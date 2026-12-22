"""Lock after goes up to 2 hours (2.4.0): the setting, the API and an older database whose users table still says
CHECK (auto_lock_minutes BETWEEN 1 AND 60)."""
from base import ADMIN, ApiTestCase, reset_state, sql
import _env  # noqa: F401

import os
import sqlite3
import unittest
from pathlib import Path

from app import config, db, sessions


class LockAfter(ApiTestCase):
    def test_two_hours_is_allowed_and_more_isnt(self):
        self.set_up(ADMIN)
        self.ok(self.put("/api/me/settings", {"autoLockMinutes": 120}))
        self.assertEqual(self.get("/api/me").json()["autoLockMinutes"], 120)
        self.assertEqual(self.put("/api/me/settings", {"autoLockMinutes": 121}).status_code, 422)
        self.ok(self.put("/api/me/settings", {"autoLockMinutes": 90}))
        with self.assertRaises(sqlite3.IntegrityError):                  # the table says so too
            sql("UPDATE users SET auto_lock_minutes = 121 WHERE id = 'u-admin'")

    def test_a_two_hour_lock_keeps_a_session_open_past_an_hour(self):
        self.set_up(ADMIN)
        self.ok(self.put("/api/me/settings", {"autoLockMinutes": 120}))
        s = sessions._sessions[self.tokens["u-admin"]]
        s.last -= 61 * 60                                                 # idle an hour and a minute: still open
        sessions.expire_idle()
        self.assertIn(self.tokens["u-admin"], sessions._sessions)
        s.last -= 60 * 60                                                 # past two hours: locked
        sessions.expire_idle()
        self.assertNotIn(self.tokens["u-admin"], sessions._sessions)

    def test_settings_offer_one_and_a_half_and_two_hours(self):
        js = (Path(__file__).resolve().parents[1] / "app" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("[1, 2, 5, 10, 15, 30, 60, 90, 120]", js)
        self.assertIn('n === 120 ? "2 hours"', js)
        self.assertIn("function lockLeft(sec)", js)                       # the countdown shows h:mm:ss past an hour


class OlderDatabase(unittest.TestCase):
    def setUp(self):
        reset_state()

    def test_the_60_minute_check_is_widened_and_nothing_is_lost(self):
        sessions.end_all()
        for ext in ("", "-wal", "-shm"):
            if os.path.exists(config.DB_PATH + ext):
                os.remove(config.DB_PATH + ext)
        old_schema = db.SCHEMA.replace("BETWEEN 1 AND 120", "BETWEEN 1 AND 60")
        c = sqlite3.connect(config.DB_PATH)
        c.executescript(old_schema)
        c.execute("ALTER TABLE users ADD COLUMN extra_from_later TEXT")   # a column added at start-up keeps its place
        c.execute("INSERT INTO users (id, name, auto_lock_minutes, created_at, extra_from_later) VALUES ('u-1', 'Asha', 45, 'x', 'kept')")
        c.execute("INSERT INTO vaults (id, kind, password_mode, name, owner_user_id, created_at) "
                  "VALUES ('v-1', 'personal', 'chosen', 'Mine', 'u-1', 'x')")
        c.commit()
        self.assertIn("BETWEEN 1 AND 60)", c.execute("SELECT sql FROM sqlite_master WHERE name = 'users'").fetchone()[0])
        c.close()

        db.init_db()
        db.init_db()                                                      # a second start changes nothing
        table = sql("SELECT sql FROM sqlite_master WHERE name = 'users'")[0]["sql"]
        self.assertIn("BETWEEN 1 AND 120)", table)
        self.assertNotIn("users_widened", table)
        self.assertEqual(sql("SELECT name, auto_lock_minutes, extra_from_later FROM users WHERE id = 'u-1'"),
                         [{"name": "Asha", "auto_lock_minutes": 45, "extra_from_later": "kept"}])
        self.assertEqual(sql("SELECT owner_user_id FROM vaults WHERE id = 'v-1'"), [{"owner_user_id": "u-1"}])
        sql("UPDATE users SET auto_lock_minutes = 120 WHERE id = 'u-1'")
        with self.assertRaises(sqlite3.IntegrityError):                   # foreign keys still checked
            sql("INSERT INTO vaults (id, kind, password_mode, name, owner_user_id, created_at) "
                "VALUES ('v-2', 'shared', 'chosen', 'X', 'nobody', 'x')")
        self.assertEqual(sql("PRAGMA foreign_key_check"), [])


if __name__ == "__main__":
    unittest.main()
