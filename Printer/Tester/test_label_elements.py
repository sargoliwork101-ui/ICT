"""تست واحد طراح لیبل چندالمانی (متن افقی/عمودی + QR + بارکد مستقل — ۱.۶۰.۰)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Code"))

import label_elements


class FakeDC:
    def __init__(self):
        self.rects = []
        self.texts = []
        self.fonts = []

    def FillSolidRect(self, rect, color):
        self.rects.append((rect, color))

    def SelectObject(self, obj):
        self.fonts.append(obj)

    def TextOut(self, x, y, text):
        self.texts.append((x, y, text))


class TrackingFont:
    """فونت ساختگی که ثبت می‌کند آیا DeleteObject صدا خورده است."""

    def __init__(self, name):
        self.name = name
        self.deleted = False

    def DeleteObject(self):
        self.deleted = True


class TrackingDC(FakeDC):
    """DC ساختگی که فونت انتخاب‌شده و فونت قبلی (stock) را مثل GDI برمی‌گرداند."""

    def __init__(self, stock_font):
        super().__init__()
        self.current = stock_font

    def SelectObject(self, obj):
        previous = self.current
        self.current = obj
        self.fonts.append(obj)
        return previous


class TestLabelElementFontRelease(unittest.TestCase):
    def test_text_element_font_is_deleted_and_stock_font_restored(self):
        stock = TrackingFont("stock")
        dc = TrackingDC(stock)
        made = []

        def fake_make_font(px, style=None, escapement=0):
            font = TrackingFont(f"font-{len(made)}")
            made.append(font)
            return font, []

        raw = [
            {"type": "text", "text": "PASS", "x_mm": 0, "y_mm": 0, "font_px": 28},
            {"type": "text", "text": "FAIL", "x_mm": 4, "y_mm": 0, "font_px": 28},
        ]
        label_elements.draw_elements_on_dc(
            dc, raw, {}, 320, 160, 40.0, 20.0, make_font_fn=fake_make_font
        )
        # هر فونتِ ساخته‌شده باید پس از استفاده آزاد شود (نشت دستگیره GDI نباشد)
        self.assertEqual(len(made), 2)
        for font in made:
            self.assertTrue(font.deleted, f"{font.name} آزاد نشده است")
        # DC باید به فونت اصلی خودش برگردد تا فونت حذف‌شده انتخاب نماند
        self.assertIs(dc.current, stock)
        self.assertEqual([t[2] for t in dc.texts], ["PASS", "FAIL"])


class TestLabelElements(unittest.TestCase):
    def test_parse_and_serialize_roundtrip(self):
        raw = [
            {"id": "el_1", "type": "text", "text": "{serial}", "x_mm": 2.5, "y_mm": -1, "rotation": 90, "font_px": 36},
            {"id": "el_2", "type": "qr", "text": "{serial}", "x_mm": -5, "y_mm": 0, "w_mm": 10, "h_mm": 10},
            {"id": "el_3", "type": "barcode", "text": "ABC-123", "x_mm": 0, "y_mm": 3, "w_mm": 20, "h_mm": 6, "rotation": 270},
        ]
        s = label_elements.serialize_elements(raw)
        parsed = label_elements.parse_elements(s)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]["rotation"], 90)
        self.assertEqual(parsed[1]["type"], "qr")
        self.assertEqual(parsed[2]["rotation"], 270)

    def test_preview_elements_renders_text_and_svg(self):
        raw = [
            {"type": "text", "text": "SN:{serial}", "rotation": 90},
            {"type": "qr", "text": "{serial}", "w_mm": 10, "h_mm": 10},
            {"type": "barcode", "text": "{serial}", "w_mm": 18, "h_mm": 6},
        ]
        prev = label_elements.preview_elements(raw, {"serial": "123456"})
        self.assertEqual(prev[0]["rendered_text"], "SN:123456")
        self.assertTrue(prev[2]["code_svg"].startswith("data:image/svg+xml;utf8,"))
        import importlib.util
        if importlib.util.find_spec("segno") is None:
            self.skipTest("segno نصب نیست")
        self.assertTrue(prev[1]["code_svg"].startswith("data:image/svg+xml;utf8,"))

    def test_draw_elements_on_dc_with_rotation(self):
        import importlib.util
        if importlib.util.find_spec("segno") is None:
            self.skipTest("segno نصب نیست")
        dc = FakeDC()
        made_fonts = []

        def fake_make_font(px, style=None, escapement=0):
            spec = (px, style, escapement)
            made_fonts.append(spec)
            return spec, []

        raw = [
            {"type": "text", "text": "PASS\n{serial}", "x_mm": 2, "y_mm": 1, "rotation": 90, "font_px": 28},
            {"type": "qr", "text": "{serial}", "x_mm": -6, "y_mm": 0, "w_mm": 10, "h_mm": 10},
            {"type": "barcode", "text": "SN-99", "x_mm": 0, "y_mm": -4, "w_mm": 16, "h_mm": 6, "rotation": 90},
        ]
        label_elements.draw_elements_on_dc(
            dc, raw, {"serial": "998877"}, 320, 160, 40.0, 20.0, make_font_fn=fake_make_font
        )
        # فونت با escapement=900 (90 درجه) ساخته شده
        self.assertEqual(made_fonts[0][2], 900)
        # هر دو خط متن رسم شده
        self.assertEqual([t[2] for t in dc.texts], ["PASS", "998877"])
        # QR و بارکد عمودی هر دو FillSolidRect داشته‌اند
        self.assertGreater(len(dc.rects), 25)

    def test_directives_qr_barcode_and_rotation(self):
        tpl = "QR{{serial} - {date}}\nR{90} PASS\nR{270} BARCODE{{serial}}"
        self.assertTrue(label_elements.has_directives(tpl))
        els = label_elements.parse_template_lines(tpl)
        self.assertEqual(len(els), 3)
        self.assertEqual(els[0]["type"], "qr")
        self.assertEqual(els[0]["text"], "{serial} - {date}")
        self.assertEqual(els[1]["type"], "text")
        self.assertEqual(els[1]["text"], "PASS")
        self.assertEqual(els[1]["rotation"], 90)
        self.assertEqual(els[2]["type"], "barcode")
        self.assertEqual(els[2]["text"], "{serial}")
        self.assertEqual(els[2]["rotation"], 270)

    def test_render_elements_image_qr_and_vertical_text(self):
        import importlib.util
        if importlib.util.find_spec("PIL") is None or importlib.util.find_spec("segno") is None:
            self.skipTest("PIL یا segno نصب نیست")
        els = [
            {"id": "e1", "type": "qr", "text": "{serial}", "x_mm": -4, "y_mm": 0, "w_mm": 12, "h_mm": 12, "rotation": 0},
            {"id": "e2", "type": "text", "text": "12/13/26", "x_mm": 6, "y_mm": 0, "font_px": 25, "rotation": 90},
        ]
        img = label_elements.render_elements_image(els, {"serial": "1234567890"}, 320, 160, 40.0, 20.0)
        # QR باید الگوی واقعی (۳۰٪ تا ۷۰٪ سیاه) داشته باشد، نه کادر کاملاً سیاه
        qr_black = sum(1 for x in range(80, 176) for y in range(32, 128) if img.getpixel((x, y))[0] < 128)
        ratio = qr_black / (96 * 96)
        self.assertGreater(ratio, 0.30)
        self.assertLess(ratio, 0.70)
        # متن عمودی کنار QR هم باید پیکسل سیاه داشته باشد
        txt_black = sum(1 for x in range(185, 250) for y in range(20, 140) if img.getpixel((x, y))[0] < 128)
        self.assertGreater(txt_black, 100)

    def test_render_elements_image_qr_size_and_font_size_change(self):
        import importlib.util
        if importlib.util.find_spec("PIL") is None or importlib.util.find_spec("segno") is None:
            self.skipTest("PIL یا segno نصب نیست")
        def count_black(img):
            return sum(1 for p in img.getdata() if p[0] < 128)

        img_qr_small = label_elements.render_elements_image(
            [{"type": "qr", "text": "123456", "w_mm": 6, "h_mm": 6}], {}, 320, 160, 40.0, 20.0
        )
        img_qr_big = label_elements.render_elements_image(
            [{"type": "qr", "text": "123456", "w_mm": 16, "h_mm": 16}], {}, 320, 160, 40.0, 20.0
        )
        self.assertGreater(count_black(img_qr_big), count_black(img_qr_small) * 3)

        img_txt_small = label_elements.render_elements_image(
            [{"type": "text", "text": "PASS", "font_px": 14}], {}, 320, 160, 40.0, 20.0
        )
        img_txt_big = label_elements.render_elements_image(
            [{"type": "text", "text": "PASS", "font_px": 42}], {}, 320, 160, 40.0, 20.0
        )
        self.assertGreater(count_black(img_txt_big), count_black(img_txt_small) * 3)


if __name__ == "__main__":
    unittest.main()
