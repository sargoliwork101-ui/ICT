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
        self.assertIn("username", known)
        self.assertIn("user_code", known)

    def test_user_is_code_username_is_login_name(self):
        out = templates_text.render_template(
            "code={user} user={username} raw={user_code}",
            {"user": "1024", "username": "ali", "user_code": "1024"})
        self.assertEqual(out, "code=1024 user=ali raw=1024")

    def test_uppercase_user_prints_code(self):
        # خواستهٔ صاحب پروژه: {USER} روی لیبل = کد کاربر
        out = templates_text.render_template("{USER}", {"user": "OP-55", "username": "ali"})
        self.assertEqual(out, "OP-55")

    def test_id_and_user_empty_render_empty(self):
        out = templates_text.render_template("[{id}][{user}]", {"id": "", "user": ""})
        self.assertEqual(out, "[][]")

    def test_no_format_injection(self):
        # متن کاربر نباید بتواند چیزی را evaluate کند
        out = templates_text.render_template("{status.__class__}", {"status": "PASS"})
        self.assertEqual(out, "{status.__class__}")


class TestBarcodeSlice(unittest.TestCase):
    """۱.۴۵.۰ — کد دستوری برش بارکد: {barcode,2,10} = کاراکتر ۲ تا ۱۰ (شمارش از ۱)."""

    BARCODE = "L20251210 15:12 67099  0263 H2"

    def render(self, text, barcode=None):
        return templates_text.render_template(
            text, {"barcode": self.BARCODE if barcode is None else barcode,
                   "serial": "S-1"})

    def test_barcode_is_a_known_variable(self):
        self.assertIn("barcode", templates_text.ALLOWED_VARIABLES)
        self.assertIn("barcode", templates_text.known_variables())
        self.assertEqual(self.render("{barcode}"), self.BARCODE)

    def test_start_and_end_are_inclusive_and_one_based(self):
        # کاراکتر ۲ تا ۱۰ = 9 کاراکتر
        self.assertEqual(self.render("{barcode,2,10}"), "20251210 ")

    def test_first_character(self):
        self.assertEqual(self.render("{barcode,1,1}"), "L")

    def test_single_number_means_to_the_end(self):
        self.assertEqual(self.render("{barcode,11,15}"), "15:12")
        self.assertEqual(self.render("{barcode,29}"), "H2")

    def test_three_segments_in_one_text(self):
        out = self.render("{barcode,1,10}|{barcode,11,15}|{barcode,29}")
        self.assertEqual(out, "L20251210 |15:12|H2")

    def test_internal_spaces_are_preserved(self):
        # بارکد نمونه دو فاصلهٔ پشت‌سرهم دارد؛ برش باید روی متنِ واقعی باشد
        self.assertEqual(self.render("{barcode,21,28}"), "9  0263 ")

    def test_persian_digits_are_accepted(self):
        self.assertEqual(self.render("{barcode,۲,۱۰}"), "20251210 ")

    def test_out_of_range_is_clamped(self):
        self.assertEqual(self.render("{barcode,20,999}"), self.BARCODE[19:])
        self.assertTrue(self.render("{barcode,20,999}").startswith("9"))

    def test_reversed_range_renders_empty(self):
        self.assertEqual(self.render("[{barcode,10,2}]"), "[]")

    def test_invalid_number_leaves_the_token(self):
        self.assertEqual(self.render("{barcode,2,x}"), "{barcode,2,x}")

    def test_empty_barcode_renders_empty(self):
        self.assertEqual(self.render("[{barcode,2,10}]", ""), "[]")

    def test_any_known_variable_can_be_sliced(self):
        # برش برای همهٔ متغیرهای مجاز کار می‌کند (کاربرد اصلی: بارکد)
        self.assertEqual(self.render("{serial,1,1}"), "S")
        self.assertEqual(self.render("{serial,1}", "{serial}"), "S-1")

    def test_unknown_name_with_range_stays_literal(self):
        self.assertEqual(self.render("{unknown,1,2}"), "{unknown,1,2}")

    def test_template_without_a_range_is_unchanged(self):
        self.assertEqual(self.render("SN={serial} B={barcode}"), "SN=S-1 B=" + self.BARCODE)


if __name__ == "__main__":
    unittest.main()
