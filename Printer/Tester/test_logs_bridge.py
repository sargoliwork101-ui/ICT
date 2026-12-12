# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل لاگ ورود و آمار — بدون tkinter
# Version: 1.47.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `logs_bridge.py` نوشته شدند.

قرارداد: همان چیزی که پنجرهٔ `login_log.py` نشان می‌داد: رویدادهای حساب از
`auth.UserStore.list_events` با جستجو، فیلتر نوع رویداد و «فقط خودم»، تاریخ شمسی
و برچسب فارسی رویداد (`auth.action_label`). آمار چاپ از `storage.PrintHistory.stats`.
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import auth         # noqa: E402
import logs_bridge  # noqa: E402
import storage      # noqa: E402


class LogsBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "logs.db")
        self.history = storage.PrintHistory(self.db)
        self.store = auth.UserStore(self.db)
        self.bridge = logs_bridge.LogsBridge(self.store, self.history, current_user="admin")
        self.store.log_event("admin", "login_ok")
        self.store.log_event("admin", "logout")
        self.store.log_event("operator", "login_fail", detail="wrong_password")
        self.store.log_event("admin", "password_change", actor="admin", detail="خودش")
        self.history.record_printed("U-1", "b.txt", "PASS", "POSTEK")
        self.history.record_event("U-2", "c.txt", "FAIL", "failed", "POSTEK", "jam")

    def tearDown(self):
        self.tmp.cleanup()


class TestLoginEvents(LogsBase):
    def test_rows_are_newest_first_with_display_fields(self):
        data = self.bridge.login_events()
        self.assertTrue(data["ok"])
        self.assertEqual(data["count"], 4)
        self.assertEqual(len(data["rows"]), 4)
        for row in data["rows"]:
            for key in ("created_at", "created_at_text", "username", "action",
                        "action_label", "actor", "detail"):
                self.assertIn(key, row)
        self.assertRegex(data["rows"][0]["created_at_text"], r"^[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2} — ")

    def test_action_labels_are_persian(self):
        labels = {row["action"]: row["action_label"]
                  for row in self.bridge.login_events()["rows"]}
        self.assertEqual(labels["login_ok"], "ورود موفق")
        self.assertEqual(labels["login_fail"], "ورود ناموفق")
        self.assertEqual(labels["logout"], "خروج")
        self.assertEqual(labels["password_change"], "تغییر رمز")

    def test_action_filter(self):
        data = self.bridge.login_events(action="login_fail")
        self.assertEqual([r["username"] for r in data["rows"]], ["operator"])
        self.assertEqual(data["action"], "login_fail")

    def test_search_filter(self):
        data = self.bridge.login_events(search="wrong_password")
        self.assertEqual(len(data["rows"]), 1)

    def test_only_me_filter(self):
        data = self.bridge.login_events(only_me=True)
        self.assertEqual({r["username"] for r in data["rows"]}, {"admin"})
        self.assertTrue(data["only_me"])

    def test_filters_catalog_is_offered(self):
        filters = self.bridge.login_events()["filters"]
        self.assertEqual(filters[0], {"label": "همهٔ رویدادها", "value": ""})
        values = [f["value"] for f in filters]
        for action in auth.ACTIONS:
            self.assertIn(action, values)
        self.assertEqual({f["label"] for f in filters if f["value"]},
                         {auth.action_label(a) for a in auth.ACTIONS})

    def test_unknown_action_filter_is_ignored(self):
        data = self.bridge.login_events(action="hack")
        self.assertEqual(data["count"], 4)

    def test_limit_is_clamped(self):
        self.assertEqual(len(self.bridge.login_events(limit=2)["rows"]), 2)
        self.assertEqual(len(self.bridge.login_events(limit="x")["rows"]), 4)

    def test_payload_is_json_safe(self):
        json.dumps(self.bridge.login_events(), ensure_ascii=False)


class TestStats(LogsBase):
    def test_stats_come_from_print_history(self):
        data = self.bridge.stats()
        self.assertTrue(data["ok"])
        stats = data["stats"]
        self.assertEqual(stats["printed"], 1)
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["duplicates"], 0)
        self.assertIn("pass_printed", stats)      # ۱.۴۷.۰
        self.assertEqual(data["stats_period"]["days"], 1)


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):
        src = open(os.path.join(CODE_DIR, "logs_bridge.py"), encoding="utf-8").read()
        for banned in ("import tkinter", "import webview", "http.server"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل لاگ باشد")



class TestUserProfile147(LogsBase):
    """۱.۴۷.۰ — «می‌خوام بتونم کاربر رو کامل ترک کنم»: پروندهٔ کاربر از پل لاگ."""

    def test_empty_username_is_rejected_softly(self):
        result = self.bridge.user_profile("")
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])

    def test_profile_of_admin_has_identity_prints_and_account(self):
        self.history.record_printed("U-3", "a.txt", "PASS", "POSTEK", user="admin")
        result = self.bridge.user_profile("admin")
        self.assertTrue(result["ok"])
        self.assertEqual(result["user"]["username"], "admin")
        self.assertTrue(result["user"]["exists"])
        self.assertEqual(result["account"]["logins"], 1)
        self.assertEqual(result["account"]["logouts"], 1)
        self.assertEqual(result["account"]["password_changes"], 1)
        self.assertEqual(result["prints"]["pass_printed"], 1)
        self.assertEqual(result["period"]["days"], 1)
        self.assertEqual(result["period"]["label"], storage.period_label(1))
        self.assertEqual(len(result["period"]), 2)

    def test_profile_labels_are_persian_and_serializable(self):
        self.store.log_event("ghost", "login_fail")
        result = self.bridge.user_profile("ghost")
        self.assertTrue(result["ok"])
        self.assertFalse(result["user"]["exists"])
        self.assertEqual(result["user"]["last_login_text"], "—")
        for row in result["account"]["recent"]:
            self.assertTrue(row["action_label"])
            self.assertTrue(row["created_at_text"])
        json.dumps(result, ensure_ascii=False)

    def test_profile_respects_the_period(self):
        self.history.set_period_days(7)
        result = self.bridge.user_profile("admin")
        self.assertEqual(result["period"]["days"], 7)
        self.assertEqual(result["user"]["username"], "admin")


if __name__ == "__main__":
    unittest.main()
