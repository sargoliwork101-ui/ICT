# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل تنظیمات (ظاهر، چاپ و ابعاد، متن آزمایشی، پشتیبان) — بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `settings_bridge.py` نوشته شدند.

قرارداد: همان چیزهایی که `printer_app.open_settings` ذخیره می‌کرد، با همان
اعتبارسنجی‌ها و همان کلیدهای دیتابیس: `print_font_px` · `test_print_text` ·
`paper_w_mm` · `paper_h_mm` · `preview_canvas_w_mm` · `preview_canvas_h_mm` ·
`theme.set_theme` · `printing.set_custom_paper_size` · `backup.create/inspect/restore`.
"""
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
sys.path.insert(0, CODE_DIR)

import backup          # noqa: E402
import config          # noqa: E402
import main_bridge     # noqa: E402
import printing        # noqa: E402
import settings_bridge  # noqa: E402
import storage         # noqa: E402
import theme           # noqa: E402


class SettingsBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "settings.db")
        self.history = storage.PrintHistory(self.db)
        self.driver_calls = []
        self.patches = [
            mock.patch.object(printing, "list_windows_printers", return_value=["POSTEK"]),
            mock.patch.object(printing, "get_default_printer", return_value="POSTEK"),
            mock.patch.object(printing, "detect_paper_mm", return_value=(40.0, 30.0)),
            mock.patch.object(printing, "set_custom_paper_size",
                              side_effect=lambda name, w, h: self.driver_calls.append((name, w, h)) or 8),
            mock.patch.object(theme, "settings_path",
                              return_value=os.path.join(self.tmp.name, "theme.json")),
        ]
        for p in self.patches:
            p.start()
        theme._current_name_cache = None
        self.main = main_bridge.MainBridge(
            self.history, username="admin", role="admin", code="A-1",
            permissions=["print", "printer", "folder", "templates", "settings", "history"])
        self.main.printer = "POSTEK"
        self.bridge = settings_bridge.SettingsBridge(self.history, self.main)

    def tearDown(self):
        theme._current_name_cache = None
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def payload(self, **over):
        data = {"font_px": "40", "test_text": "TEST\nچاپ آزمایشی",
                "paper_w_mm": "50", "paper_h_mm": "40",
                "canvas_w_mm": "", "canvas_h_mm": ""}
        data.update(over)
        return data


class TestState(SettingsBase):
    def test_state_has_everything_the_window_needs(self):
        data = self.bridge.state()
        self.assertTrue(data["ok"])
        self.assertEqual(data["version"], config.APP_VERSION)
        self.assertEqual(data["db_path"], self.db)
        self.assertEqual(data["printer"], "POSTEK")
        self.assertEqual(data["font_px"], 34)
        self.assertIn("چاپ آزمایشی", data["test_text"])
        self.assertEqual(data["paper"]["detected"], [40.0, 30.0])
        self.assertFalse(data["paper"]["saved"])
        self.assertEqual(data["paper"]["w"], "40")
        self.assertEqual(data["paper"]["h"], "30")
        self.assertEqual(data["canvas"], {"w": "", "h": ""})
        self.assertEqual(data["theme"], theme.DEFAULT_THEME)
        self.assertIn("default_name", data["backup"])

    def test_saved_paper_is_reported_as_saved(self):
        self.history.set_kv("paper_w_mm", "60")
        self.history.set_kv("paper_h_mm", "45")
        paper = self.bridge.state()["paper"]
        self.assertTrue(paper["saved"])
        self.assertEqual((paper["w"], paper["h"]), ("60", "45"))

    def test_theme_list_has_names_labels_swatches_and_css(self):
        themes = self.bridge.state()["themes"]
        self.assertEqual([t["name"] for t in themes], theme.theme_names())
        for item in themes:
            self.assertTrue(item["label"])
            self.assertEqual(len(item["swatches"]), 6)
            for color in item["swatches"]:
                self.assertRegex(color, r"^#[0-9a-f]{6}$")
            self.assertIn("--bg", item["css"])
            self.assertIn("--primary", item["css"])

    def test_state_is_json_safe(self):
        json.dumps(self.bridge.state(), ensure_ascii=False)


class TestThemeMapping(SettingsBase):
    """تم پیش‌فرض باید دقیقاً همان توکن‌های فعلی CSS باشد (ظاهر پذیرفته‌شده عوض نشود)."""

    def test_analyzer_css_matches_stylesheet_tokens(self):
        css = open(os.path.join(UI_DIR, "style.css"), encoding="utf-8").read()
        root = re.search(r":root\s*{([^}]*)}", css, re.S).group(1)
        declared = dict(re.findall(r"(--[a-z-]+)\s*:\s*([^;]+);", root))
        mapping = settings_bridge.ANALYZER_CSS
        for name, value in mapping.items():
            self.assertIn(name, declared, f"توکن {name} در :root نیست")
            self.assertEqual(declared[name].strip(), value, f"توکن {name} با CSS یکی نیست")

    def test_analyzer_css_keeps_analyzer_palette(self):
        mapping = settings_bridge.ANALYZER_CSS
        self.assertEqual(mapping["--bg"], "#0b1120")
        self.assertEqual(mapping["--panel-solid"], "#1e293b")
        self.assertEqual(mapping["--primary"], "#00f2ff")
        self.assertEqual(mapping["--success"], "#00ff99")
        self.assertEqual(mapping["--danger"], "#ff0055")
        self.assertEqual(mapping["--warning"], "#ffcc00")
        self.assertEqual(mapping["--text"], "#f8fafc")
        self.assertEqual(mapping["--muted"], "#94a3b8")
        self.assertEqual(mapping["--deep"], "#0072ff")
        self.assertEqual(mapping["--grad-from"], "#00c6ff")
        self.assertEqual(mapping["--grad-to"], "#0072ff")

    def test_other_themes_derive_from_palette(self):
        item = next(t for t in self.bridge.state()["themes"] if t["name"] == "violet")
        palette = theme.THEMES["violet"]
        self.assertEqual(item["css"]["--bg"], palette["BG"])
        self.assertEqual(item["css"]["--primary"], palette["ACCENT"])
        self.assertEqual(item["css"]["--deep"], palette["ACCENT_DEEP"])
        self.assertEqual(item["css"]["--text"], palette["TEXT"])
        self.assertRegex(item["css"]["--accent-rgb"], r"^\d+,\d+,\d+$")

    def test_every_theme_defines_the_same_tokens(self):
        keys = set(settings_bridge.ANALYZER_CSS)
        for item in self.bridge.state()["themes"]:
            self.assertEqual(set(item["css"]), keys, item["name"])


class TestWatchLimit(SettingsBase):
    """۱.۴۲.۴ — «تعداد اینو بیار توی صفحهٔ تنظیمات»: سقف رویدادهای کارت پایش."""

    def test_state_reports_the_default_fifteen(self):
        self.assertEqual(self.bridge.state()["watch_limit"], 15)

    def test_save_persists_a_new_limit(self):
        payload = dict(self.payload(), watch_limit="30")
        result = self.bridge.save(payload)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("watch_event_limit"), "30")
        self.assertEqual(result["watch_limit"], 30)
        self.assertEqual(self.bridge.state()["watch_limit"], 30)

    def test_persian_digits_are_accepted(self):
        result = self.bridge.save(dict(self.payload(), watch_limit="۲۵"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["watch_limit"], 25)

    def test_empty_means_default(self):
        self.bridge.save(dict(self.payload(), watch_limit="40"))
        result = self.bridge.save(dict(self.payload(), watch_limit=""))
        self.assertEqual(result["watch_limit"], 15)

    def test_payload_without_the_key_keeps_the_saved_value(self):
        """اگر رابطی این کلید را نفرستد، عدد ذخیره‌شده نباید به پیش‌فرض برگردد."""
        self.bridge.save(dict(self.payload(), watch_limit="40"))
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("watch_event_limit"), "40")

    def test_out_of_range_and_junk_are_refused_with_a_persian_message(self):
        for bad in ("3", "101", "abc"):
            result = self.bridge.save(dict(self.payload(), watch_limit=bad))
            self.assertFalse(result["ok"], bad)
            self.assertIn("تعداد رویدادهای نمایش", result["message"])
        self.assertEqual(self.history.get_kv("watch_event_limit", ""), "")


class TestWatchRecursive(SettingsBase):
    """۱.۴۶.۰ — تیک «زیرپوشه‌های این مسیر هم بررسی شوند»."""

    def test_state_reports_off_by_default(self):
        self.assertFalse(self.bridge.state()["watch_recursive"])

    def test_save_turns_it_on_and_asks_for_a_watch_restart(self):
        result = self.bridge.save(dict(self.payload(), watch_recursive=True))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("watch_recursive"), "1")
        self.assertTrue(result["watch_recursive"])
        self.assertTrue(result.get("watch_restart"))
        self.assertIn("زیرپوشه", result["message"])
        self.assertTrue(self.bridge.state()["watch_recursive"])

    def test_turning_it_off_says_so_and_restarts_too(self):
        self.bridge.save(dict(self.payload(), watch_recursive="1"))
        result = self.bridge.save(dict(self.payload(), watch_recursive=""))
        self.assertTrue(result["ok"])
        self.assertFalse(result["watch_recursive"])
        self.assertTrue(result.get("watch_restart"))
        self.assertIn("دیگر زیرپوشه", result["message"])

    def test_payload_without_the_key_keeps_the_saved_value(self):
        self.bridge.save(dict(self.payload(), watch_recursive=True))
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"], result.get("message"))
        self.assertFalse(result.get("watch_restart"))
        self.assertEqual(self.history.get_kv("watch_recursive"), "1")

    def test_unchanged_value_does_not_restart_the_watcher(self):
        result = self.bridge.save(dict(self.payload(), watch_recursive=False))
        self.assertTrue(result["ok"])
        self.assertFalse(result.get("watch_restart"))
        self.assertNotIn("زیرپوشه", result["message"])


class TestSave(SettingsBase):
    def test_save_persists_everything(self):
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("print_font_px"), "40")
        self.assertEqual(self.history.get_kv("test_print_text"), "TEST\nچاپ آزمایشی")
        self.assertEqual(self.history.get_kv("paper_w_mm"), "50")
        self.assertEqual(self.history.get_kv("paper_h_mm"), "40")
        self.assertEqual(self.history.get_kv("preview_canvas_w_mm"), "")
        self.assertEqual(self.history.get_kv("preview_canvas_h_mm"), "")
        self.assertEqual(result["font_px"], 40)
        self.assertIn("50×40", result["message"])

    def test_save_applies_paper_size_to_driver(self):
        self.bridge.save(self.payload())
        self.assertEqual(self.driver_calls, [("POSTEK", 50.0, 40.0)])
        self.assertTrue(self.bridge.state()["paper"]["saved"])

    def test_driver_failure_does_not_lose_settings(self):
        printing.set_custom_paper_size.side_effect = RuntimeError("denied")
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"])
        self.assertEqual(self.history.get_kv("paper_w_mm"), "50")
        self.assertIn("denied", result["message"])

    def test_save_without_printer_only_stores(self):
        self.main.printer = ""
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"])
        self.assertEqual(self.driver_calls, [])

    def test_invalid_font_is_rejected_and_nothing_is_written(self):
        for bad in ("5", "121", "abc", ""):
            result = self.bridge.save(self.payload(font_px=bad))
            self.assertFalse(result["ok"], bad)
            self.assertEqual(self.history.get_kv("print_font_px", ""), "")

    def test_empty_test_text_is_rejected(self):
        result = self.bridge.save(self.payload(test_text="   "))
        self.assertFalse(result["ok"])
        self.assertEqual(self.history.get_kv("test_print_text", ""), "")

    def test_invalid_dimensions_are_rejected(self):
        for bad in ("4", "301", "abc"):
            self.assertFalse(self.bridge.save(self.payload(paper_w_mm=bad))["ok"], bad)
            self.assertFalse(self.bridge.save(self.payload(paper_h_mm=bad))["ok"], bad)
        self.assertEqual(self.history.get_kv("paper_w_mm", ""), "")

    def test_persian_digits_and_decimal_comma_are_accepted(self):
        result = self.bridge.save(self.payload(paper_w_mm="۵۰", paper_h_mm="40,5"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("paper_h_mm"), "40.5")

    def test_canvas_smaller_than_minimum_is_raised(self):
        result = self.bridge.save(self.payload(canvas_w_mm="55", canvas_h_mm="45"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.history.get_kv("preview_canvas_w_mm"), "70")
        self.assertEqual(self.history.get_kv("preview_canvas_h_mm"), "60")

    def test_canvas_is_kept_when_valid(self):
        self.bridge.save(self.payload(canvas_w_mm="90", canvas_h_mm="80"))
        self.assertEqual(self.history.get_kv("preview_canvas_w_mm"), "90")
        self.assertEqual(self.history.get_kv("preview_canvas_h_mm"), "80")

    def test_theme_change_is_persisted(self):
        result = self.bridge.save(self.payload(theme="violet"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["theme"], "violet")
        self.assertEqual(theme.load_saved_name(), "violet")

    def test_unknown_theme_is_rejected(self):
        result = self.bridge.save(self.payload(theme="rainbow"))
        self.assertFalse(result["ok"])
        self.assertIn("rainbow", result["message"])
        self.assertEqual(theme.load_saved_name(), theme.DEFAULT_THEME)

    def test_unchanged_theme_is_not_rewritten(self):
        self.bridge.save(self.payload(theme="violet"))
        os.remove(theme.settings_path())
        self.bridge.save(self.payload(theme="violet"))
        self.assertFalse(os.path.exists(theme.settings_path()))

    def test_non_dict_payload_is_refused(self):
        self.assertFalse(self.bridge.save(None)["ok"])


class TestCanvasHint(SettingsBase):
    def test_hint_reports_minimum_and_room(self):
        data = self.bridge.canvas_hint("40", "30", "", "")
        self.assertTrue(data["ok"])
        self.assertEqual((data["min_w"], data["min_h"]), (60.0, 50.0))
        self.assertEqual((data["canvas_w"], data["canvas_h"]), (60.0, 50.0))
        self.assertEqual(data["room_x"], 10.0)
        self.assertIn("حداقل", data["message"])

    def test_hint_raises_small_canvas(self):
        data = self.bridge.canvas_hint("40", "30", "45", "45")
        self.assertEqual((data["canvas_w"], data["canvas_h"]), (60.0, 50.0))

    def test_hint_with_invalid_label_is_not_ok(self):
        self.assertFalse(self.bridge.canvas_hint("", "", "", "")["ok"])


class TestBackup(SettingsBase):
    def test_create_inspect_restore_round_trip(self):
        self.history.set_kv("folder", "D:/reports")
        self.history.record_event("U-1", "b.txt", "PASS", "printed", "POSTEK")
        dest = os.path.join(self.tmp.name, "backup.db")
        created = self.bridge.backup_create(dest)
        self.assertTrue(created["ok"], created.get("message"))
        self.assertTrue(created["summary"])
        self.assertEqual(created["history"], 1)

        self.history.set_kv("folder", "D:/other")
        info = self.bridge.backup_inspect(dest)
        self.assertTrue(info["ok"])
        self.assertEqual(info["settings"], created["settings"])

        restored = self.bridge.backup_restore(dest)
        self.assertTrue(restored["ok"], restored.get("message"))
        self.assertEqual(self.history.get_kv("folder"), "D:/reports")
        self.assertTrue(restored.get("safety_path"))

    def test_theme_restore_warning_is_exposed(self):
        dest = os.path.join(self.tmp.name, "backup.db")
        self.assertTrue(self.bridge.backup_create(dest)["ok"])
        with mock.patch.object(theme, 'set_theme', side_effect=OSError('read only')):
            result = self.bridge.backup_restore(dest)
        self.assertTrue(result['ok'])
        self.assertIn('تم', result['message'])
        self.assertTrue(result['theme_warning'])

    def test_restore_rejects_foreign_file(self):
        foreign = os.path.join(self.tmp.name, "foreign.db")
        with open(foreign, "wb") as fh:
            fh.write(b"not a database")
        result = self.bridge.backup_restore(foreign)
        self.assertFalse(result["ok"])
        self.assertEqual(self.history.get_kv("folder", ""), "")

    def test_inspect_missing_file(self):
        self.assertFalse(self.bridge.backup_inspect(os.path.join(self.tmp.name, "nope.db"))["ok"])

    def test_default_name_matches_backup_module(self):
        self.assertRegex(self.bridge.backup_default_name(), r"^ict_printer_backup_\d{8}_\d{6}\.db$")
        self.assertEqual(self.bridge.backup_default_name(), backup.default_name())


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):
        src = open(os.path.join(CODE_DIR, "settings_bridge.py"), encoding="utf-8").read()
        for banned in ("import tkinter", "import webview", "http.server"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل تنظیمات باشد")



class TestStatsPeriodSetting147(SettingsBase):
    """۱.۴۷.۰ — «بازه‌اش (تعداد روز شمارش کارت آمار) در تنظیمات باشد»."""

    def test_state_exposes_period_and_choices(self):
        data = self.bridge.state()
        self.assertEqual(data["stats_period"], 1)
        values = [item["value"] for item in data["stats_periods"]]
        self.assertEqual(values, [1, 7, 30, 0])
        for item in data["stats_periods"]:
            self.assertTrue(item["label"])

    def test_saving_period_sticks_and_changes_the_note(self):
        result = self.bridge.save(self.payload(stats_period="7"))
        self.assertTrue(result["ok"])
        self.assertEqual(self.history.period_days(), 7)
        self.assertEqual(self.bridge.state()["stats_period"], 7)
        self.assertIn(storage.period_label(7), result["message"])

    def test_bad_period_falls_back_to_default(self):
        # فیلد در صفحه `select` است؛ اگر چیزی جز ۱/۷/۳۰/همیشه فرستاده شود، پیش‌فرض ۱
        self.history.set_period_days(30)
        result = self.bridge.save(self.payload(stats_period="خالی"))
        self.assertTrue(result["ok"])
        self.assertEqual(self.history.period_days(), 1)
        self.assertEqual(self.bridge.state()["stats_period"], 1)

    def test_period_is_optional_in_the_payload(self):
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"])
        self.assertEqual(self.history.period_days(), 1)
        self.assertEqual(result["stats_period"], 1)


class AdminTokenSettingsTest(SettingsBase):
    """۱.۶۶.۱۳۴: روش ورود ادمین با کد گوشی — از مسیر واقعیِ تنظیمات."""

    def test_default_is_off_and_app_behaves_as_before(self):
        data = self.bridge.state()
        self.assertIn("admin_token", data)
        self.assertEqual("off", data["admin_token"]["mode"])
        self.assertFalse(data["admin_token"]["enabled"])
        self.assertFalse(data["admin_token"]["token_only"])

    def test_saving_both_methods(self):
        result = self.bridge.save(self.payload(admin_token_mode="both"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual("both", self.bridge.state()["admin_token"]["mode"])
        self.assertTrue(self.bridge.state()["admin_token"]["enabled"])
        self.assertFalse(self.bridge.state()["admin_token"]["token_only"])

    def test_saving_token_only(self):
        result = self.bridge.save(self.payload(admin_token_mode="only"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(self.bridge.state()["admin_token"]["token_only"])

    def test_token_only_is_refused_without_key(self):
        """۱.۶۶.۱۳۶: بدون کلید، حالت «فقط کد گوشی» ذخیره نمی‌شود (خطر قفل‌شدن)."""
        import token_bridge
        with mock.patch.object(token_bridge, "has_key", return_value=False), \
             mock.patch.object(token_bridge, "read_key", return_value=""), \
             mock.patch.object(token_bridge, "key_path", return_value=None):
            result = self.bridge.save(self.payload(admin_token_mode="only"))
            self.assertFalse(result["ok"])
            self.assertIn("admin_key.txt", result["message"])
            self.assertEqual("off", self.bridge.state()["admin_token"]["mode"])
            allowed = self.bridge.save(self.payload(admin_token_mode="both"))
            self.assertTrue(allowed["ok"], allowed.get("message"))

    def test_saving_token_mode_needs_the_admin_role(self):
        """۱.۶۶.۱۳۸: نقشِ غیرادمین نمی‌تواند روشِ ورود ادمین را عوض کند."""
        result = self.bridge.save(self.payload(admin_token_mode="both"), role="operator")
        self.assertFalse(result["ok"])
        self.assertIn("ادمین", result["message"])
        self.assertEqual("off", self.bridge.state()["admin_token"]["mode"])
        allowed = self.bridge.save(self.payload(admin_token_mode="both"), role="admin")
        self.assertTrue(allowed["ok"], allowed.get("message"))
        self.assertEqual("both", self.bridge.state()["admin_token"]["mode"])

    def test_back_to_off(self):
        self.bridge.save(self.payload(admin_token_mode="both"))
        result = self.bridge.save(self.payload(admin_token_mode="off"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual("off", self.bridge.state()["admin_token"]["mode"])

    def test_unknown_mode_is_rejected_not_saved(self):
        self.bridge.save(self.payload(admin_token_mode="both"))
        result = self.bridge.save(self.payload(admin_token_mode="چیزی دیگر"))
        self.assertFalse(result["ok"])
        self.assertEqual("both", self.bridge.state()["admin_token"]["mode"])

    def test_option_is_optional_in_the_payload(self):
        # نبودِ کلید یعنی «دست نزن» — رابط قدیمی هم بتواند ذخیره کند
        self.bridge.save(self.payload(admin_token_mode="both"))
        result = self.bridge.save(self.payload())
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual("both", self.bridge.state()["admin_token"]["mode"])


if __name__ == "__main__":
    unittest.main()
