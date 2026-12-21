# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل پیش‌نمایش جایگاه چاپ — بدون tkinter، بدون پرینتر واقعی
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `position_bridge.py` نوشته شدند.

قرارداد: همان هندسه و همان محدودیت‌های `printer_app.open_position_preview`:
ابعاد لیبل (تنظیمات ← درایور ← ۴۰×۳۰) · صفحهٔ سفید (`preview_canvas_mm`) ·
بازهٔ مجاز از **خود متن** (`offset_room_for_text`) · چیدمان واقعی (`measure_layout`)
· اسنپ نیم‌میلی‌متری و گام‌های `nudge_offset`. پل فقط خروجی را به میلی‌متر برمی‌گرداند
تا رابط HTML آن را بکشد؛ هیچ محاسبه‌ای در جاوااسکریپت تکرار نمی‌شود.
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

import main_bridge      # noqa: E402
import position_bridge  # noqa: E402
import printing         # noqa: E402
import storage          # noqa: E402
import witness_bridge   # noqa: E402
import witness_store    # noqa: E402


class PositionBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "position.db")
        self.history = storage.PrintHistory(self.db)
        self.patches = [
            mock.patch.object(printing, "list_windows_printers", return_value=["POSTEK"]),
            mock.patch.object(printing, "get_default_printer", return_value="POSTEK"),
            mock.patch.object(printing, "detect_paper_mm", return_value=(40.0, 30.0)),
            mock.patch.object(printing, "get_physical_caps", return_value=None),
        ]
        for p in self.patches:
            p.start()
        self.main = main_bridge.MainBridge(
            self.history, username="admin", role="admin", code="A-1",
            permissions=["print", "printer", "folder", "templates", "settings", "history"])
        self.main.printer = "POSTEK"
        self.witness = witness_bridge.WitnessBridge(
            witness_store.WitnessStore(self.db), self.main)
        self.bridge = position_bridge.PositionBridge(self.main, witness_bridge=self.witness)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class TestGeometry(PositionBase):
    def test_geometry_uses_saved_paper_then_driver_then_fallback(self):
        data = self.bridge.preview("pass")
        self.assertEqual(data["paper_w_mm"], 40.0)
        self.assertEqual(data["paper_h_mm"], 30.0)
        self.assertEqual(data["canvas_w_mm"], 60.0)
        self.assertEqual(data["canvas_h_mm"], 50.0)
        self.assertEqual(data["page_w_mm"], 40.0)
        self.assertEqual(data["dev_w"], 320)
        self.assertEqual(data["dev_h"], 240)
        self.assertFalse(data["using_driver_area"])
        self.assertIsNone(data["physical"])

    def test_saved_paper_wins_over_driver(self):
        self.history.set_kv("paper_w_mm", "60")
        self.history.set_kv("paper_h_mm", "40")
        data = self.bridge.preview("pass")
        self.assertEqual((data["paper_w_mm"], data["paper_h_mm"]), (60.0, 40.0))
        self.assertEqual((data["canvas_w_mm"], data["canvas_h_mm"]), (80.0, 60.0))

    def test_saved_canvas_is_used(self):
        self.history.set_kv("preview_canvas_w_mm", "100")
        self.history.set_kv("preview_canvas_h_mm", "90")
        data = self.bridge.preview("pass")
        self.assertEqual((data["canvas_w_mm"], data["canvas_h_mm"]), (100.0, 90.0))

    def test_driver_caps_give_real_printable_area(self):
        printing.get_physical_caps.return_value = {
            "printable_px": (320, 240), "printable_mm": (40, 30),
            "physical_px": (328, 248), "physical_offset_px": (4, 4), "dpi": (203, 203)}
        data = self.bridge.preview("pass")
        self.assertTrue(data["using_driver_area"])
        self.assertAlmostEqual(data["page_w_mm"], 40.04, places=1)
        self.assertEqual((data["dev_w"], data["dev_h"]), (320, 240))
        self.assertIsNotNone(data["physical"])
        self.assertLess(data["physical"]["x_mm"], 0)

    def test_geometry_is_json_safe(self):
        json.dumps(self.bridge.preview("pass"), ensure_ascii=False)


class TestPreview(PositionBase):
    def test_lines_have_mm_coordinates(self):
        data = self.bridge.preview("pass")
        self.assertTrue(data["ok"])
        self.assertTrue(data["lines"])
        for line in data["lines"]:
            for key in ("x_mm", "y_mm", "w_mm", "text", "ok"):
                self.assertIn(key, line)
            self.assertGreater(line["w_mm"], 0)
        self.assertGreater(data["font_mm"], 0)

    def test_saved_offset_is_used(self):
        self.history.set_kv("offset_pass_x_mm", "2.5")
        self.history.set_kv("offset_pass_y_mm", "-1")
        self.assertEqual(self.bridge.preview("pass")["offset"], [2.5, -1.0])

    def test_positive_x_moves_text_right(self):
        base = self.bridge.preview("pass", 0, 0)
        moved = self.bridge.preview("pass", 3, 0)
        for a, b in zip(base["lines"], moved["lines"]):
            self.assertAlmostEqual(b["x_mm"] - a["x_mm"], 3.0, delta=0.2)

    def test_positive_y_moves_text_up(self):
        base = self.bridge.preview("pass", 0, 0)
        moved = self.bridge.preview("pass", 0, 3)
        for a, b in zip(base["lines"], moved["lines"]):
            self.assertAlmostEqual(a["y_mm"] - b["y_mm"], 3.0, delta=0.2)

    def test_room_contains_zero_and_is_four_numbers(self):
        room = self.bridge.preview("pass")["room"]
        self.assertEqual(len(room), 4)
        min_x, max_x, min_y, max_y = room
        self.assertLessEqual(min_x, 0)
        self.assertGreaterEqual(max_x, 0)
        self.assertLessEqual(min_y, 0)
        self.assertGreaterEqual(max_y, 0)

    def test_offset_is_kept_exactly_as_given(self):
        """مورد۲: پیش‌نمایش جای واقعی را نشان می‌دهد؛ بیرون‌بودن فقط هشدار دارد."""
        data = self.bridge.preview("pass", 500, -500)
        self.assertEqual(data["offset"], [500, -500],
                         "کادر فقط راهنماست — جای کاربر نباید جابه‌جا شود (مورد۲)")
        self.assertTrue(any(not line["ok"] for line in data["lines"]),
                        "بیرون‌بودن باید هشدار داشته باشد (هشدار، نه برش)")

    def test_text_outside_label_is_flagged(self):
        data = self.bridge.preview("pass", 500, 0)
        self.assertTrue(any(not line["ok"] for line in data["lines"]))

    def test_kind_selects_template(self):
        self.history.set_kv("pass_template", "PASSED {serial}")
        self.history.set_kv("fail_template", "FAILED {serial}")
        self.assertEqual(self.bridge.preview("pass")["lines"][0]["text"], "PASSED 123456")
        self.assertEqual(self.bridge.preview("fail")["lines"][0]["text"], "FAILED 123456")
        self.assertEqual(self.bridge.preview("FAIL")["kind"], "fail")

    def test_unsaved_template_can_be_previewed(self):
        data = self.bridge.preview("pass", None, None, "HELLO {USER} {USER-CODE}")
        self.assertEqual(data["lines"][0]["text"], "HELLO admin A-1")

    def test_pass_and_fail_offsets_are_separate(self):
        self.history.set_kv("offset_pass_x_mm", "1")
        self.history.set_kv("offset_fail_x_mm", "4")
        self.assertEqual(self.bridge.preview("pass")["offset"][0], 1.0)
        self.assertEqual(self.bridge.preview("fail")["offset"][0], 4.0)


class TestCommit(PositionBase):
    def test_commit_persists_offset(self):
        result = self.bridge.commit("pass", 2.5, -1)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("offset_pass_x_mm"), "2.5")
        self.assertEqual(self.history.get_kv("offset_pass_y_mm"), "-1")
        self.assertEqual(self.main.state()["offsets"]["pass"], [2.5, -1.0])
        self.assertIn("PASS", result["message"])

    def test_commit_keeps_user_offset(self):
        """مورد۲: ذخیره بدون جابه‌جایی خودکار — همان عدد کاربر ثبت می‌شود."""
        result = self.bridge.commit("pass", 500, 0)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["offset"], [500, 0])
        self.assertEqual(self.history.get_kv("offset_pass_x_mm"), "500")

    def test_commit_does_not_touch_other_kind(self):
        self.bridge.commit("fail", 3, 0)
        self.assertEqual(self.history.get_kv("offset_pass_x_mm", "0"), "0")
        self.assertEqual(self.history.get_kv("offset_fail_x_mm"), "3")

    def test_commit_with_bad_values_uses_saved(self):
        self.history.set_kv("offset_pass_x_mm", "1")
        result = self.bridge.commit("pass", "abc", None)
        self.assertEqual(result["offset"][0], 1.0)


class TestNudge(PositionBase):
    def test_nudge_moves_half_a_millimetre(self):
        self.assertEqual(self.bridge.nudge("pass", "right")["offset"], [0.5, 0.0])
        self.assertEqual(self.bridge.nudge("pass", "left")["offset"], [-0.5, 0.0])
        self.assertEqual(self.bridge.nudge("pass", "up")["offset"], [0.0, 0.5])
        self.assertEqual(self.bridge.nudge("pass", "down")["offset"], [0.0, -0.5])

    def test_fine_nudge_is_half_step(self):
        self.assertEqual(self.bridge.nudge("pass", "right", fine=True)["offset"], [0.25, 0.0])

    def test_nudge_does_not_save(self):
        self.bridge.nudge("pass", "right")
        self.assertEqual(self.history.get_kv("offset_pass_x_mm", "0"), "0")

    def test_nudge_stops_only_at_the_sanity_bound(self):
        """مورد۲: گام آزاد است — فقط سقف سلامت ±۱۰۰mm (مثل printing.nudge_offset)."""
        data = self.bridge.nudge("pass", "right")
        for _ in range(400):
            data = self.bridge.nudge("pass", "right")
        self.assertEqual(data["offset"][0], 100.0)

    def test_unknown_direction_is_refused(self):
        result = self.bridge.nudge("pass", "sideways")
        self.assertFalse(result["ok"])


class FakePrinterModule:
    """جایگزین `printing.print_label` — هیچ چاپ واقعی انجام نمی‌شود."""

    def __init__(self, fail_with=None):
        self.calls = []
        self.fail_with = fail_with

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer",
                    offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                    paper_width_mm=None, paper_height_mm=None, style=None,
                    shift_mm=None, **kwargs):
        # shift_mm: جابه‌جایی کلی چاپ (۱.۶۶.۵۳) — ثبت می‌شود تا تست عبورش را ببیند.
        if self.fail_with is not None:
            raise RuntimeError(str(self.fail_with))
        self.calls.append({"printer": printer_name, "text": text, "box": bool(box),
                           "job_name": job_name, "offset_x_mm": offset_x_mm,
                           "offset_y_mm": offset_y_mm, "font_height_px": font_height_px,
                           "paper_width_mm": paper_width_mm,
                           "paper_height_mm": paper_height_mm, "shift_mm": shift_mm})
        return None


class TestPrintCurrent(PositionBase):
    """«چاپ همین» در ۱.۴۲.۰: چاپ با جایگاه فعلی، ماندن در صفحه، **هیچ ذخیره‌ای**.

    درخواست صاحب پروژه: «چاپ هم باید چاپ کنه در همین صفحه بمونه و هیچیو ذخیره نکنه».
    """

    def setUp(self):
        super().setUp()
        self.printer = FakePrinterModule()
        self.bridge = position_bridge.PositionBridge(self.main, printer_module=self.printer)

    def test_print_uses_the_position_on_screen(self):
        result = self.bridge.print_current("pass", 3.5, -2)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(len(self.printer.calls), 1)
        call = self.printer.calls[0]
        self.assertEqual((call["offset_x_mm"], call["offset_y_mm"]), (3.5, -2.0))
        self.assertTrue(call["box"], "PASS کادر دارد")
        self.assertEqual(call["printer"], "POSTEK")

    def test_print_saves_nothing(self):
        self.bridge.print_current("pass", 3.5, -2)
        self.assertEqual(self.history.get_kv("offset_pass_x_mm", "0"), "0")
        self.assertEqual(self.history.get_kv("offset_pass_y_mm", "0"), "0")
        self.assertEqual(self.history.history(), [])

    def test_print_after_saving_still_prints_the_screen_position(self):
        self.bridge.commit("pass", 1, 1)
        self.bridge.print_current("pass", 4, 0)
        self.assertEqual(self.printer.calls[0]["offset_x_mm"], 4.0)
        self.assertEqual(self.history.get_kv("offset_pass_x_mm"), "1")

    def test_print_uses_the_fail_template_without_a_box(self):
        result = self.bridge.print_current("fail", 0, 0)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertFalse(self.printer.calls[0]["box"])
        self.assertIn("FAIL", self.printer.calls[0]["text"].upper())

    def test_print_reports_missing_printer(self):
        self.main.printer = ""
        result = self.bridge.print_current("pass", 0, 0)
        self.assertFalse(result["ok"])
        self.assertIn("پرینتر", result["message"])
        self.assertEqual(self.printer.calls, [])

    def test_print_reports_printer_errors(self):
        self.printer.fail_with = "کاغذ تمام شد"
        result = self.bridge.print_current("pass", 0, 0)
        self.assertFalse(result["ok"])
        self.assertIn("کاغذ تمام شد", result["message"])

    def test_print_sends_the_offset_the_user_chose(self):
        """مورد۲: چاپ همان جایی را می‌فرستد که روی صفحه است (بدون clamp سمت سرور)."""
        result = self.bridge.print_current("pass", 500, 0)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.printer.calls[0]["offset_x_mm"], 500)


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):
        src = open(os.path.join(CODE_DIR, "position_bridge.py"), encoding="utf-8").read()
        for banned in ("import tkinter", "import webview", "http.server"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل جایگاه باشد")

    def test_bridge_reuses_printing_geometry(self):
        src = open(os.path.join(CODE_DIR, "position_bridge.py"), encoding="utf-8").read()
        for helper in ("preview_canvas_mm", "offset_room_for_text",
                       "measure_layout", "nudge_offset"):
            self.assertIn(helper, src, f"منطق {helper} باید از printing بیاید، نه بازنویسی")


if __name__ == "__main__":
    unittest.main()


class TestFontPerBox(PositionBase):
    """۱.۴۳.۱ — «سایز فونت هر کادر هم باید کنارش باشه که بشه تغییرش داد».

    فونتِ روی صفحه باید در پیش‌نمایش و «چاپ همین» همان باشد («چاپ = آنچه می‌بینی»)
    و «ثبت جایگاه» آن را برای **همان کادر** ذخیره کند.
    """

    def setUp(self):
        super().setUp()
        self.sample = self.witness.save({"code": "900", "template": "900\n{title}",
                                         "font_px": "", "offset_x_mm": "0",
                                         "offset_y_mm": "0"})["sample"]

    def test_preview_uses_the_font_on_screen(self):
        small = self.bridge.preview("pass", 0, 0, None, None, "", "12")
        big = self.bridge.preview("pass", 0, 0, None, None, "", "48")
        self.assertTrue(small["ok"] and big["ok"])
        self.assertLess(small["font_mm"], big["font_mm"])
        self.assertEqual(big["font_px"], 48)

    def test_empty_font_means_automatic(self):
        auto = self.bridge.preview("pass", 0, 0, None, None, "", "")
        stored = self.bridge.preview("pass", 0, 0)
        self.assertEqual(auto["font_px"], stored["font_px"])

    def test_persian_digits_are_accepted(self):
        data = self.bridge.preview("fail", 0, 0, None, None, "", "۴۲")
        self.assertTrue(data["ok"], data.get("message"))
        self.assertEqual(data["font_px"], 42)

    def test_invalid_font_is_reported_not_ignored(self):
        for value in ("abc", "3", "500"):
            data = self.bridge.preview("pass", 0, 0, None, None, "", value)
            self.assertFalse(data["ok"], value)
            self.assertIn("فونت", data["message"])

    def test_commit_saves_the_font_of_that_box_only(self):
        data = self.bridge.commit("pass", 0, 0, None, "", "40")
        self.assertTrue(data["ok"], data.get("message"))
        self.assertTrue(data.get("font_saved"))
        self.assertEqual(str(self.main._fonts()["pass"]), "40")
        self.assertEqual(str(self.main._fonts()["fail"]), "")

    def test_commit_without_font_keeps_the_saved_one(self):
        self.main.save_templates({"pass_font_px": "38"})
        data = self.bridge.commit("pass", 0, 0)
        self.assertTrue(data["ok"], data.get("message"))
        self.assertEqual(str(self.main._fonts()["pass"]), "38")
        self.assertNotIn("font_saved", data)

    def test_witness_font_is_saved_for_that_code(self):
        data = self.bridge.commit("witness", 0, 0, self.sample["id"], "", "52")
        self.assertTrue(data["ok"], data.get("message"))
        row = self.witness.store.get(self.sample["id"])
        self.assertEqual(row["font_px"], "52")

    def test_print_current_uses_the_font_on_screen(self):
        calls = []

        def fake_print(printer, text, **kwargs):
            calls.append(kwargs)

        self.bridge.printer_module = type("P", (), {"print_label": staticmethod(fake_print),
                                                    "resolve_font_px": staticmethod(
                                                        printing.resolve_font_px)})
        self.main.printer = "POSTEK"
        result = self.bridge.print_current("pass", 0, 0, None, None, "", "44")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(calls[-1]["font_height_px"], 44)
        self.assertEqual(str(self.main._fonts()["pass"]), "")     # چیزی ذخیره نشد


class TestWitnessSheet(PositionBase):
    """۱.۴۳.۰ — پیش‌نمایش/جایگاه برگهٔ «کد شاهد» از همین هندسه (بدون منطق تکراری)."""

    def setUp(self):
        super().setUp()
        self.sample = self.witness.save({"code": "123111", "title": "مرجع خط ۲",
                                         "template": "123111\n{title}\nتاریخ {date}",
                                         "offset_x_mm": "0", "offset_y_mm": "0"})["sample"]
        self.other = self.witness.save({"code": "123222", "title": "دیگری",
                                        "template": "123222",
                                        "offset_x_mm": "3", "offset_y_mm": "-2"})["sample"]

    def test_preview_uses_the_codes_own_text_font_and_offset(self):
        data = self.bridge.preview("witness", sample_id=self.sample["id"])
        self.assertTrue(data["ok"], data.get("message"))
        self.assertEqual(data["kind"], "witness")
        self.assertEqual(data["label"], "کد شاهد 123111")
        self.assertEqual([line["text"] for line in data["lines"]][0].strip(), "123111")
        self.assertTrue(any("{title}" not in line["text"] for line in data["lines"]))
        self.assertEqual(data["offset"], [0.0, 0.0])
        self.assertEqual(data["sample_id"], self.sample["id"])

    def test_preview_uses_the_unsaved_text_from_the_form(self):
        data = self.bridge.preview("witness", sample_id=self.sample["id"],
                                   template="متن روی صفحه {code}")
        self.assertTrue(any("متن روی صفحه" in line["text"] for line in data["lines"]))
        self.assertEqual(self.witness.find_sample(self.sample["id"])["template"],
                         self.sample["template"])       # ذخیره‌شده دست نخورد

    def test_commit_saves_only_that_code(self):
        data = self.bridge.commit("witness", 2.5, -1.5, sample_id=self.sample["id"])
        self.assertTrue(data["ok"], data.get("message"))
        self.assertTrue(data["saved"])
        row = self.witness.find_sample(self.sample["id"])
        self.assertEqual(float(row["offset_x_mm"]), 2.5)
        self.assertEqual(float(row["offset_y_mm"]), -1.5)
        other = self.witness.find_sample(self.other["id"])
        self.assertEqual((other["offset_x_mm"], other["offset_y_mm"]), ("3", "-2"))

    def test_commit_by_code_without_id(self):
        data = self.bridge.commit("witness", 1, 1, code="123222")
        self.assertTrue(data["ok"], data.get("message"))
        row = self.witness.find_sample(code="123222")
        self.assertEqual((float(row["offset_x_mm"]), float(row["offset_y_mm"])), (1.0, 1.0))
        self.assertEqual(float(self.witness.find_sample(self.sample["id"])["offset_x_mm"]), 0.0)

    def test_nudge_starts_from_the_codes_saved_offset(self):
        data = self.bridge.nudge("witness", "right", sample_id=self.other["id"])
        self.assertTrue(data["ok"], data.get("message"))
        self.assertAlmostEqual(data["offset"][0], 3.5, places=3)
        self.assertAlmostEqual(data["offset"][1], -2.0, places=3)
        self.assertEqual(float(self.witness.find_sample(self.other["id"])["offset_x_mm"]), 3.0)

    def test_print_uses_the_on_screen_offset_and_saves_nothing(self):
        printer = mock.Mock()
        self.bridge.printer_module = printer
        self.witness.printer_module = printer
        data = self.bridge.print_current("witness", 4, 5, template="چاپ همین {code}",
                                         sample_id=self.sample["id"])
        self.assertTrue(data["ok"], data.get("message"))
        self.assertEqual(printer.print_label.call_args.kwargs["offset_x_mm"], 4)
        self.assertEqual(printer.print_label.call_args.kwargs["offset_y_mm"], 5)
        self.assertIn("چاپ همین 123111", printer.print_label.call_args.args[1])
        row = self.witness.find_sample(self.sample["id"])
        self.assertEqual((float(row["offset_x_mm"]), float(row["offset_y_mm"])), (0.0, 0.0))

    def test_unknown_code_fails_cleanly(self):
        for call in (self.bridge.preview("witness", sample_id=999),
                     self.bridge.commit("witness", 0, 0, sample_id=999),
                     self.bridge.print_current("witness", 0, 0, sample_id=999)):
            self.assertFalse(call["ok"])
            self.assertIn("پیدا نشد", call["message"])

    def test_pass_and_fail_are_untouched(self):
        data = self.bridge.preview("pass")
        self.assertEqual(data["kind"], "pass")
        self.assertNotIn("sample_id", data)
        self.bridge.commit("fail", 1, 2)
        self.assertEqual(list(self.main._offsets()["fail"]), [1.0, 2.0])
