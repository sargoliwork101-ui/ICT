# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست دفتر ایده‌ها — تاریخ و وضعیت هر ایده (۱.۶۶.۱۲۳)
# -------------------------------------------------------------------
"""خواستهٔ صاحب پروژه: «یه فایل به عنوان ایده ها توی یک پوشه جدا بزار که بتونیم
ایده هامونو بنویسیم و سر فرصت بهش اضافه کنیم … تاریخ امروز هم بنویس جلوی هر ایده.»

این تست ناظرِ همان قاعده است (نه محتوای ایده‌ها): فایل هست، راهنمای افزودن ایده
هست، هر ایده **تاریخ ثبت** دارد و **وضعیت** آن یکی از وضعیت‌های مجاز است، و
جدولِ فهرست بالای فایل با تعداد ایده‌ها هم‌خوان است (تا با اضافه‌کردن ایده،
فهرست جا نماند).
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
# ۱.۶۶.۱۳۳: پوشه و فایل‌های ایده به نام‌های انگلیسی داخل خودِ برنامه آمدند
# (Printer/Ideas/) تا نامِ فارسی در مسیر ویندوز و اسکریپت‌ها مشکل نسازد.
IDEAS_DIR = os.path.abspath(os.path.join(HERE, "..", "Ideas"))
IDEAS_FILE = os.path.join(IDEAS_DIR, "Ideas.md")

STATUSES = ("پیش‌نویس", "در بررسی", "تصمیم گرفته شد", "رد شد")
JALALI_DATE = re.compile(r"[\u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8\u06F9\u06F0]{4}/"
                         r"[\u06F0-\u06F9]{2}/[\u06F0-\u06F9]{2}")
ISO_DATE = re.compile(r"\((20\d\d-\d\d-\d\d)\)")


def read_ideas():
    with open(IDEAS_FILE, encoding="utf-8") as handle:
        return handle.read()


def idea_blocks(text):
    """هر سرتیتر «## ایدهٔ N — …» را با متنِ زیرش تا سرتیتر بعدی جدا می‌کند."""
    blocks = []
    current = None
    for line in text.splitlines():
        if line.startswith("## ایدهٔ ") or line.startswith("## ایده "):
            current = [line, []]
            blocks.append(current)
        elif line.startswith("## "):
            current = None
        elif current is not None:
            current[1].append(line)
    return [(title, "\n".join(body)) for title, body in blocks]


class IdeasLogTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue(os.path.isdir(IDEAS_DIR), "پوشهٔ Ideas نیست")
        self.assertTrue(os.path.isfile(IDEAS_FILE), IDEAS_FILE)
        self.text = read_ideas()

    def test_folder_keeps_the_remaining_work_list_too(self):
        others = [name for name in os.listdir(IDEAS_DIR) if name.endswith(".md")]
        self.assertGreaterEqual(len(others), 2,
                                f"دفتر ایده باید کنار فهرست کارهای باقی‌مانده بماند: {others}")

    def test_how_to_add_an_idea_is_written(self):
        self.assertIn("چطور ایده اضافه کنیم", self.text)
        self.assertIn("## فهرست سریع", self.text)

    def test_every_idea_has_a_date(self):
        blocks = idea_blocks(self.text)
        self.assertGreaterEqual(len(blocks), 2, "هنوز ایده‌ها ثبت نشده‌اند")
        for title, body in blocks:
            with self.subTest(idea=title):
                self.assertIn("**تاریخ ثبت:**", body, f"ایدهٔ «{title}» تاریخ ثبت ندارد")
                self.assertRegex(body, JALALI_DATE, f"تاریخ شمسی در «{title}» نیست")
                self.assertRegex(body, ISO_DATE, f"تاریخ میلادی در «{title}» نیست")

    def test_every_idea_has_an_allowed_status(self):
        for title, body in idea_blocks(self.text):
            with self.subTest(idea=title):
                match = re.search(r"\*\*وضعیت:\*\*\s*(.+)", body)
                self.assertIsNotNone(match, f"وضعیتِ «{title}» نوشته نشده")
                status = match.group(1).strip()
                self.assertIn(status, STATUSES,
                              f"وضعیت «{status}» در «{title}» مجاز نیست")

    def test_index_table_matches_the_ideas(self):
        index_rows = [line for line in self.text.splitlines()
                      if line.startswith("| ") and re.match(r"\|\s*[\u06F0-\u06F9\d]+\s*\|", line)]
        ideas = idea_blocks(self.text)
        self.assertEqual(len(index_rows), len(ideas),
                         f"فهرست {len(index_rows)} ردیف دارد ولی {len(ideas)} ایده ثبت شده")


if __name__ == "__main__":
    unittest.main()
