# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست API یکپارچهٔ رابط تازه (نشست + مجوزها + همهٔ پل‌ها) — بدون webview
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `desktop_api.py` نوشته شدند.

قرارداد کلیدی:
  ۱) تا وقتی کاربر وارد نشده، **هیچ** متدی جز متدهای نشست کار نمی‌کند.
  ۲) هر متد مجوز خودش را از `permissions` می‌گیرد (همان قفل‌های `_apply_role` در Tk).
  ۳) ورود/خروج، پایش خودکار را شروع/متوقف می‌کند و رویداد خروج را ثبت می‌کند.
  ۴) بازگردانی پشتیبان، نشست را می‌بندد تا کاربر با دیتابیس تازه دوباره وارد شود.
  ۵) هیچ tkinter/webview/سروری در این لایه نیست؛ دیالوگ‌های بومی تزریقی‌اند.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, HERE)
sys.path.insert(0, CODE_DIR)

import helpers        # noqa: E402
import auth           # noqa: E402
import desktop_api    # noqa: E402
import permissions as perms  # noqa: E402
import printing       # noqa: E402
import theme          # noqa: E402


class FakeWatcher:
    instances = []

    def __init__(self, folder, on_ready=None, **_kw):
        self.folder = folder
        self.on_ready = on_ready
        self.kwargs = dict(_kw)            # ۱.۴۶.۰: برای بررسی رسیدن تیک زیرپوشه‌ها
        self.marked = False
        self.started = False
        self.stopped = False
        FakeWatcher.instances.append(self)

    def mark_existing(self):
        self.marked = True

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def deliver(self, path):
        self.on_ready(path)


class FakePrinter:
    def __init__(self):
        self.calls = []

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer",
                    offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                    paper_width_mm=None, paper_height_mm=None, style=None, **kwargs):
        self.calls.append({"printer": printer_name, "text": text, "box": bool(box),
                           "offset": (offset_x_mm, offset_y_mm),
                           "font": font_height_px, "job": job_name})


class ApiBase(unittest.TestCase):
    def setUp(self):
        FakeWatcher.instances.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "app.db")
        self.folder = os.path.join(self.tmp.name, "reports")
        os.makedirs(self.folder)
        self.printer = FakePrinter()
        self.saved_to = []
        self.opened = []
        self.patches = [
            mock.patch.object(printing, "list_windows_printers",
                              return_value=["POSTEK", "PDF Printer"]),
            mock.patch.object(printing, "get_default_printer", return_value="POSTEK"),
            mock.patch.object(printing, "detect_paper_mm", return_value=(40.0, 30.0)),
            mock.patch.object(printing, "get_physical_caps", return_value=None),
            mock.patch.object(printing, "get_devmode_summary", return_value=[("فرم", "A4")]),
            mock.patch.object(printing, "list_forms", return_value=["A4"]),
            mock.patch.object(printing, "set_custom_paper_size", return_value=8),
            mock.patch.object(theme, "settings_path",
                              return_value=os.path.join(self.tmp.name, "theme.json")),
        ]
        for p in self.patches:
            p.start()
        theme._current_name_cache = None
        self.api = self.make_api()

    def tearDown(self):
        theme._current_name_cache = None
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def fake_open_picker(self, extension="", directory=""):
        """جایگزین دیالوگ «انتخاب فایل»: مثل کاربری که آخرین پشتیبانِ ساخته‌شده را
        انتخاب می‌کند، آن را به نامی که دیالوگ برمی‌گرداند کپی می‌کند.

        (دیالوگ واقعی همیشه یک فایلِ موجود برمی‌گرداند؛ فایلِ ناموجود پشتیبانِ معتبری نیست.)
        """
        self.opened.append(extension)
        chosen = os.path.join(self.tmp.name, "chosen" + (extension or ""))
        for name in reversed(self.saved_to):
            source = os.path.join(self.tmp.name, name)
            if name.endswith(extension or "") and os.path.isfile(source):
                shutil.copyfile(source, chosen)
                break
        return chosen

    def make_api(self, **over):
        options = dict(
            db_path=self.db,
            folder_picker=lambda: self.folder,
            save_picker=lambda default_name="", extension="", directory="": (
                self.saved_to.append(default_name) or
                os.path.join(self.tmp.name, default_name or "out" + extension)),
            open_picker=self.fake_open_picker,
            printer_module=self.printer,
            watcher_factory=lambda folder, on_ready=None, **kw: FakeWatcher(folder, on_ready, **kw),
        )
        options.update(over)
        return desktop_api.DesktopApi(**options)

    def login(self, username="admin", password="admin"):
        result = self.api.login(username, password)
        self.assertTrue(result["ok"], result.get("message"))
        return result


class TestSession(ApiBase):
    def test_starts_unauthenticated(self):
        state = self.api.app_state()
        self.assertTrue(state["ok"])
        self.assertTrue(state["login_required"])
        self.assertFalse(state["authenticated"])
        self.assertIsNone(state["user"])
        self.assertEqual(state["can"], {})
        self.assertIn("theme_css", state)
        self.assertEqual(state["theme"], theme.DEFAULT_THEME)

    def test_everything_is_refused_before_login(self):
        for name, args in (("print_state", ()), ("history_list", ()), ("settings_state", ()),
                           ("snapshot", ()), ("watch_status", ()), ("position_preview", ()),
                           ("driver_summary", ()), ("login_log", ()), ("export_csv", ())):
            result = getattr(self.api, name)(*args)
            self.assertFalse(result["ok"], name)
            self.assertTrue(result.get("auth_required"), name)

    def test_login_opens_the_session(self):
        result = self.login()
        self.assertEqual(result["user"]["username"], "admin")
        self.assertTrue(result["state"]["authenticated"])
        self.assertEqual(sorted(result["state"]["can"]), sorted(perms.KEYS))
        self.assertEqual(result["state"]["user"]["role"], "admin")
        self.assertTrue(self.api.print_state()["ok"])

    def test_wrong_password_keeps_session_closed(self):
        result = self.api.login("admin", "nope")
        self.assertFalse(result["ok"])
        self.assertFalse(self.api.app_state()["authenticated"])
        self.assertTrue(self.api.print_state().get("auth_required"))

    def test_logout_closes_the_session(self):
        self.login()
        result = self.api.logout()
        self.assertTrue(result["ok"])
        self.assertFalse(result["state"]["authenticated"])
        self.assertTrue(self.api.print_state().get("auth_required"))
        events = auth.UserStore(self.db).list_events(limit=20)
        self.assertTrue(any(e["action"] == "logout" for e in events))

    def test_login_after_logout_switches_user(self):
        self.login()
        self.api.logout()
        result = self.login("operator", "operator")
        self.assertEqual(result["user"]["username"], "operator")
        self.assertEqual(sorted(result["state"]["can"]), sorted(perms.DEFAULT_OPERATOR))

    def test_login_can_be_disabled_like_tk(self):
        api = self.make_api(login_required=False)
        state = api.app_state()
        self.assertFalse(state["login_required"])
        self.assertTrue(state["authenticated"])
        self.assertEqual(state["user"]["username"], "admin")

    def test_own_password_change(self):
        self.login("operator", "operator")
        bad = self.api.change_own_password({"old": "wrong", "new": "newpass", "confirm": "newpass"})
        self.assertFalse(bad["ok"])
        good = self.api.change_own_password({"old": "operator", "new": "newpass",
                                             "confirm": "newpass"})
        self.assertTrue(good["ok"], good.get("message"))
        self.api.logout()
        self.assertTrue(self.api.login("operator", "newpass")["ok"])

    def test_own_password_change_needs_login(self):
        result = self.api.change_own_password({"old": "x", "new": "newpass", "confirm": "newpass"})
        self.assertFalse(result["ok"])
        self.assertTrue(result.get("auth_required"))

    def test_recover_access_requires_token(self):
        # امنیت (بازبینی ۲۰۲۶-۱۲-۱۳): بازنشانی رمز ادمین بدون توکن ممنوع است
        auth.UserStore(self.db).set_password("admin", "forgotten")
        result = self.api.recover_access()
        self.assertFalse(result["ok"])
        self.assertIn("توکن", result.get("message", ""))
        self.assertTrue(self.api.login("admin", "forgotten")["ok"])  # رمز دست‌نخورده ماند

    def test_recover_access_with_valid_token_resets(self):
        import recovery_token
        auth.UserStore(self.db).set_password("admin", "forgotten")
        token_path = os.path.join(self.tmp.name, "admin_recovery.token")
        token = recovery_token.ensure_token(token_path)
        api = self.make_api(recovery_token_path=token_path)
        result = api.recover_access({"token": token})
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(api.login("admin", "admin")["ok"])

    def test_shutdown_stops_watcher_and_logs_out(self):
        self.login()
        self.api.set_folder(self.folder)
        result = self.api.shutdown()
        self.assertTrue(result["ok"])
        self.assertTrue(FakeWatcher.instances[-1].stopped)
        self.assertFalse(self.api.app_state()["authenticated"])

    def test_state_is_json_safe(self):
        self.login()
        json.dumps(self.api.app_state(), ensure_ascii=False)


class TestPermissions(ApiBase):
    def setUp(self):
        super().setUp()
        self.store = auth.UserStore(self.db)
        self.store.create_user("nina", "pass1234", "operator",
                               permissions=["print", "preview", "history"])

    def test_operator_cannot_open_settings_or_users(self):
        self.login("nina", "pass1234")
        for name in ("settings_state", "settings_save", "driver_summary", "snapshot",
                     "list_users", "login_log", "create_user"):
            result = getattr(self.api, name)({}) if name in ("settings_save", "create_user") \
                else getattr(self.api, name)()
            self.assertFalse(result["ok"], name)
            self.assertTrue(result.get("denied"), name)

    def test_operator_can_print_and_read_history(self):
        self.login("nina", "pass1234")
        self.assertTrue(self.api.print_state()["ok"])
        self.assertTrue(self.api.history_list()["ok"])
        self.assertTrue(self.api.position_preview("pass")["ok"])
        self.assertFalse(self.api.export_csv()["ok"])

    def test_position_preview_needs_the_preview_permission(self):
        # ۱.۶۶.۵۴: چاپ و پیش‌نمایش از هم جدا شدند
        self.store.update_user("nina", permissions=["print", "history"])
        self.login("nina", "pass1234")
        result = self.api.position_preview("pass")
        self.assertFalse(result["ok"])
        self.assertTrue(result.get("denied"))

    def test_granted_permission_opens_the_feature(self):
        self.store.update_user("nina", permissions=["print", "history", "export_csv", "settings"])
        self.login("nina", "pass1234")
        self.assertTrue(self.api.settings_state()["ok"])
        self.assertTrue(self.api.export_csv()["ok"])

    def test_backup_is_admin_only(self):
        self.store.update_user("nina", permissions=list(perms.KEYS))
        self.login("nina", "pass1234")
        result = self.api.backup_create()
        self.assertFalse(result["ok"])
        self.assertIn("ادمین", result["message"])

    def test_denied_message_names_the_permission(self):
        self.login("nina", "pass1234")
        message = self.api.settings_state()["message"]
        self.assertIn(perms.label("settings"), message)


class TestWatch(ApiBase):
    def test_login_starts_watching_when_folder_and_printer_exist(self):
        self.api.set_folder  # noqa: B018 — فقط نام متد
        auth.UserStore(self.db)
        self.api._history.set_kv("folder", self.folder)
        self.api._history.set_kv("printer", "POSTEK")
        self.login()
        self.assertTrue(self.api.watch_status()["watching"])
        self.assertTrue(FakeWatcher.instances[-1].started)
        self.assertTrue(FakeWatcher.instances[-1].marked)

    def test_set_folder_starts_the_watcher(self):
        self.login()
        self.assertFalse(self.api.watch_status()["watching"])
        result = self.api.set_folder(self.folder)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(self.api.watch_status()["watching"])
        self.assertEqual(FakeWatcher.instances[-1].folder, self.folder)

    def test_choose_printer_restarts_the_watcher(self):
        self.login()
        self.api.set_folder(self.folder)
        first = FakeWatcher.instances[-1]
        result = self.api.choose_printer("PDF Printer")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(first.stopped)
        self.assertTrue(FakeWatcher.instances[-1].started)
        self.assertEqual(self.api.watch_status()["printer"], "PDF Printer")

    def test_new_report_is_printed_and_pushed_to_the_ui(self):
        self.login()
        self.api.set_folder(self.folder)
        path = os.path.join(self.folder, "board.txt")
        helpers.copy_sample("pass_sample.txt", path, serial="SN-DESK-1")
        FakeWatcher.instances[-1].deliver(path)
        # ۱.۶۶.۳۶ (مورد۱): پیش‌فرض «روش جدید» است — پردازش با کارگر صف انجام
        # می‌شود؛ تا رویداد برسد صبر می‌کنیم (همان قرارداد، فقط غیرهم‌زمان).
        deadline = time.time() + 6.0
        while time.time() < deadline and not self.api.watch_events(0)["events"]:
            time.sleep(0.05)
        self.assertEqual(len(self.printer.calls), 1)
        events = self.api.watch_events(0)["events"]
        self.assertEqual(events[0]["result"], "printed")
        self.assertEqual(self.api.watch_status()["stats"]["printed"], 1)

    def test_watch_events_needs_login(self):
        self.assertTrue(self.api.watch_events(0).get("auth_required"))


class TestRecursiveWatchThroughApi(ApiBase):
    """۱.۴۶.۰ — تیک «زیرپوشه‌های این مسیر هم بررسی شوند» از رابط وب."""

    def test_off_by_default(self):
        self.login()
        self.assertFalse(self.api.watch_set_recursive()["recursive"])
        self.assertFalse(self.api.print_state()["recursive"])

    def test_turning_it_on_restarts_the_watcher_with_the_flag(self):
        self.login()
        self.api.set_folder(self.folder)
        before = FakeWatcher.instances[-1]
        result = self.api.watch_set_recursive(True)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(result["recursive"])
        self.assertIn("زیرپوشه", result["message"])
        self.assertTrue(before.stopped)
        fresh = FakeWatcher.instances[-1]
        self.assertTrue(fresh.started)
        self.assertTrue(fresh.kwargs.get("recursive"))

    def test_turning_it_off_is_reported_and_persisted(self):
        self.login()
        self.api.set_folder(self.folder)
        self.api.watch_set_recursive("on")
        result = self.api.watch_set_recursive("")
        self.assertTrue(result["ok"])
        self.assertFalse(result["recursive"])
        self.assertEqual(self.api._history.get_kv("watch_recursive"), "")
        self.assertFalse(FakeWatcher.instances[-1].kwargs.get("recursive"))
        self.assertFalse(self.api.watch_status()["recursive"])

    def test_saved_flag_is_used_when_login_starts_watching(self):
        auth.UserStore(self.db)
        self.api._history.set_kv("folder", self.folder)
        self.api._history.set_kv("printer", "POSTEK")
        self.api._history.set_kv("watch_recursive", "1")
        self.login()
        self.assertTrue(FakeWatcher.instances[-1].kwargs.get("recursive"))

    def test_it_needs_the_folder_permission(self):
        auth.UserStore(self.db).create_user("nina", "pass1234", "operator",
                                            permissions=["print", "history"])
        self.login("nina", "pass1234")
        result = self.api.watch_set_recursive(True)
        self.assertFalse(result["ok"])
        self.assertTrue(result.get("denied"))
        self.assertEqual(self.api._history.get_kv("watch_recursive", ""), "")


class TestTemplatesThroughApi(ApiBase):
    """۱.۴۲.۱: متن/فونتِ روی صفحه از درگاه رد می‌شود و «همان که می‌بینی» چاپ می‌شود."""

    def test_print_test_forwards_the_on_screen_text_and_font(self):
        self.login()
        result = self.api.print_test("pass", "از صفحه {serial}", "۴۴")
        self.assertTrue(result["ok"], result["message"])
        call = self.printer.calls[-1]
        self.assertEqual(call["text"], "از صفحه 123456")
        self.assertEqual(call["font"], 44)

    def test_print_test_text_forwards_the_settings_text(self):
        self.login()
        result = self.api.print_test_text("متن آزمایشی از صفحه", "۲۰")
        self.assertTrue(result["ok"], result["message"])
        call = self.printer.calls[-1]
        self.assertEqual(call["text"], "متن آزمایشی از صفحه")
        self.assertEqual(call["font"], 20)

    def test_save_templates_normalizes_persian_font_digits(self):
        self.login()
        result = self.api.save_templates({"pass_font_px": "۳۶"})
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual(self.api.print_state()["fonts"]["pass"], "36")


class TestHistory(ApiBase):
    def test_barcode_requires_history_permission_and_returns_exact_rows(self):
        self.assertFalse(self.api.history_barcode('ABC')['ok'])
        self.login()
        self.api._history.record_printed('ABC | file', 'f.txt', 'PASS', 'P', user='ali', serial='ABC')
        self.api._history.record_printed('ABCD', 'f2.txt', 'PASS', 'P', serial='ABCD')
        rows = self.api.history_barcode('ABC')['rows']
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['serial'], rows[0]['user']), ('ABC', 'ali'))

    def test_history_list_and_export(self):
        self.login()
        self.api._history.record_printed("U-1", "b.txt", "PASS", "POSTEK")
        data = self.api.history_list("b.txt")
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["rows"]), 1)
        result = self.api.export_csv()
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(os.path.isfile(result["path"]))
        self.assertRegex(self.saved_to[-1], r"^print_history_\d{8}_\d{6}\.csv$")

    def test_export_without_picker_is_refused(self):
        api = self.make_api(save_picker=None)
        api.login("admin", "admin")
        result = api.export_csv()
        self.assertFalse(result["ok"])


class TestSettingsAndBackup(ApiBase):
    def test_settings_save_and_state(self):
        self.login()
        result = self.api.settings_save({"font_px": "44", "test_text": "سلام",
                                         "paper_w_mm": "50", "paper_h_mm": "40"})
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.api.settings_state()["font_px"], 44)

    def test_canvas_hint(self):
        self.login()
        hint = self.api.settings_canvas_hint("40", "30", "", "")
        self.assertTrue(hint["ok"])
        self.assertEqual(hint["min_w"], 60.0)

    def test_backup_create_pick_and_restore(self):
        self.login()
        self.api._history.set_kv("folder", "D:/reports")
        created = self.api.backup_create()
        self.assertTrue(created["ok"], created.get("message"))
        self.assertTrue(os.path.isfile(created["path"]))
        self.assertIn("ict_printer_backup_", self.saved_to[-1])

        self.api._history.set_kv("folder", "D:/other")
        picked = self.api.backup_pick()
        self.assertTrue(picked["ok"], picked.get("message"))
        self.assertEqual(picked["path"], os.path.join(self.tmp.name, "chosen.db"))

        restored = self.api.backup_restore(picked["path"])
        self.assertTrue(restored["ok"], restored.get("message"))
        self.assertFalse(restored["state"]["authenticated"], "بعد از بازگردانی باید دوباره وارد شد")
        self.assertEqual(self.api._history.get_kv("folder"), "D:/reports")
        self.assertTrue(self.api.login("admin", "admin")["ok"])

    def test_restore_older_history_upgrades_before_next_print(self):
        import sqlite3
        self.login()
        created = self.api.backup_create()
        self.assertTrue(created['ok'])
        with sqlite3.connect(created['path']) as conn:
            for col in ('test_date', 'test_time', 'test_status', 'confirmer', 'approval_reason'):
                conn.execute('ALTER TABLE events DROP COLUMN ' + col)
        result = self.api.backup_restore(created['path'])
        self.assertTrue(result['ok'], result.get('message'))
        self.api._history.record_event('uid', 'file', 'PASS', 'printed', serial='SN', test_date='01/05/26')
        self.assertEqual(self.api._history.history_for_serial('SN')[0]['test_date'], '01/05/26')

    def test_restore_of_foreign_file_keeps_session(self):
        self.login()
        foreign = os.path.join(self.tmp.name, "foreign.db")
        with open(foreign, "wb") as fh:
            fh.write(b"nope")
        result = self.api.backup_restore(foreign)
        self.assertFalse(result["ok"])
        self.assertTrue(self.api.app_state()["authenticated"])

    def test_backup_pick_without_picker_is_refused(self):
        api = self.make_api(open_picker=None)
        api.login("admin", "admin")
        self.assertFalse(api.backup_pick()["ok"])


class TestPositionAndDriver(ApiBase):
    def test_position_commit_updates_print_state(self):
        self.login()
        result = self.api.position_commit("pass", 2, 0)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.api.print_state()["offsets"]["pass"], [2.0, 0.0])

    def test_position_preview_accepts_template_override(self):
        self.login()
        data = self.api.position_preview("pass", None, None, "ONLY {user}")
        self.assertEqual(data["lines"][0]["text"], "ONLY admin")

    def test_driver_summary_and_action(self):
        self.login()
        summary = self.api.driver_summary()
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["rows"], [{"label": "فرم", "value": "A4"}])
        with mock.patch.object(printing, "open_printer_preferences") as opened:
            result = self.api.driver_action("preferences")
        self.assertTrue(result["ok"], result.get("message"))
        opened.assert_called_once_with("POSTEK")


    def test_position_print_uses_the_screen_position_and_saves_nothing(self):
        """«چاپ هم باید چاپ کنه در همین صفحه بمونه و هیچیو ذخیره نکنه»."""
        self.login()
        before = self.api._history.get_kv("offset_pass_x_mm", "0")
        result = self.api.position_print("pass", 2, 1)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(self.printer.calls[-1]["offset"], (2.0, 1.0))
        self.assertEqual(self.api._history.get_kv("offset_pass_x_mm", "0"), before)
        self.assertEqual(self.api._history.get_kv("offset_pass_x_mm", "0"), "0")

    def test_position_commit_saves_the_font_for_the_admin(self):
        self.login()
        result = self.api.position_commit("pass", 1, 0, None, "", "46")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(str(self.api.print_state()["fonts"]["pass"]), "46")
        self.assertIn("فونت", result["message"])

    def test_font_without_templates_permission_is_not_saved(self):
        """۱.۴۳.۱: جایگاه ثبت می‌شود، ولی فونت فقط با مجوز «متن و فونت»."""
        auth.UserStore(self.db).create_user("nina", "pass1234", "operator",
                                            permissions=["print", "preview"])
        self.login("nina", "pass1234")
        result = self.api.position_commit("pass", 1, 0, None, "", "46")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(str(self.api.print_state()["fonts"]["pass"]), "")
        self.assertIn("مجوز", result["message"])

    def test_render_mode_requires_edit_permission_to_persist(self):
        auth.UserStore(self.db).create_user("nina", "pass1234", "operator",
                                            permissions=["print", "preview"])
        self.login("nina", "pass1234")
        self.assertTrue(self.api.position_commit("pass", 0, 0, None, "", None, "bold", "qr")["ok"])
        self.assertEqual(self.api._history.get_kv("pass_render_mode", "text"), "text")
        self.assertEqual(self.api._history.get_kv("pass_style", ""), "")
        self.login()
        self.assertTrue(self.api.position_commit("pass", 0, 0, None, "", None, None, "qr")["ok"])
        self.assertEqual(self.api._history.get_kv("pass_render_mode", "text"), "qr")

    def test_position_print_needs_the_print_permission(self):
        auth.UserStore(self.db).create_user("nina", "pass1234", "operator",
                                            permissions=["history"])
        self.login("nina", "pass1234")
        result = self.api.position_print("pass", 0, 0)
        self.assertFalse(result["ok"])
        self.assertTrue(result.get("denied"))


class TestUsers(ApiBase):
    def test_user_mutations_refresh_the_session(self):
        self.login()
        result = self.api.update_user({"username": "admin", "code": "Z-9",
                                       "role": "admin", "permissions": list(perms.KEYS)})
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["session"]["user"]["code"], "Z-9")
        self.assertEqual(self.api.print_state()["user"]["code"], "Z-9")

    def test_admin_cannot_delete_self_and_stays_logged_in(self):
        self.login()
        result = self.api.delete_user({"username": "admin"})
        self.assertFalse(result["ok"])
        self.assertTrue(self.api.app_state()["authenticated"])

    def test_snapshot_has_session_info(self):
        self.login()
        data = self.api.snapshot()
        self.assertTrue(data["ok"])
        self.assertEqual(data["current"], "admin")
        self.assertTrue(data["session"]["authenticated"])


class TestWitness(ApiBase):
    """«نمونه‌های شاهد» — صفحهٔ تازهٔ ۱.۴۲.۰: مجوز `witness` + کلید کلی تنظیمات."""

    def setUp(self):
        super().setUp()
        self.store = auth.UserStore(self.db)
        self.store.create_user("nina", "pass1234", "operator", permissions=["print"])

    def sheet(self, code="W-1", **over):
        data = {"code": code, "title": "نمونهٔ مرجع", "font_px": "26",
                "offset_x_mm": "1", "offset_y_mm": "0",
                "template": "نمونهٔ شاهد\nکد: {code}\n{title}"}
        data.update(over)
        return data

    def test_needs_login(self):
        result = self.api.witness_list()
        self.assertFalse(result["ok"])
        self.assertTrue(result.get("auth_required"))
        self.assertTrue(self.api.witness_save(self.sheet()).get("auth_required"))

    def test_denied_without_the_permission(self):
        self.login("nina", "pass1234")
        result = self.api.witness_list()
        self.assertFalse(result["ok"])
        self.assertTrue(result.get("denied"))
        self.assertIn(perms.label("witness"), result["message"])

    def test_admin_can_save_list_print_and_delete(self):
        self.login()
        saved = self.api.witness_save(self.sheet())
        self.assertTrue(saved["ok"], saved.get("message"))
        data = self.api.witness_list()
        self.assertTrue(data["ok"])
        self.assertEqual([row["code"] for row in data["rows"]], ["W-1"])
        sample_id = data["rows"][0]["id"]

        printed = self.api.witness_print(sample_id)
        self.assertTrue(printed["ok"], printed.get("message"))
        self.assertEqual(self.printer.calls[-1]["offset"], (1.0, 0.0))
        self.assertEqual(self.printer.calls[-1]["font"], 26)

        deleted = self.api.witness_delete(sample_id)
        self.assertTrue(deleted["ok"], deleted.get("message"))
        self.assertEqual(self.api.witness_list()["count"], 0)

    def test_barcode_is_saved_and_can_be_scanned_back(self):
        """۱.۴۴.۰: «بارکد قطعه» ذخیره می‌شود و با بارکدخوان پیدا می‌شود."""
        self.login()
        saved = self.api.witness_save(self.sheet(part_barcode="SN-2601-0042"))
        self.assertTrue(saved["ok"], saved.get("message"))
        self.assertEqual(saved["sample"]["part_barcode"], "SN-2601-0042")
        row = self.api.witness_list()["rows"][0]
        self.assertEqual(row["barcode"], "SN-2601-0042")
        found = self.api.witness_by_barcode(" sn-2601-0042\r\n")
        self.assertTrue(found["ok"], found.get("message"))
        self.assertEqual(found["sample"]["code"], "W-1")
        self.assertEqual(self.api.witness_by_barcode("NOPE")["ok"], False)

    def test_set_barcode_endpoint(self):
        self.login()
        self.api.witness_save(self.sheet())
        result = self.api.witness_set_barcode(code="W-1", barcode="A-7")
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual(result["sample"]["part_barcode"], "A-7")

    def test_barcode_endpoints_need_the_permission(self):
        self.store.create_user("sara", "pass1234", "operator", permissions=["print", "witness"])
        self.login("sara", "pass1234")
        self.api.witness_save(self.sheet(part_barcode="X-1"))
        self.assertTrue(self.api.witness_by_barcode("X-1")["ok"])
        self.store.update_user("sara", permissions=["print"])
        self.login("sara", "pass1234")
        for call in (lambda: self.api.witness_by_barcode("X-1"),
                     lambda: self.api.witness_set_barcode(code="W-1", barcode="Z-1")):
            result = call()
            self.assertFalse(result["ok"])
            self.assertTrue(result.get("denied"))

    def test_witness_designer_permissions_and_save_without_templates_permission(self):
        self.store.create_user("sara", "pass1234", "operator", permissions=["print", "witness"])
        self.login("sara", "pass1234")
        sample = self.api.witness_save(self.sheet())['sample']
        items = [{'id':'line_1', 'text':'{code}', 'x_mm':3}]
        result = self.api.position_save_elements('witness', items, None, sample['id'], sample['code'])
        self.assertTrue(result['ok'], result.get('message'))
        self.assertTrue(self.api.position_preview_elements('witness', items, sample['id'], sample['code'])['ok'])
        self.store.update_user("sara", permissions=["print"])
        self.login("sara", "pass1234")
        for kind in ('witness', 'WITNESS'):
            self.assertTrue(self.api.position_save_elements(kind, items, None, sample['id'], sample['code']).get('denied'))
            self.assertTrue(self.api.position_preview_elements(kind, items, sample['id'], sample['code']).get('denied'))

    def test_app_state_reports_the_switch(self):
        self.login()
        self.assertTrue(self.api.app_state()["witness_enabled"])

    def test_switch_off_from_settings_disables_the_feature(self):
        self.login()
        result = self.api.settings_save({"font_px": "34", "test_text": "سلام",
                                         "paper_w_mm": "40", "paper_h_mm": "30",
                                         "witness_enabled": False})
        self.assertTrue(result["ok"], result.get("message"))
        self.assertFalse(result["witness_enabled"])
        self.assertFalse(self.api.app_state()["witness_enabled"])
        listed = self.api.witness_list()
        self.assertFalse(listed["ok"])
        self.assertTrue(listed.get("disabled"))
        self.assertTrue(self.api.witness_save(self.sheet()).get("disabled"))

    def test_switch_back_on(self):
        self.login()
        self.api.settings_save({"font_px": "34", "test_text": "سلام",
                                "paper_w_mm": "40", "paper_h_mm": "30",
                                "witness_enabled": False})
        self.api.settings_save({"font_px": "34", "test_text": "سلام",
                                "paper_w_mm": "40", "paper_h_mm": "30",
                                "witness_enabled": True})
        self.assertTrue(self.api.witness_list()["ok"])


class TestStaticContract(unittest.TestCase):
    def test_no_gui_or_server_imports(self):
        with open(os.path.join(CODE_DIR, "desktop_api.py"), encoding="utf-8") as fh:
            src = fh.read()
        for banned in ("import tkinter", "import webview", "http.server", "import webbrowser",
                       "serve_forever"):
            self.assertNotIn(banned, src, f"{banned} نباید در لایهٔ API باشد")

    def test_launcher_exposes_the_same_api(self):
        import ui_launcher
        self.assertIs(ui_launcher.DesktopApi, desktop_api.DesktopApi)

    def test_passwords_are_never_logged(self):
        with open(os.path.join(CODE_DIR, "desktop_api.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("log_login_failure(self.db_path, username, password)", src)



class TestDatabaseAndProfile147(ApiBase):
    """۱.۴۷.۰ — «اولین بار دیتابیس می‌سازد؟» و «پروندهٔ کامل کاربر»."""

    def test_first_run_creates_the_database_then_reuses_it(self):
        refused = self.api.database_info()
        self.assertFalse(refused["ok"])
        self.login()
        info = self.api.database_info()
        self.assertTrue(info["ok"])
        self.assertTrue(info["created"])
        self.assertEqual(info["path"], self.db)
        self.assertEqual(info["users"], 2)
        for table in ("events", "printed_ids", "kv", "users", "account_events"):
            self.assertIn(table, info["tables"])
        self.assertEqual(info["period_days"], 1)
        self.assertIn("تازه", info["message"])

        auth.UserStore(self.db).create_user("nina", "pass1234", "operator",
                                        permissions=["print"])
        fresh = self.make_api()
        self.assertTrue(fresh.login("admin", "admin")["ok"])
        again = fresh.database_info()
        self.assertFalse(again["created"])
        self.assertGreaterEqual(again["users"], 3)     # دادهٔ قبلی سر جایش است
        self.assertIn("موجود", again["message"])
        json.dumps(again, ensure_ascii=False)

    def test_profile_needs_login_and_lists_the_user(self):
        refused = self.api.log_user_profile("admin")
        self.assertFalse(refused["ok"])
        self.login()
        result = self.api.log_user_profile("admin")
        self.assertTrue(result["ok"])
        self.assertEqual(result["user"]["username"], "admin")
        self.assertTrue(result["user"]["exists"])
        self.assertIn("prints", result)
        self.assertIn("account", result)
        json.dumps(result, ensure_ascii=False)

    def test_profile_without_username_is_refused_softly(self):
        self.login()
        result = self.api.log_user_profile("")
        self.assertFalse(result["ok"])
        self.assertTrue(result["message"])


class TestDuplicateConfirmation(ApiBase):
    """درخواست مستقیم صاحب پروژه: چاپ تکراری فقط با سهمیه + رمزِ تأییدکننده + دلیل."""

    def _wait_for(self, predicate, timeout=6.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.05)
        return predicate()

    def _deliver_duplicate(self):
        """فایلِ همان گزارش را با امضای تازه تحویل می‌دهیم (روش صف: فایلِ
        بی‌تغییر دوباره پردازش نمی‌شود) — محتوا یکسان، شناسه یکسان ← تکراری."""
        path = os.path.join(self.folder, "board.txt")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n")
        FakeWatcher.instances[-1].deliver(path)
        return path

    def test_printer_failure_allows_exactly_one_retry_for_same_event(self):
        self.login()
        self.api._store.update_user("admin", dup_quota_daily=3)
        self.api.set_folder(self.folder)
        path = os.path.join(self.folder, "retry.txt")
        helpers.copy_sample("pass_sample.txt", path, serial="SN-DESK-1")
        FakeWatcher.instances[-1].deliver(path)
        self.assertTrue(self._wait_for(
            lambda: any(e["result"] == "printed" for e in self.api.watch_events(0)["events"])))

        self.printer.print_label = mock.Mock(side_effect=RuntimeError("printer offline"))
        first = self.api.duplicate_print(path, "admin", "admin", "آزمون چاپ", "retry-event-1")
        self.assertFalse(first["ok"])
        self.assertTrue(first["retry_allowed"])
        self.assertEqual(first["attempts_used"], 1)
        second = self.api.duplicate_print(path, "admin", "admin", "آزمون دوباره", "retry-event-1")
        self.assertFalse(second["ok"])
        self.assertFalse(second["retry_allowed"])
        self.assertEqual(second["attempts_used"], 2)
        self.assertEqual(self.printer.print_label.call_count, 2)
        third = self.api.duplicate_print(path, "admin", "admin", "نباید چاپ کند", "retry-event-1")
        self.assertEqual(third.get("code"), "retry_limit")
        self.assertEqual(self.printer.print_label.call_count, 2)

    def test_partial_printer_failure_does_not_allow_duplicate_retry(self):
        self.login()
        self.api._store.update_user("admin", dup_quota_daily=3)
        self.api.set_folder(self.folder)
        path = os.path.join(self.folder, "partial-retry.txt")
        helpers.copy_sample("pass_sample.txt", path, serial="SN-DESK-1")
        FakeWatcher.instances[-1].deliver(path)
        self.assertTrue(self._wait_for(
            lambda: any(e["result"] == "printed" for e in self.api.watch_events(0)["events"])))

        self.api._history.set_kv("pass_copies", "2")
        self.printer.print_label = mock.Mock(side_effect=[None, RuntimeError("paper jam")])
        result = self.api.duplicate_print(path, "admin", "admin", "نقص نسخه", "partial-event")
        self.assertFalse(result["ok"])
        self.assertFalse(result["retry_allowed"])
        self.assertEqual(result["attempts_used"], 2)
        again = self.api.duplicate_print(path, "admin", "admin", "تلاش اضافی", "partial-event")
        self.assertEqual(again.get("code"), "retry_limit")
        self.assertEqual(self.printer.print_label.call_count, 2)

    def test_duplicate_window_topmost_callback_is_exposed(self):
        self.login()
        callback = mock.Mock(return_value=True)
        self.api._duplicate_window_topmost = callback
        self.assertTrue(self.api.set_duplicate_dialog_topmost(True)["ok"])
        self.assertTrue(self.api.set_duplicate_dialog_topmost(False)["ok"])
        self.assertEqual(callback.call_args_list, [mock.call(True), mock.call(False)])

    def test_quota_password_reason_gate_end_to_end(self):
        self.login()
        self.api.set_folder(self.folder)
        # سهمیهٔ ادمین در تنظیمات کاربران: ۲ لیبل در روز
        ok, message = self.api._store.update_user("admin", dup_quota_daily=2)
        self.assertTrue(ok, message)

        path = os.path.join(self.folder, "board.txt")
        helpers.copy_sample("pass_sample.txt", path, serial="SN-4455")
        FakeWatcher.instances[-1].deliver(path)
        self.assertTrue(self._wait_for(
            lambda: any(e["result"] == "printed"
                        for e in self.api.watch_events(0)["events"])),
            "چاپِ بار اول باید انجام شود")

        # بار دوم ← رویدادِ تکراری با پرچمِ نیاز به تأیید و مسیر فایل
        dup_path = self._deliver_duplicate()
        self.assertTrue(self._wait_for(
            lambda: any(e["result"] == "duplicate"
                        for e in self.api.watch_events(0)["events"])))
        dup = [e for e in self.api.watch_events(0)["events"]
               if e["result"] == "duplicate"][0]
        self.assertTrue(dup.get("needs_auth"),
                        "رویداد تکراری باید پنجرهٔ تأیید را خبر کند")
        self.assertEqual(dup.get("path"), dup_path)
        self.assertEqual(dup.get("serial"), "SN-4455")

        # دلیل خالی ← رد
        res = self.api.duplicate_print(dup_path, "admin", "admin", "   ")
        self.assertFalse(res["ok"])
        self.assertEqual(res.get("code"), "reason")
        # رمز غلط ← رد + ثبت در لاگ
        res = self.api.duplicate_print(dup_path, "admin", "wrong-pass", "دلیل")
        self.assertFalse(res["ok"])
        self.assertEqual(res.get("code"), "credentials")
        # تأیید درست ← چاپ و ۱ از ۲
        res = self.api.duplicate_print(dup_path, "admin", "admin", "لیبل جایگزین مشتری")
        self.assertTrue(res["ok"], res.get("message"))
        self.assertEqual(res["used"], 1)
        self.assertEqual(res["limit"], 2)
        self.assertIn("۱ از ۲", res["message"])
        # بار دوم ← ۲ از ۲
        res = self.api.duplicate_print(dup_path, "admin", "admin", "دوباره لازم بود")
        self.assertTrue(res["ok"], res.get("message"))
        self.assertEqual(res["used"], 2)
        # سومی ← سهمیهٔ روز تمام
        res = self.api.duplicate_print(dup_path, "admin", "admin", "باز هم لازم بود")
        self.assertFalse(res["ok"])
        self.assertEqual(res.get("code"), "exhausted")
        # کاربر بدون سهمیه (پیش‌فرض operator صفر است)
        res = self.api.duplicate_print(dup_path, "operator", "operator", "دلیل")
        self.assertFalse(res["ok"])
        self.assertEqual(res.get("code"), "no_quota")

        # لاگ رویدادهای حساب: دو چاپِ موفق با دلیل + شکست‌ها
        with __import__("sqlite3").connect(self.api.db_path) as conn:
            conn.row_factory = __import__("sqlite3").Row
            rows = conn.execute(
                "SELECT action, detail FROM account_events ORDER BY id").fetchall()
        actions = [r["action"] for r in rows]
        self.assertEqual(actions.count("dup_printed"), 2)
        self.assertIn("لیبل جایگزین مشتری",
                      [r["detail"] for r in rows if r["action"] == "dup_printed"][0])
        self.assertGreaterEqual(actions.count("dup_denied"), 2)

    def test_duplicate_quota_reports_remaining(self):
        """۱.۶۶.۴۱ (درخواست صاحب پروژه): کاربر باید بداند چند تأیید دیگر دارد."""
        self.login()
        ok, message = self.api._store.update_user("admin", dup_quota_daily=3)
        self.assertTrue(ok, message)
        res = self.api.duplicate_quota()
        self.assertTrue(res["ok"], res.get("message"))
        self.assertEqual(res["limit"], 3)
        self.assertEqual(res["used"], 0)
        self.assertEqual(res["remaining"], 3)
        self.assertTrue(res["allowed"])

    def test_decline_is_logged_without_printing(self):
        """«خیر» باید فقط در لاگ ثبت شود (درخواست صاحب پروژه: «فقط لاگشو
        باید درست ثبت کنه») — نه چاپ، نه مصرف سهمیه."""
        self.login()
        self.api.set_folder(self.folder)
        path = os.path.join(self.folder, "board.txt")
        helpers.copy_sample("pass_sample.txt", path, serial="SN-DESK-1")

        res = self.api.duplicate_declined(path)
        self.assertTrue(res["ok"], res.get("message"))
        self.assertIn("رد شد", res["message"])

        with __import__("sqlite3").connect(self.api.db_path) as conn:
            conn.row_factory = __import__("sqlite3").Row
            rows = conn.execute(
                "SELECT actor, detail FROM account_events "
                "WHERE action='dup_declined'").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["actor"], "admin")
        self.assertIn("board.txt", rows[0]["detail"])
        # بدون چاپ و بدون سهمیه
        with __import__("sqlite3").connect(self.api.db_path) as conn:
            printed = conn.execute(
                "SELECT COUNT(*) FROM printed_ids").fetchone()[0]
        self.assertEqual(printed, 0)
        # مسیرِ خارج از پوشهٔ گزارش‌ها رد می‌شود
        outside = os.path.join(self.folder, "..", "outside.txt")
        res2 = self.api.duplicate_declined(outside)
        self.assertFalse(res2["ok"])

class TokenLoginTest(ApiBase):
    """۱.۶۶.۱۳۵: ورود ادمین با کد ۴ رقمیِ اپ گوشی — از مسیر واقعیِ API."""

    KEY = "ICT-fBXk5OqApRH0EI06dYJ0g799QEg4"

    def setUp(self):
        super().setUp()
        import token_bridge
        self.token_bridge = token_bridge
        self.patches += [
            mock.patch.object(token_bridge, "read_key", return_value=self.KEY),
            mock.patch.object(token_bridge, "has_key", return_value=True),
            mock.patch.object(token_bridge, "key_path", return_value="C:/app/admin_key.txt"),
        ]
        for patch in self.patches[-3:]:
            patch.start()

    def tearDown(self):
        for patch in self.patches[-3:]:
            patch.stop()
        super().tearDown()

    def enable(self, mode="both"):
        self.token_bridge.set_mode(self.api._history, mode)

    def test_state_is_public_default_off(self):
        info = self.api.token_info()
        self.assertTrue(info["ok"])
        self.assertEqual("off", info["token"]["mode"])
        self.assertFalse(info["token"]["enabled"])

    def test_challenge_refused_when_off(self):
        result = self.api.token_challenge()
        self.assertFalse(result["ok"])
        self.assertIn("خاموش", result["message"])

    def test_full_flow_both(self):
        self.enable("both")
        challenge = self.api.token_challenge()
        self.assertTrue(challenge["ok"], challenge.get("message"))
        code = self.token_bridge.response_for_challenge(self.KEY, challenge["challenge"])
        result = self.api.token_login(challenge["challenge"], code)
        self.assertTrue(result["ok"], result.get("message"))
        self.assertTrue(result["state"]["authenticated"])
        self.assertEqual("admin", result["user"]["role"])
        # چالش یک‌بارمصرف است
        again = self.api.token_login(challenge["challenge"], code)
        self.assertFalse(again["ok"])

    def test_persian_digits_are_accepted(self):
        self.enable("both")
        challenge = self.api.token_challenge()["challenge"]
        code = self.token_bridge.response_for_challenge(self.KEY, challenge)
        persian = code.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        self.assertTrue(self.api.token_login(challenge, persian)["ok"])

    def test_wrong_code_counts_and_locks(self):
        self.enable("both")
        for attempt in range(3):
            challenge = self.api.token_challenge()["challenge"]
            wrong = "0000"
            if self.token_bridge.response_for_challenge(self.KEY, challenge) == wrong:
                wrong = "1111"
            result = self.api.token_login(challenge, wrong)
            self.assertFalse(result["ok"])
            if attempt == 2:
                self.assertIn("قفل", result["message"])
        # بعد از ۳ خطا، گرفتنِ چالشِ تازه هم رد می‌شود
        self.assertFalse(self.api.token_challenge()["ok"])
        self.assertTrue(self.token_bridge.is_locked(self.api._history))

    def test_expired_challenge_is_refused(self):
        self.enable("both")
        challenge = self.api.token_challenge()["challenge"]
        self.api._token_challenge["expires"] = 0
        result = self.api.token_login(challenge, "1234")
        self.assertFalse(result["ok"])
        self.assertIn("منقضی", result["message"])

    def test_token_only_blocks_admin_password(self):
        self.enable("only")
        result = self.api.login("admin", "admin")
        self.assertFalse(result["ok"])
        self.assertIn("کد گوشی", result["message"])

    def test_off_keeps_old_password_login_working(self):
        result = self.api.login("admin", "admin")
        self.assertTrue(result["ok"], result.get("message"))

    def test_token_only_without_key_falls_back_to_password(self):
        """۱.۶۶.۱۳۶: کلید نباشد، «فقط کد گوشی» ادمین را قفل نمی‌کند."""
        self.enable("only")
        with mock.patch.object(self.token_bridge, "has_key", return_value=False), \
             mock.patch.object(self.token_bridge, "read_key", return_value=""):
            state = self.api.token_info()["token"]
            self.assertEqual("only", state["mode"])
            self.assertFalse(state["token_only"])
            self.assertFalse(state["key_found"])
            result = self.api.login("admin", "admin")
            self.assertTrue(result["ok"], result.get("message"))


class AdminTokenAccessTest(ApiBase):
    """۱.۶۶.۱۳۸: تنظیمِ «ورود ادمین با کد گوشی» فقط برای حساب ادمین است."""

    def setUp(self):
        super().setUp()
        self.store = auth.UserStore(self.db)
        self.store.create_user("sara", "pass1234", "operator",
                               permissions=["print", "settings"])

    def payload(self, **over):
        data = {"font_px": "40", "test_text": "TEST\nچاپ آزمایشی",
                "paper_w_mm": "50", "paper_h_mm": "40",
                "canvas_w_mm": "", "canvas_h_mm": ""}
        data.update(over)
        return data

    def test_admin_sees_the_setting(self):
        self.login()
        self.assertIn("admin_token", self.api.settings_state())

    def test_admin_can_change_the_method(self):
        self.login()
        result = self.api.settings_save(self.payload(admin_token_mode="both"))
        self.assertTrue(result["ok"], result.get("message"))
        self.assertEqual("both", self.api.settings_state()["admin_token"]["mode"])

    def test_supervisor_never_receives_the_setting(self):
        self.assertTrue(self.api.login("sara", "pass1234")["ok"])
        state = self.api.settings_state()
        self.assertTrue(state["ok"], state.get("message"))
        self.assertNotIn("admin_token", state)

    def test_supervisor_cannot_change_the_method(self):
        self.assertTrue(self.api.login("sara", "pass1234")["ok"])
        result = self.api.settings_save(self.payload(admin_token_mode="both"))
        self.assertFalse(result["ok"])
        self.assertIn("ادمین", result["message"])
        # مقدار همچنان پیش‌فرض است
        self.login()
        self.assertEqual("off", self.api.settings_state()["admin_token"]["mode"])

    def test_supervisor_can_still_save_other_settings(self):
        self.assertTrue(self.api.login("sara", "pass1234")["ok"])
        result = self.api.settings_save(self.payload(font_px="38"))
        self.assertTrue(result["ok"], result.get("message"))


if __name__ == "__main__":
    unittest.main()
