# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل تنظیمات درایور و لاگ چاپ — بدون tkinter، بدون ویندوز
# Version: 1.43.1
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `driver_bridge.py` نوشته شدند.

قرارداد: همان کارهای `printer_app.show_driver_settings` و `open_print_log` با همان
توابع `printing`: `get_devmode_summary` · `list_forms` · `open_printer_preferences` ·
`open_printer_properties` · `print_windows_test_page` · `open_log_file`.
هیچ خطایی نباید به رابط نشت کند؛ همه به پیام فارسی تبدیل می‌شوند.
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import driver_bridge  # noqa: E402
import main_bridge    # noqa: E402
import printing       # noqa: E402
import storage        # noqa: E402


class DriverBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "driver.db")
        self.history = storage.PrintHistory(self.db)
        self.calls = []
        self.log_path = os.path.join(self.tmp.name, "print_debug.log")
        self.patches = [
            mock.patch.object(printing, "list_windows_printers", return_value=["POSTEK"]),
            mock.patch.object(printing, "get_default_printer", return_value="POSTEK"),
            mock.patch.object(printing, "detect_paper_mm", return_value=(40.0, 30.0)),
            mock.patch.object(printing, "get_devmode_summary",
                              return_value=[("فرم پیش‌فرض", "A4"), ("کیفیت چاپ", "300 dpi")]),
            mock.patch.object(printing, "list_forms", return_value=["A4 — 210×297 میلی‌متر"]),
            mock.patch.object(printing, "debug_log_path", return_value=self.log_path),
            mock.patch.object(printing, "open_printer_preferences",
                              side_effect=lambda name: self.calls.append(("preferences", name))),
            mock.patch.object(printing, "open_printer_properties",
                              side_effect=lambda name: self.calls.append(("properties", name))),
            mock.patch.object(printing, "print_windows_test_page",
                              side_effect=lambda name: self.calls.append(("test_page", name))),
            mock.patch.object(printing, "open_log_file",
                              side_effect=lambda path=None: self.calls.append(("log", path)) or path),
        ]
        for p in self.patches:
            p.start()
        self.main = main_bridge.MainBridge(
            self.history, username="admin", role="admin", code="A-1",
            permissions=["print", "printer", "folder", "templates", "settings", "history"])
        self.main.printer = "POSTEK"
        self.bridge = driver_bridge.DriverBridge(self.main)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class TestSummary(DriverBase):
    def test_summary_lists_devmode_rows_and_forms(self):
        data = self.bridge.summary()
        self.assertTrue(data["ok"])
        self.assertEqual(data["printer"], "POSTEK")
        self.assertEqual(data["rows"], [{"label": "فرم پیش‌فرض", "value": "A4"},
                                        {"label": "کیفیت چاپ", "value": "300 dpi"}])
        self.assertEqual(data["forms"], ["A4 — 210×297 میلی‌متر"])
        self.assertEqual(data["rows_error"], "")
        self.assertEqual(data["forms_error"], "")
        self.assertTrue(data["note"])

    def test_summary_without_printer_is_refused(self):
        self.main.printer = ""
        data = self.bridge.summary()
        self.assertFalse(data["ok"])
        self.assertIn("پرینتر", data["message"])

    def test_driver_error_is_reported_not_raised(self):
        printing.get_devmode_summary.side_effect = RuntimeError("باز کردن پرینتر ناموفق بود")
        data = self.bridge.summary()
        self.assertTrue(data["ok"])
        self.assertEqual(data["rows"], [])
        self.assertIn("ناموفق", data["rows_error"])

    def test_forms_error_is_reported_not_raised(self):
        printing.list_forms.side_effect = RuntimeError("خواندن فرم‌ها ناموفق بود")
        data = self.bridge.summary()
        self.assertEqual(data["forms"], [])
        self.assertIn("ناموفق", data["forms_error"])

    def test_empty_driver_answer_is_explained(self):
        printing.get_devmode_summary.return_value = []
        printing.list_forms.return_value = []
        data = self.bridge.summary()
        self.assertEqual(data["rows"], [])
        self.assertEqual(data["forms"], [])
        self.assertTrue(data["empty_hint"])

    def test_summary_is_json_safe(self):
        json.dumps(self.bridge.summary(), ensure_ascii=False)


class TestActions(DriverBase):
    def test_each_action_calls_the_matching_printing_function(self):
        for name, expected in (("preferences", "preferences"), ("properties", "properties"),
                               ("test_page", "test_page")):
            result = self.bridge.action(name)
            self.assertTrue(result["ok"], result.get("message"))
            self.assertEqual(self.calls[-1], (expected, "POSTEK"))
            self.assertEqual(result["action"], name)

    def test_unknown_action_is_refused(self):
        result = self.bridge.action("format_disk")
        self.assertFalse(result["ok"])
        self.assertEqual(self.calls, [])

    def test_action_without_printer_is_refused(self):
        self.main.printer = ""
        self.assertFalse(self.bridge.action("preferences")["ok"])
        self.assertEqual(self.calls, [])

    def test_action_error_is_reported_not_raised(self):
        printing.open_printer_preferences.side_effect = RuntimeError("ویندوز اجازه نداد")
        result = self.bridge.action("preferences")
        self.assertFalse(result["ok"])
        self.assertIn("اجازه", result["message"])


class TestPrintLog(DriverBase):
    def test_existing_log_is_opened(self):
        with open(self.log_path, "w", encoding="utf-8") as fh:
            fh.write("log")
        result = self.bridge.open_print_log()
        self.assertTrue(result["ok"])
        self.assertEqual(result["path"], self.log_path)
        self.assertEqual(self.calls[-1], ("log", self.log_path))

    def test_missing_log_opens_its_folder(self):
        result = self.bridge.open_print_log()
        self.assertTrue(result["ok"])
        self.assertIsNone(result["path"])
        self.assertIn("پوشه", result["message"])

    def test_log_error_is_reported_not_raised(self):
        printing.open_log_file.side_effect = RuntimeError("باز کردن لاگ ناموفق بود")
        result = self.bridge.open_print_log()
        self.assertFalse(result["ok"])
        self.assertIn("ناموفق", result["message"])


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):
        src = open(os.path.join(CODE_DIR, "driver_bridge.py"), encoding="utf-8").read()
        for banned in ("import tkinter", "import webview", "http.server", "os.startfile"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل درایور باشد")


if __name__ == "__main__":
    unittest.main()
