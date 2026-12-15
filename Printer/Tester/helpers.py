# -*- coding: utf-8 -*-
"""ابزار مشترک تست‌های پرینتر — بدون اینترنت، بدون پرینتر واقعی."""
import os
import sys
import tempfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CODE_DIR = os.path.join(REPO_ROOT, "Code")
sys.path.insert(0, CODE_DIR)

import theme  # noqa: E402  (بعد از sys.path — منبع واحد رنگ/RTL)

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")


def sample_path(name):
    return os.path.join(SAMPLES, name)


def temp_db_path():
    fd, path = tempfile.mkstemp(prefix="ict_printer_test_", suffix=".db")
    os.close(fd)
    os.unlink(path)  # sqlite خودش ایجاد می‌کند
    return path


class FakePrinter:
    """جایگزین چاپگر واقعی: ثبت چیزهایی که قرار بود چاپ شوند."""

    def __init__(self, fail_with=None):
        self.calls = []          # [(printer, text, box)]
        self.fail_with = fail_with  # خطا برای شبیه‌سازی خرابی پرینتر

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer", **kwargs):
        if self.fail_with is not None:
            raise RuntimeError(str(self.fail_with))
        self.calls.append((printer_name, text, bool(box)))
        return None


# -------------------------------------------------------------------
# ابزار RTL برای تست‌ها — از ماژول theme استفاده می‌کند (منبع واحد)
# -------------------------------------------------------------------
BIDI_CONTROL_CODEPOINTS = {
    0x200E, 0x200F, 0x061C, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
    0x2066, 0x2067, 0x2068, 0x2069,
}


def has_bidi_controls(text):
    """آیا متن علامت کنترلی جهت دارد؟"""
    return any(ord(ch) in BIDI_CONTROL_CODEPOINTS for ch in str(text or ""))


def visible_text(text):
    """متن بدون علامت‌های کنترلی جهت — برای مقایسهٔ محتوای نمایشی."""
    return "".join(ch for ch in str(text or "")
                   if ord(ch) not in BIDI_CONTROL_CODEPOINTS)


def first_strong_direction(text):
    """جهت اولین کاراکتر «قوی» متن: 'rtl' | 'ltr' | None (مثل الگوریتم Unicode P2/P3)."""
    for ch in str(text or ""):
        if ord(ch) in (0x200E, 0x200F, 0x061C, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
                       0x2066, 0x2067, 0x2068, 0x2069):
            if ord(ch) in (0x200F, 0x061C, 0x202B, 0x202E, 0x2067):
                return "rtl"
            return "ltr"
        if ch.isspace():
            continue
        if "\u0600" <= ch <= "\u06FF":
            return "rtl"
        if ch.isalpha():
            return "ltr"
    return None


def assert_rtl_first(testcase, text, label=""):
    """قاعدهٔ نمایش را بررسی می‌کند: متن فارسی باید با RLM شروع شود تا راست‌چین دیده شود."""
    testcase.assertEqual(first_strong_direction(theme.rtl(text)), "rtl",
                         f"{label}: متن فارسی RTL آغاز نمی‌شود — {text!r}")


# -------------------------------------------------------------------
# tkinter جعلی برای تست — روی لینوکس (بدون tkinter) هم کار می‌کند
# -------------------------------------------------------------------
def fake_tkinter():
    """یک ماژول tkinter جعلی با رفتار واقعی Tk (گزینه‌های معتبر، بافر متن).

    این تابع از test_gui_smoke استفاده می‌کند تا منطق mock یک‌جا بماند (قانون ۴).
    """
    import importlib.util
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_gui_smoke.py")
    spec = importlib.util.spec_from_file_location("_gui_module", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._build_fake_tkinter()


def install_fake_tkinter():
    """tkinter جعلی را در sys.modules نصب و ماژول tkinter را برمی‌گرداند."""
    modules = fake_tkinter()
    sys.modules.update(modules)
    return modules["tkinter"]
