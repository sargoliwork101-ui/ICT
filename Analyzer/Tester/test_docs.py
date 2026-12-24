# -*- coding: utf-8 -*-
"""
تست مستندات پروژه (هیستوری، قوانین کار، README) — نگهبان یکپارچگی اسناد
اجرا: python -m unittest Tester.test_docs -v
"""
import os
import unittest

# ۱.۶۶.۱۳۲: اسناد خودِ آنالایزر در پوشهٔ `Analyzer/` هستند؛ `WORK_RULES.md` تنها
# سندِ مشترکِ کل مخزن است و در ریشهٔ مخزن (یک سطح بالاتر) می‌ماند.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WORKSPACE_ROOT = os.path.abspath(os.path.join(REPO_ROOT, ".."))


def read_repo_file(name):
    path = os.path.join(REPO_ROOT, name)
    if not os.path.isfile(path):
        path = os.path.join(WORKSPACE_ROOT, name)   # قانون‌های مشترکِ مخزن
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestHistoryDoc(unittest.TestCase):
    def test_history_exists_and_has_changelog_guide(self):
        content = read_repo_file("HISTORY.md")
        self.assertIn("راهنمای ثبت تغییر جدید", content)

    def test_history_has_required_sections(self):
        content = read_repo_file("HISTORY.md")
        for section in ["file_parser", "database_manager", "scan_engine",
                        "api_routes", "optimizer", "comparator"]:
            self.assertIn(section, content)


class TestWorkRulesDoc(unittest.TestCase):
    def test_all_eleven_rules_present(self):
        content = read_repo_file("WORK_RULES.md")
        for header in [
            "قانون ۱", "قانون ۲", "قانون ۳", "قانون ۴", "قانون ۵", "قانون ۶",
            "قانون ۷", "قانون ۸", "قانون ۹", "قانون ۱۰", "قانون ۱۱",
        ]:
            self.assertIn(header, content, f"{header} در WORK_RULES.md نیست")

    def test_rules_reference_history_and_tester(self):
        content = read_repo_file("WORK_RULES.md")
        self.assertIn("هیستوری", content)
        self.assertIn("Tester", content)
        self.assertIn("run_all_tests.py", content)

    def test_checklist_covers_all_rules(self):
        content = read_repo_file("WORK_RULES.md")
        for persian_num in ["۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹", "۱۰", "۱۱"]:
            self.assertIn(f"قانون {persian_num}", content)


class TestReadmes(unittest.TestCase):
    def test_readme_mentions_project(self):
        content = read_repo_file("README.md")
        self.assertTrue(content.strip())

    def test_tester_readme_lists_tests(self):
        content = read_repo_file(os.path.join("Tester", "README.md"))
        for module in ["test_file_parser", "test_comparator", "test_database",
                       "test_optimizer", "test_scan_engine", "test_api",
                       "run_all_tests"]:
            self.assertIn(module, content)

    def test_requirements_txt_exists(self):
        # A12 (27.23): وابستگی‌های برنامه باید اعلام شده باشند
        content = read_repo_file("requirements.txt")
        self.assertIn("flask", content.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
