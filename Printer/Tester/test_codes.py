"""تست واحد تولید QR Code و بارکد Code 128 (۱.۵۸.۰)."""
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from Code import codes

_HAS_SEGNO = importlib.util.find_spec("segno") is not None


class FakeDC:
    """شبیه‌ساز سادهٔ win32ui DC برای بررسی FillSolidRect."""
    def __init__(self):
        self.rects = []

    def FillSolidRect(self, rect, color):
        self.rects.append((rect, color))


class TestCodes(unittest.TestCase):
    def test_normalize_mode(self):
        self.assertEqual(codes.normalize_mode("qr"), "qr")
        self.assertEqual(codes.normalize_mode("QR"), "qr")
        self.assertEqual(codes.normalize_mode("barcode"), "barcode")
        self.assertEqual(codes.normalize_mode("text"), "text")
        self.assertEqual(codes.normalize_mode("unknown"), "text")
        self.assertEqual(codes.normalize_mode(None), "text")

    @unittest.skipUnless(_HAS_SEGNO, "segno نصب نیست")
    def test_qr_matrix_and_svg(self):
        matrix, warn = codes.qr_matrix("SN-123456-PASS")
        self.assertEqual(warn, "")
        self.assertGreaterEqual(len(matrix), 21)
        self.assertEqual(len(matrix), len(matrix[0]))
        svg, svg_warn = codes.render_svg_data_uri("qr", "SN-123456-PASS")
        self.assertEqual(svg_warn, "")
        self.assertTrue(svg.startswith("data:image/svg+xml;utf8,"))
        self.assertIn("%3Csvg", svg)

    def test_code128_modules_and_svg(self):
        bars, warn = codes.code128_modules("ABC-12345")
        self.assertEqual(warn, "")
        self.assertGreater(len(bars), 50)
        svg, svg_warn = codes.render_svg_data_uri("barcode", "ABC-12345")
        self.assertEqual(svg_warn, "")
        self.assertTrue(svg.startswith("data:image/svg+xml;utf8,"))
        self.assertIn("%3Crect", svg)

    def test_code128_rejects_non_ascii(self):
        with self.assertRaises(ValueError):
            codes.code128_modules("سلام")

    def test_draw_qr_and_barcode_on_dc(self):
        dc_bc = FakeDC()
        codes.draw_code_on_dc(dc_bc, "barcode", "SN-999", 200, 120)
        self.assertGreater(len(dc_bc.rects), 10)
        if not _HAS_SEGNO:
            self.skipTest("segno نصب نیست")
        dc_qr = FakeDC()
        codes.draw_code_on_dc(dc_qr, "qr", "SN-999", 200, 120)
        self.assertGreater(len(dc_qr.rects), 20)


if __name__ == "__main__":
    unittest.main()
