"""A calendar file (.ics) fills the Add-a-task form (SPEC §5.2a): nothing is saved; the time in Home Assistant's zone;
the location matched to a saved place, or a new place offered with a name and address; online meetings as the link;
several events; the file's limits. All events, places and addresses here are invented."""
import _env  # noqa: F401  (must be first)

import unittest

from test_api import ALICE, ApiBase

from app import config, db, ics_import


def ics(*events, crlf=True):
    body = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Test//EN"]
    for e in events:
        body += ["BEGIN:VEVENT", *e, "END:VEVENT"]
    body.append("END:VCALENDAR")
    return ("\r\n" if crlf else "\n").join(body).encode()


DENTIST = ["UID:1@test", "SUMMARY:Dentist check\\, cleaning", "DTSTART;TZID=America/New_York:20261215T090000",
           "DTEND;TZID=America/New_York:20261215T100000",
           "LOCATION:Smile Dental\\, 123 Main St\\, Riverton\\, CO 802", " 02",          # a folded line
           "DESCRIPTION:Bring the\\ninsurance card", "BEGIN:VALARM", "DESCRIPTION:Reminder", "TRIGGER:-PT1H",
           "END:VALARM"]


class Parsing(unittest.TestCase):
    def setUp(self):
        config.set_timezone("America/Chicago")

    def tearDown(self):
        config.set_timezone("UTC")

    def test_an_event(self):
        [e] = ics_import.parse(ics(DENTIST))
        self.assertEqual((e["title"], e["date"], e["time"]), ("Dentist check, cleaning", "2026-12-15", "08:00"))
        self.assertEqual(e["location"], "Smile Dental, 123 Main St, Riverton, CO 80202")
        self.assertEqual(e["notes"], "Ends at 09:00\n\nBring the\ninsurance card")           # not the alarm's text
        self.assertFalse(e["repeats"])

    def test_times(self):
        cases = [("DTSTART:20261215T180000Z", ("2026-12-15", "12:00")),
                 ("DTSTART:20261215T180000", ("2026-12-15", "18:00")),                     # floating: local
                 ("DTSTART;TZID=Pacific Standard Time:20261215T090000", ("2026-12-15", "11:00")),   # Outlook
                 ("DTSTART;TZID=Nowhere/Strange:20261215T090000", ("2026-12-15", "09:00")),
                 ("DTSTART;VALUE=DATE:20261224", ("2026-12-24", None)),
                 ("DTSTART:20261216T050000Z", ("2026-12-15", "23:00"))]                     # the day before here
        for line, want in cases:
            with self.subTest(line=line):
                [e] = ics_import.parse(ics(["SUMMARY:x", line]))
                self.assertEqual((e["date"], e["time"]), want)

    def test_all_day_and_multi_day_and_repeats(self):
        [e] = ics_import.parse(ics(["SUMMARY:Trip", "DTSTART;VALUE=DATE:20261224", "DTEND;VALUE=DATE:20261227",
                                    "RRULE:FREQ=YEARLY"]))
        self.assertEqual((e["endDate"], e["repeats"]), ("2026-12-26", True))
        self.assertTrue(e["notes"].startswith("Until 2026-12-26\nRepeats"))
        [one] = ics_import.parse(ics(["SUMMARY:Day off", "DTSTART;VALUE=DATE:20261224", "DTEND;VALUE=DATE:20261225"]))
        self.assertEqual(one["notes"], "")                                                # one day: nothing to say

    def test_online_meeting_cancelled_and_order(self):
        evs = ics_import.parse(ics(
            ["SUMMARY:Later", "DTSTART:20261220T150000Z", "LOCATION:https://meet.example.com/abc"],
            ["SUMMARY:Gone", "DTSTART:20261216T150000Z", "STATUS:CANCELLED"],
            ["SUMMARY:Sooner", "DTSTART:20261218T150000Z", "URL:https://school.example.org/play"],
            ["SUMMARY:No start"], crlf=False))
        self.assertEqual([e["title"] for e in evs], ["Sooner", "Later"])
        self.assertEqual((evs[1]["location"], evs[1]["url"]), ("", "https://meet.example.com/abc"))
        self.assertEqual(evs[0]["url"], "https://school.example.org/play")

    def test_apple_place_title(self):
        [e] = ics_import.parse(ics(["SUMMARY:Lunch", "DTSTART:20261218T190000Z", "LOCATION:42 Elm Road\\, Riverton",
                                    'X-APPLE-STRUCTURED-LOCATION;VALUE=URI;X-TITLE="Corner Cafe":geo:39.7,-104.9']))
        self.assertEqual(e["locationName"], "Corner Cafe")
        self.assertEqual(ics_import.suggest_place(e["location"], e["locationName"]),
                         {"name": "Corner Cafe", "address": "42 Elm Road, Riverton"})

    def test_not_a_calendar_or_too_big(self):
        for bad in (b"hello", b"BEGIN:VCARD\r\nEND:VCARD", b"x" * (ics_import.MAX_BYTES + 1)):
            with self.assertRaises(ics_import.IcsError):
                ics_import.parse(bad)

    def test_suggested_places(self):
        s = ics_import.suggest_place
        self.assertEqual(s("Smile Dental, 123 Main St, Riverton", None), {"name": "Smile Dental", "address": "123 Main St, Riverton"})
        self.assertEqual(s("123 Main St, Riverton", None), {"name": "", "address": "123 Main St, Riverton"})
        self.assertEqual(s("Conference room B", None), {"name": "", "address": "Conference room B"})


class ReadRoute(ApiBase):
    def read(self, data, h=ALICE, name="invite.ics"):
        return self.c.post("/api/ics/read", files={"file": (name, data, "text/calendar")}, headers=h)

    def test_matches_saved_places_and_saves_nothing(self):
        clinic = self.post("/api/places", {"name": "Smile Dental", "address": "77 Other Ave"}).json()
        home = self.post("/api/places", {"name": "Grandma", "address": "123  MAIN st, Riverton, CO 80202"}).json()
        school = self.post("/api/places", {"name": "Oak School", "address": "9 Oak Lane, Riverton"}).json()
        with db.get_conn() as conn:
            before = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], \
                conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
        r = self.read(ics(DENTIST,
                          ["SUMMARY:Play", "DTSTART:20261218T010000Z", "LOCATION:Oak School"],
                          ["SUMMARY:Drop-off", "DTSTART:20261219T150000Z", "LOCATION:9 Oak Lane"],
                          ["SUMMARY:Party", "DTSTART:20261220T150000Z", "LOCATION:Fun Zone\\, 5 Pine St\\, Lakeside"]))
        self.assertEqual(r.status_code, 200, r.text)
        evs = r.json()["events"]
        self.assertEqual(evs[0]["place"], {"id": home["id"], "name": "Grandma"})        # the same address, any spacing
        self.assertIsNone(evs[0]["newPlace"])
        self.assertEqual(evs[1]["place"]["id"], school["id"])                           # by its name
        self.assertEqual(evs[2]["place"]["id"], school["id"])                           # by its address's first line
        self.assertIsNone(evs[3]["place"])
        self.assertEqual(evs[3]["newPlace"], {"name": "Fun Zone", "address": "5 Pine St, Lakeside"})
        self.assertNotEqual(evs[0]["place"]["id"], clinic["id"])
        with db.get_conn() as conn:
            after = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], \
                conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
        self.assertEqual(before, after)                                                  # nothing was created

    def test_refusals(self):
        r = self.read(b"not a calendar")
        self.assertEqual(r.status_code, 422)
        self.assertIn("isn't a calendar file", r.json()["detail"])
        r = self.read(ics(["SUMMARY:No start"]))
        self.assertEqual(r.status_code, 422)
        self.assertIn("No events", r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
