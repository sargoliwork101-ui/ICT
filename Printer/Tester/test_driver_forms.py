# -*- coding: utf-8 -*-
"""فرم‌های درایور پرینتر — رفع خطای EnumForms — نسخهٔ ۱.۶۶.۹۲.

صحنهٔ واقعی (اسکرین‌شات صاحب پروژه): در صفحهٔ «تنظیمات ← درایور پرینتر»، کادر
«اندازه‌ها/فرم‌های موجود در درایور» قرمز می‌شد با پیام:

    EnumForms() takes exactly 1 argument (2 given)

علت: در ``printing.list_forms`` تابع با دو آرگومان صدا زده می‌شد، در حالی که
``pywin32`` فقط هندل پرینتر را می‌گیرد. این تست‌ها با یک ``win32print`` تقلبی
همان مسیر واقعی کد را اجرا می‌کنند (بدون نیاز به ویندوز).
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import printing  # noqa: E402


class FakePrinter(object):
    """win32print تقلبی با همان قرارداد واقعی: EnumForms(hPrinter)"""

    def __init__(self, forms=None, error=None):
        self.forms = forms if forms is not None else []
        self.error = error
        self.enum_calls = []
        self.closed = []

    def OpenPrinter(self, name):
        return ("HANDLE", name)

    def EnumForms(self, *args, **kwargs):
        self.enum_calls.append((args, kwargs))
        if self.error:
            raise self.error
        return self.forms

    def ClosePrinter(self, handle):
        self.closed.append(handle)


def run_list_forms(fake, name="HP Test"):
    with mock.patch.object(printing, "_load_win32", return_value=(fake, None, None)):
        return printing.list_forms(name)


class TestEnumFormsCall(unittest.TestCase):
    def test_called_with_only_the_printer_handle(self):
        fake = FakePrinter()
        run_list_forms(fake)
        self.assertEqual(len(fake.enum_calls), 1, "EnumForms باید یک بار صدا زده شود")
        args, kwargs = fake.enum_calls[0]
        self.assertEqual(len(args), 1,
                         "EnumForms فقط هندل پرینتر را می‌گیرد؛ آرگومان دوم خطای "
                         "«takes exactly 1 argument (2 given)» می‌دهد")
        self.assertEqual(args[0], ("HANDLE", "HP Test"))
        self.assertEqual(kwargs, {})

    def test_rows_are_formatted(self):
        fake = FakePrinter([{"pName": "A4", "Size": (210000, 297000)},
                            {"pName": "Label 60×40", "Size": (60000, 40000)}])
        rows = run_list_forms(fake)
        self.assertEqual(len(rows), 2)
        self.assertIn("A4", rows[0])
        self.assertIn("210×297", rows[0])
        self.assertIn("Label 60×40", rows[1])

    def test_empty_list_is_not_an_error(self):
        self.assertEqual(run_list_forms(FakePrinter([])), [])

    def test_driver_error_is_reported_in_persian(self):
        fake = FakePrinter(error=RuntimeError("EnumForms() takes exactly 1 argument (2 given)"))
        with self.assertRaises(RuntimeError) as ctx:
            run_list_forms(fake)
        self.assertIn("خواندن فرم‌ها/اندازه‌ها ناموفق بود", str(ctx.exception))

    def test_printer_handle_is_always_closed(self):
        fake = FakePrinter()
        run_list_forms(fake)
        self.assertEqual(fake.closed, [("HANDLE", "HP Test")])
        broken = FakePrinter(error=RuntimeError("boom"))
        with self.assertRaises(RuntimeError):
            run_list_forms(broken)
        self.assertEqual(broken.closed, [("HANDLE", "HP Test")],
                         "حتی با خطا هم هندل باید بسته شود")

    def test_open_failure_is_reported(self):
        fake = FakePrinter()
        fake.OpenPrinter = mock.Mock(side_effect=RuntimeError("access denied"))
        with self.assertRaises(RuntimeError) as ctx:
            run_list_forms(fake)
        self.assertIn("باز کردن پرینتر ناموفق بود", str(ctx.exception))
        self.assertEqual(fake.closed, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
