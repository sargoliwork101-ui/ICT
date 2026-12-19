# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «شرط‌های مستقلِ ضدتکرار» (درخواست صاحب پروژه)
# Version: 1.66.39
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول) — درخواست صاحب پروژه:

«یک فایل را برمی‌دارم و کپی می‌کنم و سریالش تکراریه اما هی پرینت میده.
باید ... اگر یکیشون هم تکراری بود پرینت نده. تیک مربوط به سریال هم زدم.»
«این‌ها باید توی دیتابیس بمونه و هیچوقت چاپ نشه اگر این شرط‌ها تکرار شد.»

قرارداد:
  ۱) هر بخشِ تیک‌خورده یک **شرطِ مستقل** است؛ مقدارش بعد از هر چاپِ PASS
     در دیتابیس (جدول printed_ids با کلیدِ ``g:...``) ثبت می‌شود.
  ۲) گزارشِ تازه‌ای که **یکی از همین مقادیر** را داشته باشد تکراری است —
     حتی اگر بقیهٔ بخش‌ها فرق کنند (کپی با نامِ جدید گیر می‌افتد).
  ۳) بردِ جدیدِ همان روز (سریال/ساعت/نامِ تازه) چاپ می‌شود.
  ۴) تاریخ و ساعتِ تیک‌خورده با هم یک شرط‌اند («تاریخ ساعت»).
  ۵) بدون تیک = خاموش؛ FAIL و شاهد دست‌نخورده؛ مهاجرتِ شناسه‌های قدیمی.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, HERE)
sys.path.insert(0, CODE_DIR)

import helpers            # noqa: E402
import dedup              # noqa: E402
import storage            # noqa: E402
import app_core           # noqa: E402
import auth                # noqa: E402

SERIAL = "Serial Number: "
ALL = ["serial", "date", "time", "filename"]


class FakePrinterModule:
    def __init__(self):
        self.calls = 0

    def print_label(self, *args, **kwargs):
        self.calls += 1


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_cond_")
        self.history = storage.PrintHistory(os.path.join(self.tmp, "app.db"))
        self.base_text = open(helpers.sample_path("pass_sample.txt"),
                              encoding="utf-8-sig").read()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def process(self, path, parts, fake):
        return app_core.process_report(path, self.history, "PRN", "P", "F", 0, 0,
                                       printer_module=fake, dedup_parts=parts)


class TestOwnersScenario(Base):
    def test_copy_with_new_name_is_duplicate_when_all_four_ticked(self):
        """سناریوی گزارش‌شده: کپیِ همان فایل با نامِ جدید نباید چاپ شود."""
        original = self.write("Board 1_260105_072843.txt",
                              self.base_text.replace(SERIAL, SERIAL + "ABC-7788", 1))
        copy = self.write("Board 1_260105_072843 - کپی.txt",
                          self.base_text.replace(SERIAL, SERIAL + "ABC-7788", 1))
        fake = FakePrinterModule()
        first, _ = self.process(original, ALL, fake)
        second, _ = self.process(copy, ALL, fake)
        self.assertEqual(first, app_core.RESULT_PRINTED)
        self.assertEqual(second, app_core.RESULT_DUPLICATE,
                         "کپی با سریالِ تکراری نباید چاپ شود")
        self.assertEqual(fake.calls, 1)

    def test_new_board_same_day_still_prints(self):
        """بردِ کاملاً جدیدِ همان روز (سریال/ساعت/نامِ تازه) باید چاپ شود."""
        first = self.write("Board 1_260105_072843.txt",
                           self.base_text.replace(SERIAL, SERIAL + "ABC-7788", 1))
        second = self.write("Board 2_260105_091500.txt",
                            self.base_text.replace(SERIAL, SERIAL + "NEW-9999", 1)
                            .replace("07:28:43", "09:15:00"))
        fake = FakePrinterModule()
        self.assertEqual(self.process(first, ALL, fake)[0], app_core.RESULT_PRINTED)
        self.assertEqual(self.process(second, ALL, fake)[0], app_core.RESULT_PRINTED)
        self.assertEqual(fake.calls, 2)

    def test_same_serial_next_day_is_duplicate(self):
        """شرطِ سریال مستقل است: همان سریال فردا هم تکراری است."""
        day1 = self.write("b1.txt",
                          self.base_text.replace(SERIAL, SERIAL + "ABC-7788", 1))
        day2 = self.write("b1-farda.txt",
                          self.base_text.replace(SERIAL, SERIAL + "ABC-7788", 1)
                          .replace("07:28:43", "11:00:00")
                          .replace("01/05/26", "02/05/26"))
        fake = FakePrinterModule()
        self.assertEqual(self.process(day1, ALL, fake)[0], app_core.RESULT_PRINTED)
        self.assertEqual(self.process(day2, ALL, fake)[0], app_core.RESULT_DUPLICATE)
        self.assertEqual(fake.calls, 1)


class TestIndependentConditions(Base):
    def test_only_date_ticked_blocks_second_label_of_the_same_day(self):
        first = self.write("a.txt",
                           self.base_text.replace(SERIAL, SERIAL + "S-1", 1))
        second = self.write("b.txt",
                            self.base_text.replace(SERIAL, SERIAL + "S-2", 1)
                            .replace("07:28:43", "09:30:00"))
        fake = FakePrinterModule()
        self.assertEqual(self.process(first, ["date"], fake)[0], app_core.RESULT_PRINTED)
        self.assertEqual(self.process(second, ["date"], fake)[0],
                         app_core.RESULT_DUPLICATE,
                         "شرطِ تاریخ: دومین برچسبِ همان روز نباید چاپ شود")
        # روزِ بعد → مقدارِ تاریخ عوض شده → چاپ می‌شود
        third = self.write("c.txt",
                           self.base_text.replace(SERIAL, SERIAL + "S-3", 1)
                           .replace("07:28:43", "10:00:00")
                           .replace("01/05/26", "02/05/26"))
        self.assertEqual(self.process(third, ["date"], fake)[0], app_core.RESULT_PRINTED)

    def test_date_and_time_form_one_condition_when_both_ticked(self):
        """هر دو تیک → شرطِ «تاریخ ساعت»: ساعتِ فرق دارد یعنی مقدار فرق دارد."""
        first = self.write("a.txt", self.base_text)
        second = self.write("b.txt", self.base_text.replace("07:28:43", "09:30:00"))
        fake = FakePrinterModule()
        self.assertEqual(self.process(first, ["date", "time"], fake)[0],
                         app_core.RESULT_PRINTED)
        self.assertEqual(self.process(second, ["date", "time"], fake)[0],
                         app_core.RESULT_PRINTED)
        exact_copy = self.write("c.txt", self.base_text)
        self.assertEqual(self.process(exact_copy, ["date", "time"], fake)[0],
                         app_core.RESULT_DUPLICATE)

    def test_filename_condition_blocks_same_name(self):
        first = self.write("same.txt", self.base_text)
        second = self.write("same.txt",
                            self.base_text.replace("07:28:43", "09:30:00")
                            .replace(SERIAL, SERIAL + "OTHER", 1))
        fake = FakePrinterModule()
        self.assertEqual(self.process(first, ["filename"], fake)[0],
                         app_core.RESULT_PRINTED)
        self.assertEqual(self.process(second, ["filename"], fake)[0],
                         app_core.RESULT_DUPLICATE)

    def test_empty_serial_blocks_the_label_when_serial_is_ticked(self):
        """۱.۶۶.۸۲: شرطِ تیک‌خوردهٔ خالی (سریالِ نمونه خالی است) ⇒ هیچ لیبلی چاپ نشود."""
        original = self.write("x.txt", self.base_text)   # سریال در نمونه خالی است
        copy = self.write("x - کپی.txt", self.base_text)
        fake = FakePrinterModule()
        result, parsed = self.process(original, ALL, fake)
        self.assertEqual(result, app_core.RESULT_MISSING_FIELD)
        self.assertEqual(self.process(copy, ALL, fake)[0], app_core.RESULT_MISSING_FIELD)
        self.assertEqual(fake.calls, 0, "با شرطِ خالی نباید هیچ لیبلی چاپ شود")
        self.assertIn("سریال", parsed.get("print_reason", ""))

    def test_same_datetime_still_blocks_copy_when_serial_not_ticked(self):
        """تیکِ سریال برداشته شده: شرطِ «تاریخ ساعت» کپیِ همان گزارش را می‌گیرد."""
        text = helpers.fill_serial(self.base_text, "ABC-7788")
        original = self.write("y.txt", text)
        copy = self.write("y - کپی.txt", text)
        fake = FakePrinterModule()
        self.assertEqual(self.process(original, ["date", "time"], fake)[0],
                         app_core.RESULT_PRINTED)
        self.assertEqual(self.process(copy, ["date", "time"], fake)[0],
                         app_core.RESULT_DUPLICATE)

    def test_off_prints_every_time_and_records_no_keys(self):
        """۱.۶۶.۸۰: بدون هیچ تیک، ضدتکرار خاموش است — لیبل هر بار چاپ می‌شود."""
        first = self.write("a.txt", self.base_text)
        second = self.write("b.txt", self.base_text)
        fake = FakePrinterModule()
        self.assertEqual(self.process(first, [], fake)[0], app_core.RESULT_PRINTED)
        self.assertEqual(self.process(second, [], fake)[0], app_core.RESULT_PRINTED)
        self.assertEqual(fake.calls, 2)
        with sqlite3.connect(self.history.db_path) as conn:
            rows = conn.execute(
                "SELECT COUNT(*) FROM printed_ids WHERE unique_id LIKE 'g:%'").fetchone()
        self.assertEqual(rows[0], 0)

    def test_values_are_persisted_in_the_database(self):
        path = self.write("a.txt", self.base_text.replace(SERIAL, SERIAL + "ABC-7788", 1))
        self.process(path, ALL, FakePrinterModule())
        with sqlite3.connect(self.history.db_path) as conn:
            keys = {row[0] for row in conn.execute(
                "SELECT unique_id FROM printed_ids WHERE unique_id LIKE 'g:%'")}
        self.assertEqual(keys, {
            "g:serial:ABC-7788",
            "g:dt:01/05/26 07:28:43",
            "g:name:a.txt",
        })

    def test_fail_prints_again_and_records_no_condition_keys(self):
        """۱.۶۶.۷۹: FAIL تکرار برایش مهم نیست — هر بار چاپ می‌شود و شرطی ثبت نمی‌کند."""
        fail_text = helpers.fill_serial(
            open(helpers.sample_path("fail_sample.txt"), encoding="utf-8-sig").read(),
            "FAIL-1")
        first = self.write("f1.txt", fail_text)
        second = self.write("f2.txt", fail_text)
        fake = FakePrinterModule()
        # چاپِ موفقِ کادر FAIL ← نتیجه «printed» («failed» فقط خطای پرینتر است)
        result1, parsed1 = self.process(first, ALL, fake)
        result2, _ = self.process(second, ALL, fake)
        self.assertEqual(result1, app_core.RESULT_PRINTED)
        self.assertEqual(parsed1.get("status"), "FAIL")
        self.assertEqual(result2, app_core.RESULT_PRINTED, "FAIL همیشه چاپ می‌شود")
        self.assertEqual(fake.calls, 2)
        with sqlite3.connect(self.history.db_path) as conn:
            rows = conn.execute(
                "SELECT COUNT(*) FROM printed_ids WHERE unique_id LIKE 'g:%'").fetchone()
        self.assertEqual(rows[0], 0, "FAIL نباید شرطی ثبت کند")


class TestCrossUserDedup(Base):
    def test_dedup_checks_are_applied_only_for_the_current_user(self):
        """تیک‌های یک حساب نباید ضدتکرارِ حساب دیگر یا حسابِ خاموش را روشن کند."""
        users = auth.UserStore(self.history.db_path)
        for existing, _role in users.list_users():
            users.set_dedup_parts(existing, [])
        self.assertTrue(users.create_user(
            "operator_a", "pass1234", "operator", dedup_parts=["serial"])[0])
        self.assertTrue(users.create_user(
            "operator_b", "pass1234", "operator", dedup_parts=["date"])[0])
        self.assertTrue(users.create_user(
            "operator_off", "pass1234", "operator", dedup_parts=[])[0])
        self.assertEqual(users.dedup_parts_for("operator_a"), ["serial"])
        self.assertEqual(users.dedup_parts_for("operator_b"), ["date"])
        self.assertEqual(users.dedup_parts_for("operator_off"), [])

        first = self.write("a.txt",
                           self.base_text.replace(SERIAL, SERIAL + "SHARED-1", 1))
        next_day = self.write("b.txt",
                              self.base_text.replace(SERIAL, SERIAL + "SHARED-1", 1)
                              .replace("01/05/26", "02/05/26")
                              .replace("07:28:43", "09:30:00"))
        same_report_new_name = self.write("c.txt",
                           self.base_text.replace(SERIAL, SERIAL + "SHARED-1", 1))
        fake = FakePrinterModule()
        self.assertEqual(self.process(first, users.dedup_parts_for("operator_a"), fake)[0],
                         app_core.RESULT_PRINTED)
        # B فقط تاریخ را تیک زده؛ تغییر تاریخ یعنی این گزارش برای B تکراری نیست.
        self.assertEqual(self.process(next_day, users.dedup_parts_for("operator_b"), fake)[0],
                         app_core.RESULT_PRINTED)
        # حساب خاموش حتی با سریال و تاریخ یکسان هم ضدتکرار ندارد (۱.۶۶.۸۰)
        self.assertEqual(self.process(same_report_new_name,
                                      users.dedup_parts_for("operator_off"), fake)[0],
                         app_core.RESULT_PRINTED)
        self.assertEqual(fake.calls, 3)

    def test_global_dedup_is_off_only_when_all_users_have_it_off(self):
        users = auth.UserStore(self.history.db_path)
        for existing, _role in users.list_users():
            users.set_dedup_parts(existing, [])
        self.assertTrue(users.create_user(
            "operator_a", "pass1234", "operator", dedup_parts=[])[0])
        self.assertTrue(users.create_user(
            "operator_b", "pass1234", "operator", dedup_parts=["filename"])[0])
        self.assertEqual(users.dedup_parts_global(), ["filename"])
        self.assertTrue(users.set_dedup_parts("operator_b", [])[0])
        self.assertEqual(users.dedup_parts_global(), [])


class TestLegacyMigration(Base):
    def test_old_composite_rows_migrate_to_condition_keys(self):
        """شناسه‌های قدیمیِ ترکیبی بعد از مهاجرت هم کپی را گیر می‌اندازند."""
        legacy_db = os.path.join(self.tmp, "legacy.db")
        with sqlite3.connect(legacy_db) as conn:
            conn.execute(
                "CREATE TABLE printed_ids(unique_id TEXT PRIMARY KEY, "
                "printed_at TEXT NOT NULL, printer TEXT, status TEXT, filename TEXT)")
            conn.execute(
                "INSERT INTO printed_ids VALUES(?, ?, ?, ?, ?)",
                ("ABC-1 | 01/05/26 | 07:28:43 | old-name.txt",
                 "2026-01-05T07:28:43", "PRN", "PASS", "old-name.txt"))
        history = storage.PrintHistory(legacy_db)
        self.assertTrue(history.is_printed("g:serial:ABC-1"))
        self.assertTrue(history.is_printed("g:dt:01/05/26 07:28:43"))
        self.assertTrue(history.is_printed("g:name:old-name.txt"))
        # کپیِ همان فایلِ قدیمی با نامِ جدید ← تکراری (بدون نیاز به چاپِ دوباره)
        copy = self.write("old-name - کپی.txt",
                          self.base_text.replace(SERIAL, SERIAL + "ABC-1", 1))
        fake = FakePrinterModule()
        result, _ = app_core.process_report(copy, history, "PRN", "P", "F", 0, 0,
                                            printer_module=fake, dedup_parts=ALL)
        self.assertEqual(result, app_core.RESULT_DUPLICATE)
        self.assertEqual(fake.calls, 0)

    def test_migration_runs_only_once(self):
        legacy_db = os.path.join(self.tmp, "legacy2.db")
        with sqlite3.connect(legacy_db) as conn:
            conn.execute(
                "CREATE TABLE printed_ids(unique_id TEXT PRIMARY KEY, "
                "printed_at TEXT NOT NULL, printer TEXT, status TEXT, filename TEXT)")
            conn.execute("INSERT INTO printed_ids VALUES('X | 01/05/26 | 07:28:43', "
                         "'t', 'p', 'PASS', 'f.txt')")
        first = storage.PrintHistory(legacy_db)
        self.assertEqual(first.get_kv("cond_keys_migrated"), "1")
        # رکوردِ تازهٔ بدون کلیدِ «شرطی» دوباره مهاجرت نمی‌شود
        with sqlite3.connect(legacy_db) as conn:
            conn.execute("INSERT OR IGNORE INTO printed_ids VALUES("
                         "'new-composite', 't2', 'p', 'PASS', 'g2.txt')")
        second = storage.PrintHistory(legacy_db)
        self.assertFalse(second.is_printed("g:new-composite"),
                         "رکوردِ تازه نباید دوباره مهاجرت کند")


class TestKeyHelpers(unittest.TestCase):
    def test_condition_keys_follow_ticked_parts_only(self):
        parsed = {"serial": "S-1", "date": "01/05/26", "time": "07:28:43",
                  "filename": "a.txt"}
        self.assertEqual(dedup.condition_keys(parsed, ["serial"]),
                         ["g:serial:S-1"])
        self.assertEqual(dedup.condition_keys(parsed, ["date", "time"]),
                         ["g:dt:01/05/26 07:28:43"])
        self.assertEqual(dedup.condition_keys(parsed, ["time"]),
                         ["g:dt:07:28:43"])
        self.assertEqual(dedup.condition_keys(parsed, []), [])
        self.assertEqual(dedup.condition_keys({"serial": "", "date": "",
                                               "time": "", "filename": ""},
                                              ["serial"]), [])

    def test_keys_from_old_uid_variants(self):
        self.assertEqual(dedup.keys_from_old_uid("g:serial:S"), [])
        self.assertEqual(dedup.keys_from_old_uid("S-1 | 01/05/26 | 07:28:43 | a.txt"),
                         ["g:serial:S-1", "g:dt:01/05/26 07:28:43", "g:name:a.txt"])
        self.assertEqual(dedup.keys_from_old_uid("01/05/26 | 07:28:43 | a.txt"),
                         ["g:dt:01/05/26 07:28:43", "g:name:a.txt"])
        self.assertEqual(dedup.keys_from_old_uid("01/05/26 07:28:43"),
                         ["g:dt:01/05/26 07:28:43"])
        self.assertEqual(dedup.keys_from_old_uid("S-9"),
                         ["g:serial:S-9", "g:name:S-9"])


if __name__ == "__main__":
    unittest.main()
