# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست پل پایش خودکار پوشه — بدون ترد واقعی، بدون پرینتر واقعی
# Version: 1.48.0
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول): این تست‌ها قبل از `watch_bridge.py` نوشته شدند.

قرارداد: پایش خودکار رابط تازه باید **همان** کاری را بکند که `printer_app.start_watch`
و `_on_new_file` می‌کنند: `EventFolderWatcher` + `app_core.process_report` با همان
پارامترها (پرینتر، قالب‌ها، فونت‌ها، آفست هر کادر، ابعاد کاغذ، کد کاربر، بخش‌های
ضدتکرار). هیچ منطق چاپی این‌جا بازنویسی نمی‌شود.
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

import helpers          # noqa: E402
import auth             # noqa: E402
import main_bridge      # noqa: E402
import watch_job_queue  # noqa: E402
import printing         # noqa: E402
import storage          # noqa: E402
import watch_bridge     # noqa: E402


class FakeWatcher:
    """جایگزین EventFolderWatcher: هیچ تردی نمی‌سازد و فایل را دستی تحویل می‌دهد."""
    instances = []

    def __init__(self, folder, on_ready=None, **_kw):
        self.folder = folder
        self.on_ready = on_ready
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
    def __init__(self, fail_with=None):
        self.calls = []
        self.fail_with = fail_with

    def print_label(self, printer_name, text, box=False, job_name="ICT Printer",
                    offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                    paper_width_mm=None, paper_height_mm=None, style=None, **kwargs):
        if self.fail_with is not None:
            raise RuntimeError(str(self.fail_with))
        self.calls.append({"printer": printer_name, "text": text, "box": bool(box),
                           "offset_x_mm": offset_x_mm, "offset_y_mm": offset_y_mm,
                           "font_height_px": font_height_px,
                           "paper_width_mm": paper_width_mm,
                           "paper_height_mm": paper_height_mm})


class WatchBase(unittest.TestCase):
    def setUp(self):
        FakeWatcher.instances.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "watch.db")
        self.folder = os.path.join(self.tmp.name, "reports")
        os.makedirs(self.folder)
        self.history = storage.PrintHistory(self.db)
        self.store = auth.UserStore(self.db)
        self.printer = FakePrinter()
        self.patches = [
            mock.patch.object(printing, "list_windows_printers", return_value=["POSTEK"]),
            mock.patch.object(printing, "get_default_printer", return_value="POSTEK"),
            mock.patch.object(printing, "detect_paper_mm", return_value=(40.0, 30.0)),
        ]
        for p in self.patches:
            p.start()
        self.main = main_bridge.MainBridge(
            self.history, username="admin", role="admin", code="A-1",
            permissions=["print", "printer", "folder", "templates", "settings", "history"])
        self.main.printer = "POSTEK"
        self.main.folder = self.folder
        # ۱.۶۶.۳۶ (مورد۱): قراردادهای قدیمیِ این تست‌ها = «روش فعلی» (پردازش مستقیم
        # در لحظهٔ رویداد)؛ روش جدید (صف + کارگر) کلاس جداگانهٔ TestQueueMethod دارد.
        watch_bridge.set_watch_method(self.history, "inline")
        self.bridge = watch_bridge.WatchBridge(
            self.main, self.store, printer_module=self.printer,
            watcher_factory=lambda folder, on_ready=None, **_k: FakeWatcher(folder, on_ready),
            witness_bridge=getattr(self, "witness_bridge", None))

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def report(self, name="pass_sample.txt", src="pass_sample.txt"):
        path = os.path.join(self.folder, name)
        shutil.copyfile(helpers.sample_path(src), path)
        return path


class TestPartialCopyFailure(WatchBase):
    def test_partial_failure_detail_is_visible_without_blind_retry(self):
        self.bridge._push('failed', {'filename': 'x.txt', 'print_error': '1 of 3 sent'})
        event = self.bridge._events[-1]
        self.assertIn('1 of 3 sent', event['message'])
        self.assertNotIn('دوباره تلاش کنید', event['message'])


class TestLifecycle(WatchBase):
    def test_start_watches_folder_and_marks_existing(self):
        status = self.bridge.start()
        self.assertTrue(status["watching"])
        self.assertEqual(len(FakeWatcher.instances), 1)
        watcher = FakeWatcher.instances[0]
        self.assertEqual(watcher.folder, self.folder)
        self.assertTrue(watcher.marked, "فایل‌های قدیمی نباید چاپ شوند")
        self.assertTrue(watcher.started)

    def test_start_without_folder_does_not_watch(self):
        self.main.folder = ""
        status = self.bridge.start()
        self.assertFalse(status["watching"])
        self.assertEqual(FakeWatcher.instances, [])
        self.assertIn("پوشه", status["message"])

    def test_start_without_printer_does_not_watch(self):
        self.main.printer = ""
        status = self.bridge.start()
        self.assertFalse(status["watching"])
        self.assertEqual(FakeWatcher.instances, [])

    def test_start_with_missing_folder_does_not_watch(self):
        self.main.folder = os.path.join(self.tmp.name, "nope")
        self.assertFalse(self.bridge.start()["watching"])

    def test_stop_stops_watcher(self):
        self.bridge.start()
        status = self.bridge.stop()
        self.assertFalse(status["watching"])
        self.assertTrue(FakeWatcher.instances[0].stopped)

    def test_restart_replaces_watcher(self):
        self.bridge.start()
        self.bridge.restart()
        self.assertEqual(len(FakeWatcher.instances), 2)
        self.assertTrue(FakeWatcher.instances[0].stopped)
        self.assertTrue(FakeWatcher.instances[1].started)
        self.assertTrue(FakeWatcher.instances[1].marked)

    def test_stop_without_start_is_safe(self):
        self.assertFalse(self.bridge.stop()["watching"])

    def test_status_carries_the_event_limit(self):
        """۱.۴۲.۴: رابط باید سقف نمایش را از تنظیمات بداند."""
        self.assertEqual(self.bridge.status()["limit"], 15)
        self.bridge._main.history.set_kv(watch_bridge.WATCH_LIMIT_KEY, "20")
        self.assertEqual(self.bridge.status()["limit"], 20)
        self.bridge._main.history.set_kv(watch_bridge.WATCH_LIMIT_KEY, "بيات")
        self.assertEqual(self.bridge.status()["limit"], 15)      # نامعتبر = پیش‌فرض

    def test_parse_watch_limit_bounds(self):
        self.assertEqual(watch_bridge.parse_watch_limit(""), 15)
        self.assertEqual(watch_bridge.parse_watch_limit("۵"), 5)
        self.assertEqual(watch_bridge.parse_watch_limit("100"), 100)
        for bad in ("4", "101", "x"):
            with self.assertRaises(ValueError):
                watch_bridge.parse_watch_limit(bad)

    def test_status_is_json_safe(self):
        self.bridge.start()
        json.dumps(self.bridge.status(), ensure_ascii=False)


class TestProcessing(WatchBase):
    def test_new_file_is_printed_and_event_pushed(self):
        self.bridge.start()
        path = self.report()
        FakeWatcher.instances[0].deliver(path)
        self.assertEqual(len(self.printer.calls), 1)
        self.assertTrue(self.printer.calls[0]["box"], "PASS باید داخل کادر چاپ شود")
        events = self.bridge.events(0)["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["result"], "printed")
        self.assertEqual(events[0]["filename"], os.path.basename(path))
        self.assertIn("چاپ شد", events[0]["message"])
        self.assertEqual(self.bridge.status()["stats"]["printed"], 1)

    def test_duplicate_pass_is_not_printed_twice(self):
        self.bridge.start()
        path = self.report()
        FakeWatcher.instances[0].deliver(path)
        FakeWatcher.instances[0].deliver(path)
        self.assertEqual(len(self.printer.calls), 1)
        events = self.bridge.events(0)["events"]
        self.assertEqual([e["result"] for e in events], ["printed", "duplicate"])

    def test_auto_watch_uses_only_the_current_accounts_dedup_checks(self):
        for username, _role in self.store.list_users():
            self.store.set_dedup_parts(username, [])
        self.store.set_dedup_parts("admin", ["serial"])
        self.assertTrue(self.store.create_user(
            "switch_user", "pass1234", "operator", dedup_parts=["date"])[0])
        self.assertTrue(self.store.create_user(
            "no_checks", "pass1234", "operator", dedup_parts=[])[0])
        with open(helpers.sample_path("pass_sample.txt"),
                  encoding="utf-8-sig") as handle:
            source = handle.read()
        first = os.path.join(self.folder, "first.txt")
        second = os.path.join(self.folder, "second.txt")
        with open(first, "w", encoding="utf-8") as handle:
            handle.write(source.replace("Serial Number: ", "Serial Number: SHARED-42", 1))
        with open(second, "w", encoding="utf-8") as handle:
            handle.write(source.replace("07:28:43", "09:30:00")
                         .replace("01/05/26", "02/05/26")
                         .replace("Serial Number: ", "Serial Number: SHARED-42", 1))

        self.assertEqual(self.bridge._process_path(first)[0], "printed")
        self.main.username = "switch_user"
        self.main.code = "switch_user"
        # فقط تاریخ برای این حساب فعال است و تاریخِ گزارش عوض شده؛ سریالِ تکراری
        # که فقط حساب admin انتخاب کرده نباید روی این نشست اثر بگذارد.
        self.assertEqual(self.bridge._process_path(second)[0], "printed")
        third = os.path.join(self.folder, "third.txt")
        with open(third, "w", encoding="utf-8") as handle:
            handle.write(source.replace("Serial Number: ", "Serial Number: SHARED-42", 1))
        self.main.username = "no_checks"
        self.main.code = "no_checks"
        # ۱.۶۶.۷۹: بدون هیچ تیک، شرط‌ها خاموش‌اند ولی «کد» برگه که قبلاً چاپ شده قفل است
        self.assertEqual(self.bridge._process_path(third)[0], "duplicate")
        fourth = os.path.join(self.folder, "fourth.txt")
        with open(fourth, "w", encoding="utf-8") as handle:
            handle.write(source.replace("Serial Number: ", "Serial Number: FRESH-77", 1))
        self.assertEqual(self.bridge._process_path(fourth)[0], "printed")
        self.assertEqual(len(self.printer.calls), 3)

    def test_fail_file_uses_fail_template_and_no_box(self):
        self.history.set_kv("fail_template", "FAILED {date}")
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report("fail_sample.txt", "fail_sample.txt"))
        self.assertEqual(len(self.printer.calls), 1)
        self.assertFalse(self.printer.calls[0]["box"])
        self.assertTrue(self.printer.calls[0]["text"].startswith("FAILED"))

    def test_empty_template_prints_nothing(self):
        self.history.set_kv("pass_template", "   ")
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report())
        self.assertEqual(self.printer.calls, [])
        self.assertEqual(self.bridge.events(0)["events"][0]["result"], "skipped_empty")

    def test_unreadable_file_is_reported_as_error(self):
        self.bridge.start()
        bad = os.path.join(self.folder, "broken.txt")
        shutil.copyfile(helpers.sample_path("broken_sample.txt"), bad)
        FakeWatcher.instances[0].deliver(bad)
        self.assertEqual(self.printer.calls, [])
        self.assertEqual(self.bridge.events(0)["events"][0]["result"], "error")

    def test_printer_failure_is_reported_not_raised(self):
        self.printer.fail_with = "paper jam"
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report())
        event = self.bridge.events(0)["events"][0]
        self.assertEqual(event["result"], "failed")
        self.assertFalse(event["ok"])

    def test_user_code_and_dedup_parts_reach_the_core(self):
        self.history.set_kv("pass_template", "U={USER} C={USER-CODE}")
        self.store.update_user("admin", code="A-1", dedup_parts=["date", "time"])
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report())
        self.assertEqual(self.printer.calls[0]["text"], "U=admin C=A-1")
        # ضدتکرار با بخش‌های انتخابیِ همین کاربر: تاریخ+ساعت (سریالِ خالیِ نمونه نادیده گرفته می‌شود)
        # قالب شناسه را parser.build_unique_id می‌سازد: بخش‌ها با « | » به هم می‌چسبند
        self.assertTrue(self.history.is_printed("01/05/26 | 07:28:43"))

    def test_offsets_and_fonts_are_read_at_print_time(self):
        self.history.set_kv("offset_pass_x_mm", "2.5")
        self.history.set_kv("offset_pass_y_mm", "-1")
        self.history.set_kv("pass_font_px", "48")
        self.history.set_kv("paper_w_mm", "50")
        self.history.set_kv("paper_h_mm", "40")
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report())
        call = self.printer.calls[0]
        self.assertEqual(call["offset_x_mm"], 2.5)
        self.assertEqual(call["offset_y_mm"], -1.0)
        self.assertEqual(call["font_height_px"], 48)
        self.assertEqual(call["paper_width_mm"], 50.0)
        self.assertEqual(call["paper_height_mm"], 40.0)

    def test_fail_offsets_are_separate(self):
        self.history.set_kv("offset_pass_x_mm", "1")
        self.history.set_kv("offset_fail_x_mm", "4")
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report("fail_sample.txt", "fail_sample.txt"))
        self.assertEqual(self.printer.calls[0]["offset_x_mm"], 4.0)

    def test_changes_after_start_are_picked_up(self):
        self.bridge.start()
        self.history.set_kv("pass_template", "LATE {date}")
        FakeWatcher.instances[0].deliver(self.report())
        self.assertTrue(self.printer.calls[0]["text"].startswith("LATE"))


class TestEvents(WatchBase):
    def test_empty_fail_event_uses_fail_label_and_error_tone(self):
        event = self.bridge._push("skipped_empty", {
            "filename": "empty-fail.txt", "status": "FAIL",
        })
        self.assertEqual(event["result_label"], "FAIL — متن خالی")
        self.assertEqual(event["result_tone"], "err")
        self.assertIn("FAIL — متن خالی", event["message"])
        self.assertEqual(event["status"], "FAIL")

    def test_empty_pass_event_keeps_the_generic_label_and_warning_tone(self):
        event = self.bridge._push("skipped_empty", {
            "filename": "empty-pass.txt", "status": "PASS",
        })
        self.assertEqual(event["result_label"], "چاپ نشد — متن خالی")
        self.assertEqual(event["result_tone"], "warn")

    def test_events_are_incremental(self):
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report())
        first = self.bridge.events(0)
        self.assertEqual(len(first["events"]), 1)
        again = self.bridge.events(first["seq"])
        self.assertEqual(again["events"], [])

    def test_event_has_display_fields(self):
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report())
        event = self.bridge.events(0)["events"][0]
        for key in ("id", "result", "result_label", "filename", "status", "unique_id",
                    "message", "ok", "at_text"):
            self.assertIn(key, event)
        self.assertTrue(event["at_text"])

    def test_events_payload_is_json_safe(self):
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report())
        json.dumps(self.bridge.events(0), ensure_ascii=False)

    def test_bad_cursor_is_tolerated(self):
        self.bridge.start()
        self.assertEqual(self.bridge.events("abc")["events"], [])


class TestRecursiveStart(WatchBase):
    """۱.۴۶.۰: مقدار kv باید به پایشگر برسد و پیام وضعیت هم بگوید."""

    def _bridge_with_spy(self):
        seen = {}

        def factory(folder, on_ready=None, **kwargs):
            seen.update(kwargs)
            return FakeWatcher(folder, on_ready)

        bridge = watch_bridge.WatchBridge(self.main, self.store,
                                          printer_module=self.printer, watcher_factory=factory)
        return bridge, seen

    def test_start_forwards_the_recursive_flag(self):
        bridge, seen = self._bridge_with_spy()
        watch_bridge.set_watch_recursive(self.history, True)
        status = bridge.start()
        self.assertTrue(seen.get("recursive"))
        self.assertTrue(status["recursive"])
        self.assertIn("زیرپوشه", status["message"])

    def test_off_by_default_and_message_says_so(self):
        bridge, seen = self._bridge_with_spy()
        status = bridge.start()
        self.assertFalse(seen.get("recursive"))
        self.assertFalse(status["recursive"])
        self.assertIn(self.folder, status["message"])

    def test_restart_picks_up_a_changed_flag(self):
        bridge, seen = self._bridge_with_spy()
        bridge.start()
        self.assertFalse(seen.get("recursive"))
        watch_bridge.set_watch_recursive(self.history, "1")
        bridge.restart()
        self.assertTrue(seen.get("recursive"))


class TestRecursiveSetting(unittest.TestCase):
    """۱.۴۶.۰ — تیک «زیرپوشه‌های این مسیر هم بررسی شوند»."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ict_rec_")
        self.store = storage.PrintHistory(os.path.join(self.tmp, "h.db"))

    def tearDown(self):
        self.tmp and shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_is_off(self):
        self.assertFalse(watch_bridge.watch_recursive(self.store))

    def test_values_are_understood(self):
        for value in (True, "1", "on", "yes", "روشن"):
            self.assertTrue(watch_bridge.parse_recursive(value), value)
        for value in (False, "", None, "0", "off", "no", "خاموش"):
            self.assertFalse(watch_bridge.parse_recursive(value), value)

    def test_set_and_read_back(self):
        self.assertTrue(watch_bridge.set_watch_recursive(self.store, "on"))
        self.assertTrue(watch_bridge.watch_recursive(self.store))
        self.assertEqual(self.store.get_kv(watch_bridge.WATCH_RECURSIVE_KEY), "1")
        self.assertFalse(watch_bridge.set_watch_recursive(self.store, False))
        self.assertFalse(watch_bridge.watch_recursive(self.store))
        self.assertEqual(self.store.get_kv(watch_bridge.WATCH_RECURSIVE_KEY), "")

    def test_factory_forwards_the_flag_to_the_watcher(self):
        seen = {}

        class SpyWatcher:
            def __init__(self, folder, on_ready=None, **kwargs):
                seen.update(kwargs)
                self.folder, self.on_ready = folder, on_ready

        from unittest import mock
        with mock.patch.object(watch_bridge.watcher, "EventFolderWatcher", SpyWatcher):
            watch_bridge._default_factory("/tmp", on_ready=None, recursive=True)
            self.assertTrue(seen.get("recursive"))
            watch_bridge._default_factory("/tmp", on_ready=None)
            self.assertFalse(seen.get("recursive"))


class TestPure(unittest.TestCase):
    def test_bridge_has_no_gui_imports(self):
        src = open(os.path.join(CODE_DIR, "watch_bridge.py"), encoding="utf-8").read()
        for banned in ("import tkinter", "import webview", "http.server"):
            self.assertNotIn(banned, src, f"{banned} نباید در پل پایش باشد")

    def test_default_factory_uses_event_watcher(self):
        src = open(os.path.join(CODE_DIR, "watch_bridge.py"), encoding="utf-8").read()
        self.assertIn("EventFolderWatcher", src)
        self.assertIn("WATCH_INTERVAL_SEC", src)
        self.assertIn("STABLE_POLLS_BEFORE_READY", src)


class WitnessBase(WatchBase):
    """پایهٔ مشترک تست‌های شاهد: یک برد شاهد با بارکد قطعه ذخیره و پل آماده می‌شود."""

    def setUp(self):
        super().setUp()
        import witness_bridge as wb
        import witness_store as ws
        self.witness_store = ws.WitnessStore(self.db)
        self.witness_store.save({"code": "W-100", "title": "نمونهٔ مرجع",
                                 "template": "شاهد {code}", "part_barcode": "SN-2601-0042"})
        self.witness_bridge = wb.WitnessBridge(self.witness_store, self.main,
                                               printer_module=self.printer)
        self.bridge = watch_bridge.WatchBridge(
            self.main, self.store, printer_module=self.printer,
            watcher_factory=lambda folder, on_ready=None, **_k: FakeWatcher(folder, on_ready),
            witness_bridge=self.witness_bridge)

    def deliver(self, src="witness_sample.txt"):
        path = self.report(name=src, src=src)
        self.bridge._on_new_file(path)
        return self.bridge.events(0)["events"]

class TestWitnessAutoPrint(WitnessBase):
    """۱.۴۴.۰: «این برد نمونهٔ شاهد است» — پایش خودکار از بارکد روی برد می‌فهمد."""

    def test_board_barcode_prints_the_witness_sheet_and_says_so(self):
        events = self.deliver()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["result"], "witness")
        self.assertEqual(events[0]["result_label"], "چاپ برگهٔ شاهد")
        self.assertEqual(events[0]["result_tone"], "ok")
        self.assertIn("کد شاهد", events[0]["result_hint"])
        self.assertEqual(events[0]["witness_code"], "W-100")
        self.assertIn("W-100", events[0]["message"])
        self.assertIn("برگهٔ شاهد", events[0]["message"])
        self.assertEqual(self.printer.calls[0]["text"], "شاهد W-100")

    def test_same_board_twice_prints_twice(self):
        self.deliver()
        self.deliver("witness_sample.txt")
        self.assertEqual(len(self.printer.calls), 2)

    def test_witness_switch_off_means_no_matching(self):
        import witness_bridge as wb
        wb.set_enabled(self.history, False)
        events = self.deliver()
        self.assertEqual(events[0]["result"], "printed")      # مسیر عادی PASS
        self.assertEqual(len(self.printer.calls), 1)

    def test_without_a_witness_bridge_the_normal_path_still_works(self):
        self.bridge.witness_bridge = None
        events = self.deliver()
        self.assertEqual(events[0]["result"], "printed")



class TestStatSplit147(WatchBase):
    """۱.۴۷.۰ — «چند تاش PASS، چند تاش FAIL، چند تاش شاهد» در کارت آمار پایش."""

    def stats(self):
        return self.bridge.status()["stats"]

    def test_status_carries_the_period_block(self):
        period = self.bridge.status()["stats_period"]
        self.assertEqual(period["days"], 1)
        self.assertTrue(period["label"])
        self.assertEqual([item["value"] for item in period["choices"]], [1, 7, 30, 0])

    def test_period_combo_changes_the_card(self):
        self.history.set_period_days(30)
        period = self.bridge.status()["stats_period"]
        self.assertEqual(period["days"], 30)
        self.assertIn("۳۰", period["label"])

    def test_pass_and_fail_are_counted_separately(self):
        self.bridge.start()
        FakeWatcher.instances[0].deliver(self.report("pass_sample.txt", "pass_sample.txt"))
        FakeWatcher.instances[0].deliver(self.report("fail_sample.txt", "fail_sample.txt"))
        stats = self.stats()
        self.assertEqual(stats["pass_printed"], 1)
        self.assertEqual(stats["fail_printed"], 1)
        self.assertEqual(stats["printed"], 2)
        self.assertEqual(stats["witness"], 0)

    def test_duplicate_pass_is_only_a_duplicate(self):
        self.bridge.start()
        path = self.report()
        FakeWatcher.instances[0].deliver(path)
        FakeWatcher.instances[0].deliver(path)
        stats = self.stats()
        self.assertEqual(stats["pass_printed"], 1)
        self.assertEqual(stats["duplicates"], 1)
        self.assertEqual(stats["printed"], 1)

    def test_stats_info_explains_the_new_split(self):
        info = self.bridge.status()["stats_info"]
        self.assertTrue(info)
        joined = json.dumps(info, ensure_ascii=False)
        self.assertIn("PASS", joined)
        self.assertIn("FAIL", joined)


class TestWitnessStat147(WitnessBase):
    """۱.۴۷.۰ — برگهٔ شاهد باید جدا از PASS شمرده شود (نه در سبد PASS)."""

    def test_witness_print_lands_in_the_witness_card(self):
        self.deliver()
        stats = self.bridge.status()["stats"]
        self.assertEqual(stats["witness"], 1)
        self.assertEqual(stats["pass_printed"], 0)
        self.assertEqual(stats["printed"], 0)

    def test_witness_is_not_a_duplicate_of_pass(self):
        self.deliver()
        self.deliver("witness_sample.txt")
        stats = self.bridge.status()["stats"]
        self.assertEqual(stats["witness"], 2)
        self.assertEqual(stats["duplicates"], 0)


class TestQueueMethod(WatchBase):
    """مورد۱ (۱.۶۶.۳۶): روش جدید — رویداد فقط «سریع ثبت» در صف پایدار؛
    پردازش/چاپ با کارگر جداگانه؛ قرارداد چاپ همان قرارداد روش فعلی است."""

    def setUp(self):
        super().setUp()
        watch_bridge.set_watch_method(self.history, "queue")

    def _queue(self):
        return watch_job_queue.WatchJobQueue(self.bridge._queue_db)

    def _pump(self, predicate, timeout=6.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.05)
        return predicate()

    def test_default_is_new_method(self):
        fresh = storage.PrintHistory(os.path.join(self.tmp.name, "fresh.db"))
        self.assertEqual(watch_bridge.watch_method(fresh), "queue")

    def test_method_values_and_errors(self):
        for value in ("queue", "new", "جدید", "صف", ""):
            self.assertEqual(watch_bridge.parse_method(value), "queue", value)
        for value in ("inline", "old", "فعلی", "مستقیم"):
            self.assertEqual(watch_bridge.parse_method(value), "inline", value)
        with self.assertRaises(ValueError):
            watch_bridge.parse_method("magic")

    def test_recovery_policy_values_and_default(self):
        fresh = storage.PrintHistory(os.path.join(self.tmp.name, "fresh2.db"))
        self.assertEqual(watch_bridge.watch_recovery(fresh), "auto")
        self.assertEqual(watch_bridge.set_watch_recovery(fresh, "دستی"), "manual")
        self.assertEqual(watch_bridge.watch_recovery(fresh), "manual")
        with self.assertRaises(ValueError):
            watch_bridge.parse_recovery("گاهی")

    def test_start_activates_queue_and_status_is_complete(self):
        status = self.bridge.start()
        self.assertTrue(status["watching"])
        self.assertEqual(status["method"], "queue")
        self.assertIn("جدید", status["method_label"])
        self.assertEqual(status["recovery_policy"], "auto")
        queue = status["queue"]
        self.assertIsNotNone(queue, "روش جدید باید وضعیت صف بدهد")
        self.assertTrue(queue["owner"], "کارگر باید مالک صف باشد")
        self.assertEqual(queue["pending"], 0)
        self.assertNotIn("روش جدید:", status["message"])
        self.assertNotIn("صف پایدار", status["message"])

    def test_delivered_file_is_processed_through_the_queue(self):
        self.bridge.start()
        path = self.report()
        FakeWatcher.instances[-1].deliver(path)
        self.assertTrue(self._pump(lambda: len(self.bridge._events) >= 1),
                        "رویداد باید بعد از پردازشِ کارگر برسد")
        event = self.bridge._events[-1]
        self.assertEqual(event["result"], "printed")
        self.assertEqual(event["filename"], "pass_sample.txt")
        counts = self._queue().counts()
        self.assertEqual(counts["done"], 1, counts)
        self.assertEqual(counts["pending"] + counts["running"], 0, counts)

    def test_duplicate_delivery_does_not_create_second_job(self):
        self.bridge.start()
        path = self.report()
        watcher = FakeWatcher.instances[-1]
        watcher.deliver(path)
        watcher.deliver(path)          # تکرارِ رویداد با امضای یکسان
        self.assertTrue(self._pump(lambda: self._queue().counts()["done"] == 1))
        time.sleep(0.3)                # اگر کارِ دومی می‌بود، همین‌جا لو می‌رود
        counts = self._queue().counts()
        self.assertEqual(counts["done"], 1, counts)
        self.assertEqual(counts["pending"] + counts["running"], 0, counts)

    def test_stop_keeps_pending_jobs_and_frees_the_lock(self):
        self.bridge.start()
        lock = self.bridge._queue_db + ".lock"
        self.assertTrue(os.path.exists(lock))
        status = self.bridge.stop()
        self.assertFalse(status["watching"])
        self.assertIn("صف", status["message"])
        self.assertFalse(os.path.exists(lock), "توقف تمیز باید قفل را آزاد کند")
        # کارِ ثبت‌نشده بعد از توقف در صف می‌ماند و اجرای بعدی بهش می‌رسد
        queue = self._queue()
        queue.enqueue(self.folder, os.path.join(self.folder, "late.txt"), "3:4")
        self.assertEqual(queue.counts()["pending"], 1)
        self.bridge.start()
        self.assertTrue(self._pump(lambda: self._queue().counts()["failed"] == 1),
                        "اجرای بعدی باید کارِ مانده را بردارد")
        self.bridge.stop()

    def test_status_is_json_safe_with_queue(self):
        self.bridge.start()
        payload = json.dumps(self.bridge.status(), ensure_ascii=False)
        self.assertIn("method", payload)
        self.assertIn("queue", payload)
        self.bridge.stop()

    def test_inline_fallback_when_queue_cannot_be_created(self):
        """اگر صف ساخته نشد، گزارش نباید گم شود — پردازش مستقیم انجام می‌شود."""
        self.bridge.start()
        self.bridge._queue = None       # شبیهٔ خطای دیتابیس صف
        path = self.report()
        FakeWatcher.instances[-1].deliver(path)
        self.assertTrue(self._pump(lambda: len(self.bridge._events) >= 1))
        self.assertEqual(self.bridge._events[-1]["result"], "printed")
        self.bridge.stop()


class TestDuplicatePrintApprovalMessage(unittest.TestCase):
    """۱.۶۶.۴۱ (درخواست صاحب پروژه): چاپِ تکراریِ تأییدشده باید در فیدِ پایش
    هم روشن بگوید «چاپ شد — با تأیید سرپرست» (منبع: process_duplicate)."""

    def test_process_duplicate_message_marks_approval(self):
        path = os.path.join(CODE_DIR, "watch_bridge.py")
        with open(path, encoding="utf-8") as handle:
            src = handle.read()
        self.assertIn("چاپ شد — با تأیید سرپرست", src)


if __name__ == "__main__":
    unittest.main()
