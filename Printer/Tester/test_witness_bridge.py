# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل «نمونه‌های شاهد» — بدون tkinter، بدون پرینتر واقعی
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `witness_bridge.py` نوشته شدند.

قرارداد:
- برگهٔ هر کد شاهد **یونیک** است: متن، فونت و جایگاه X/Y خودش.
- متغیرهای برگه: `{code}` · `{title}` · `{date}` · `{time}` · `{user}` · `{username}`
  (متغیر ناشناخته دست‌نخورده می‌ماند — بدون eval).
- هر چاپ یک رویداد «چاپ شاهد» (`result="witness"`) در تاریخچهٔ محلی می‌گذارد؛
  ضدتکرار روی برگهٔ شاهد اعمال **نمی‌شود** (یک کد هر چند بار لازم شد چاپ می‌شود).
- کلید کلی `witness_enabled` در تنظیمات، همهٔ متدها را می‌بندد.
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import main_bridge    # noqa: E402
import printing       # noqa: E402
import storage        # noqa: E402
import witness_bridge  # noqa: E402
import witness_store   # noqa: E402


class FakePrinterModule:
    """جایگزین `printing.print_label` — هیچ چاپ واقعی انجام نمی‌شود."""

    def __init__(self, fail_with=None):
        self.calls = []
        self.fail_with = fail_with

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer",
                    offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                    paper_width_mm=None, paper_height_mm=None, style=None, **kwargs):
        if self.fail_with is not None:
            raise RuntimeError(str(self.fail_with))
        self.calls.append({
            "printer": printer_name, "text": text, "box": bool(box), "job_name": job_name,
            "offset_x_mm": offset_x_mm, "offset_y_mm": offset_y_mm,
            "font_height_px": font_height_px,
            "paper_width_mm": paper_width_mm, "paper_height_mm": paper_height_mm,
        })
        return None


class BridgeBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "witness.db")
        self.history = storage.PrintHistory(self.db)
        self.main = main_bridge.MainBridge(self.history, username="ali", role="admin",
                                           code="T-11", permissions=["print"])
        self.main.printer = "POSTEK"
        self.store = witness_store.WitnessStore(self.db)
        self.printer = FakePrinterModule()
        self.bridge = witness_bridge.WitnessBridge(self.store, self.main,
                                                  printer_module=self.printer)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, **overrides):
        data = {"code": "W-001", "title": "نمونهٔ مرجع", "font_px": "28",
                "offset_x_mm": "1.5", "offset_y_mm": "-2",
                "template": "نمونهٔ شاهد\nکد: {code}\n{title}\nتاریخ: {date}"}
        data.update(overrides)
        return self.store.save(data)


class TestState(BridgeBase):
    def test_state_has_everything_the_page_needs(self):
        data = self.bridge.state()
        self.assertTrue(data["ok"])
        for key in ("enabled", "printer", "rows", "count", "total", "variables",
                    "default_template", "font_px"):
            self.assertIn(key, data)
        self.assertTrue(data["enabled"])
        self.assertEqual(data["printer"], "POSTEK")
        self.assertEqual(data["font_px"], 34)
        self.assertIn("{code}", data["variables"])
        self.assertIn("{title}", data["variables"])

    def test_rows_are_decorated_for_display(self):
        self.add()
        row = self.bridge.list("")["rows"][0]
        self.assertIn("updated_text", row)
        self.assertIn("offset_text", row)
        self.assertRegex(row["updated_text"], r"^[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2}")

    def test_payload_is_json_safe(self):
        self.add()
        json.dumps(self.bridge.list(""), ensure_ascii=False)


class TestListAndSearch(BridgeBase):
    def test_list_returns_saved_codes(self):
        self.add(code="W-1")
        self.add(code="W-2")
        data = self.bridge.list("")
        self.assertEqual([row["code"] for row in data["rows"]], ["W-1", "W-2"])
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["total"], 2)

    def test_search_filters(self):
        self.add(code="W-1", title="خط دو")
        self.add(code="W-2", title="خط سه")
        self.assertEqual([row["code"] for row in self.bridge.list("خط سه")["rows"]], ["W-2"])


class TestSaveAndDelete(BridgeBase):
    def test_save_validates_before_writing(self):
        result = self.bridge.save({"code": "", "template": "x"})
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])
        self.assertEqual(self.store.count(), 0)

    def test_save_and_delete_round_trip(self):
        created = self.bridge.save({"code": "W-9", "title": "تازه", "template": "کد {code}"})
        self.assertTrue(created["ok"], created.get("message"))
        sample_id = self.store.by_code("W-9")["id"]
        deleted = self.bridge.delete(sample_id)
        self.assertTrue(deleted["ok"], deleted.get("message"))
        self.assertEqual(self.store.count(), 0)


class TestIdentityFallback(BridgeBase):
    """۱.۴۲.۵ — ردیفِ هدف حتی اگر «شناسه» نیامده باشد با «کد» پیدا می‌شود."""

    def test_save_without_id_updates_the_named_code(self):
        self.add(code="123111", title="اول")
        self.add(code="123222", title="دوم")
        result = self.bridge.save({"code": "123222", "title": "دوم — ویرایش‌شده",
                                   "template": "متن تازه", "sample_code": "123222"})
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.store.count(), 2)
        self.assertEqual(self.store.by_code("123222")["title"], "دوم — ویرایش‌شده")
        self.assertEqual(self.store.by_code("123111")["title"], "اول")
        self.assertEqual(result["sample"]["code"], "123222")

    def test_delete_and_print_accept_a_code(self):
        self.add(code="W-5")
        printed = self.bridge.print_sheet(None, "W-5")
        self.assertTrue(printed["ok"], printed.get("message"))
        self.assertEqual(len(self.printer.calls), 1)
        removed = self.bridge.delete(None, "W-5")
        self.assertTrue(removed["ok"], removed.get("message"))
        self.assertEqual(self.store.count(), 0)

    def test_rows_carry_a_numeric_id(self):
        self.add(code="W-6")
        row = self.bridge.list()["rows"][0]
        self.assertIsInstance(row["id"], int)
        self.assertEqual(row["code"], "W-6")


class TestFontOfOneSheet(BridgeBase):
    """۱.۴۳.۱ — فونت برگهٔ همین کد (از پنجرهٔ پیش‌نمایش یا فرم)."""

    def test_set_font_changes_only_the_target_code(self):
        first = self.add(code="A", font_px="20")["sample"]
        self.add(code="B", font_px="30")
        result = self.bridge.set_font(first["id"], "", "44")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.bridge.store.get(first["id"])["font_px"], "44")
        self.assertEqual(self.bridge.store.by_code("B")["font_px"], "30")

    def test_set_font_by_code_and_empty_means_auto(self):
        self.add(code="900", font_px="30")
        self.assertTrue(self.bridge.set_font(None, "900", "")["ok"])
        self.assertEqual(self.bridge.store.by_code("900")["font_px"], "")

    def test_set_font_rejects_unknown_code(self):
        result = self.bridge.set_font(None, "nope", "20")
        self.assertFalse(result["ok"])
        self.assertIn("پیدا نشد", result["message"])

    def test_disabled_switch_saves_nothing(self):
        created = self.add(code="A", font_px="20")["sample"]
        import witness_bridge
        witness_bridge.set_enabled(self.main.history, False)
        try:
            result = self.bridge.set_font(created["id"], "", "44")
        finally:
            witness_bridge.set_enabled(self.main.history, True)
        self.assertFalse(result["ok"])
        self.assertEqual(self.bridge.store.get(created["id"])["font_px"], "20")


class TestCopyAndGeometry(BridgeBase):
    """۱.۴۳.۰ — کپی کد شاهد و جایگاه/متن همان برگه."""

    def test_copy_creates_a_new_code_with_the_same_sheet(self):
        created = self.add(code="123111", title="مرجع", font_px="40",
                           offset_x_mm="2", offset_y_mm="-3")
        result = self.bridge.copy(created["sample"]["id"])
        self.assertTrue(result["ok"], result.get("message"))
        clone = result["sample"]
        self.assertEqual(clone["code"], "123111-2")
        self.assertEqual(clone["title"], "مرجع")
        self.assertEqual(clone["font_px"], "40")
        self.assertEqual((clone["offset_x_mm"], clone["offset_y_mm"]), ("2", "-3"))
        self.assertIn("کپی", result["message"])
        self.assertEqual(self.store.count(), 2)

    def test_copy_by_code_and_unknown_code(self):
        self.add(code="W-1")
        self.assertTrue(self.bridge.copy(None, "W-1")["ok"])
        self.assertFalse(self.bridge.copy(None, "nope")["ok"])

    def test_sheet_text_and_font_come_from_the_same_code(self):
        sample = self.add(code="123111", title="خط دو", font_px="30")["sample"]
        text = self.bridge.sheet_text(sample)
        self.assertIn("123111", text)
        self.assertIn("خط دو", text)
        self.assertEqual(self.bridge.sheet_font(sample), 30)
        override = self.bridge.sheet_text(sample, "روی صفحه {code}")
        self.assertEqual(override.strip(), "روی صفحه 123111")

    def test_set_offsets_saves_only_that_code(self):
        first = self.add(code="A")["sample"]
        self.add(code="B", offset_x_mm="5", offset_y_mm="6")
        result = self.bridge.set_offsets(first["id"], "", 1.5, -2.5)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertIn("جایگاه", result["message"])
        row = self.store.get(first["id"])
        self.assertEqual((row["offset_x_mm"], row["offset_y_mm"]), ("1.5", "-2.5"))
        other = self.store.by_code("B")
        self.assertEqual((other["offset_x_mm"], other["offset_y_mm"]), ("5", "6"))

    def test_switch_off_closes_copy_and_offsets_too(self):
        sample = self.add(code="A")["sample"]
        witness_bridge.set_enabled(self.history, False)
        self.assertFalse(self.bridge.copy(sample["id"])["ok"])
        self.assertFalse(self.bridge.set_offsets(sample["id"], "", 1, 1)["ok"])
        witness_bridge.set_enabled(self.history, True)
        self.assertTrue(self.bridge.copy(sample["id"])["ok"])


class TestPrintSheet(BridgeBase):
    def test_print_uses_the_codes_own_text_font_and_position(self):
        self.add(code="W-001", font_px="28", offset_x_mm="1.5", offset_y_mm="-2")
        sample_id = self.store.by_code("W-001")["id"]
        result = self.bridge.print_sheet(sample_id)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(len(self.printer.calls), 1)
        call = self.printer.calls[0]
        self.assertEqual(call["printer"], "POSTEK")
        self.assertEqual(call["font_height_px"], 28)
        self.assertEqual(call["offset_x_mm"], 1.5)
        self.assertEqual(call["offset_y_mm"], -2)
        self.assertFalse(call["box"], "برگهٔ شاهد کادر PASS ندارد")
        self.assertIn("W-001", call["text"])
        self.assertIn("نمونهٔ مرجع", call["text"])
        self.assertIn("W-001", call["job_name"])

    def test_each_code_prints_its_own_sheet(self):
        self.add(code="A", template="برگهٔ آلفا {code}")
        self.add(code="B", template="برگهٔ بتا {code}")
        self.bridge.print_sheet(self.store.by_code("A")["id"])
        self.bridge.print_sheet(self.store.by_code("B")["id"])
        first, second = self.printer.calls[0]["text"], self.printer.calls[1]["text"]
        self.assertIn("آلفا", first)
        self.assertNotIn("بتا", first)
        self.assertIn("بتا", second)

    def test_empty_font_falls_back_to_the_app_font(self):
        self.add(font_px="")
        self.bridge.print_sheet(self.store.by_code("W-001")["id"])
        self.assertEqual(self.printer.calls[0]["font_height_px"], 34)

    def test_unknown_variables_are_left_untouched(self):
        self.add(template="{code} و {unknown_var}")
        self.bridge.print_sheet(self.store.by_code("W-001")["id"])
        self.assertIn("{unknown_var}", self.printer.calls[0]["text"])

    def test_default_template_renders_code_and_title(self):
        self.add(template=witness_store.default_template())
        self.bridge.print_sheet(self.store.by_code("W-001")["id"])
        text = self.printer.calls[0]["text"]
        self.assertIn("W-001", text)
        self.assertIn("نمونهٔ مرجع", text)
        self.assertNotIn("{code}", text)

    def test_print_is_recorded_as_a_witness_event(self):
        self.add(code="W-555")
        self.bridge.print_sheet(self.store.by_code("W-555")["id"])
        rows = self.history.history()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["result"], "witness")
        self.assertEqual(rows[0]["status"], "WITNESS")
        self.assertIn("W-555", rows[0]["unique_id"])

    def test_no_dedup_for_witness_codes(self):
        """برگهٔ شاهد تکرار نمی‌شود تا قفل شود — هر بار که خواستید چاپ می‌شود."""
        self.add(code="W-1")
        sample_id = self.store.by_code("W-1")["id"]
        self.assertTrue(self.bridge.print_sheet(sample_id)["ok"])
        self.assertTrue(self.bridge.print_sheet(sample_id)["ok"])
        self.assertEqual(len(self.printer.calls), 2)
        self.assertEqual(len(self.history.history()), 2)

    def test_failed_print_is_not_recorded_as_printed(self):
        self.add(code="W-1")
        self.printer.fail_with = "کاغذ تمام شد"
        result = self.bridge.print_sheet(self.store.by_code("W-1")["id"])
        self.assertFalse(result["ok"])
        self.assertIn("کاغذ تمام شد", result["message"])
        self.assertEqual(self.history.history(), [])

    def test_without_printer_it_says_so(self):
        self.add()
        self.main.printer = ""
        result = self.bridge.print_sheet(self.store.by_code("W-001")["id"])
        self.assertFalse(result["ok"])
        self.assertIn("پرینتر", result["message"])

    def test_unknown_code_fails_cleanly(self):
        result = self.bridge.print_sheet(4242)
        self.assertFalse(result["ok"])
        self.assertIn("پیدا نشد", result["message"])
        self.assertEqual(self.printer.calls, [])


class TestPartBarcode(BridgeBase):
    """۱.۴۴.۰: «بارکد قطعه» در پل — ذخیره، پیدا کردن با بارکدخوان، و {barcode} در برگه."""

    def test_list_exposes_the_barcode_for_the_table(self):
        self.add(code="W-1", part_barcode="SN-2601-0042")
        row = self.bridge.list("")["rows"][0]
        self.assertEqual(row["barcode"], "SN-2601-0042")
        self.assertEqual(row["barcode_text"], "SN-2601-0042")

    def test_empty_barcode_shows_a_dash(self):
        self.add(code="W-1")
        self.assertEqual(self.bridge.list("")["rows"][0]["barcode_text"], "—")

    def test_by_barcode_finds_the_sample(self):
        self.add(code="W-1", part_barcode="SN-2601-0042")
        data = self.bridge.by_barcode(" sn-2601-0042\r\n")
        self.assertTrue(data["ok"], data.get("message"))
        self.assertEqual(data["sample"]["code"], "W-1")

    def test_by_barcode_reports_unknown_values(self):
        data = self.bridge.by_barcode("NOPE-1")
        self.assertFalse(data["ok"])
        self.assertIn("پیدا نشد", data["message"])
        self.assertFalse(self.bridge.by_barcode("")["ok"])

    def test_set_barcode_touches_only_that_row(self):
        self.add(code="W-1")
        self.add(code="W-2")
        result = self.bridge.set_barcode(code="W-1", barcode="A-7")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["sample"]["part_barcode"], "A-7")
        self.assertEqual(self.store.by_code("W-2")["part_barcode"], "")

    def test_set_barcode_warns_about_another_owner(self):
        self.add(code="W-1", part_barcode="A-7")
        self.add(code="W-2")
        result = self.bridge.set_barcode(code="W-2", barcode="A-7")
        self.assertTrue(result["ok"])
        self.assertEqual(result["conflict"], "W-1")
        self.assertIn("W-1", result["message"])

    def test_save_warns_when_the_barcode_is_already_used(self):
        self.add(code="W-1", part_barcode="A-7")
        result = self.bridge.save({"code": "W-2", "template": "x", "part_barcode": "A-7"})
        self.assertTrue(result["ok"], result.get("message"))
        self.assertIn("W-1", result["message"])

    def test_sheet_can_render_the_barcode(self):
        self.add(code="W-1", part_barcode="SN-2601-0042", template="B={barcode}")
        sample = self.store.by_code("W-1")
        self.assertEqual(self.bridge.sheet_text(sample), "B=SN-2601-0042")

    def test_barcode_is_a_known_sheet_variable(self):
        self.assertIn("{barcode}", witness_bridge.SHEET_VARIABLES)

    def test_barcode_methods_respect_the_global_switch(self):
        self.add(code="W-1", part_barcode="A-7")
        witness_bridge.set_enabled(self.history, False)
        for result in (self.bridge.by_barcode("A-7"), self.bridge.set_barcode(code="W-1",
                                                                             barcode="B-8")):
            self.assertFalse(result["ok"])
            self.assertTrue(result.get("disabled"))


class TestGlobalSwitch(BridgeBase):
    def test_enabled_by_default(self):
        self.assertTrue(witness_bridge.is_enabled(self.history))
        self.assertTrue(self.bridge.state()["enabled"])

    def test_switch_off_closes_every_method(self):
        witness_bridge.set_enabled(self.history, False)
        self.assertFalse(witness_bridge.is_enabled(self.history))
        self.add(code="W-1")
        sample_id = self.store.by_code("W-1")["id"]
        for call in (lambda: self.bridge.list(""),
                     lambda: self.bridge.save({"code": "X", "template": "y"}),
                     lambda: self.bridge.print_sheet(sample_id),
                     lambda: self.bridge.delete(sample_id)):
            result = call()
            self.assertFalse(result["ok"])
            self.assertTrue(result.get("disabled"))
            self.assertIn("خاموش", result["message"])
        self.assertEqual(self.printer.calls, [])
        self.assertEqual(self.store.count(), 1)      # هیچ چیز حذف/عوض نشد

    def test_switch_back_on_works_again(self):
        witness_bridge.set_enabled(self.history, False)
        witness_bridge.set_enabled(self.history, True)
        self.assertTrue(self.bridge.list("")["ok"])

    def test_switch_accepts_text_values(self):
        for raw in ("0", "off", "false", "no"):
            self.history.set_kv(witness_bridge.ENABLED_KEY, raw)
            self.assertFalse(witness_bridge.is_enabled(self.history), raw)
        for raw in ("1", "on", "true", ""):
            self.history.set_kv(witness_bridge.ENABLED_KEY, raw)
            self.assertTrue(witness_bridge.is_enabled(self.history), raw)


class TestPurity(unittest.TestCase):
    def test_bridge_has_no_gui_dependency(self):
        for name in ("witness_bridge.py", "witness_store.py"):
            source = open(os.path.join(CODE_DIR, name), encoding="utf-8").read()
            for forbidden in ("import tkinter", "import webview", "http.server", "import webbrowser"):
                self.assertNotIn(forbidden, source, f"{name}: {forbidden}")

    def test_sheet_variables_are_known_to_the_renderer(self):
        for name in ("code", "title"):
            self.assertIn("{%s}" % name, witness_bridge.SHEET_VARIABLES)


if __name__ == "__main__":
    unittest.main(verbosity=2)
