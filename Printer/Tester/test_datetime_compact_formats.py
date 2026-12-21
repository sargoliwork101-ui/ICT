"""Short date/time formats for human-readable and compact QR payloads."""
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'Code')]
import templates_text
import label_elements
import codes
import app_core
from test_position_bridge import PositionBase
from test_app_core import TestProcessReport


class TestCompactFormats(unittest.TestCase):
    def render(self, template, date='01/05/26', time='07:28:43'):
        return templates_text.render_template(template, {'date': date, 'time': time, 'serial': 'ABCDEFG'})

    def test_format_examples_and_case_insensitivity(self):
        self.assertEqual(self.render('{date,short}|{time,short}|{date,compact}'), '01/05/26|07:28|010526')
        self.assertEqual(self.render('{DATE, COMPACT} {TIME, SHORT}'), '010526 07:28')

    def test_short_date_reduces_four_digit_year_without_reordering(self):
        self.assertEqual(self.render('{date,short}', date='2026-01-05'), '26-01-05')
        self.assertEqual(self.render('{date,short}', date='01/05/2026'), '01/05/26')
        self.assertEqual(self.render('{date,short}', date='۱۴۰۴/۱۰/۱۵'), '۰۴/۱۰/۱۵')

    def test_persian_digits_remain_in_selected_mode(self):
        self.assertEqual(self.render('{date,compact} {time,short}', date='۱۴۰۴/۱۰/۱۵', time='۰۷:۲۸:۴۳'), '۱۴۰۴۱۰۱۵ ۰۷:۲۸')

    def test_unknown_or_malformed_values_are_not_silently_lost(self):
        self.assertEqual(self.render('{date,compact} {time,short}', date='unknown', time='bad time'), 'unknown bad time')
        self.assertEqual(self.render('{serial,compact} {date,nonsense}'), '{serial,compact} {date,nonsense}')

    def test_existing_slices_and_normal_formats_are_unchanged(self):
        self.assertEqual(self.render('{date} {time} {serial,2,4}'), '01/05/26 07:28:43 BCD')

    def test_real_qr_payload_reduces_matrix_in_example(self):
        import importlib.util
        if importlib.util.find_spec('segno') is None:
            self.skipTest('segno نصب نیست')
        original = self.render('{serial} {date} {time}').replace('ABCDEFG', '123456')
        compact = self.render('{serial} {date,compact} {time,short}').replace('ABCDEFG', '123456')
        full_qr, _ = codes.qr_matrix(original)
        short_qr, _ = codes.qr_matrix(compact)
        self.assertLess(len(short_qr), len(full_qr))
        self.assertEqual(compact, '123456 010526 07:28')


class TestPreview(PositionBase):
    def test_qr_preview_expands_new_formats(self):
        data = self.bridge.preview('pass', template='QR{{date,compact} {time,short}}')
        self.assertEqual(len(data['elements']), 1)
        self.assertNotIn('{date', data['elements'][0]['rendered_text'])
        import importlib.util
        if importlib.util.find_spec('segno') is None:
            self.skipTest('segno نصب نیست')
        self.assertTrue(data['elements'][0]['code_svg'].startswith('data:image/svg+xml'))


class TestAutoPrint(TestProcessReport):
    def test_report_print_uses_compact_formats(self):
        fake = mock.Mock()
        result, _ = app_core.process_report(self.pass_file, self.history, 'PRN',
                     'QR{{date,compact} {time,short}}', 'FAIL', printer_module=fake)
        self.assertEqual(result, 'printed')
        self.assertEqual(fake.print_label.call_args.args[1], 'QR{010526 07:28}')


if __name__ == '__main__':
    unittest.main()
