# -*- coding: utf-8 -*-
"""قانون ۱۷ — ابزار لازم برای تست را نصب و ثبت کن — نسخهٔ ۱.۶۶.۹۰.

خواستهٔ صاحب پروژه: «برای تست‌هات هرچی که نیاز هست رو نصب کن که بتونی
تست‌هاتو کامل‌تر بگیری» + «به قوانینتم اضافه کن این مورد رو».

این تست نگهبانِ همان قانون است: مطمئن می‌شود قانون در هر دو نسخهٔ
``WORK_RULES.md`` (ریشه و ``Printer/``) هست و یکسان است، ابزارهای تست در مخزن
ثبت شده‌اند، و فایل‌های تستِ تازه در ``run_all_tests.py`` فراموش نشده‌اند.
"""
import io
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def read(*parts):
    with io.open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


class TestLaw17IsRecorded(unittest.TestCase):
    def test_law_exists_in_both_copies(self):
        for name in ("WORK_RULES.md", os.path.join("Printer", "WORK_RULES.md")):
            text = read(name)
            self.assertIn("قانون ۱۷", text, f"{name}: قانون ۱۷ ثبت نشده")
            self.assertIn("jsdom", text, f"{name}: ابزارهای تست نام برده نشده‌اند")
            self.assertIn("skip", text, f"{name}: رفتار تستِ بدون ابزار مشخص نشده")

    def test_both_copies_are_identical(self):
        self.assertEqual(read("WORK_RULES.md"),
                         read("Printer", "WORK_RULES.md"),
                         "دو نسخهٔ WORK_RULES.md باید یکسان باشند")

    def test_agent_instructions_mention_installing_tools(self):
        text = read("AGENTS.md")
        self.assertIn("Install whatever the tests need", text)
        self.assertIn("jsdom", text)

    def test_checklist_has_law_17_item(self):
        text = read("WORK_RULES.md")
        checklist = text.split("## چک‌لیست هر تغییر", 1)[-1]
        self.assertIn("قانون ۱۷", checklist, "ردیف قانون ۱۷ در چک‌لیست نیست")


class TestToolingIsDeclared(unittest.TestCase):
    def setUp(self):
        self.folder = os.path.join(HERE, "ui_tests")

    def test_package_json_declares_node_tests(self):
        data = read("Printer", "Tester", "ui_tests", "package.json")
        self.assertIn('"jsdom"', data, "jsdom در package.json ثبت نشده")
        self.assertIn("run_dom_tests.js", data, "اسکریپت npm test مشخص نشده")
        self.assertIn("node", data, "نسخهٔ node مشخص نشده")

    def test_lockfile_is_committed(self):
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "package-lock.json")),
                        "package-lock.json باید کامیت شود تا نصب تکرارپذیر باشد")

    def test_node_modules_and_npm_logs_are_ignored(self):
        ignore = read(".gitignore")
        self.assertIn("node_modules/", ignore, "پکیج‌های نصب‌شده نباید کامیت شوند")
        self.assertIn("npm-debug.log", ignore, "لاگ npm نباید کامیت شود")
        self.assertNotIn("package-lock.json", ignore, "lockfile نباید ignore شود")

    def test_python_validators_are_documented(self):
        text = read("Printer", "Tester", "test_ui_assets_valid.py")
        self.assertIn("tinycss2", text)
        self.assertIn("html5lib", text)


class TestNewTestsAreRegistered(unittest.TestCase):
    NEW_FILES = ("test_ui_assets_valid.py", "test_ui_dom_jsdom.py", "test_test_tooling_rule.py")

    def test_run_all_tests_lists_every_new_file(self):
        runner = read("Printer", "Tester", "run_all_tests.py")
        for name in self.NEW_FILES:
            self.assertIn('"%s"' % name, runner, f"{name} در run_all_tests.py نیست")

    def test_registered_files_exist_on_disk(self):
        runner = read("Printer", "Tester", "run_all_tests.py")
        listed = set(re.findall(r'"(test_[A-Za-z0-9_]+\.py)"', runner))
        missing = sorted(name for name in listed
                         if not os.path.isfile(os.path.join(HERE, name)))
        self.assertEqual(missing, [], "فایل‌های ثبت‌شدهٔ ناموجود: %s" % missing)


if __name__ == "__main__":
    unittest.main(verbosity=2)
