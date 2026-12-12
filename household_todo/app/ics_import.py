"""A calendar file (.ics) → what a new task's form is filled with (SPEC §5.2a). Nothing is saved: the page shows
the details in the Add-a-task form and the person changes them and adds the task (or doesn't).

- **Events**: each VEVENT's SUMMARY, DTSTART (converted to Home Assistant's time zone: a `Z` time, a TZID — IANA
  or the common Windows names Outlook writes —, or a floating time taken as local; a DATE is all day), DTEND,
  LOCATION, DESCRIPTION and URL; folded lines and `\\,` `\\;` `\\n` escapes are undone. A repeating event (RRULE)
  gives its first date and says it repeats. At most MAX_EVENTS, by start time.
- **Place**: LOCATION is matched to the household's places (`match_place`) — the same address (spaces and case
  ignored), one containing the other, the first part ("Smile Dental, 123 Main St …") equal to a place's name or to
  its address's first line, or the place's name in it as whole words. Without a match the page offers a new place,
  filled with a name and address split from LOCATION (Apple's X-APPLE-STRUCTURED-LOCATION X-TITLE as the name).
  A LOCATION that is a web address (an online meeting) becomes the task's link instead.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import config, db

MAX_BYTES = 1024 * 1024
MAX_EVENTS = 50

# the zones Outlook/Exchange write by their Windows names (the usual ones; others are taken as local time)
WINDOWS_ZONES = {
    "Pacific Standard Time": "America/Los_Angeles", "Mountain Standard Time": "America/Boise",
    "US Mountain Standard Time": "America/Phoenix", "Central Standard Time": "America/Chicago",
    "Eastern Standard Time": "America/New_York", "Alaskan Standard Time": "America/Anchorage",
    "Hawaiian Standard Time": "Pacific/Honolulu", "Atlantic Standard Time": "America/Halifax",
    "GMT Standard Time": "Europe/London", "W. Europe Standard Time": "Europe/Berlin",
    "Romance Standard Time": "Europe/Paris", "Central Europe Standard Time": "Europe/Budapest",
    "India Standard Time": "Asia/Kolkata", "China Standard Time": "Asia/Shanghai",
    "Tokyo Standard Time": "Asia/Tokyo", "AUS Eastern Standard Time": "Australia/Sydney",
    "UTC": "UTC", "Coordinated Universal Time": "UTC",
}


class IcsError(ValueError):
    pass


def _unfold(text: str) -> list[str]:
    out: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]
        elif raw:
            out.append(raw)
    return out


def _split(line: str) -> tuple[str, dict, str]:
    """NAME;PARAM=V;P2="a:b":value → (NAME, {PARAM: V, …}, value); quoted parameter values may hold : and ;."""
    i, quoted = 0, False
    while i < len(line):
        c = line[i]
        if c == '"':
            quoted = not quoted
        elif c == ":" and not quoted:
            break
        i += 1
    head, value = line[:i], line[i + 1:]
    parts, cur, quoted = [], "", False
    for c in head:
        if c == '"':
            quoted = not quoted
        if c == ";" and not quoted:
            parts.append(cur)
            cur = ""
        else:
            cur += c
    parts.append(cur)
    params = {}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        params[k.strip().upper()] = v.strip().strip('"')
    return parts[0].strip().upper(), params, value


def _text(value: str) -> str:
    out, i = [], 0
    while i < len(value):
        c = value[i]
        if c == "\\" and i + 1 < len(value):
            n = value[i + 1]
            out.append("\n" if n in "nN" else n)
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out).strip()


def _zone(tzid: str | None):
    if not tzid:
        return None
    name = WINDOWS_ZONES.get(tzid, tzid).strip("/")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _when(value: str, params: dict) -> tuple[date | None, str | None]:
    """(local date, "HH:MM" or None for all day) in Home Assistant's zone."""
    v = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", v):
        try:
            return datetime.strptime(v[:8], "%Y%m%d").date(), None
        except ValueError:
            return None, None
    m = re.fullmatch(r"(\d{8})T(\d{4})(\d{2})?(Z?)", v)
    if not m:
        return None, None
    try:
        naive = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M")
    except ValueError:
        return None, None
    local = config.ZONE.tz
    if m.group(4):
        dt = naive.replace(tzinfo=timezone.utc).astimezone(local)
    else:
        zone = _zone(params.get("TZID"))
        dt = naive.replace(tzinfo=zone).astimezone(local) if zone else naive
    return dt.date(), dt.strftime("%H:%M")


def parse(data: bytes) -> list[dict]:
    if len(data) > MAX_BYTES:
        raise IcsError("That calendar file is too big (at most 1 MB).")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    lines = _unfold(text)
    if not any(l.strip().upper() == "BEGIN:VCALENDAR" for l in lines[:5]):
        raise IcsError("That isn't a calendar file (.ics).")
    events, cur, depth = [], None, 0
    for line in lines:
        name, params, value = _split(line)
        if name == "BEGIN" and value.strip().upper() == "VEVENT":
            cur, depth = {}, 0
            continue
        if cur is None:
            continue
        if name == "BEGIN":                 # an alarm inside the event: its fields aren't the event's
            depth += 1
            continue
        if name == "END":
            if depth:
                depth -= 1
                continue
            if value.strip().upper() == "VEVENT":
                events.append(cur)
                cur = None
            continue
        if depth:
            continue
        if name in ("SUMMARY", "LOCATION", "DESCRIPTION", "URL", "STATUS"):
            cur[name] = _text(value) if name != "URL" else value.strip()
        elif name in ("DTSTART", "DTEND"):
            cur[name] = _when(value, params)
        elif name == "RRULE":
            cur["RRULE"] = True
        elif name == "X-APPLE-STRUCTURED-LOCATION" and params.get("X-TITLE"):
            cur["TITLE"] = _text(params["X-TITLE"])
    out = []
    for e in events:
        if e.get("STATUS", "").upper() == "CANCELLED":
            continue
        start, start_time = e.get("DTSTART") or (None, None)
        if start is None:
            continue
        end, end_time = e.get("DTEND") or (None, None)
        if end is not None and end_time is None and start_time is None:
            end -= timedelta(days=1)                         # an all-day event's DTEND is the day after
        if end is not None and (end < start or (end == start and end_time is None and start_time is not None)):
            end, end_time = None, None
        location = " ".join((e.get("LOCATION") or "").split())[:300]
        url = e.get("URL") or ""
        if re.match(r"(?i)^https?://\S+$", location):     # an online meeting: the link, not a place
            url, location = url or location, ""
        out.append({"title": (e.get("SUMMARY") or "").strip()[:200], "date": start.isoformat(), "time": start_time,
                    "endDate": end.isoformat() if end else None, "endTime": end_time,
                    "location": location, "locationName": (e.get("TITLE") or "")[:60] or None,
                    "description": (e.get("DESCRIPTION") or "")[:4000],
                    "url": url[:2000] if re.match(r"(?i)^https?://", url) else None, "repeats": bool(e.get("RRULE"))})
    for x in out:
        x["notes"] = _notes(x)
    out.sort(key=lambda x: (x["date"], x["time"] or ""))
    return out[:MAX_EVENTS]


def _notes(e: dict) -> str:
    """The task's notes: when it ends (a task has only a start), that it repeats, then the event's description."""
    lines = []
    if e["endDate"] and e["endDate"] != e["date"]:
        lines.append(f"Until {e['endDate']}" + (f" {e['endTime']}" if e["endTime"] else ""))
    elif e["endTime"] and e["endTime"] != e["time"]:
        lines.append(f"Ends at {e['endTime']}")
    if e["repeats"]:
        lines.append("Repeats (in the calendar file) — this is the first date.")
    if e["description"]:
        lines.append(("\n" if lines else "") + e["description"])
    return "\n".join(lines)[:5000]


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", (s or "").lower()).split())


def match_place(conn, location: str, title_hint: str | None = None) -> dict | None:
    """The household's place this LOCATION is (see the module's note), or None."""
    loc = _norm(location)
    if not loc:
        return None
    head = _norm(location.split(",")[0])
    best, best_score = None, 0
    for p in conn.execute("SELECT id, name, address FROM places"):
        name, addr = _norm(p["name"]), _norm(p["address"])
        first = _norm(p["address"].split(",")[0])
        score = 0
        if addr and loc == addr:
            score = 100
        elif addr and len(addr) >= 8 and (addr in loc or (len(loc) >= 8 and loc in addr)):
            score = 90
        elif name and (head == name or (title_hint and _norm(title_hint) == name)):
            score = 85
        elif first and len(first) >= 6 and (head == first or f" {first} " in f" {loc} "):
            score = 80
        elif name and len(name) >= 3 and f" {name} " in f" {loc} ":
            score = 70
        if score > best_score:
            best, best_score = p, score
    return {"id": best["id"], "name": best["name"], "address": best["address"]} if best else None


def suggest_place(location: str, title: str | None) -> dict:
    """A name and an address for a new place, from LOCATION."""
    parts = [p.strip() for p in location.split(",") if p.strip()]
    if title:
        name, address = title, location
    elif len(parts) > 1 and not re.match(r"^\d", parts[0]):
        name, address = parts[0], ", ".join(parts[1:])
    else:
        name, address = "", location
    return {"name": name[:60], "address": address[:300]}


def for_form(conn, data: bytes) -> dict:
    """{events: [… each with place: {id, name} | null and newPlace: {name, address} | null]}."""
    events = parse(data)
    if not events:
        raise IcsError("No events in that calendar file.")
    for e in events:
        hit = match_place(conn, e["location"], e["locationName"]) if e["location"] else None
        e["place"] = {"id": hit["id"], "name": hit["name"]} if hit else None
        e["newPlace"] = suggest_place(e["location"], e["locationName"]) if e["location"] and not hit else None
    return {"events": events}
