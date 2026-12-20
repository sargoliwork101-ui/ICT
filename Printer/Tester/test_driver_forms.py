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
    """win32print تقلبی با همان قرارداد واقعی ویندوز."""

    def __init__(self, forms=None, error=None, printer_info=None, paper_names=None,
                 paper_sizes=None, devmode=None, devmode_error=None, info_error=None,
                 capabilities_error=None):
        self.forms = forms if forms is not None else []
        self.error = error
        self.printer_info = printer_info if printer_info is not None else {}
        self.paper_names = paper_names
        self.paper_sizes = paper_sizes
        self.devmode = devmode
        self.devmode_error = devmode_error
        self.info_error = info_error
        self.capabilities_error = capabilities_error
        self.enum_calls = []
        self.capability_calls = []
        self.devmode_calls = []
        self.closed = []

    def GetPrinter(self, handle, level):
        if self.info_error:
            raise self.info_error
        return dict(self.printer_info)

    def DeviceCapabilities(self, device, port, capability, profile=None):
        self.capability_calls.append((device, port, capability))
        if self.capabilities_error:
            raise self.capabilities_error
        if capability == 16:
            return tuple(self.paper_names or ())
        if capability == 3:
            return tuple(self.paper_sizes or ())
        return ()

    def DocumentProperties(self, hwnd, handle, device, devmode, mode):
        self.devmode_calls.append((hwnd, handle, device, devmode, mode))
        if self.devmode_error:
            raise self.devmode_error
        return self.devmode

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


def run_summary(fake, name="HP Test"):
    with mock.patch.object(printing, "_load_win32", return_value=(fake, None, None)):
        return printing.get_devmode_summary(name)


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

    def test_driver_error_falls_back_without_a_scary_message(self):
        """۱.۶۶.۹۵: خطای EnumForms دیگر پیام قرمز نمی‌سازد؛ سراغ مسیر دوم می‌رود."""
        fake = FakePrinter(error=RuntimeError("EnumForms() takes exactly 1 argument (2 given)"))
        self.assertEqual(run_list_forms(fake), [])

    def test_printer_handle_is_always_closed(self):
        fake = FakePrinter()
        run_list_forms(fake)
        self.assertEqual(fake.closed, [("HANDLE", "HP Test")])
        broken = FakePrinter(error=RuntimeError("boom"))
        self.assertEqual(run_list_forms(broken), [])
        self.assertEqual(broken.closed, [("HANDLE", "HP Test")],
                         "حتی با خطا هم هندل باید بسته شود")

    def test_open_failure_is_reported(self):
        fake = FakePrinter()
        fake.OpenPrinter = mock.Mock(side_effect=RuntimeError("access denied"))
        with self.assertRaises(RuntimeError) as ctx:
            run_list_forms(fake)
        self.assertIn("باز کردن پرینتر ناموفق بود", str(ctx.exception))
        self.assertEqual(fake.closed, [])


class TestDeviceCapabilitiesFallback(unittest.TestCase):
    """درایورهایی مثل POSTEK EnumForms را نمی‌دهند؛ لیست از DeviceCapabilities می‌آید."""

    NAMES = ("POSTEK 60×40", "A4", "Label 4×6")
    SIZES = ((600, 400), (2100, 2970), (1016, 1524))

    def test_used_when_enum_forms_raises(self):
        fake = FakePrinter(error=RuntimeError("EnumForms: (0, 'موفق')"),
                           paper_names=self.NAMES, paper_sizes=self.SIZES,
                           printer_info={"pPortName": "USB001"})
        rows = run_list_forms(fake)
        self.assertEqual(len(rows), 3)
        self.assertIn("POSTEK 60×40", rows[0])
        self.assertIn("60×40", rows[0])
        self.assertIn("A4", rows[1])
        self.assertEqual(fake.capability_calls[0], ("HP Test", "USB001", 16))

    def test_used_when_enum_forms_is_empty(self):
        fake = FakePrinter(forms=[], paper_names=self.NAMES, paper_sizes=self.SIZES)
        self.assertEqual(len(run_list_forms(fake)), 3)

    def test_names_without_sizes_still_listed(self):
        fake = FakePrinter(paper_names=("POSTEK 60×40", "A4"), paper_sizes=None)
        self.assertEqual(run_list_forms(fake), ["POSTEK 60×40", "A4"])

    def test_short_size_list_is_safe(self):
        fake = FakePrinter(paper_names=("A4", "A5"), paper_sizes=((2100, 2970),))
        rows = run_list_forms(fake)
        self.assertEqual(len(rows), 2)
        self.assertIn("210×297", rows[0])
        self.assertEqual(rows[1], "A5")

    def test_no_red_error_when_nothing_works(self):
        fake = FakePrinter(error=RuntimeError("EnumForms failed"),
                           capabilities_error=RuntimeError("DeviceCapabilities failed"))
        self.assertEqual(run_list_forms(fake), [],
                         "وقتی هیچ مسیری جواب نمی‌دهد، فهرست خالی (بدون پیام قرمز)")

    def test_printer_handle_closed_after_fallbacks(self):
        fake = FakePrinter(error=RuntimeError("x"), paper_names=self.NAMES)
        run_list_forms(fake)
        self.assertEqual(fake.closed, [("HANDLE", "HP Test")])


class FakeDevmode(object):
    """PyDEVMODE تقلبی (فقط ویژگی‌ها، مثل خود pywin32)."""

    FormName = "POSTEK 60×40"
    PaperSize = 256
    PaperWidth = 600
    PaperHeight = 400
    Orientation = 1
    PrintQuality = 300
    YResolution = 300
    Copies = 1


class TestDevmodeFallback(unittest.TestCase):
    """GetPrinter مقدار pDevMode نمی‌دهد (درایور POSTEK) → DocumentProperties."""

    def test_summary_comes_from_document_properties(self):
        fake = FakePrinter(devmode=FakeDevmode())
        rows = run_summary(fake)
        labels = " ".join(label for label, _ in rows)
        values = " ".join(value for _, value in rows)
        self.assertIn("فرم پیش‌فرض", labels)
        self.assertIn("POSTEK 60×40", values)
        self.assertIn("60.0 میلی‌متر", values)
        self.assertIn("40.0 میلی‌متر", values)
        self.assertEqual(len(fake.devmode_calls), 1)

    def test_out_buffer_mode_is_requested(self):
        fake = FakePrinter(devmode=FakeDevmode())
        run_summary(fake)
        hwnd, handle, device, devmode, mode = fake.devmode_calls[0]
        self.assertEqual(mode, printing.DM_OUT_BUFFER)
        self.assertIsNone(devmode)
        self.assertEqual(device, "HP Test")

    def test_getprinter_devmode_still_wins_when_present(self):
        fake = FakePrinter(printer_info={"pDevMode": {"FormName": "A4", "PaperWidth": 2100,
                                                      "PaperHeight": 2970}},
                           devmode=FakeDevmode())
        rows = run_summary(fake)
        values = " ".join(value for _, value in rows)
        self.assertIn("A4", values)
        self.assertEqual(fake.devmode_calls, [], "وقتی مسیر اول جواب داد، لازم نیست")

    def test_no_crash_and_empty_when_everything_fails(self):
        fake = FakePrinter(info_error=RuntimeError("no info"),
                           devmode_error=RuntimeError("no devmode"))
        self.assertEqual(run_summary(fake), [])

    def test_empty_devmode_object_is_safe(self):
        self.assertEqual(run_summary(FakePrinter(devmode=None)), [])

    def test_devmode_to_dict_accepts_plain_dict(self):
        self.assertEqual(printing.devmode_to_dict({"FormName": "A4"}), {"FormName": "A4"})
        self.assertEqual(printing.devmode_to_dict(None), {})


class TestCapabilityHelpers(unittest.TestCase):
    def test_forms_from_capabilities_builds_rows(self):
        """۰٫۱ میلی‌متر (DeviceCapabilities) → هزارم میلی‌متر (قالب Size)"""
        rows = printing.forms_from_capabilities(["A4"], [(2100, 2970)])
        self.assertEqual(rows, [{"pName": "A4", "Size": (210000, 297000)}])

    def test_forms_from_capabilities_handles_empty(self):
        self.assertEqual(printing.forms_from_capabilities(None, None), [])
        self.assertEqual(printing.forms_from_capabilities([], []), [])

    def test_formatted_units_are_millimetres(self):
        rows = printing.format_forms(printing.forms_from_capabilities(["L"], [(600, 400)]))
        self.assertEqual(rows, ["L — 60×40 میلی‌متر"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
