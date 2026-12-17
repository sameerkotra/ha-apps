"""In-app PDF viewer (see app/pdfview.py for why it renders page images).

    GET /pdf-view?kind=statement|utility|toll&id=N[&q=text][&amount=12.34][&embed=1]
    GET /pdf-page?kind=...&id=N&page=P            (one page as a PNG)

Opened in the same window (or inside a modal on the Uploads page), never a new
tab — a new tab is handed to the phone's own browser by the Home Assistant app,
which has no Home Assistant session and answers 401.

Scoping: the acting user's own rows; an admin (the debug views' audience) may
open any row. Only files inside PENDING_DIR are ever read (app/storage.py). The PDF is gone once a
statement has completed, in which case the page says so instead of erroring.
"""
import math
import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates

from ..auth import User, get_acting_user, get_current_user
from .. import storage
from ..db import get_db
from ..pdfview import find_hits, load_pages, render_page, stamp_tag
from ..version import APP_VERSION
from .accounts import _acting_banner, _acting_qs
from .upload import statement_flows

router = APIRouter()
from ..template_filters import install as _install_filters
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))
_install_filters(templates.env)
templates.env.globals["app_version"] = APP_VERSION


# What a viewer link may ask for: a search text and a few amounts to highlight. Each one is matched
# against every word of every page, so they are capped.
MAX_QUERY_CHARS = 200
MAX_AMOUNTS = 10
# The page images never change for a given file (the address carries the file's stamp), so the
# browser may keep them for a day instead of fetching every page again on each visit.
PAGE_CACHE = "private, max-age=86400"


def _money(value: float) -> str:
    return f"{value:,.2f}"


_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")


def _date_texts(iso: str | None) -> list[str]:
    """The ways a statement or bill usually prints a date: 12/05/2026, 12/5/2026, 12/05/26, Dec 5, 2026,
    December 5, 2026 (matched word by word, punctuation ignored)."""
    try:
        y, m, d = (int(x) for x in (iso or "")[:10].split("-"))
    except ValueError:
        return []
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return []
    month = _MONTHS[m - 1]
    return list(dict.fromkeys([f"{m:02d}/{d:02d}/{y}", f"{m}/{d}/{y}", f"{m:02d}/{d:02d}/{y % 100:02d}",
                               f"{month[:3]} {d}, {y}", f"{month} {d}, {y}", f"{d} {month[:3]} {y}"]))


def _number_text(value: float) -> str:
    """742.0 → "742"; 1234.5 → "1234.5" (a printed "1,234.5" matches: commas are ignored)."""
    return f"{value:.0f}" if float(value).is_integer() else f"{value:g}"


def _amount(kind: str, label: str, value) -> dict:
    return {"kind": kind, "label": label, "amount": value, "display": _money(value) if value is not None else "—"}


def _texts(kind: str, label: str, display: str, texts: list[str]) -> dict:
    return {"kind": kind, "label": label, "texts": texts, "display": display}


def _resolve(conn: sqlite3.Connection, kind: str, id_: int, current: User, acting: User) -> dict | None:
    """What the viewer needs about one document, or None when it isn't the caller's.

    The same for a bank statement, a utility bill and a toll statement: `targets` (the figures highlighted in the
    PDF), `facts` (figures shown, not looked for: the number of transactions, of passes), `state` ("awaiting" its
    confirmation, "review" — a check failed — or None), `notice` (why it needs review), `confirm` (how the viewer's
    Confirm button confirms it: {action, fields, note}, or None when it can't be confirmed from here) and `review`
    (the Check & confirm or Review page)."""
    if kind == "statement":
        sql = ("SELECT s.id, s.user_id, s.pdf_path, s.original_filename, s.status, s.needs_confirmation, s.confirmed_at, "
               "s.previous_balance, s.new_balance, s.balance_mismatch, s.statement_period, "
               "a.name AS account_name, a.type AS account_type FROM statements s JOIN accounts a ON a.id = s.account_id "
               "WHERE s.id = ? AND s.deleted_at IS NULL")
    elif kind == "utility":
        sql = ("SELECT * FROM utility_bills WHERE id = ? AND deleted_at IS NULL")
    elif kind == "toll":
        sql = ("SELECT * FROM toll_statements WHERE id = ? AND deleted_at IS NULL")
    else:
        return None
    params: list = [id_]
    if not current.is_admin:
        sql += " AND " + ("s." if kind == "statement" else "") + "user_id = ?"
        params.append(acting.id)
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return None
    mine = row["user_id"] == acting.id
    pending = row["status"] == "pending_review" and mine
    doc = {"id": row["id"], "user_id": row["user_id"], "pdf_path": row["pdf_path"], "kind": kind,
           "facts": [], "notice": None, "confirm": None, "review": None, "state": None}
    if kind == "statement":
        flow = statement_flows(conn, row["user_id"], id_).get(id_, {"money_in": 0, "money_out": 0})
        txn_count, flagged = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(review_status = 'pending_review'), 0) FROM transactions "
            "WHERE statement_id = ? AND deleted_at IS NULL", (id_,)).fetchone()
        doc["title"] = f"{row['account_name']} — {row['original_filename'] or 'statement'}"
        doc["targets"] = [_amount("in", "Money in", flow["money_in"]), _amount("out", "Money out", flow["money_out"])]
        if row["previous_balance"] is not None:
            doc["targets"].append(_amount("balance", "Opening balance", row["previous_balance"]))
        if row["new_balance"] is not None:
            doc["targets"].append(_amount("balance", "Closing balance", row["new_balance"]))
        doc["facts"] = [("Transactions", f"{txn_count:,}")]
        if row["statement_period"]:
            doc["facts"].append(("Period", row["statement_period"]))
        if row["account_type"] == "credit_card":
            doc["card_hint"] = True
        awaiting = pending and bool(row["needs_confirmation"]) and not row["confirmed_at"]
        if awaiting:
            doc["state"] = "awaiting"
            doc["review"] = ("Check & confirm", f"statement-confirm?id={id_}")
            note = None
            if flagged:
                note = (f"{flagged} transaction{'s' if flagged != 1 else ''} still need{'' if flagged != 1 else 's'} "
                        "review: confirming records your check, and the statement completes once "
                        f"{'they are' if flagged != 1 else 'it is'} resolved on the Review page.")
            if row["balance_mismatch"]:
                doc["notice"] = f"Balance check: {row['balance_mismatch']} Confirming also acknowledges this."
            doc["confirm"] = {"action": "statement-confirm", "fields": {"id": id_}, "note": note}
        elif pending:
            doc["state"] = "review"
            doc["review"] = ("Review", f"review?statement_id={id_}")
            doc["notice"] = (f"{flagged} transaction{'s' if flagged != 1 else ''} need{'' if flagged != 1 else 's'} "
                             "review — approve or correct them on the Review page.") if flagged else (
                row["balance_mismatch"] or "This statement needs review.")
        doc["back"] = "uploads"
    elif kind == "toll":
        doc["title"] = f"Tolls — {row['original_filename'] or 'toll statement'}"
        # The printed Grand Totals is what the passes are checked against (it prints negative; matched as a
        # positive amount).
        printed = row["total_tolls_printed"]
        doc["targets"] = [_amount("total", "Grand Totals", printed)] if printed else []
        if pending:
            from .toll_statements import _load_extractions
            from ..parser.toll_pipeline import default_rows, diff_extractions
            det, ai = _load_extractions(row)
            diff = diff_extractions(det, ai) if det and ai else {"agree": [], "differ": []}
            rows = default_rows(diff)
            total = round(sum(r["amount"] for r in rows), 2)
            doc["facts"] = [("Passes", f"{len(rows):,}"), ("Passes add up to", _money(total))]
            if diff["differ"]:
                doc["facts"].append(("Readings disagree on", f"{len(diff['differ'])} pass{'es' if len(diff['differ']) != 1 else ''}"))
            doc["state"] = "review"
            doc["review"] = ("Review", f"toll-review?id={id_}")
            if printed is not None and round(printed - total, 2):
                doc["notice"] = (f"The passes add up to {_money(total)}, the Grand Totals is {_money(printed)}: "
                                 "confirming records the difference as acknowledged.")
            note = None
            if diff["differ"]:
                n = len(diff["differ"])
                note = (f"Confirming from here keeps the pre-selected reading of the {n} pass{'es' if n != 1 else ''} "
                        "the two readings disagree on — open Review to choose, edit or add passes.")
            doc["confirm"] = {"action": "toll-resolve", "fields": {"id": id_}, "note": note}
        else:
            count = conn.execute("SELECT COUNT(*) FROM toll_transactions WHERE statement_id = ? AND deleted_at IS NULL",
                                 (id_,)).fetchone()[0]
            doc["facts"] = [("Passes", f"{count:,}")]
        doc["back"] = "tolls?tab=upload"
    else:
        doc["title"] = f"{row['provider']} — {row['original_filename'] or 'bill'}"
        doc["targets"] = [_amount("total", "Bill total", row["cost"])] if row["cost"] is not None else []
        if row["usage_amount"] is not None:
            shown = _number_text(row["usage_amount"])
            doc["targets"].append(_texts("usage", "Usage", f"{shown} {row['usage_unit'] or ''}".strip(), [shown]))
        for label, column in (("Period start", "period_start_date"), ("Period end", "period_end_date"),
                              ("Due date", "due_date")):
            if row[column]:
                doc["targets"].append(_texts("date", label, row[column], _date_texts(row[column])))
        if pending:
            awaiting = bool(row["needs_confirmation"]) and not row["error_message"]
            doc["state"] = "awaiting" if awaiting else "review"
            doc["review"] = ("Check & confirm" if awaiting else "Review", f"utility-review?id={id_}")
            if not awaiting:
                doc["notice"] = row["error_message"] or "This bill was flagged for review."
            if row["cost"] is not None and row["period_start_date"] and row["period_end_date"]:
                # utility-resolve with the values as read (the review page sends the person's edits instead)
                fields = {"id": id_, "period_start_date": row["period_start_date"],
                          "period_end_date": row["period_end_date"], "cost": f"{row['cost']:.2f}",
                          "usage_amount": "" if row["usage_amount"] is None else _number_text(row["usage_amount"]),
                          "usage_unit": row["usage_unit"] or "", "due_date": row["due_date"] or "",
                          "account_number_last4": row["account_number_last4"] or ""}
                meter = conn.execute("SELECT * FROM electric_meter_details WHERE utility_bill_id = ?",
                                     (id_,)).fetchone() if row["utility_type"] == "electric" else None
                if meter is not None:
                    from ..parser.utility_pipeline import _METER_COLUMNS
                    for col in _METER_COLUMNS:
                        fields[f"meter_{col}"] = "" if meter[col] is None else repr(meter[col])
                doc["confirm"] = {"action": "utility-resolve", "fields": fields, "note": None}
            else:
                doc["notice"] = ((doc["notice"] + " ") if doc["notice"] else "") + \
                    "The cost or the billing period wasn't read, so fill them in on the review page."
        doc["back"] = "utilities?tab=upload"
    return doc


def _path_or_none(doc: dict) -> str | None:
    return storage.stored_path(doc["pdf_path"])


@router.get("/pdf-view")
def pdf_view(
    request: Request,
    kind: str,
    id: int,
    q: str = "",
    embed: int = 0,
    current: User = Depends(get_current_user),
    acting: User = Depends(get_acting_user),
):
    conn = get_db()
    try:
        doc = _resolve(conn, kind, id, current, acting)
    finally:
        conn.close()

    qs = _acting_qs(current, acting)
    context = {
        "user": acting, "embed": bool(embed), "doc": doc, "q": q.strip()[:MAX_QUERY_CHARS], "pages": [], "summary": [],
        "acting_qs": qs, "acting_as_banner": _acting_banner(current, acting),
        "active_page": {"utility": "utilities", "toll": "tolls"}.get(kind, "uploads"), "tab": "upload",
        "error": None,
    }
    if doc is None:
        return templates.TemplateResponse(request, "not_found.html", {"user": acting}, status_code=404)

    path = _path_or_none(doc)
    if path is None:
        context["error"] = "The PDF is no longer available — it is deleted once a statement completes."
        return templates.TemplateResponse(request, "pdf_view.html", context)

    try:
        pages = load_pages(path)
        doc["stamp"] = stamp_tag(path)
    except Exception as exc:  # surfaced on the page, not a 500
        context["error"] = f"Could not read this PDF: {exc}"
        return templates.TemplateResponse(request, "pdf_view.html", context)

    # Figures to highlight: the document's own (amounts, and texts in their usual printed forms), any ?amount=,
    # and the search text.
    targets = []
    for t in doc["targets"]:
        if t.get("amount"):
            targets.append({"kind": t["kind"], "label": t["label"], "amount": t["amount"]})
        for text in t.get("texts") or []:
            targets.append({"kind": t["kind"], "label": t["label"], "text": text})
    for raw in request.query_params.getlist("amount")[:MAX_AMOUNTS]:
        try:
            value = abs(float(raw[:40]))
        except ValueError:
            continue
        if math.isfinite(value):
            targets.append({"kind": "find", "label": "Amount", "amount": value})
    if context["q"]:
        targets.append({"kind": "find", "label": context["q"], "text": context["q"]})
    per_page = find_hits(pages, targets)

    context["pages"] = [
        {"number": i + 1, "width": p["width"], "height": p["height"], "hits": per_page[i]}
        for i, p in enumerate(pages)
    ]
    # One line per figure: where it was found (page numbers) or that it wasn't.
    for t in doc["targets"]:
        searched = bool(t.get("amount") or t.get("texts"))
        found = sorted({pg["number"] for pg in context["pages"] for h in pg["hits"]
                        if h["kind"] == t["kind"] and h["label"] == t["label"]}) if searched else []
        context["summary"].append({"kind": t["kind"], "label": t["label"], "amount": t["display"],
                                   "pages": found, "searched": searched})
    if context["q"]:
        pages_found = sorted({pg["number"] for pg in context["pages"] for h in pg["hits"] if h["kind"] == "find" and h["label"] == context["q"]})
        context["q_pages"] = pages_found
    return templates.TemplateResponse(request, "pdf_view.html", context)


@router.get("/pdf-page")
def pdf_page(
    kind: str,
    id: int,
    page: int,
    v: str = "",
    current: User = Depends(get_current_user),
    acting: User = Depends(get_acting_user),
):
    conn = get_db()
    try:
        doc = _resolve(conn, kind, id, current, acting)
    finally:
        conn.close()
    path = _path_or_none(doc) if doc else None
    if path is None:
        return Response("PDF not found", status_code=404)
    if not 1 <= page <= len(load_pages(path)):
        return Response("No such page", status_code=404)
    # Cached by the browser only when the address names this very file (v= is its stamp).
    cache = PAGE_CACHE if v and v == stamp_tag(path) else "no-store"
    return Response(render_page(path, page), media_type="image/png", headers={"Cache-Control": cache})
