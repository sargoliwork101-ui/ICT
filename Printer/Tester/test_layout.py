# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

from printing import layout_lines


class TestLayout(unittest.TestCase):
    def test_box_created_for_pass(self):
        lay = layout_lines("QC PASSED\nDate: x", True, 800, 600)
        self.assertIsNotNone(lay["box"])
        self.assertEqual(len(lay["lines"]), 2)
        self.assertLess(lay["box"][1], lay["lines"][0][1], "کادر باید بالای متن شروع شود")

    def test_no_box_for_fail(self):
        lay = layout_lines("QC FAILED", False, 800, 600)
        self.assertIsNone(lay["box"])
        self.assertEqual(len(lay["lines"]), 1)

    def test_margins_respected(self):
        lay = layout_lines("a\nb\nc", True, 800, 600, margin=40)
        self.assertTrue(all(x >= 40 for x, _, _ in lay["lines"]))


if __name__ == "__main__":
    unittest.main()
