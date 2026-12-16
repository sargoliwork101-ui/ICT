# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست «جابه‌جایی کلی چاپ» (movement) — تنظیمات + پیش‌نمایش + چاپ
# Version: 1.66.53
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از پیاده‌سازی نوشته شدند.

قرارداد (درخواست صاحب پروژه: «تنظیمات قبلی باید باشه و این تنظیم movement
کادر باید اضافه بشه به اون — جوری که بتونیم برگردیم یا توی تنظیمات باشه»):

- یک جفت عدد X/Y به‌نام «جابه‌جایی کلی چاپ» در همان صفحهٔ «تنظیمات ← چاپ و ابعاد»
  (هم رابط WebView، هم پنجرهٔ Tk) اضافه می‌شود.
- مقدار ۰/خالی = بدون جابه‌جایی = رفتار قبلی (برگشت کامل با صفر کردن).
- جابه‌جایی در **پیش‌نمایش و همهٔ مسیرهای چاپ** (از پیش‌نمایش، چاپ تست، چاپ
  خودکار، شاهد) یکسان اعمال می‌شود — قانون ۱۳ (WYSIWYG).
- آفست ذخیره‌شدهٔ هر کادر خالص می‌ماند؛ جابه‌جایی لایهٔ جداگانه است (پس ذخیره
  دوباره جمع نمی‌شود و «صفر کردن» همه‌چیز را به قبل برمی‌گرداند).
- خودِ کادر خط‌چین (لیبل) جابه‌جا نمی‌شود — لیبل فیزیکی سر جایش است؛ محتوا
  نسبت به آن جابه‌جا می‌شود.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
sys.path.insert(0, CODE_DIR)

import printing          # noqa: E402
from test_settings_bridge import SettingsBase   # noqa: E402
from test_position_bridge import PositionBase, FakePrinterModule  # noqa: E402


class TestPrintShiftHelper(unittest.TestCase):
    """خواندن/اعمال جابه‌جایی از kv — بدون وابستگی به رابط."""

    def _getter(self, pairs):
        return lambda key, default="": pairs.get(key, default)

    def test_default_is_zero(self):
        self.assertEqual(printing.print_shift(self._getter({})), (0.0, 0.0))

    def test_reads_signed_values(self):
        get = self._getter({"print_shift_x_mm": "2.5", "print_shift_y_mm": "-3"})
        self.assertEqual(printing.print_shift(get), (2.5, -3.0))

    def test_invalid_or_out_of_range_is_zero(self):
        """ kv دست‌کاری‌شده نباید چاپ را بشکند — نامعتبر = صفر. """
        for bad in ("abc", "200", "-150"):
            self.assertEqual(
                printing.print_shift(self._getter({"print_shift_x_mm": bad})),
                (0.0, 0.0), bad)

    def test_empty_string_is_zero(self):
        self.assertEqual(
            printing.print_shift(self._getter({"print_shift_x_mm": "",
                                               "print_shift_y_mm": ""})),
            (0.0, 0.0))

    def test_apply_shift_adds_to_offset(self):
        self.assertEqual(printing.apply_print_shift(1.0, 2.0, (3.0, -4.0)),
                         (4.0, -2.0))

    def test_apply_shift_without_value_is_noop(self):
        self.assertEqual(printing.apply_print_shift(1.0, 2.0, None), (1.0, 2.0))
        self.assertEqual(printing.apply_print_shift(1.0, 2.0, (0.0, 0.0)),
                         (1.0, 2.0))


class TestPrintLabelAcceptsShift(unittest.TestCase):
    """نقطهٔ اعمال در چاپ: print_label ← _print_label_impl."""

    def test_print_label_signature_has_shift_mm(self):
        import inspect
        sig = inspect.signature(printing.print_label)
        self.assertIn("shift_mm", sig.parameters)
        self.assertEqual(sig.parameters["shift_mm"].default, None)

    def test_impl_applies_shift_at_entry(self):
        src = open(os.path.join(CODE_DIR, "printing.py"), encoding="utf-8").read()
        start = src.index("def _print_label_impl(")
        body = src[start:start + 1600]
        self.assertIn("apply_print_shift", body,
                      "جابه‌جایی کلی باید همان اولِ چاپ به آفست اضافه شود")

    def test_printer_self_test_page_is_not_shifted(self):
        """صفحهٔ SELF-TEST چاپگر برگهٔ کالیبراسیون است — جابه‌جایی نمی‌گیرد."""
        src = open(os.path.join(CODE_DIR, "printing.py"), encoding="utf-8").read()
        idx = src.index("SELF-TEST")
        call = src[src.rfind("print_label(", 0, idx):idx]
        self.assertNotIn("shift_mm", call)


class TestSettingsBridgePrintShift(SettingsBase):
    """فیلد جدید در همان ذخیره/بازخوانی تنظیمات قبلی."""

    def payload(self, **over):
        data = {"font_px": "40", "test_text": "TEST\nچاپ آزمایشی",
                "paper_w_mm": "50", "paper_h_mm": "40",
                "canvas_w_mm": "", "canvas_h_mm": ""}
        data.update(over)
        return data

    def test_state_defaults_to_zero(self):
        data = self.bridge.state()
        self.assertEqual(data["print_shift"], {"x": 0.0, "y": 0.0})

    def test_save_and_state_roundtrip(self):
        result = self.bridge.save(self.payload(print_shift_x_mm="2.5",
                                               print_shift_y_mm="-1"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("print_shift_x_mm"), "2.5")
        self.assertEqual(self.history.get_kv("print_shift_y_mm"), "-1")
        self.assertEqual(self.bridge.state()["print_shift"],
                         {"x": 2.5, "y": -1.0})

    def test_zero_is_stored_as_revertible_value(self):
        """صفر کردن باید ذخیره شود تا برگشت کامل قابل ردیابی باشد."""
        self.bridge.save(self.payload(print_shift_x_mm="4", print_shift_y_mm="4"))
        result = self.bridge.save(self.payload(print_shift_x_mm="0",
                                               print_shift_y_mm="0"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("print_shift_x_mm"), "0")
        self.assertEqual(self.bridge.state()["print_shift"], {"x": 0.0, "y": 0.0})

    def test_invalid_value_is_rejected_with_persian_message(self):
        result = self.bridge.save(self.payload(print_shift_x_mm="abc"))
        self.assertFalse(result["ok"])
        self.assertIn("جابه‌جایی", result["message"])

    def test_out_of_range_is_rejected(self):
        result = self.bridge.save(self.payload(print_shift_x_mm="250"))
        self.assertFalse(result["ok"])

    def test_payload_without_the_key_keeps_saved_value(self):
        """رابطی که کلید را نفرستد نباید مقدار ذخیره‌شده را صفر کند."""
        self.bridge.save(self.payload(print_shift_x_mm="3", print_shift_y_mm="2"))
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.bridge.state()["print_shift"], {"x": 3.0, "y": 2.0})


class TestPositionBridgePrintShift(PositionBase):
    """پیش‌نمایش جایگاه: نمایش جابه‌جایی + پرچم بیرون‌بودن روی مقدار مؤثر."""

    def test_preview_exposes_print_shift(self):
        data = self.bridge.preview("pass")
        self.assertEqual(data["print_shift"], [0.0, 0.0])
        self.history.set_kv("print_shift_x_mm", "2")
        self.history.set_kv("print_shift_y_mm", "-1")
        data = self.bridge.preview("pass")
        self.assertEqual(data["print_shift"], [2.0, -1.0])

    def test_lines_are_drawn_at_effective_position(self):
        """خط‌ها باید جایی را نشان دهند که چاپ واقعاً می‌نشیند (قانون ۱۳)."""
        base = self.bridge.preview("pass", 0, 0)["lines"]
        self.history.set_kv("print_shift_x_mm", "3")
        shifted = self.bridge.preview("pass", 0, 0)["lines"]
        self.assertTrue(base and shifted)
        self.assertAlmostEqual(shifted[0]["x_mm"] - base[0]["x_mm"], 3.0,
                               places=1,
                               msg="جابه‌جایی کلی روی خطوط پیش‌نمایش اعمال نشد")

    def test_off_page_flag_uses_effective_position(self):
        """اگر جابه‌جایی محتوا را بیرون ببرد، هشدار باید بیاید (هشدار، نه برش)."""
        self.history.set_kv("print_shift_x_mm", "60")
        data = self.bridge.preview("pass", 0, 0)
        self.assertTrue(data["off_page"],
                        "بیرون‌زدگیِ ناشی از جابه‌جایی کلی پرچم نخورد")
        self.assertTrue(any(not line["ok"] for line in data["lines"]))

    def test_print_current_passes_shift_to_printer(self):
        self.history.set_kv("print_shift_x_mm", "2.5")
        self.history.set_kv("print_shift_y_mm", "-1")
        fake = FakePrinterModule()
        self.bridge.printer_module = fake
        result = self.bridge.print_current("pass", 1, 0)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(fake.calls[0].get("shift_mm"), (2.5, -1.0))
        # آفست ارسالی همان آفست کاربر است — جابه‌جایی لایهٔ جداگانه می‌ماند
        self.assertEqual(fake.calls[0]["offset_x_mm"], 1)


class TestEveryPrintCallSitePassesShift(unittest.TestCase):
    """قانون ۱۳: هیچ مسیر چاپی نباید جابه‌جایی کلی را جا بیندازد."""

    def _chunks(self, src, keyword):
        idx = 0
        while True:
            i = src.find(keyword, idx)
            if i < 0:
                return
            line_start = src.rfind("\n", 0, i) + 1
            if src[line_start:i].strip().startswith("def "):
                idx = i + len(keyword)
                continue
            depth, j = 0, i + len(keyword) - 1
            while j < len(src):
                if src[j] == "(":
                    depth += 1
                elif src[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            yield src[i:j + 1]
            idx = j + 1

    def test_python_call_sites_pass_shift_mm(self):
        for name in sorted(os.listdir(CODE_DIR)):
            if not name.endswith(".py"):
                continue
            src = open(os.path.join(CODE_DIR, name), encoding="utf-8").read()
            for keyword in ("print_copies(", "print_label("):
                for chunk in self._chunks(src, keyword):
                    if "shift_mm" in chunk:
                        continue
                    if "*args" in chunk:          # عبور از kwargs داخل print_copies
                        continue
                    if "SELF-TEST" in chunk:      # برگهٔ کالیبراسیون پرینتر
                        continue
                    self.fail(f"{name}: فراخوانی چاپ بدون shift_mm:\n{chunk[:200]}")

    def test_witness_module_print_sheet_accepts_shift(self):
        src = open(os.path.join(CODE_DIR, "witness_bridge.py"), encoding="utf-8").read()
        start = src.index("def print_sheet(")
        signature = src[start:src.index("):", start)]
        self.assertIn("shift_mm", signature,
                      "print_sheet سراسری باید shift_mm بگیرد")
        # متد رابط باید مقدار را از تاریخچه بخواند و عبور دهد:
        self.assertIn("shift_mm=printing.print_shift", src,
                      "متد WitnessBridge باید جابه‌جایی را از تاریخچه بخواند")

    def test_app_core_auto_print_passes_shift(self):
        src = open(os.path.join(CODE_DIR, "app_core.py"), encoding="utf-8").read()
        self.assertIn("shift_mm=printing.print_shift", src)


class TestWebViewShift(unittest.TestCase):
    """رابط WebView: فیلد در تنظیمات + اعمال در رندر + ارسال هنگام ذخیره."""

    def _read(self, rel):
        with open(os.path.join(UI_DIR, rel), encoding="utf-8") as fh:
            return fh.read()

    def test_settings_has_shift_fields(self):
        html = self._read("index.html")
        self.assertIn('id="set-shift-x"', html)
        self.assertIn('id="set-shift-y"', html)
        self.assertIn("جابه‌جایی کلی چاپ", html)

    def test_settings_load_and_save_roundtrip_in_js(self):
        js = self._read("app.js")
        self.assertIn("print_shift_x_mm:", js, "saveSettings کلید را نمی‌فرستد")
        self.assertIn("print_shift_y_mm:", js, "saveSettings کلید را نمی‌فرستد")
        self.assertIn("$('set-shift-x').value", js, "applySettings فیلد را پر نمی‌کند")

    def test_render_applies_shift(self):
        js = self._read("app.js")
        # المان‌ها، کد QR/بارکد و readout باید جابه‌جایی کلی را اضافه کنند
        self.assertGreaterEqual(js.count("print_shift"), 4,
                                "جابه‌جایی کلی در رندر WebView اعمال نمی‌شود")

    def test_drag_and_commit_stay_in_pure_space(self):
        """درگ/ثبت با آفست خالص کار می‌کنند — جابه‌جایی جمع ذخیره نمی‌شود."""
        js = self._read("app.js")
        self.assertIn("function commitPosition", js)  # نقطهٔ ثبت موجود است
        # ثبت باید POS.x خالص بفرستد (نه POS.x + shift)
        start = js.index("function commitPosition")
        body = js[start:start + 1200]
        self.assertNotIn("print_shift", body,
                         "ثبت جایگاه نباید جابه‌جایی کلی را جمع بزند")


class TestTkShift(unittest.TestCase):
    """پنجرهٔ Tk: فیلد در همان تنظیمات + اعمال در پیش‌نمایش جایگاه."""

    def _src(self):
        with open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_settings_row_exists(self):
        src = self._src()
        self.assertIn('_dim_row(3, "جابه‌جایی کلی:"', src)
        self.assertIn("print_shift_x_mm", src)

    def test_settings_saves_both_axes(self):
        # ذخیره در handler تو‌در‌توی open_settings است؛ بازه تا تابع بعدیِ سطح‌بالا.
        src = self._src()
        start = src.index("def open_settings")
        body = src[start:src.index("def open_position_preview", start)]
        self.assertIn('set_kv("print_shift_x_mm"', body)
        self.assertIn('set_kv("print_shift_y_mm"', body)

    def test_position_preview_uses_effective_offset(self):
        src = self._src()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertGreaterEqual(body.count("print_shift"), 1,
                                "پیش‌نمایش Tk جابه‌جایی کلی را اعمال نمی‌کند")

    def test_readout_shows_effective_position(self):
        src = self._src()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn("print_shift", body)


class TestGuideMentionsShift(unittest.TestCase):
    """راهنمای درون‌برنامه‌ای باید فیلد جدید را بگوید (راهنما + index جفت‌اند)."""

    def test_guide_content_and_index_mention_it(self):
        guide = open(os.path.join(CODE_DIR, "guide_content.py"), encoding="utf-8").read()
        html = open(os.path.join(UI_DIR, "index.html"), encoding="utf-8").read()
        self.assertIn("جابه‌جایی کلی چاپ", guide)
        self.assertIn("جابه‌جایی کلی چاپ", html)


if __name__ == "__main__":
    unittest.main()
