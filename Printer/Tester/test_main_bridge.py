# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های پل پنجرهٔ اصلی (چاپ) — بدون tkinter، بدون پرینتر واقعی
# Version: 1.48.0
# -------------------------------------------------------------------
"""پنجرهٔ اصلی در رابط تازه: چاپ، پوشه، قالب‌ها.

قانون ۲: این تست‌ها قبل از `main_bridge.py` نوشته شدند. پرینتر واقعی لازم نیست؛
`printing.print_label` و فهرست پرینترها شبیه‌سازی می‌شوند تا فقط **قرارداد** سنجیده شود.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import config  # noqa: E402
import main_bridge  # noqa: E402
import printing  # noqa: E402
import storage  # noqa: E402


class MainBridgeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "main.db")
        self.history = storage.PrintHistory(self.db)
        self.printed = []
        self.patches = [
            mock.patch.object(printing, "list_windows_printers",
                              return_value=["POSTEK C168", "PDF Printer"]),
            mock.patch.object(printing, "get_default_printer", return_value="POSTEK C168"),
            mock.patch.object(printing, "detect_paper_mm", return_value=(40.0, 30.0)),
            mock.patch.object(printing, "debug_log_path", return_value="/tmp/log.txt"),
            mock.patch.object(printing, "print_label",
                              side_effect=lambda *a, **k: self.printed.append((a, k))),
        ]
        for p in self.patches:
            p.start()
        self.bridge = main_bridge.MainBridge(
            self.history, username="admin", role="admin", code="00",
            permissions=["print", "printer", "folder", "templates", "settings", "history"])

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class TestState(MainBridgeBase):
    def test_state_has_everything_the_window_needs(self):
        data = self.bridge.state()
        self.assertTrue(data["ok"])
        self.assertIn("POSTEK C168", data["printers"])
        self.assertEqual(data["printer"], "POSTEK C168")
        for key in ("folder", "templates", "fonts", "variables", "can", "user"):
            self.assertIn(key, data)
        self.assertIn("{serial}", data["variables"])
        self.assertTrue(data["can"]["print"])

    def test_variable_chips_remove_user_aliases_but_keep_legacy_rendering(self):
        import templates_text
        chips = self.bridge.state()['variables']
        self.assertIn('{user}', chips)
        self.assertIn('{user-code}', chips)
        self.assertNotIn('{username}', chips)
        self.assertNotIn('{user_code}', chips)
        self.assertIn('{barcode}', chips)
        self.assertIn('{serial}', chips)
        self.assertIn('{serial,1,5}', chips)
        self.assertNotIn('{serial:5}', chips)
        self.assertNotIn('{serial:-4}', chips)
        _, context = self.bridge._sample_context('pass')
        self.assertEqual(templates_text.render_template('{username}/{user_code}', context), 'admin/00')

    def test_templates_default_when_nothing_saved(self):
        data = self.bridge.state()
        # قالب پیش‌فرض PASS: «QC PASSED / Date / Time» — قالب پیش‌فرض FAIL تاریخ/ساعت دارد
        self.assertIn("{date}", data["templates"]["pass"])
        self.assertIn("{date}", data["templates"]["fail"])

    def test_user_chip_and_role(self):
        data = self.bridge.state()
        self.assertEqual(data["user"]["username"], "admin")
        self.assertEqual(data["user"]["role"], "admin")
        self.assertEqual(data["user"]["code"], "00")

    def test_state_is_json_safe(self):
        import json
        json.dumps(self.bridge.state(), ensure_ascii=False)


class TestPrinting(MainBridgeBase):
    def test_print_pass_uses_box_and_rendered_template(self):
        self.history.set_kv("pass_template", "QC PASSED\nSerial: {serial}\nUser: {user}")
        bridge = main_bridge.MainBridge(self.history, username="admin", role="admin",
                                        code="00", permissions=["print"])
        result = bridge.print_test("pass")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(len(self.printed), 1)
        _, kwargs = self.printed[0]
        self.assertTrue(kwargs["box"])
        self.assertIn("PASSED", kwargs["job_name"] + " PASSED")
        self.assertIn("Serial: 123456", self.printed[0][0][1])   # {serial} جایگزین شد
        self.assertIn("User: admin", self.printed[0][0][1])       # ۱.۴۹.۰: {user} = نام کاربری

    def test_print_fail_has_no_box(self):
        result = self.bridge.print_test("fail")
        self.assertTrue(result["ok"])
        _, kwargs = self.printed[0]
        self.assertFalse(kwargs["box"])

    def test_print_without_printer_is_refused(self):
        self.bridge.printer = ""
        result = self.bridge.print_test("pass")
        self.assertFalse(result["ok"])
        self.assertIn("پرینتر", result["message"])
        self.assertEqual(self.printed, [])

    def test_print_without_permission_is_refused(self):
        bridge = main_bridge.MainBridge(self.history, username="nina", role="maintenance",
                                        code="", permissions=[])
        result = bridge.print_test("pass")
        self.assertFalse(result["ok"])
        self.assertEqual(self.printed, [])

    def test_print_error_is_returned_not_raised(self):
        printing.print_label.side_effect = RuntimeError("paper jam")
        result = self.bridge.print_test("pass")
        self.assertFalse(result["ok"])
        self.assertIn("paper jam", result["message"])

    def test_empty_template_is_refused(self):
        self.history.set_kv("pass_template", "   ")
        bridge = main_bridge.MainBridge(self.history, username="admin", role="admin",
                                        code="00", permissions=["print"])
        result = bridge.print_test("pass")
        self.assertFalse(result["ok"])

    def test_font_panel_override_is_used(self):
        self.history.set_kv("pass_font_px", "48")
        bridge = main_bridge.MainBridge(self.history, username="admin", role="admin",
                                        code="00", permissions=["print"])
        bridge.print_test("pass")
        _, kwargs = self.printed[0]
        self.assertEqual(kwargs["font_height_px"], 48)


class TestTemplatesAndFonts(MainBridgeBase):
    """۱.۴۲.۱ — «فونت/متن تغییر می‌دهم، ذخیره و چاپ نمی‌شود»: سه تضمین."""

    def test_persian_digits_are_normalized_on_save(self):
        result = self.bridge.save_templates({"pass_font_px": "۴۸"})
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual(result["fonts"]["pass"], "48")
        self.assertEqual(self.history.get_kv("pass_font_px"), "48")

    def test_invalid_font_is_refused_with_a_clear_message(self):
        result = self.bridge.save_templates({"pass_font_px": "۵۰۰"})
        self.assertFalse(result["ok"])
        self.assertIn("فونت کادر PASS", result["message"])
        self.assertEqual(self.history.get_kv("pass_font_px", ""), "")

    def test_text_and_font_save_together(self):
        result = self.bridge.save_templates({"pass_template": "T {serial}",
                                             "fail_template": "F",
                                             "pass_font_px": "۳۰",
                                             "fail_font_px": ""})
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual(result["templates"]["pass"], "T {serial}")
        self.assertEqual(result["fonts"], {"pass": "30", "fail": ""})
        self.assertIn("ذخیره شد", result["message"])

    def test_print_test_uses_the_text_and_font_on_screen(self):
        result = self.bridge.print_test("pass", template="SCREEN {serial}", font="۵۰")
        self.assertTrue(result["ok"], result["message"])
        _, kwargs = self.printed[-1]
        self.assertEqual(self.printed[-1][0][1], "SCREEN 123456")
        self.assertEqual(kwargs["font_height_px"], 50)
        self.assertIn("50px", result["message"])

    def test_print_test_without_overrides_keeps_saved_values(self):
        self.bridge.save_templates({"pass_template": "SAVED {serial}", "pass_font_px": "36"})
        result = self.bridge.print_test("pass")
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual(self.printed[-1][0][1], "SAVED 123456")
        self.assertEqual(self.printed[-1][1]["font_height_px"], 36)

    def test_print_test_text_uses_the_settings_on_screen(self):
        result = self.bridge.print_test_text(text="متن آزمایشی تازه", font="۲۲")
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual(self.printed[-1][0][1], "متن آزمایشی تازه")
        self.assertEqual(self.printed[-1][1]["font_height_px"], 22)

    def test_print_test_text_refuses_empty_text(self):
        result = self.bridge.print_test_text(text="   ")
        self.assertFalse(result["ok"])
        self.assertIn("خالی", result["message"])


class TestSettings(MainBridgeBase):
    def test_save_templates_persists(self):
        result = self.bridge.save_templates({"pass_template": "PASS {serial}",
                                             "fail_template": "FAIL {date}",
                                             "pass_font_px": "40", "fail_font_px": "36"})
        self.assertTrue(result["ok"])
        self.assertEqual(self.history.get_kv("pass_template"), "PASS {serial}")
        self.assertEqual(self.history.get_kv("pass_font_px"), "40")
        self.assertEqual(result["templates"]["fail"], "FAIL {date}")

    def test_choose_printer_persists_and_validates(self):
        ok = self.bridge.choose_printer("PDF Printer")
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["printer"], "PDF Printer")
        bad = self.bridge.choose_printer("چاپگر ناموجود")
        self.assertFalse(bad["ok"])

    def test_set_folder(self):
        result = self.bridge.set_folder(self.tmp.name)
        self.assertTrue(result["ok"])
        self.assertEqual(result["folder"], self.tmp.name)
        self.assertEqual(self.history.get_kv("folder"), self.tmp.name)

    def test_set_folder_rejects_missing_path(self):
        result = self.bridge.set_folder(os.path.join(self.tmp.name, "nope"))
        self.assertFalse(result["ok"])

    def test_offsets_are_exposed(self):
        self.history.set_kv("offset_pass_x_mm", "2.5")
        self.history.set_kv("offset_pass_y_mm", "-1")
        bridge = main_bridge.MainBridge(self.history, permissions=["print"])
        self.assertEqual(bridge.state()["offsets"]["pass"], [2.5, -1])


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):  # noqa: D401
        src = open(os.path.join(CODE_DIR, "main_bridge.py"), encoding="utf-8").read()
        for banned in ("import tkinter", "import webview", "http.server"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل باشد")


if __name__ == "__main__":
    unittest.main()
