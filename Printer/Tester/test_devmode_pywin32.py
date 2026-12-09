# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست ساخت DEVMODE با pywin32 + تشخیص ناهم‌خوانی اندازهٔ لیبل
# Version: 1.28.5
# -------------------------------------------------------------------
"""تست‌های v1.28.5 — ریشهٔ واقعی «کاغذ جا می‌ماند» از لاگ واقعی مشتری.

**چرا این فایل ساخته شد؟** لاگ ۵۹۳۶ خطی روی ویندوز نشان داد:
    FileNotFoundError: Could not find module 'winspool'
    AttributeError: winspool
در `ctypes.windll.winspool.drv` — یعنی **۱۵۷ بار از ۱۵۷ بار** ساخت DEVMODE با
`ctypes` شکست خورد و برنامه بی‌صدا به `CreatePrinterDC` (اندازهٔ خود درایور) برگشت.
در نتیجه «ابعاد لیبل» ذخیره‌شده در تنظیمات **هیچ اثری روی چاپ نداشت**: درایور
همیشه فرم ۲۰٫۱۵×۱۰٫۰۸mm می‌داد، در حالی که لیبل مشتری ۱۶×۱۰mm بود.

این تست‌ها قفل می‌کنند:
  ۱) `build_custom_devmode` (منطق خالص) فقط ابعاد را عوض می‌کند، بقیهٔ فیلدها را نه.
  ۲) مسیر pywin32 باید **اول** امتحان شود، نه ctypes (چون pywin32 روی همان سیستم
     جواب می‌داد — پنل تنظیمات درایور را پر می‌کرد).
  ۳) تشخیص ناهم‌خوانی: اگر اندازهٔ درایور با تنظیمات اختلاف > ۱mm داشت،
     هشدار **صریح** با هر دو عدد تولید شود (نه پیام مبهم «صفحهٔ درایور کوچک است»).
  ۴) آستانهٔ قدیمی `page_w < 400` حذف شده باشد (برای ۱۶×۱۰ مثبت کاذب بود).
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "Code"))

import helpers  # noqa: F401,E402

import printing  # noqa: E402


class TestBuildCustomDevmodePure(unittest.TestCase):
    """منطق خالص: دیکشنری DEVMODE + ابعاد ← دیکشنری جدید (بدون ویندوز)."""

    def test_sets_user_paper_and_size(self):
        dm = {"FormName": "Form 1", "PrintQuality": 600, "Orientation": 1}
        out = printing.build_custom_devmode(dm, 16, 10)
        self.assertEqual(out["PaperSize"], printing.DMPAPER_USER)
        self.assertEqual(out["PaperWidth"], 160)     # دهم میلی‌متر
        self.assertEqual(out["PaperHeight"], 100)
        for bit in (printing.DM_PAPERSIZE, printing.DM_PAPERLENGTH, printing.DM_PAPERWIDTH):
            self.assertTrue(out["Fields"] & bit, f"بیت {bit} ست نشد")

    def test_other_fields_untouched(self):
        dm = {"FormName": "Form 1", "PrintQuality": 600, "Orientation": 1, "Fields": 0}
        out = printing.build_custom_devmode(dm, 16, 10)
        self.assertEqual(out["FormName"], "Form 1")
        self.assertEqual(out["PrintQuality"], 600)
        self.assertEqual(out["Orientation"], 1)

    def test_input_not_mutated(self):
        dm = {"PaperWidth": 999, "Fields": 0}
        printing.build_custom_devmode(dm, 16, 10)
        self.assertEqual(dm["PaperWidth"], 999)

    def test_out_of_range_rejected(self):
        for bad in (0, 4.9, 300.1, "abc", None):
            with self.assertRaises((ValueError, TypeError)):
                printing.build_custom_devmode({}, bad, 10)
            with self.assertRaises((ValueError, TypeError)):
                printing.build_custom_devmode({}, 16, bad)

    def test_existing_field_bits_preserved(self):
        out = printing.build_custom_devmode({"Fields": 0x400}, 16, 10)
        self.assertTrue(out["Fields"] & 0x400)


class TestDevmodeUsesPywin32First(unittest.TestCase):
    """مسیر pywin32 باید قبل از ctypes امتحان شود (ریشهٔ خطای winspool)."""

    def test_order_pywin32_before_ctypes(self):
        """کد منبع باید win32print پیش از ctypes.windll فراخوانی کند."""
        import inspect
        src = inspect.getsource(printing._build_custom_devmode_buffer)
        i_pywin32 = src.find("win32print")
        i_ctypes = src.find("_ctypes")
        self.assertGreaterEqual(i_pywin32, 0, "pywin32 اصلاً استفاده نشده")
        self.assertTrue(i_ctypes < 0 or i_pywin32 < i_ctypes,
                        "ctypes باید بعد از pywin32 باشد (اول pywin32)")

    def test_no_bare_ctypes_windll_winspool(self):
        """الگوی شکستهٔ `ctypes.windll.winspool.drv` نباید در **کد اجرایی** باشد.

        توضیح در docstring (شرح درس گرفته‌شده) مجاز است؛ فقط فراخوانی واقعی ممنوع.
        """
        import inspect
        src = inspect.getsource(printing._build_custom_devmode_buffer)
        code_lines = [ln for ln in src.splitlines()
                      if "winspool" in ln and not ln.strip().startswith("#")]
        offending = [ln.strip() for ln in code_lines if "windll.winspool.drv" in ln]
        self.assertEqual(offending, [],
                         f"مسیر شکستهٔ ctypes.windll.winspool.drv باید حذف شده باشد: {offending}")


class TestPaperMismatchDetection(unittest.TestCase):
    """تشخیص ناهم‌خوانی ابعاد — پیام باید هر دو عدد را نشان دهد."""

    def test_mismatch_height(self):
        msg = printing.describe_paper_mismatch(
            saved_mm=(16, 10), driver_mm=(20.15, 10.08), dpi=300)
        self.assertIn("16", msg)
        self.assertIn("20.15", msg)
        self.assertIn("هشدار", msg)

    def test_mismatch_width_reported(self):
        msg = printing.describe_paper_mismatch(
            saved_mm=(16, 10), driver_mm=(20.15, 10.08), dpi=300)
        self.assertIn("عرض", msg)

    def test_match_returns_empty(self):
        """اختلاف کمتر از نیم میلی‌متر ← هشدار نده (نویز)."""
        self.assertEqual(printing.describe_paper_mismatch((16, 10), (16.1, 10.05), 300), "")

    def test_missing_data_is_silent(self):
        for args in ((None, (16, 10), 300), ((16, 10), None, 300), ((16, 10), (16, 10), 0)):
            self.assertEqual(printing.describe_paper_mismatch(*args), "")


class TestSmallPageWarningRemoved(unittest.TestCase):
    """آستانهٔ ۴۰۰×۲۰۰ برای ۱۶×۱۰ مثبت کاذب بود و باید حذف شده باشد."""

    def test_no_hardcoded_400_threshold(self):
        import inspect
        src = inspect.getsource(printing._print_label_impl)
        self.assertNotIn("page_w < 400", src)
        self.assertNotIn("page_h < 200", src)


class TestDetectPaperFromDriver(unittest.TestCase):
    """پیش‌فرض ابعاد لیبل باید از **خود درایور** خوانده شود، نه عدد ثابت ۴۰×۳۰.

    درخواست صاحب پروژه: «هر چی مربوط به پرینتر هست رو باید از خودش بخونی».

    ترتیب خواندن:
      ۱) DEVMODE (PaperWidth/PaperHeight به دهم میلی‌متر) — دقیق‌ترین منبع
      ۲) GetDeviceCaps (HORZSIZE/VERTSIZE) — ناحیهٔ چاپی
      ۳) هیچ‌کدام ← None (فراخواننده تصمیم می‌گیرد)
    """

    def test_from_devmode_returns_mm(self):
        dm = {"PaperWidth": 189, "PaperHeight": 100}   # 18.9 × 10.0 mm
        self.assertEqual(printing.paper_mm_from_devmode(dm), (18.9, 10.0))

    def test_devmode_missing_returns_none(self):
        for dm in ({}, None, {"PaperWidth": 0, "PaperHeight": 0}, {"PaperWidth": "x"}):
            self.assertIsNone(printing.paper_mm_from_devmode(dm))

    def test_caps_fallback(self):
        caps = {"printable_mm": (20.15, 10.08), "dpi": (300, 300)}
        w, h = printing.paper_mm_from_caps(caps)
        self.assertAlmostEqual(w, 20.15, places=2)
        self.assertAlmostEqual(h, 10.08, places=2)

    def test_caps_none_returns_none(self):
        for caps in (None, {}, {"printable_mm": (0, 0)}):
            self.assertIsNone(printing.paper_mm_from_caps(caps))

    def test_detect_prefers_devmode_over_caps(self):
        """اگر DEVMODE موجود بود، بر GetDeviceCaps اولویت دارد."""
        dm = {"PaperWidth": 160, "PaperHeight": 100}
        caps = {"printable_mm": (20.15, 10.08), "dpi": (300, 300)}
        self.assertEqual(printing.choose_paper_mm(dm, caps), (16.0, 10.0))

    def test_detect_falls_back_to_caps(self):
        caps = {"printable_mm": (20.15, 10.08), "dpi": (300, 300)}
        self.assertEqual(printing.choose_paper_mm(None, caps), (20.15, 10.08))

    def test_detect_none_when_both_missing(self):
        self.assertIsNone(printing.choose_paper_mm(None, None))


if __name__ == "__main__":
    unittest.main()
