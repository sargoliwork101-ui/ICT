# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل لاگ ورود و آمار — بدون tkinter
# Version: 1.48.0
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
        with open(os.path.join(CODE_DIR, "logs_bridge.py"), encoding="utf-8") as fh:
            src = fh.read()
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

    def test_profile_all_history_returns_all_days_fail_labels_and_case_insensitive(self):
        import sqlite3
        with sqlite3.connect(self.db) as conn:
            for i in range(15):
                day = "2026-12-16" if i >= 3 else "2026-12-10"
                result_kind = "skipped_empty" if i == 2 else "printed"
                status = "FAIL" if i in (0, 2, 14) else "PASS"
                conn.execute(
                    "INSERT INTO events(unique_id, filename, status, result, printer, detail, "
                    "created_at, user) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                    (f"P-{i}", f"f{i}.txt", status, result_kind, "POSTEK", "",
                     f"{day}T10:{i:02d}:00", "Admin" if i == 0 else "admin"))
            for i in range(15):
                day = "2026-12-16" if i >= 3 else "2026-12-10"
                conn.execute(
                    "INSERT INTO account_events(username, action, actor, detail, created_at) "
                    "VALUES(?, ?, ?, ?, ?)",
                    ("Admin" if i == 0 else "admin", "login_ok", "", "", f"{day}T09:{i:02d}:00"))
        profile = self.bridge.user_profile("admin", days=0)
        self.assertTrue(profile["ok"])
        self.assertEqual(profile["user"]["username"], "admin")
        self.assertEqual(profile["prints"]["total_events"], 15)
        self.assertEqual(len(profile["prints_recent"]), 15)
        self.assertEqual({r["created_at"][:10] for r in profile["prints_recent"]},
                         {"2026-12-10", "2026-12-16"})
        by_uid = {r["unique_id"]: r for r in profile["prints_recent"]}
        self.assertEqual(by_uid["P-14"]["result_label"], "چاپ FAIL")
        self.assertEqual(by_uid["P-14"]["result_tone"], "ok")
        self.assertEqual(by_uid["P-0"]["result_label"], "چاپ FAIL")
        self.assertEqual(by_uid["P-2"]["result_label"], "FAIL — متن خالی")
        self.assertEqual(by_uid["P-2"]["result_tone"], "err")
        self.assertEqual(len(profile["account"]["recent"]), profile["account"]["total"])
        self.assertIn("2026-12-10", {r["created_at"][:10] for r in profile["account"]["recent"]})

    def test_login_events_search_matches_jalali_and_persian_action_label(self):
        import jalali
        jalali_today = jalali.format_date(
            self.bridge.login_events()["rows"][0]["created_at"])
        ascii_today = jalali_today.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        self.assertGreaterEqual(len(self.bridge.login_events(search=jalali_today)["rows"]), 1)
        self.assertGreaterEqual(len(self.bridge.login_events(search=ascii_today)["rows"]), 1)
        fail_rows = self.bridge.login_events(search="ورود ناموفق")["rows"]
        self.assertEqual([r["username"] for r in fail_rows], ["operator"])

    def test_no_5000_cap_on_search_filter_paging_and_profile_totals(self):
        import sqlite3
        with sqlite3.connect(self.db) as conn:
            conn.executemany(
                "INSERT INTO account_events(username, action, actor, detail, created_at) "
                "VALUES(?, ?, ?, ?, ?)",
                [("admin", "login_ok", "", f"bulk-{i}", f"2026-12-16T08:00:{i % 60:02d}")
                 for i in range(5010)])
            conn.execute("UPDATE account_events SET detail='NEEDLE_OLD' WHERE id=1")
        found = self.bridge.login_events(search="NEEDLE_OLD")
        self.assertEqual(found["total"], 1)
        self.assertEqual(len(found["rows"]), 1)
        self.assertEqual(found["rows"][0]["detail"], "NEEDLE_OLD")
        page1 = self.bridge.login_events(limit=500, offset=0)
        page2 = self.bridge.login_events(limit=500, offset=500)
        self.assertEqual(page1["total"], 5014)
        self.assertTrue(page1["has_more"])
        self.assertEqual(len(page2["rows"]), 500)
        self.assertTrue({r["id"] for r in page1["rows"]}.isdisjoint({r["id"] for r in page2["rows"]}))
        profile = self.bridge.user_profile("admin", days=0)
        self.assertEqual(profile["account"]["total"], 5013)
        self.assertEqual(profile["account"]["logins"], 5011)
        self.assertEqual(len(profile["account"]["recent"]), logs_bridge.PROFILE_RECENT_LIMIT)

    def test_dup_declined_is_in_filters(self):
        filters = self.bridge.login_events()["filters"]
        by_val = {f["value"]: f["label"] for f in filters}
        self.assertEqual(by_val.get("dup_declined"), "انصراف از چاپ تکراری")


if __name__ == "__main__":
    unittest.main()
