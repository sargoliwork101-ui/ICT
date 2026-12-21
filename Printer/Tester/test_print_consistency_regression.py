"""Regression tests for label printing and preview consistency."""
import importlib.util
import sys
import unittest
from unittest import mock
from pathlib import Path

_HAS_PIL = importlib.util.find_spec('PIL') is not None
_HAS_SEGNO = importlib.util.find_spec('segno') is not None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'Code'))

import label_elements
import printing
from test_main_bridge import MainBridgeBase
from test_position_bridge import PositionBase


class TestPrintConsistency(MainBridgeBase):
    def test_test_print_passes_sample_context_with_saved_elements(self):
        self.history.set_kv('pass_elements', '[{"type":"text","text":"{serial}"}]')
        result = self.bridge.print_test('pass')
        self.assertTrue(result['ok'], result.get('message'))
        self.assertEqual(self.printed[0][1]['context']['serial'], '123456')


class TestPreviewDpi(PositionBase):
    def test_preview_print_passes_live_elements_and_context(self):
        fake = mock.Mock()
        self.bridge.printer_module = fake
        elements = [{'type': 'text', 'text': '{serial}', 'x_mm': 2, 'font_px': 25}]
        result = self.bridge.print_current('pass', 1, 0, elements=elements)
        self.assertTrue(result['ok'], result.get('message'))
        kwargs = fake.print_label.call_args.kwargs
        self.assertEqual(kwargs['elements'], elements)
        self.assertEqual(kwargs['context']['serial'], '123456')
        self.assertEqual(kwargs['offset_x_mm'], 1)

    def test_vertical_dpi_is_used_for_vertical_dimensions(self):
        printing.get_physical_caps.return_value = {
            'printable_px': (400, 300), 'physical_px': (420, 320),
            'physical_offset_px': (10, 10), 'dpi': (254, 127)}
        data = self.bridge.preview('pass')
        self.assertAlmostEqual(data['page_w_mm'], 40, places=1)
        self.assertAlmostEqual(data['page_h_mm'], 60, places=1)
        self.assertAlmostEqual(data['physical']['y_mm'], -2, places=1)


class TestElementFont(unittest.TestCase):
    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_bundled_font_is_used(self):
        font = label_elements._load_pil_font(24)
        self.assertEqual(Path(font.path).name, 'Vazirmatn-Regular.ttf')
        self.assertEqual(Path(font.path).parent.name, 'fonts')
        self.assertEqual(Path(font.path).parent.parent.name, 'Assets')

    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_bitmap_failure_is_not_silently_swallowed(self):
        with mock.patch.object(label_elements, 'render_elements_image', side_effect=RuntimeError('render failed')):
            with self.assertRaisesRegex(RuntimeError, 'render failed'):
                label_elements.draw_elements_on_dc(mock.Mock(GetHandleOutput=lambda: 1), [{'text': 'x'}], {}, 320, 160, 40, 20)

    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_text_styles_change_bitmap(self):
        def render(style):
            return label_elements.render_elements_image(
                [{'type': 'text', 'text': 'Sample', 'font_px': 36, 'style': style}],
                {}, 320, 160, 40, 20).tobytes()
        plain = render('')
        for style in ('italic', 'underline', 'strike'):
            with self.subTest(style=style):
                self.assertNotEqual(plain, render(style))

    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_later_code_does_not_erase_earlier_text(self):
        text = {'type': 'text', 'text': 'TEST', 'font_px': 36}
        barcode = {'type': 'barcode', 'text': '123456', 'w_mm': 30, 'h_mm': 14}
        only_text = label_elements.render_elements_image([text], {}, 320, 160, 40, 20)
        both = label_elements.render_elements_image([text, barcode], {}, 320, 160, 40, 20)
        for original, combined in zip(only_text.convert('L').getdata(), both.convert('L').getdata()):
            self.assertLessEqual(combined, original)

    def test_paper_setup_failure_is_not_hidden(self):
        win32print = mock.Mock()
        win32print.GetDefaultPrinter.return_value = 'printer'
        with mock.patch.object(printing, '_load_win32', return_value=(win32print, mock.Mock(), mock.Mock())), \
             mock.patch.object(printing, '_create_dc_with_devmode', side_effect=RuntimeError('paper rejected')), \
             mock.patch.object(printing, 'debug_log'):
            with self.assertRaisesRegex(RuntimeError, 'paper rejected'):
                printing.print_label('printer', 'test', paper_width_mm=40, paper_height_mm=20)

    def test_preview_applies_group_offset(self):
        js = (HERE.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        canvas = js.split('function renderElementsCanvas(', 1)[1].split('function ', 1)[0]
        self.assertIn('Number(POS.x)', canvas)
        self.assertIn('Number(POS.y)', canvas)

class TestGuideBoundaryDoesNotCrop(unittest.TestCase):
    def test_preview_warning_does_not_claim_automatic_cropping(self):
        html = (HERE.parent / 'ui' / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('متن قرمز یعنی روی کاغذ بریده می‌شود', html)
        self.assertIn('درایور و محدودهٔ فیزیکی چاپگر', html)

    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_print_bitmap_contains_text_and_codes_beyond_each_edge(self):
        cases = [
            {'type': 'text', 'text': 'PASS', 'font_px': 36, 'x_mm': 25},
            {'type': 'text', 'text': 'QC', 'font_px': 36, 'x_mm': -25, 'rotation': 90},
            {'type': 'barcode', 'text': '123456', 'w_mm': 14, 'h_mm': 8, 'y_mm': 15},
            {'type': 'qr', 'text': '123456', 'w_mm': 10, 'h_mm': 10, 'y_mm': -15},
        ]
        for element in cases:
            if element['type'] == 'qr' and not _HAS_SEGNO:
                continue
            with self.subTest(element=element):
                image, left, top = label_elements.render_elements_for_print([element], {}, 320, 160, 40, 20)
                self.assertLessEqual(left, 0)
                self.assertLessEqual(top, 0)
                pixels = image.convert('L')
                if element.get('x_mm', 0) > 0:
                    region = pixels.crop((320-left, 0, image.width, image.height))
                elif element.get('x_mm', 0) < 0:
                    region = pixels.crop((0, 0, -left, image.height))
                elif element['y_mm'] > 0:
                    region = pixels.crop((0, 0, image.width, -top))
                else:
                    region = pixels.crop((0, 160-top, image.width, image.height))
                self.assertLess(region.getextrema()[0], 255)

    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_extreme_element_fails_without_allocating_unbounded_bitmap(self):
        element = {'type': 'barcode', 'text': '1', 'w_mm': 1000000, 'h_mm': 10}
        with self.assertRaises(ValueError):
            label_elements.render_elements_for_print([element], {}, 320, 160, 40, 20)

    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_expanded_bitmap_preserves_original_page_coordinates(self):
        elements = [{'type': 'text', 'text': 'PASS', 'x_mm': 19, 'font_px': 40},
                    {'type': 'text', 'text': 'QC', 'x_mm': -23, 'font_px': 24}]
        old = label_elements.render_elements_image(elements, {}, 320, 160, 40, 20)
        expanded, left, top = label_elements.render_elements_for_print(elements, {}, 320, 160, 40, 20)
        self.assertEqual(old.tobytes(), expanded.crop((-left, -top, 320-left, 160-top)).tobytes())

    @unittest.skipUnless(_HAS_PIL, 'PIL نصب نیست')
    def test_windows_bitmap_draw_uses_expanded_coordinates(self):
        from PIL import ImageWin
        dc = mock.Mock()
        dc.GetHandleOutput.return_value = 42
        image = mock.Mock(width=420, height=220)
        dib = mock.Mock()
        with mock.patch.object(label_elements, 'render_elements_for_print', return_value=(image, -40, -20)), \
             mock.patch.object(ImageWin, 'Dib', return_value=dib):
            label_elements.draw_elements_on_dc(dc, [{'text': 'PASS'}], {}, 320, 160, 40, 20)
        dib.draw.assert_called_once_with(42, (-40, -20, 380, 200))

    def test_print_path_never_installs_label_clip(self):
        dc = mock.Mock()
        caps = {8: 320, 10: 160, 4: 40, 6: 20, 88: 203, 90: 203, 110: 320, 111: 160, 112: 0, 113: 0}
        dc.GetDeviceCaps.side_effect = lambda key: caps.get(key, 203)
        dc.GetTextExtent.return_value = (60, 20)
        ui = mock.Mock()
        ui.CreateDC.return_value = dc
        win = mock.Mock()
        win.GetDefaultPrinter.return_value = 'P'
        with mock.patch.object(printing, '_load_win32', return_value=(win, ui, mock.Mock())), \
             mock.patch.object(printing, 'debug_log'), \
             mock.patch.object(label_elements, 'draw_elements_on_dc') as draw:
            printing.print_label('P', 'QC PASS', elements=[{'text': 'PASS', 'x_mm': 25}])
        dc.IntersectClipRect.assert_not_called()
        draw.assert_called_once()
        self.assertEqual(draw.call_args.args[1][0]['x_mm'], 25)

    def test_printing_does_not_explicitly_clip_to_label(self):
        source = (HERE.parent / 'Code' / 'printing.py').read_text(encoding='utf-8')
        impl = source.split('def _print_label_impl(', 1)[1].split('def get_devmode_summary(', 1)[0]
        self.assertNotIn('IntersectClipRect(', impl)


class TestPrintingSourceHygiene(unittest.TestCase):
    def test_no_undefined_font_name_in_printing(self):
        # باگ پنهان (بازبینی ۲۰۲۶-۱۲-۱۳): FONT_NAME در printing.py هیچ‌جا تعریف نشده بود
        src = (HERE.parent / 'Code' / 'printing.py').read_text(encoding='utf-8')
        self.assertNotRegex(src, r'\bFONT_NAME\b')
        self.assertIn('PRINT_FONT', src)


if __name__ == '__main__':
    unittest.main()
