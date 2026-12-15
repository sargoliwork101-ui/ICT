# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست دروازهٔ چاپ تکراریِ تأییدشده (سهمیه + رمز + دلیل + لاگ)
# Version: 1.66.37
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): قراردادِ درخواست مستقیم صاحب پروژه.

- هر کاربر در تنظیمات کاربران «سهمیهٔ روزانهٔ چاپ تکراری» دارد (۰ = بدون اجازه).
- هر لیبل تکراریِ PASS فقط با نام کاربری + رمزِ کاربرِ دارای سهمیه + **دلیل
  الزامی** چاپ می‌شود؛ هر لیبل ۱ واحد از سهمیهٔ تأییدکننده.
- مصرف فقط با چاپِ موفق؛ روزبه‌روز از صفر؛ همه در لاگِ رویدادهای حساب.
- بدون تأیید، رفتار قبلی («تکراری — چاپ نشد») دست‌نخورده می‌ماند.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, HERE)
sys.path.insert(0, CODE_DIR)

import helpers            # noqa: E402
import auth               # noqa: E402
import dup_auth           # noqa: E402
import storage            # noqa: E402
from app_core import process_report, RESULT_DUPLICATE, RESULT_PRINTED  # noqa: E402


class FakePrinterModule:
    def __init__(self, fail_with=None):
        self.calls = []
        self.fail_with = fail_with

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer",
                    offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                    paper_width_mm=None, paper_height_mm=None, style=None, **kwargs):
        if self.fail_with is not None:
            raise RuntimeError(str(self.fail_with))
        self.calls.append({"printer": printer_name, "text": text, "box": bool(box)})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_dup_")
        self.db = os.path.join(self.tmp, "app.db")
        self.store = auth.UserStore(self.db)
        self.history = storage.PrintHistory(self.db)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_user(self, username="boss", password="boss-pass", quota=5):
        ok, message = self.store.create_user(
            username, password, "operator", dup_quota_daily=quota)
        self.assertTrue(ok, message)
        return username, password

    def events(self, action=None):
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM account_events ORDER BY id").fetchall()
        if action:
            rows = [r for r in rows if r["action"] == action]
        return [dict(r) for r in rows]


class TestQuotaField(Base):
    def test_default_is_zero(self):
        self.assertEqual(auth.parse_quota(0), 0)
        self.assertEqual(auth.parse_quota(""), 0)
        self.assertEqual(auth.parse_quota("۵"), 5)       # رقم فارسی
        self.assertIsNone(auth.parse_quota(None))        # دست نخوردن

    def test_invalid_values_raise_persian_error(self):
        for bad in ("abc", "-1", "1000", True):
            with self.assertRaises(ValueError):
                auth.parse_quota(bad)

    def test_create_and_update_user_quota(self):
        self.make_user(quota="7")
        self.assertEqual(self.store.get_user("boss")["dup_quota_daily"], 7)
        ok, _ = self.store.update_user("boss", dup_quota_daily="۳")
        self.assertTrue(ok)
        self.assertEqual(self.store.get_user("boss")["dup_quota_daily"], 3)
        # None یعنی دست نخوردن
        ok, _ = self.store.update_user("boss", dup_quota_daily=None)
        self.assertTrue(ok)
        self.assertEqual(self.store.get_user("boss")["dup_quota_daily"], 3)
        # خالی یعنی صفر (بی‌سهمیه)
        ok, _ = self.store.update_user("boss", dup_quota_daily="")
        self.assertTrue(ok)
        self.assertEqual(self.store.get_user("boss")["dup_quota_daily"], 0)
        # نامعتبر → پیام فارسی، بدون تغییر
        ok, message = self.store.update_user("boss", dup_quota_daily="زیاد")
        self.assertFalse(ok)
        self.assertIn("سهمیه", message)
        self.assertEqual(self.store.get_user("boss")["dup_quota_daily"], 0)

    def test_invalid_quota_on_create_fails_cleanly(self):
        ok, message = self.store.create_user("badq", "pass1234", "operator",
                                             dup_quota_daily="نامعتبر")
        self.assertFalse(ok)
        self.assertIn("سهمیه", message)
        self.assertIsNone(self.store.get_user("badq"))

    def test_list_users_carries_quota(self):
        self.make_user(quota=4)
        rows = self.store.list_users_detailed()
        boss = [r for r in rows if r["username"] == "boss"][0]
        self.assertEqual(boss["dup_quota_daily"], 4)

    def test_old_database_gains_column_without_losing_users(self):
        """دیتابیس قدیمی (بدون ستون) → مهاجرت امن با حفظ کاربران."""
        old_db = os.path.join(self.tmp, "old.db")
        with sqlite3.connect(old_db) as conn:
            conn.execute(
                "CREATE TABLE users(username TEXT PRIMARY KEY, role TEXT NOT NULL, "
                "salt TEXT NOT NULL, hash TEXT NOT NULL, "
                "code TEXT NOT NULL DEFAULT '', permissions TEXT NOT NULL DEFAULT '', "
                "dedup_parts TEXT, created_at TEXT NOT NULL)")
            conn.execute(
                "INSERT INTO users(username, role, salt, hash, created_at) "
                "VALUES('legacy','admin','s','h','2026-01-01T00:00:00')")
        store = auth.UserStore(old_db)
        user = store.get_user("legacy")
        self.assertIsNotNone(user, "کاربر قدیمی نباید گم شود")
        self.assertEqual(user["dup_quota_daily"], 0)


class TestAuthorize(Base):
    def setUp(self):
        super().setUp()
        self.username, self.password = self.make_user(quota=5)

    def test_ok_returns_confirmer_and_counts(self):
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, self.password, "لیبل جایگزین مشتری")
        self.assertTrue(info["ok"], info)
        self.assertEqual(info["confirmer"], "boss")
        self.assertEqual(info["used"], 0)
        self.assertEqual(info["limit"], 5)

    def test_empty_reason_is_rejected_before_anything(self):
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, self.password, "   ")
        self.assertFalse(info["ok"])
        self.assertEqual(info["code"], "reason")
        self.assertIn("الزامی", info["message"])

    def test_wrong_password_is_denied_and_logged(self):
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, "wrong-pass", "دلیل")
        self.assertFalse(info["ok"])
        self.assertEqual(info["code"], "credentials")
        denied = self.events("dup_denied")
        self.assertEqual(len(denied), 1)
        self.assertEqual(denied[0]["username"], "boss")

    def test_user_without_quota_cannot_confirm(self):
        self.make_user(username="plain", password="plain-pass", quota=0)
        info = dup_auth.authorize(self.store, self.history,
                                  "plain", "plain-pass", "دلیل")
        self.assertFalse(info["ok"])
        self.assertEqual(info["code"], "no_quota")

    def test_exhausted_quota_is_reported(self):
        for _ in range(5):
            info = dup_auth.authorize(self.store, self.history,
                                      self.username, self.password, "دلیل")
            self.assertTrue(info["ok"])
            dup_auth.consume(self.store, self.history, info)
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, self.password, "دلیل")
        self.assertFalse(info["ok"])
        self.assertEqual(info["code"], "exhausted")
        self.assertIn("تمام شد", info["message"])

    def test_consume_counts_and_logs_with_reason(self):
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, self.password, "خرابیِ بسته‌بندی")
        used = dup_auth.consume(self.store, self.history, info, detail="F.txt")
        self.assertEqual(used, 1)
        self.assertEqual(dup_auth.used_today(self.history, "boss"), 1)
        printed = self.events("dup_printed")
        self.assertEqual(len(printed), 1)
        self.assertIn("خرابیِ بسته‌بندی", printed[0]["detail"])
        # ۱.۶۶.۴۱: لاگ باید روشن بگوید چاپ «با تأیید سرپرست» بوده
        self.assertIn("چاپ شد — با تأیید سرپرست", printed[0]["detail"])
        status = dup_auth.status(self.store, self.history, "boss")
        self.assertEqual(status["used"], 1)
        self.assertEqual(status["remaining"], 4)

    def test_quota_resets_on_new_day(self):
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, self.password, "دلیل")
        dup_auth.consume(self.store, self.history, info,
                         day=date(2026, 12, 13))
        self.assertEqual(
            dup_auth.used_today(self.history, "boss", day=date(2026, 12, 13)), 1)
        self.assertEqual(
            dup_auth.used_today(self.history, "boss", day=date(2026, 12, 14)), 0,
            "نیمه‌شب باید سهمیه صفر شود")
        info2 = dup_auth.authorize(self.store, self.history,
                                   self.username, self.password, "دلیل",
                                   day=date(2026, 12, 14))
        self.assertTrue(info2["ok"])
        self.assertEqual(info2["used"], 0)

    def test_failed_print_does_not_consume_quota(self):
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, self.password, "دلیل")
        dup_auth.log_print_failed(self.store, info, detail="پرینتر خاموش")
        self.assertEqual(dup_auth.used_today(self.history, "boss"), 0)
        failed = self.events("dup_print_failed")
        self.assertEqual(len(failed), 1)

    def test_reason_is_capped(self):
        info = dup_auth.authorize(self.store, self.history,
                                  self.username, self.password, "د" * 500)
        self.assertTrue(info["ok"])
        self.assertEqual(len(info["reason"]), dup_auth.MAX_REASON)


class TestGate(unittest.TestCase):
    """دروازه در `app_core`: بدون مجوز = همان «تکراری» قبلی؛ با مجوز = چاپ."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_dupgate_")
        self.history = storage.PrintHistory(os.path.join(self.tmp, "app.db"))
        self.pass_file = os.path.join(self.tmp, "Board 1_260105_072843.txt")
        shutil.copyfile(helpers.sample_path("pass_sample.txt"), self.pass_file)
        self.fake = FakePrinterModule()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, **kwargs):
        return process_report(self.pass_file, self.history, "PRN", "X", "Y",
                              printer_module=self.fake, **kwargs)

    def test_without_auth_behaviour_is_unchanged(self):
        r1, _ = self._run()
        r2, _ = self._run()
        self.assertEqual(r1, RESULT_PRINTED)
        self.assertEqual(r2, RESULT_DUPLICATE)
        self.assertEqual(len(self.fake.calls), 1)

    def test_with_auth_the_same_report_prints_again(self):
        r1, _ = self._run()
        r2, parsed = self._run(dup_auth={"confirmer": "boss", "reason": "دلیل"})
        self.assertEqual(r1, RESULT_PRINTED)
        self.assertEqual(r2, RESULT_PRINTED, "با مجوز باید دوباره چاپ شود")
        self.assertEqual(len(self.fake.calls), 2)


if __name__ == "__main__":
    unittest.main()
