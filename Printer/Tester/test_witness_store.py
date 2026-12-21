# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست انبار «نمونه‌های شاهد» (SQLite محلی، بدون سقف تعداد) — بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `witness_store.py` نوشته شدند.

قرارداد صاحب پروژه (مورد ۴ درخواست ۱.۴۲.۰):
- هر کد شاهد **یک ردیف** در دیتابیس محلی است؛ تعداد کدها **محدود نیست**.
- هر کد **برگهٔ چاپ مخصوص خودش** را دارد: متن، فونت و جایگاه X/Y مستقل.
- کدها **یکتا** هستند (به بزرگ/کوچک‌نویسی حساس نیست) و ورودی نامعتبر ذخیره نمی‌شود.
- دادهٔ کاربر ارزشمند است: ذخیره = migration امن (`CREATE TABLE IF NOT EXISTS`)، نه پاک‌کردن.
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import witness_store  # noqa: E402


def sample(**overrides):
    data = {"code": "W-001", "title": "نمونهٔ مرجع خط ۲",
            "template": "نمونهٔ شاهد\nکد: {code}\n{title}", "font_px": "",
            "offset_x_mm": "0", "offset_y_mm": "0"}
    data.update(overrides)
    return data


class StoreBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "witness.db")
        self.store = witness_store.WitnessStore(self.db)

    def tearDown(self):
        self.tmp.cleanup()


class TestCreateAndList(StoreBase):
    def test_new_store_is_empty(self):
        self.assertEqual(self.store.count(), 0)
        self.assertEqual(self.store.list(), [])

    def test_save_then_list_returns_the_full_sheet(self):
        result = self.store.save(sample())
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(result["created"])
        rows = self.store.list()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        for key in ("id", "code", "title", "template", "font_px",
                    "offset_x_mm", "offset_y_mm", "created_at", "updated_at"):
            self.assertIn(key, row)
        self.assertEqual(row["code"], "W-001")
        self.assertEqual(row["title"], "نمونهٔ مرجع خط ۲")

    def test_no_limit_on_witness_codes(self):
        """«روی نمونه شاهد ها نباید محدودیتی باشه» — ۲۵۰ کد ثبت و خوانده می‌شود."""
        for index in range(250):
            result = self.store.save(sample(code=f"W-{index:03d}", title=f"کد {index}"))
            self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.count(), 250)
        self.assertEqual(len(self.store.list()), 250)

    def test_rows_survive_a_new_store_instance(self):
        self.store.save(sample(code="W-777"))
        again = witness_store.WitnessStore(self.db)
        self.assertEqual([row["code"] for row in again.list()], ["W-777"])

    def test_list_is_sorted_by_code(self):
        for code in ("W-010", "W-002", "W-100"):
            self.store.save(sample(code=code))
        self.assertEqual([row["code"] for row in self.store.list()],
                         ["W-002", "W-010", "W-100"])

    def test_rows_are_json_safe(self):
        self.store.save(sample())
        json.dumps(self.store.list(), ensure_ascii=False)


class TestValidation(StoreBase):
    def assertRejected(self, data, contains=""):
        result = self.store.save(data)
        self.assertFalse(result["ok"])
        self.assertIn(contains, result["message"])
        self.assertEqual(self.store.count(), 0)

    def test_empty_code_rejected(self):
        self.assertRejected(sample(code="   "), "کد شاهد")

    def test_long_code_rejected(self):
        self.assertRejected(sample(code="X" * (witness_store.CODE_MAX_LEN + 1)), "۳۲")

    def test_code_with_newline_rejected(self):
        self.assertRejected(sample(code="W-1\nW-2"), "خط جدید")

    def test_empty_template_rejected(self):
        self.assertRejected(sample(template="   "), "متن برگه")

    def test_too_long_template_rejected(self):
        self.assertRejected(sample(template="x" * (witness_store.TEMPLATE_MAX_LEN + 1)), "۴۰۰۰")

    def test_too_long_title_rejected(self):
        self.assertRejected(sample(title="x" * (witness_store.TITLE_MAX_LEN + 1)), "۱۲۰")

    def test_font_must_be_between_6_and_120(self):
        self.assertFalse(self.store.save(sample(font_px="5"))["ok"])
        self.assertFalse(self.store.save(sample(font_px="121"))["ok"])
        self.assertFalse(self.store.save(sample(font_px="abc"))["ok"])
        self.assertTrue(self.store.save(sample(font_px="26"))["ok"])
        self.assertEqual(self.store.list()[0]["font_px"], "26")

    def test_empty_font_means_automatic(self):
        self.assertTrue(self.store.save(sample(font_px=""))["ok"])
        self.assertEqual(self.store.list()[0]["font_px"], "")

    def test_offset_must_stay_within_100mm(self):
        self.assertFalse(self.store.save(sample(offset_x_mm="101"))["ok"])
        self.assertFalse(self.store.save(sample(offset_y_mm="-101"))["ok"])
        self.assertTrue(self.store.save(sample(offset_x_mm="12.5"))["ok"])
        self.assertEqual(self.store.list()[0]["offset_x_mm"], "12.5")

    def test_persian_digits_are_accepted(self):
        result = self.store.save(sample(font_px="۲۶", offset_x_mm="۱٫۵"))
        self.assertTrue(result["ok"], result.get("message"))
        row = self.store.list()[0]
        self.assertEqual(row["font_px"], "26")
        self.assertEqual(row["offset_x_mm"], "1.5")


class TestUniqueness(StoreBase):
    def test_duplicate_code_rejected(self):
        self.assertTrue(self.store.save(sample(code="W-5"))["ok"])
        again = self.store.save(sample(code="W-5", title="تکراری", template="متن دیگر"))
        self.assertFalse(again["ok"])
        self.assertIn("قبلاً ثبت شده", again["message"])
        self.assertEqual(self.store.count(), 1)

    def test_duplicate_is_case_insensitive(self):
        self.assertTrue(self.store.save(sample(code="W-5"))["ok"])
        self.assertFalse(self.store.save(sample(code="w-5"))["ok"])

    def test_history_records_are_not_touched(self):
        """انبار شاهد جدا از تاریخچهٔ چاپ است — هیچ رویدادی نمی‌سازد."""
        import storage
        history = storage.PrintHistory(self.db)
        self.store.save(sample())
        stats = history.stats()
        self.assertEqual((stats["printed"], stats["failed"], stats["duplicates"]), (0, 0, 0))
        self.assertEqual(stats["witness"], 0)      # ۱.۴۷.۰: کلید تازه، همچنان صفر
        self.assertEqual(history.history(), [])


class TestUpdateAndDelete(StoreBase):
    def test_update_changes_the_same_row(self):
        created = self.store.save(sample(code="W-9"))
        sample_id = created["sample"]["id"]
        result = self.store.save(sample(id=sample_id, code="W-9",
                                        title="عنوان تازه", template="متن تازه",
                                        font_px="40", offset_x_mm="2"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertFalse(result["created"])
        self.assertEqual(self.store.count(), 1)
        row = self.store.get(sample_id)
        self.assertEqual(row["title"], "عنوان تازه")
        self.assertEqual(row["template"], "متن تازه")
        self.assertEqual(row["font_px"], "40")
        self.assertEqual(row["offset_x_mm"], "2")

    def test_code_can_be_renamed_if_unique(self):
        created = self.store.save(sample(code="W-1"))
        sample_id = created["sample"]["id"]
        self.assertTrue(self.store.save(sample(id=sample_id, code="W-2"))["ok"])
        self.assertEqual(self.store.get(sample_id)["code"], "W-2")

    def test_update_to_existing_code_rejected(self):
        first = self.store.save(sample(code="W-1"))["sample"]["id"]
        self.store.save(sample(code="W-2"))
        result = self.store.save(sample(id=first, code="W-2"))
        self.assertFalse(result["ok"])
        self.assertEqual(self.store.get(first)["code"], "W-1")

    def test_update_unknown_id_fails(self):
        result = self.store.save(sample(id=9999, code="W-3"))
        self.assertFalse(result["ok"])
        self.assertIn("پیدا نشد", result["message"])

    def test_delete_removes_only_that_code(self):
        first = self.store.save(sample(code="W-1"))["sample"]["id"]
        self.store.save(sample(code="W-2"))
        result = self.store.delete(first)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual([row["code"] for row in self.store.list()], ["W-2"])

    def test_delete_unknown_fails(self):
        self.assertFalse(self.store.delete(1234)["ok"])
        self.assertFalse(self.store.delete(None)["ok"])

    def test_get_and_by_code(self):
        sample_id = self.store.save(sample(code="W-4"))["sample"]["id"]
        self.assertEqual(self.store.get(sample_id)["code"], "W-4")
        self.assertEqual(self.store.by_code("w-4")["id"], sample_id)
        self.assertIsNone(self.store.get(4242))
        self.assertIsNone(self.store.by_code("nope"))


class TestIdentityByCode(StoreBase):
    """۱.۴۲.۵ — «هر دو ردیف انتخاب می‌شد و ویرایش عوض نمی‌شد».

    ریشه: رابط انتخاب را با «شناسهٔ داخلی» مقایسه می‌کرد؛ اگر شناسه به هر دلیلی
    نیامده/تکراری باشد همهٔ ردیف‌ها با هم می‌خوانند. حالا «کد» (یکتای دیتابیس) مرجع
    است و پایتون هم اگر شناسه نیامد با همان کد ردیف را پیدا می‌کند.
    """

    def test_update_without_id_but_with_sample_code_hits_that_row(self):
        self.store.save(sample(code="W-1", title="یک"))
        self.store.save(sample(code="W-2", title="دو"))
        result = self.store.save(dict(sample(code="W-2", title="دو — ویرایش‌شده"),
                                      id=None, sample_code="W-2"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertFalse(result["created"])
        self.assertEqual(self.store.count(), 2)
        self.assertEqual(self.store.by_code("W-2")["title"], "دو — ویرایش‌شده")
        self.assertEqual(self.store.by_code("W-1")["title"], "یک")     # ردیف دیگر دست‌نخورده

    def test_sample_code_is_case_insensitive(self):
        self.store.save(sample(code="W-7", title="اول"))
        result = self.store.save(dict(sample(code="W-7", title="دوم"), sample_code="w-7"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.count(), 1)
        self.assertEqual(self.store.by_code("W-7")["title"], "دوم")

    def test_find_prefers_the_code_when_the_id_points_elsewhere(self):
        """کدِ عددی با شناسهٔ عددیِ دیگری اشتباه نشود."""
        self.store.save(sample(code="100"))      # ردیف با id=1
        self.store.save(sample(code="200"))      # ردیف با id=2
        found = self.store.find(1, "200")        # شناسهٔ ۱ به کد ۲۰۰ نمی‌خواند
        self.assertIsNotNone(found)
        self.assertEqual(found["code"], "200")
        self.assertEqual(self.store.find(2, "100")["code"], "100")
        self.assertEqual(self.store.find(1, "100")["code"], "100")     # هم‌خوان → همان ردیف

    def test_delete_accepts_a_code(self):
        self.store.save(sample(code="W-1"))
        self.store.save(sample(code="W-2"))
        result = self.store.delete(None, "W-2")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual([row["code"] for row in self.store.list()], ["W-1"])

    def test_delete_with_a_mismatching_id_and_code_is_safe(self):
        self.store.save(sample(code="W-1"))
        self.store.save(sample(code="W-2"))
        self.assertFalse(self.store.delete(None, "NOPE")["ok"])
        self.assertEqual(self.store.count(), 2)

    def test_old_table_without_id_is_migrated_without_losing_rows(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = os.path.join(tmp.name, "old.db")
        import sqlite3
        with sqlite3.connect(db) as conn:
            conn.execute("""CREATE TABLE witness_samples(
                code TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', template TEXT NOT NULL,
                font_px TEXT NOT NULL DEFAULT '', offset_x_mm TEXT NOT NULL DEFAULT '0',
                offset_y_mm TEXT NOT NULL DEFAULT '0')""")
            conn.execute("INSERT INTO witness_samples(code, title, template) VALUES('123111','قدیمی','متن')")
        store = witness_store.WitnessStore(db)
        rows = store.list()
        self.assertEqual(len(rows), 1)
        self.assertIsInstance(rows[0]["id"], int)          # ستون شناسه اضافه شد
        self.assertEqual(rows[0]["code"], "123111")
        self.assertEqual(rows[0]["template"], "متن")
        self.assertTrue(store.save(dict(sample(code="123111", title="نو"), sample_code="123111"))["ok"])
        self.assertEqual(store.count(), 1)
        self.assertEqual(store.by_code("123111")["title"], "نو")


class TestCopyAndOffsets(StoreBase):
    """۱.۴۳.۰ — «کپی هر نمونهٔ شاهد» و «ثبت جایگاه همان کد»."""

    def test_copy_clones_every_field_with_a_free_code(self):
        source = self.store.save(sample(code="123111", title="مرجع", template="متن {code}",
                                        font_px="40", offset_x_mm="2", offset_y_mm="-3"))["sample"]
        result = self.store.copy(source["id"])
        self.assertTrue(result["ok"], result.get("message"))
        clone = result["sample"]
        self.assertEqual(clone["code"], "123111-2")
        self.assertEqual(clone["title"], "مرجع")
        self.assertEqual(clone["template"], "متن {code}")
        self.assertEqual(clone["font_px"], "40")
        self.assertEqual((clone["offset_x_mm"], clone["offset_y_mm"]), ("2", "-3"))
        self.assertNotEqual(clone["id"], source["id"])

    def test_copy_keeps_the_source_untouched(self):
        source = self.store.save(sample(code="A", title="مبدأ"))["sample"]
        self.store.copy(source["id"])
        self.assertEqual(self.store.count(), 2)
        row = self.store.get(source["id"])
        self.assertEqual((row["code"], row["title"]), ("A", "مبدأ"))

    def test_copy_of_a_copy_gets_the_next_free_suffix(self):
        source = self.store.save(sample(code="W"))["sample"]
        first = self.store.copy(source["id"])["sample"]
        second = self.store.copy(first["id"])["sample"]
        codes = sorted(row["code"] for row in self.store.list())
        self.assertEqual(codes, ["W", "W-2", "W-3"])
        self.assertEqual(second["code"], "W-3")

    def test_copy_of_a_dashed_code_appends_a_new_suffix(self):
        """«W-100» یک کد کامل است (نه «W» با شمارهٔ ۱۰۰) — کپی‌اش «W-100-2» می‌شود."""
        source = self.store.save(sample(code="W-100"))["sample"]
        first = self.store.copy(source["id"])["sample"]
        self.assertEqual(first["code"], "W-100-2")
        self.assertEqual(self.store.copy(first["id"])["sample"]["code"], "W-100-3")

    def test_copy_by_code_without_id(self):
        self.store.save(sample(code="123222"))
        result = self.store.copy(None, "123222")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.by_code("123222-2")["code"], "123222-2")

    def test_copy_of_unknown_code_fails(self):
        self.assertFalse(self.store.copy(999)["ok"])
        self.assertFalse(self.store.copy(None, "nope")["ok"])

    def test_update_offsets_touches_only_that_row(self):
        first = self.store.save(sample(code="A", offset_x_mm="0", offset_y_mm="0"))["sample"]
        self.store.save(sample(code="B", offset_x_mm="5", offset_y_mm="6"))
        result = self.store.update_offsets(first["id"], "", "1.5", "-2.5")
        self.assertTrue(result["ok"], result.get("message"))
        row = self.store.get(first["id"])
        self.assertEqual((row["offset_x_mm"], row["offset_y_mm"]), ("1.5", "-2.5"))
        other = self.store.by_code("B")
        self.assertEqual((other["offset_x_mm"], other["offset_y_mm"]), ("5", "6"))
        self.assertEqual(result["sample"]["code"], "A")

    def test_update_offsets_accepts_persian_digits_and_code(self):
        self.store.save(sample(code="۱۲۳"))
        result = self.store.update_offsets(None, "۱۲۳", "۲", "۳")
        self.assertTrue(result["ok"], result.get("message"))
        row = self.store.by_code("۱۲۳")
        self.assertEqual((row["offset_x_mm"], row["offset_y_mm"]), ("2", "3"))

    def test_update_font_touches_only_that_row(self):
        first = self.store.save(sample(code="A", font_px="20"))["sample"]
        self.store.save(sample(code="B", font_px="30"))
        result = self.store.update_font(first["id"], "", "42")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.get(first["id"])["font_px"], "42")
        self.assertEqual(self.store.by_code("B")["font_px"], "30")
        self.assertEqual(result["sample"]["code"], "A")

    def test_update_font_accepts_persian_digits_and_empty(self):
        self.store.save(sample(code="۱۲۳", font_px="20"))
        self.assertTrue(self.store.update_font(None, "۱۲۳", "۴۸")["ok"])
        self.assertEqual(self.store.by_code("۱۲۳")["font_px"], "48")
        # خالی = «خودکار»
        self.assertTrue(self.store.update_font(None, "۱۲۳", "")["ok"])
        self.assertEqual(self.store.by_code("۱۲۳")["font_px"], "")

    def test_update_font_rejects_invalid_and_unknown(self):
        self.store.save(sample(code="A", font_px="20"))
        bad = self.store.update_font(None, "A", "abc")
        self.assertFalse(bad["ok"])
        self.assertIn("فونت", bad["message"])
        self.assertEqual(self.store.by_code("A")["font_px"], "20")   # دست‌نخورده
        self.assertFalse(self.store.update_font(None, "nope", "20")["ok"])

    def test_update_offsets_unknown_or_invalid(self):
        self.assertFalse(self.store.update_offsets(999, "", 1, 1)["ok"])
        sample_id = self.store.save(sample(code="A"))["sample"]["id"]
        result = self.store.update_offsets(sample_id, "", "abc", "1")
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])
        self.assertEqual(self.store.get(sample_id)["offset_x_mm"], "0")


class TestSearch(StoreBase):
    def setUp(self):
        super().setUp()
        self.store.save(sample(code="W-100", title="خط دو", template="متن آلفا"))
        self.store.save(sample(code="W-200", title="خط سه", template="متن بتا"))

    def test_search_matches_code(self):
        self.assertEqual([row["code"] for row in self.store.list("200")], ["W-200"])

    def test_search_matches_title(self):
        self.assertEqual([row["code"] for row in self.store.list("خط دو")], ["W-100"])

    def test_search_matches_template(self):
        self.assertEqual([row["code"] for row in self.store.list("بتا")], ["W-200"])

    def test_empty_search_returns_everything(self):
        self.assertEqual(len(self.store.list("")), 2)


class TestPartBarcode(StoreBase):
    """۱.۴۴.۰: «بارکد قطعه» — جدا از کد شاهد، برای شناختن برد در چاپ خودکار."""

    def test_barcode_is_saved_and_trimmed(self):
        result = self.store.save(sample(code="W-1", part_barcode="  SN-2601-0042 \r\n"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["sample"]["part_barcode"], "SN-2601-0042")

    def test_internal_spaces_of_the_barcode_are_kept(self):
        """۱.۴۵.۰: برش کاراکتری {barcode,2,10} روی متنِ واقعیِ بارکد انجام می‌شود؛
        پس فاصله‌های وسطِ بارکد (مثل «L20251210 15:12 67099  0263 H2») نباید جمع شوند."""
        real = "L20251210 15:12 67099  0263 H2"
        self.store.save(sample(code="W-9", part_barcode=real))
        self.assertEqual(self.store.by_code("W-9")["part_barcode"], real)
        # جست‌وجو/تطبیق همچنان فاصله‌ها را نادیده می‌گیرد
        self.assertEqual(self.store.by_barcode("L20251210 15:12 67099 0263 H2")["code"], "W-9")

    def test_barcode_is_separate_from_the_code(self):
        self.store.save(sample(code="W-1", part_barcode="SN-2601-0042"))
        row = self.store.by_code("W-1")
        self.assertEqual(row["code"], "W-1")
        self.assertEqual(row["part_barcode"], "SN-2601-0042")

    def test_two_samples_can_share_a_barcode(self):
        """بارکد تکراری برای نمونه‌های شاهد مهم نیست (خواست صاحب پروژه)."""
        self.assertTrue(self.store.save(sample(code="W-1", part_barcode="SN-1"))["ok"])
        self.assertTrue(self.store.save(sample(code="W-2", part_barcode="SN-1"))["ok"])
        self.assertEqual(self.store.by_barcode("SN-1")["id"], self.store.by_code("W-1")["id"])

    def test_by_barcode_is_case_and_space_insensitive(self):
        self.store.save(sample(code="W-1", part_barcode="SN-2601-0042"))
        self.assertEqual(self.store.by_barcode(" sn-2601-0042 ")["code"], "W-1")
        self.assertIsNone(self.store.by_barcode("SN-OTHER"))
        self.assertIsNone(self.store.by_barcode(""))

    def test_update_barcode_touches_only_that_row(self):
        self.store.save(sample(code="W-1", part_barcode="A-1"))
        self.store.save(sample(code="W-2", part_barcode="B-1"))
        result = self.store.update_barcode(code="W-1", barcode="C-9")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.by_code("W-1")["part_barcode"], "C-9")
        self.assertEqual(self.store.by_code("W-2")["part_barcode"], "B-1")
        cleared = self.store.update_barcode(code="W-1", barcode="")
        self.assertTrue(cleared["ok"])
        self.assertEqual(self.store.by_code("W-1")["part_barcode"], "")

    def test_barcode_owner_ignores_the_same_row(self):
        row = self.store.save(sample(code="W-1", part_barcode="A-1"))["sample"]
        self.assertIsNone(self.store.barcode_owner("A-1", row["id"]))
        self.store.save(sample(code="W-2", part_barcode="A-1"))
        self.assertEqual(self.store.barcode_owner("A-1", row["id"])["code"], "W-2")

    def test_long_barcode_is_rejected(self):
        # ۱.۵۵.۳: سقف طول بارکد ۲۵۶ است؛ رد شدن باید بالای همان سقف باشد (نه ۲۰۰)
        too_long = "X" * (witness_store.BARCODE_MAX_LEN + 1)
        result = self.store.save(sample(part_barcode=too_long))
        self.assertFalse(result["ok"])
        self.assertIn("بارکد", result["message"])

    def test_search_finds_the_barcode(self):
        self.store.save(sample(code="W-1", part_barcode="SN-2601-0042"))
        self.store.save(sample(code="W-2", part_barcode="OTHER-77"))
        self.assertEqual([row["code"] for row in self.store.list("2601")], ["W-1"])

    def test_copy_does_not_clone_the_barcode(self):
        self.store.save(sample(code="W-1", part_barcode="SN-2601-0042"))
        result = self.store.copy(code="W-1")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["sample"]["part_barcode"], "")
        self.assertIn("بارکد قطعه کپی نشد", result["message"])

    def test_old_database_gets_the_column_without_losing_rows(self):
        import sqlite3
        old_db = os.path.join(self.tmp.name, "old.db")
        conn = sqlite3.connect(old_db)
        conn.execute("""CREATE TABLE witness_samples(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL COLLATE NOCASE UNIQUE,
            title TEXT NOT NULL DEFAULT '',
            template TEXT NOT NULL,
            font_px TEXT NOT NULL DEFAULT '',
            offset_x_mm TEXT NOT NULL DEFAULT '0',
            offset_y_mm TEXT NOT NULL DEFAULT '0',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL)""")
        conn.execute("INSERT INTO witness_samples(code, title, template, created_at, updated_at) "
                     "VALUES('OLD-1', 'قدیمی', 'متن', '2025-01-01T00:00:00', "
                     "'2025-01-01T00:00:00')")
        conn.commit()
        conn.close()
        store = witness_store.WitnessStore(old_db)
        row = store.by_code("OLD-1")
        self.assertIsNotNone(row)
        self.assertEqual(row["part_barcode"], "")
        self.assertTrue(store.save(sample(id=row["id"], code="OLD-1",
                                          part_barcode="NEW-1"))["ok"])
        self.assertEqual(store.by_barcode("NEW-1")["code"], "OLD-1")


class TestDefaults(unittest.TestCase):
    def test_default_template_contains_the_sheet_variables(self):
        text = witness_store.default_template()
        for variable in ("{code}", "{title}", "{date}", "{time}", "{user}"):
            self.assertIn(variable, text)

    def test_module_does_not_import_gui(self):
        source = open(os.path.join(CODE_DIR, "witness_store.py"), encoding="utf-8").read()
        for forbidden in ("import tkinter", "import webview", "http.server", "import webbrowser"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
