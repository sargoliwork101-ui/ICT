# -*- coding: utf-8 -*-
"""تست منطق خواندن/تنظیم Location پرینتر با win32print جعلی — بدون نیاز به ویندوز."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

import printing


class FakeWin32Print:
    """شبیه‌ساز win32print: پرینتر "FAKE-PRT" با location اولیهٔ "Old Loc"."""

    def __init__(self):
        self.printers = {"FAKE-PRT": {
            "pPrinterName": "FAKE-PRT", "pShareName": "FAKESHARE", "pPortName": "USB001",
            "pDriverName": "POSTEK C168 Series", "pLocation": "Old Loc",
            "pComment": "test comment", "pServerName": "",
            "pPrintProcessor": "WinPrint", "pDatatype": "RAW",
            "Status": 0, "Attributes": 8, "DefaultPriority": 1}}
        self.calls = []

    def OpenPrinter(self, name):
        if name not in self.printers:
            raise RuntimeError(f"printer not found: {name}")
        self.calls.append(("OpenPrinter", name))
        return name  # handle = نام

    def GetPrinter(self, handle, level):
        self.assert_level2(level)
        return dict(self.printers[handle])

    def SetPrinter(self, handle, level, info, command):
        self.assert_level2(level)
        self.calls.append(("SetPrinter", handle, dict(info), command))
        self.printers[handle].update(info)

    def ClosePrinter(self, handle):
        self.calls.append(("ClosePrinter", handle))

    def assert_level2(self, level):
        assert level == 2, f"expected level 2, got {level}"


def install_fake(monkey_target=printing):
    fake = FakeWin32Print()
    orig = printing._load_win32
    printing._load_win32 = lambda: (fake, None, None)
    return fake, orig


def restore(orig):
    printing._load_win32 = orig


class TestPrinterLocation(unittest.TestCase):
    def setUp(self):
        self.fake, self.orig = install_fake()

    def tearDown(self):
        restore(self.orig)

    def test_get_printer_info_reads_location(self):
        info = printing.get_printer_info("FAKE-PRT")
        self.assertEqual(info["pLocation"], "Old Loc")
        self.assertEqual(info["pDriverName"], "POSTEK C168 Series")
        self.assertEqual(info["pShareName"], "FAKESHARE")
        self.assertEqual(info["pPrintProcessor"], "WinPrint")
        self.assertEqual(info["pDatatype"], "RAW")
        self.assertEqual(info["Status"], "0")     # مقدار عددی به رشته تبدیل شد
        self.assertEqual(info["Attributes"], "8")
        self.assertIn(("ClosePrinter", "FAKE-PRT"), self.fake.calls)

    def test_get_printer_info_unknown_printer_raises(self):
        with self.assertRaises(RuntimeError):
            printing.get_printer_info("NO-SUCH-PRT")

    def test_set_printer_location_updates_and_roundtrips(self):
        printing.set_printer_location("FAKE-PRT", "خط تولید — ایستگاه ICT")
        info = printing.get_printer_info("FAKE-PRT")
        self.assertEqual(info["pLocation"], "خط تولید — ایستگاه ICT")
        # سطح دسترسی و ساختار پایدار ماند (SetPrinter با level 2 و همان dict کامل)
        set_calls = [c for c in self.fake.calls if c[0] == "SetPrinter"]
        self.assertEqual(len(set_calls), 1)
        _, handle, info_sent, command = set_calls[0]
        self.assertEqual(handle, "FAKE-PRT")
        self.assertEqual(info_sent["pLocation"], "خط تولید — ایستگاه ICT")
        self.assertEqual(info_sent["pPortName"], "USB001")  # سایر فیلدها دست‌نخورده ماندند
        self.assertEqual(command, 0)

    def test_set_printer_location_trims_whitespace(self):
        printing.set_printer_location("FAKE-PRT", "   اینجا   ")
        self.assertEqual(self.fake.printers["FAKE-PRT"]["pLocation"], "اینجا")

    def test_set_printer_location_unknown_printer_raises(self):
        with self.assertRaises(RuntimeError):
            printing.set_printer_location("NO-SUCH-PRT", "X")


if __name__ == "__main__":
    unittest.main()
