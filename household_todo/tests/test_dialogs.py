"""Questions use the app's own dialog (UI.confirmDialog through ask()), never the browser's alert / confirm / prompt
boxes: those look foreign inside the Home Assistant app and some phone web views don't show them at all."""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
POPUP = re.compile(r"(?<![.\w])(?:alert|confirm|prompt)\(")


class NoBrowserPopUps(unittest.TestCase):
    def test_no_alert_confirm_or_prompt_in_the_pages(self):
        for js in sorted(STATIC.glob("*.js")):
            with self.subTest(js.name):
                self.assertEqual(POPUP.findall(js.read_text(encoding="utf-8")), [])

    def test_ask_is_the_shared_dialog_and_every_question_waits_for_it(self):
        app = (STATIC / "app.js").read_text(encoding="utf-8")
        self.assertIn("UI.confirmDialog(title, message", app)
        for name in ("app.js", "maintenance.js"):
            text = (STATIC / name).read_text(encoding="utf-8")
            calls = re.findall(r"(.)ask\(\"", text)
            self.assertTrue(calls, name)
            self.assertEqual(text.count("await ask(\""), len(calls), name)   # an un-awaited ask() would always be truthy


if __name__ == "__main__":
    unittest.main()
