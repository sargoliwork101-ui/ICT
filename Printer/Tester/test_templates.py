# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import helpers  # noqa: F401

import templates_text


class TestRenderTemplate(unittest.TestCase):
    def test_known_variables_replaced(self):
        out = templates_text.render_template(
            "SN={serial} D={date} T={time} S={status} F={filename}",
            {"serial": "X1", "date": "01/05/26", "time": "07:00", "status": "PASS", "filename": "f.txt"})
        self.assertEqual(out, "SN=X1 D=01/05/26 T=07:00 S=PASS F=f.txt")

    def test_unknown_variables_left_untouched(self):
        out = templates_text.render_template("{unknown} {status}", {"status": "FAIL"})
        self.assertEqual(out, "{unknown} FAIL")

    def test_empty_template(self):
        self.assertEqual(templates_text.render_template("", {"status": "PASS"}), "")

    def test_empty_serial_renders_empty(self):
        out = templates_text.render_template("[{serial}]", {"serial": ""})
        self.assertEqual(out, "[]")

    def test_id_and_user_replaced_case_insensitive(self):
        out = templates_text.render_template(
            "{ID}/{user}/{Id}/{USER}", {"id": "UID-7", "user": "admin"})
        self.assertEqual(out, "UID-7/admin/UID-7/admin")

    def test_id_and_user_known(self):
        known = templates_text.known_variables()
        self.assertIn("id", known)
        self.assertIn("user", known)

    def test_id_and_user_empty_render_empty(self):
        out = templates_text.render_template("[{id}][{user}]", {"id": "", "user": ""})
        self.assertEqual(out, "[][]")

    def test_no_format_injection(self):
        # متن کاربر نباید بتواند چیزی را evaluate کند
        out = templates_text.render_template("{status.__class__}", {"status": "PASS"})
        self.assertEqual(out, "{status.__class__}")


if __name__ == "__main__":
    unittest.main()
