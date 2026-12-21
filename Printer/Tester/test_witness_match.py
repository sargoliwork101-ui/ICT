# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست تطبیق «بارکد روی برد» با «بارکد قطعهٔ» نمونه‌های شاهد (۱.۴۴.۰)
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): قبل از `witness_match.py` نوشته شد.

درخواست صاحب پروژه: «از کجا می‌فهمه الان این برد نمونهٔ شاهده؟ باید از بارکد روی
برد بفهمه و بره لاگ رو بگرده؛ اگر این برد با این بارکد اومد، متن مربوط به اونو
پرینت بگیره. تکراری بودن بارکد برای نمونه‌های شاهد مهم نیست.»

این تست‌ها همان قرارداد را قفل می‌کنند:
- بارکد ممکن است در `Serial Number:`، هر کلید سربرگ دیگر، یا داخل ردیف‌ها باشد.
- مقایسه بدون حساسیت به بزرگ/کوچک‌نویسی، فاصله، Tab و Enter (خروجی بارکدخوان).
- بارکد کوتاه/خالی هرگز تصادفی جور نمی‌شود.
- چند نمونه با یک بارکد ← قدیمی‌ترین (کوچک‌ترین شناسه) برنده است.
- انبار خاموش (`store=None`) ← هیچ تطبیقی.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "Code")))

import parser as ict_parser  # noqa: E402
import witness_match  # noqa: E402
import witness_store  # noqa: E402

HEADER_LOG = ("Serial Number: SN-2601-0042\n"
              "Date: 01/05/26\n"
              "Time: 08:00:00\n"
              "Status: PASS\n"
              "1\t1\tR\tRA1\t4.7K\n")
EMPTY_SERIAL_LOG = ("Serial Number: \n"
                    "Date: 01/05/26\n"
                    "Time: 07:28:43\n"
                    "Status: FAIL\n"
                    "1\t1\tR\tRA1\t4.7K\n")
BODY_ONLY_LOG = ("Serial Number: \n"
                 "Date: 01/05/26\n"
                 "Time: 07:28:43\n"
                 "Status: PASS\n"
                 "1\t1\tR\tRA1\t4.7K\tQA-77-XX\n")


def rows(*barcodes):
    """ردیف‌های سادهٔ انبار (همان شکل `store.list`)."""
    out = []
    for index, barcode in enumerate(barcodes, start=1):
        out.append({"id": index, "code": f"W-{index}", "title": "", "template": "x",
                    "font_px": "", "offset_x_mm": "0", "offset_y_mm": "0",
                    "part_barcode": barcode, "created_at": "", "updated_at": ""})
    return out


class TestNormalize(unittest.TestCase):
    def test_scanner_newline_and_spaces_are_ignored(self):
        self.assertEqual(witness_store.normalize_barcode(" sn-2601-0042 \r\n"), "SN-2601-0042")
        self.assertEqual(witness_store.normalize_barcode("sn 2601\t0042"), "SN26010042")

    def test_empty_values(self):
        for value in (None, "", "   ", "\r\n\t"):
            self.assertEqual(witness_store.normalize_barcode(value), "")


class TestFindMatch(unittest.TestCase):
    def test_serial_in_header_matches(self):
        parsed = ict_parser.parse_ict_text(HEADER_LOG)
        hit = witness_match.find_match(HEADER_LOG, parsed, rows("SN-2601-0042"))
        self.assertIsNotNone(hit)
        self.assertEqual(hit["sample"]["code"], "W-1")
        self.assertEqual(hit["how"], "serial")

    def test_case_and_scanner_suffix_do_not_matter(self):
        parsed = ict_parser.parse_ict_text(HEADER_LOG)
        hit = witness_match.find_match(HEADER_LOG, parsed, rows("sn-2601-0042\r\n"))
        self.assertIsNotNone(hit)

    def test_other_header_key_matches(self):
        """بارکد لازم نیست سریال باشد؛ هر کلید سربرگ (`Barcode:`/`Part No:`) قبول است."""
        log = HEADER_LOG.replace("Serial Number: SN-2601-0042",
                                 "Serial Number: \nBarcode: QA-77-XX")
        parsed = ict_parser.parse_ict_text(log)
        hit = witness_match.find_match(log, parsed, rows("QA-77-XX"))
        self.assertIsNotNone(hit)
        self.assertEqual(hit["how"], "header")

    def test_barcode_inside_the_rows_matches(self):
        parsed = ict_parser.parse_ict_text(BODY_ONLY_LOG)
        hit = witness_match.find_match(BODY_ONLY_LOG, parsed, rows("QA-77-XX"))
        self.assertIsNotNone(hit)
        self.assertEqual(hit["how"], "body")

    def test_space_separated_barcode_as_complete_table_cell(self):
        barcode = 'L20251210 15:12 67099 0263 H2'
        log = EMPTY_SERIAL_LOG + '2\t' + barcode + '\tPASS\n'
        hit = witness_match.find_match(log, {}, rows(barcode))
        self.assertEqual(hit['how'], 'body')

    def test_do_not_match_barcode_as_substring_of_table_cell(self):
        barcode = 'L20251210 15:12 67099 0263 H2'
        log = EMPTY_SERIAL_LOG + '2\tX' + barcode + 'Y\tPASS\n'
        self.assertIsNone(witness_match.find_match(log, {}, rows(barcode)))

    def test_same_barcode_prefers_oldest_id_even_if_code_sorts_earlier(self):
        samples = rows('SN-2601-0042', 'SN-2601-0042')
        samples[0]['code'], samples[1]['code'] = 'Z-OLD', 'A-NEW'
        hit = witness_match.find_match(HEADER_LOG, {}, samples)
        self.assertEqual(hit['sample']['id'], 1)

    def test_no_barcode_no_match(self):
        parsed = ict_parser.parse_ict_text(EMPTY_SERIAL_LOG)
        self.assertIsNone(witness_match.find_match(EMPTY_SERIAL_LOG, parsed, rows("SN-2601-0042")))

    def test_samples_without_barcode_never_match(self):
        parsed = ict_parser.parse_ict_text(HEADER_LOG)
        self.assertIsNone(witness_match.find_match(HEADER_LOG, parsed, rows("", "  ")))

    def test_short_barcode_is_ignored(self):
        """بارکد دو حرفی نباید با متن گزارش جور دربیاید."""
        parsed = ict_parser.parse_ict_text(EMPTY_SERIAL_LOG)
        self.assertIsNone(witness_match.find_match(EMPTY_SERIAL_LOG, parsed, rows("1\t1")))

    def test_duplicate_barcode_picks_the_oldest_sample(self):
        parsed = ict_parser.parse_ict_text(HEADER_LOG)
        hit = witness_match.find_match(HEADER_LOG, parsed, rows("SN-2601-0042", "SN-2601-0042"))
        self.assertEqual(hit["sample"]["id"], 1)

    def test_serial_wins_over_body_token(self):
        samples = rows("1", "SN-2601-0042")     # اولی در متن هست ولی کوتاه/ضعیف است
        parsed = ict_parser.parse_ict_text(HEADER_LOG)
        hit = witness_match.find_match(HEADER_LOG, parsed, samples)
        self.assertEqual(hit["sample"]["id"], 2)
        self.assertEqual(hit["how"], "serial")

    def test_match_text_without_store_is_none(self):
        parsed = ict_parser.parse_ict_text(HEADER_LOG)
        self.assertIsNone(witness_match.match_text(HEADER_LOG, parsed, None))

    def test_match_text_with_real_store(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        store = witness_store.WitnessStore(os.path.join(tmp.name, "w.db"))
        store.save({"code": "W-9", "title": "", "template": "x", "part_barcode": "SN-2601-0042"})
        parsed = ict_parser.parse_ict_text(HEADER_LOG)
        hit = witness_match.match_text(HEADER_LOG, parsed, store)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["sample"]["code"], "W-9")
        tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
