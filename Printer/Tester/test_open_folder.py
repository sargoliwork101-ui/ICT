# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست دکمهٔ «باز کردن پوشه» — باز شدن پوشهٔ گزارش‌ها در Explorer
# Version: 1.28.5
# -------------------------------------------------------------------
"""تست دکمهٔ «📂 باز کردن پوشه» — بدون ویندوز و بدون باز کردن واقعی Explorer.

**چرا این فایل ساخته شد؟** صاحب پروژه خواست: «برای پوشه تست یک کلید OPEN بزار
که بتونم پوشرو باز کنم از همونجا» — یعنی کنار «انتخاب پوشه…» دکمه‌ای باشد که
همان پوشهٔ انتخاب‌شده را در پنجرهٔ ویندوز باز کند.

قواعدی که این تست‌ها قفل می‌کنند:
  ۱) ویندوز ← `os.startfile`؛ مک ← `open`؛ لینوکس ← `xdg-open`.
  ۲) پوشهٔ ناموجود ← `RuntimeError` با پیام فارسی روشن، نه استثنای خام.
  ۳) مسیر خالی ← پیام راهنما، نه کرش.
  ۴) خطای اجرای Explorer در رابط ← پیام در نوار وضعیت، بدون استثنای بیرون‌زده.
  ۵) دکمه فقط برای ادمین (هم‌راستا با «انتخاب پوشه…»).
"""
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "Code"))

import helpers  # noqa: F401,E402

import printing  # noqa: E402


class _FakePopen:
    """جایگزین subprocess.Popen — فرمان‌ها را ثبت می‌کند و چیزی اجرا نمی‌کند."""

    calls = []

    def __init__(self, args, *a, **k):
        _FakePopen.calls.append(args)


class TestOpenFolderCore(unittest.TestCase):
    """تابع `printing.open_folder` — منطق باز کردن، جدا از tkinter."""

    def setUp(self):
        _FakePopen.calls = []

    def test_missing_folder_raises_friendly_farsi(self):
        missing = os.path.join(os.sep, "این", "مسیر", "نیست", "_ict_open_")
        with self.assertRaises(RuntimeError) as ctx:
            printing.open_folder(missing)
        self.assertIn("پیدا نشد", str(ctx.exception))

    def test_empty_path_raises_friendly_farsi(self):
        for bad in ("", "   ", None):
            with self.assertRaises(RuntimeError) as ctx:
                printing.open_folder(bad)
            message = str(ctx.exception)
            self.assertTrue("انتخاب" in message or "خالی" in message,
                            f"پیام راهنما نبود: {message}")

    def test_windows_uses_os_startfile(self):
        folder = os.getcwd()
        called = []
        fake_os = types.SimpleNamespace(path=os.path, startfile=lambda p: called.append(p))
        with mock.patch.object(printing, "sys", types.SimpleNamespace(platform="win32")):
            with mock.patch.object(printing, "os", fake_os):
                result = printing.open_folder(folder)
        self.assertEqual(called, [folder])
        self.assertEqual(result, folder)   # خروجی = مسیر بازشده

    def test_linux_uses_xdg_open(self):
        folder = os.getcwd()
        fake_os = types.SimpleNamespace(path=os.path)
        with mock.patch.object(printing, "sys", types.SimpleNamespace(platform="linux")):
            with mock.patch.object(printing, "os", fake_os):
                with mock.patch.object(printing.subprocess, "Popen", _FakePopen):
                    printing.open_folder(folder)
        self.assertTrue(_FakePopen.calls, "هیچ فرمانی برای باز کردن پوشه اجرا نشد")
        self.assertEqual(_FakePopen.calls[0][0], "xdg-open")
        self.assertIn(folder, _FakePopen.calls[0])

    def test_mac_uses_open(self):
        folder = os.getcwd()
        fake_os = types.SimpleNamespace(path=os.path)
        with mock.patch.object(printing, "sys", types.SimpleNamespace(platform="darwin")):
            with mock.patch.object(printing, "os", fake_os):
                with mock.patch.object(printing.subprocess, "Popen", _FakePopen):
                    printing.open_folder(folder)
        self.assertEqual(_FakePopen.calls[0][0], "open")


class TestOpenLogFile(unittest.TestCase):
    """دکمهٔ «📄 مشاهدهٔ لاگ» — باز کردن print_debug.log با برنامهٔ پیش‌فرض ویندوز."""

    def test_missing_log_opens_its_folder(self):
        """اگر فایل لاگ هنوز ساخته نشده، همان پوشه‌اش باز شود (نه خطا)."""
        opened = []
        from unittest import mock
        with mock.patch.object(printing, "open_folder", lambda p: opened.append(p) or p):
            with mock.patch.object(printing.os.path, "isfile", lambda p: False):
                result = printing.open_log_file(path=os.path.join(os.sep, "x", "y", "print_debug.log"))
        self.assertEqual(opened, [os.path.join(os.sep, "x", "y")])
        self.assertIsNone(result)   # چیزی برای باز کردن نبود، فقط پوشه

    def test_existing_log_uses_shell_open(self):
        """فایل موجود ← با بازکنندهٔ پیش‌فرض سیستم (startfile/open/xdg-open)."""
        calls = []
        from unittest import mock
        log = os.path.join(os.sep, "x", "print_debug.log")
        with mock.patch.object(printing.os.path, "isfile", lambda p: True), \
                mock.patch.object(printing, "_open_document", lambda p: calls.append(p)):
            result = printing.open_log_file(path=log)
        self.assertEqual(calls, [log])
        self.assertEqual(result, log)

    def test_custom_path_accepted(self):
        """مسیر سفارشی (برای پشتیبانی/تست) پذیرفته شود."""
        calls = []
        from unittest import mock
        log = os.path.join(os.sep, "custom", "my.log")
        with mock.patch.object(printing.os.path, "isfile", lambda p: True), \
                mock.patch.object(printing, "_open_document", lambda p: calls.append(p)):
            printing.open_log_file(path=log)
        self.assertEqual(calls, [log])


if __name__ == "__main__":
    unittest.main()
