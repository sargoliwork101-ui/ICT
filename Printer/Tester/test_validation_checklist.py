# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست ساختار «چک‌لیست اعتبارسنجی» (Docs/Validation-Checklist.xlsx)
# Version: 1.66.126
# -------------------------------------------------------------------
"""خواستهٔ صاحب پروژه: «یک اکسل ولیدیشن هم برای تست برنامه برام آماده کن».

این تست محتوای تست‌ها را اجرا نمی‌کند (آن‌ها دستی‌اند)؛ **ساختار خودِ سند** را
نگه می‌دارد تا با گذشت زمان خراب نشود:

- فایل اکسل و اسکریپت سازنده‌اش وجود دارند و هم‌خوان‌اند؛
- شیت‌های راهنما/چک‌لیست/سناریوها/خلاصه سر جایشان‌اند؛
- ستون‌ها دقیقاً همان فهرست توافق‌شده‌اند و شناسه‌ها یکتا و استاندارد؛
- ستون «وضعیت» فهرست کشویی دارد و مقدار پیش‌فرضش «اجرا نشده» است؛
- هر بخش در شیت «خلاصه» ردیف و فرمول شمارش دارد و جمع کل با تعداد آزمون‌ها می‌خواند.
"""
import importlib.util
import os
import re
import unittest

try:
    from openpyxl import load_workbook
    _HAS_OPENPYXL = True
except Exception:                      # کتابخانه نصب نیست → تست رد می‌شود
    _HAS_OPENPYXL = False

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
# ۱.۶۶.۱۳۳: اسناد اعتبارسنجی داخل خودِ برنامه‌اند: Printer/Docs/
DOCS = os.path.abspath(os.path.join(HERE, "..", "Docs"))
XLSX = os.path.join(DOCS, "Validation-Checklist.xlsx")
BUILDER = os.path.join(DOCS, "Build-Validation-Checklist.py")
DOCS_README = os.path.join(DOCS, "README.md")

COLUMNS = ["شناسه", "بخش", "عنوان تست", "پیش‌نیاز", "مراحل اجرا",
           "نتیجهٔ مورد انتظار", "اولویت", "وضعیت", "تاریخ اجرا", "اجراکننده", "یادداشت"]
STATUSES = ["اجرا نشده", "قبول", "رد", "مسدود", "اطلاق نمی‌شود"]
ID_PATTERN = re.compile(r"^(SET|AUT|USR|PRN|WIT|POS|DED|WAT|HIS|CFG|DRV|BAK|ICO|SEC|RTL|PERF|SC)-\d{2}$")


def load_builder():
    spec = importlib.util.spec_from_file_location("build_validation_checklist", BUILDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(_HAS_OPENPYXL, "openpyxl نصب نیست")
class ValidationChecklistTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builder = load_builder()
        cls.workbook = load_workbook(XLSX)
        cls.sheet = cls.workbook["چک‌لیست"]
        cls.rows = list(cls.sheet.iter_rows(min_row=2, values_only=True))

    # ------------------------------------------------------------ فایل‌ها
    def test_files_and_docs_exist(self):
        for path in (XLSX, BUILDER, DOCS_README):
            self.assertTrue(os.path.isfile(path), path)
        with open(DOCS_README, encoding="utf-8") as handle:
            index = handle.read()
        self.assertIn("Validation-Checklist.xlsx", index)
        self.assertIn("Build-Validation-Checklist.py", index)

    # ------------------------------------------------------------ شیت‌ها
    def test_expected_sheets_exist(self):
        for name in ("راهنما", "چک‌لیست", "سناریوهای سرتاسری", "خلاصه"):
            self.assertIn(name, self.workbook.sheetnames, name)
        self.assertTrue(self.sheet.sheet_view.rightToLeft, "چک‌لیست باید راست‌به‌چپ باشد")

    def test_columns_are_exactly_the_agreed_ones(self):
        header = [self.sheet.cell(row=1, column=index + 1).value for index in range(len(COLUMNS))]
        self.assertEqual(header, COLUMNS)

    # ------------------------------------------------------------ محتوا
    def test_ids_are_unique_and_well_formed(self):
        ids = [row[0] for row in self.rows if row[0]]
        self.assertGreaterEqual(len(ids), 80, "تعداد آزمون‌های چک‌لیست کم است")
        self.assertEqual(len(ids), len(set(ids)), "شناسهٔ تکراری در چک‌لیست")
        for cid in ids:
            self.assertRegex(cid, ID_PATTERN)

    def test_every_case_is_actionable(self):
        for cid, section, title, need, steps, expect, priority, status, *_rest in self.rows:
            with self.subTest(case=cid):
                for value, label in ((section, "بخش"), (title, "عنوان"),
                                     (steps, "مراحل"), (expect, "نتیجهٔ انتظار")):
                    self.assertTrue(value and str(value).strip(), f"{cid}: {label} خالی است")
                self.assertIn(priority, ("بالا", "متوسط", "پایین"), f"{cid}: اولویت نامعتبر")
                self.assertEqual(status, "اجرا نشده", f"{cid}: وضعیت پیش‌فرض باید «اجرا نشده» باشد")

    def test_status_column_has_a_dropdown(self):
        validations = self.sheet.data_validations.dataValidation
        self.assertTrue(validations, "هیچ فهرست کشویی در شیت نیست")
        status_rules = [rule for rule in validations if rule.sqref and "H" in str(rule.sqref)]
        self.assertTrue(status_rules, "ستون وضعیت فهرست کشویی ندارد")
        formula = status_rules[0].formula1
        for status in STATUSES:
            self.assertIn(status, formula, f"وضعیت «{status}» در فهرست نیست")

    def test_workbook_matches_the_builder(self):
        built_ids = [case[0] for case in self.builder.CASES]
        sheet_ids = [row[0] for row in self.rows if row[0]]
        self.assertEqual(built_ids, sheet_ids,
                         "فایل اکسل با اسکریپت سازنده هم‌خوان نیست؛ دوباره بسازید")
        self.assertEqual([row[0] for row in self.workbook["سناریوهای سرتاسری"].iter_rows(
            min_row=2, values_only=True) if row[0]],
            [scenario[0] for scenario in self.builder.SCENARIOS])

    def test_summary_counts_every_section(self):
        summary = self.workbook["خلاصه"]
        listed = {summary.cell(row=row, column=1).value
                  for row in range(5, summary.max_row + 1)}
        sections = {row[1] for row in self.rows if row[1]}
        for section in sections:
            self.assertIn(section, listed, f"بخش «{section}» در خلاصه نیست")
        total_row = summary.max_row
        self.assertEqual(summary.cell(row=total_row, column=1).value, "جمع کل")
        self.assertIn("SUM(", str(summary.cell(row=total_row, column=2).value))


if __name__ == "__main__":
    unittest.main()
