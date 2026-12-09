# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های لاگ دیباگ چاپ
# Version: 1.28.5
# -------------------------------------------------------------------
import os
import sys
import unittest
import inspect

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

import printing  # noqa: E402


class TestDebugLog(unittest.TestCase):
    def test_log_path_absolute_and_named(self):
        p = printing.debug_log_path()
        self.assertTrue(os.path.isabs(p))
        self.assertTrue(p.endswith("print_debug.log"))

    def test_debug_log_never_raises(self):
        printing.debug_log("تست از یونیت‌تست — نباید استثنا دهد")

    def test_print_label_and_impl_signatures(self):
        outer = inspect.signature(printing.print_label).parameters
        inner = inspect.signature(printing._print_label_impl).parameters
        for params in (outer, inner):
            self.assertIn("offset_x_mm", params)
            self.assertIn("offset_y_mm", params)

    def test_print_label_raises_without_name(self):
        with self.assertRaises(RuntimeError):
            printing.print_label("", "متن")


if __name__ == "__main__":
    unittest.main()
