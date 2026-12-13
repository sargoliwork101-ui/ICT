"""Regression: label style controls apply to all text elements in every print path."""
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'Code')]
import app_core
from test_position_bridge import PositionBase
from test_main_bridge import MainBridgeBase
from test_app_core import TestProcessReport

ELEMENTS = '[{"id":"line_1","type":"text","text":"old","style":"italic","x_mm":3},{"id":"manual","type":"qr","text":"123","style":""}]'


class TestPreviewStyle(PositionBase):
    def test_saved_elements_use_current_style_even_when_plain(self):
        self.history.set_kv('pass_elements', ELEMENTS)
        for style in ('bold', 'italic', 'underline', 'strike', ''):
            with self.subTest(style=style):
                data = self.bridge.preview('pass', template='PASS', style=style)
                self.assertEqual(data['elements'][0]['style'], style)
                self.assertEqual(data['elements'][0]['x_mm'], 3)

    def test_live_edited_elements_print_current_style(self):
        fake = mock.Mock()
        self.bridge.printer_module = fake
        elements = [{'id':'line_1','type':'text','text':'PASS','style':'','x_mm':4}]
        result = self.bridge.print_current('pass', 0, 0, template='PASS', style='bold,underline', elements=elements)
        self.assertTrue(result['ok'], result.get('message'))
        self.assertEqual(fake.print_label.call_args.kwargs['elements'][0]['style'], 'bold,underline')
        self.assertEqual(elements[0]['style'], '')


class TestPanelPrintStyle(MainBridgeBase):
    def test_test_print_uses_current_panel_style(self):
        self.history.set_kv('pass_elements', ELEMENTS)
        for style in ('bold', 'italic', 'underline', 'strike', ''):
            with self.subTest(style=style):
                result = self.bridge.print_test('pass', template='PASS', style=style)
                self.assertTrue(result['ok'], result.get('message'))
                self.assertEqual(self.printed[-1][1]['elements'][0]['style'], style)
                self.assertEqual(self.printed[-1][1]['elements'][1]['type'], 'qr')


class TestAutomaticStyle(TestProcessReport):
    def test_report_uses_saved_style_not_old_element_style(self):
        fake = mock.Mock()
        result, _ = app_core.process_report(self.pass_file, self.history, 'PRN', 'PASS', 'FAIL',
                    pass_elements=ELEMENTS, pass_style='underline,strike', printer_module=fake)
        self.assertEqual(result, 'printed')
        self.assertEqual(fake.print_label.call_args.kwargs['elements'][0]['style'], 'underline,strike')


class TestPreviewUi(unittest.TestCase):
    def test_live_element_preview_uses_modal_style_not_stale_element_css(self):
        js = (HERE.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        canvas = js.split('function renderElementsCanvas(', 1)[1].split('function ', 1)[0]
        self.assertIn('styleCss(POS.style)', canvas)
        self.assertNotIn('item.style_css', canvas)


if __name__ == '__main__':
    unittest.main()
