# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست ساختاری رابطِ «تأیید چاپ تکراری» و فیلد سهمیه
# Version: 1.66.38
# -------------------------------------------------------------------
"""قانون ۲ (تست‌اول) — درخواست صاحب پروژه (نسخهٔ رابطِ D2):

«وقتی لیبل تکراری می‌آید باید به کاربر بگوید این لیبل تکراری است و
می‌خواهید چاپش کنید؟ اگر زد بله، باید رمز سرپرست را بزند تا چاپ شود؛
اگر نزد که نمی‌تواند چاپ کند. این سناریو فقط برای لیبل تکراری PASS است.»

این تست‌ها ساختار را می‌سنجد (متن‌ها، شناسه‌ها، سیم‌کشی) — رفتارِ سرور
در `test_dup_auth.py` و `test_desktop_api.py` پوشش داده شده است.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
sys.path.insert(0, CODE_DIR)

import result_labels  # noqa: E402


def read_ui(name):
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def squeeze(text):
    return re.sub(r"\s+", " ", text)


class TestDuplicateDialogMarkup(unittest.TestCase):
    def setUp(self):
        self.html = read_ui("index.html")

    def test_modal_exists_with_the_question(self):
        self.assertIn('id="modal-duplicate"', self.html)
        self.assertIn("این لیبل تکراری است", self.html)
        self.assertIn("می‌خواهید چاپش کنید؟", self.html)

    def test_duplicate_history_result_uses_a_colored_badge(self):
        css = read_ui("style.css")
        js = read_ui("app.js")
        self.assertIn(".result-tag.warn", css)
        self.assertIn("border:1px solid rgba(255,204,0,.35)", css)
        self.assertIn("'result-tag ' + (row.result_tone || row.result)", js)
        self.assertEqual(result_labels.tone(result_labels.RESULT_DUPLICATE), "warn")

    def test_success_result_badges_use_green_border(self):
        css = read_ui("style.css")
        self.assertIn(".result-tag.printed,.result-tag.ok", css)
        self.assertIn("color:var(--success)", css)
        self.assertIn("border:1px solid rgba(0,255,153,.35)", css)

    def test_step1_has_yes_and_no(self):
        self.assertIn('id="btn-dup-yes"', self.html)
        self.assertIn("بله — می‌خواهم چاپ شود", self.html)
        self.assertIn('id="btn-dup-no"', self.html)
        self.assertIn("خیر — چاپ نشود", self.html)

    def test_step2_has_supervisor_password_and_mandatory_reason(self):
        for element_id in ("dup-step2", "f-dup-user", "f-dup-pass",
                           "f-dup-reason", "btn-dup-print", "btn-dup-back",
                           "dup-error", "dup-serial"):
            self.assertIn(f'id="{element_id}"', self.html, element_id)
        self.assertIn("سریال برد:", self.html)
        self.assertNotIn('id="dup-file"', self.html)
        self.assertNotIn('id="dup-uid"', self.html)
        self.assertIn("رمز سرپرست", self.html)
        self.assertIn("دلیل چاپ تکراری (الزامی)", self.html)

    def test_only_pass_scenario_is_stated(self):
        # فقط PASS: هم در دیدگاهِ کد و هم در راهنمای متنی (شکستِ خط‌ها نادیده گرفته می‌شود)
        page = squeeze(self.html)
        self.assertIn("لیبل تکراریِ PASS", page)
        self.assertIn("فقط برای لیبل تکراریِ PASS", page)

    def test_users_form_has_quota_field(self):
        self.assertIn('id="f-quota"', self.html)
        self.assertRegex(self.html,
                         r'id="f-quota"[^>]*type="number"[^>]*min="0"[^>]*max="999"')
        self.assertIn("سهمیهٔ چاپ تکراری در روز", self.html)
        self.assertIn("(۰ = بدون اجازه)", self.html)

    def test_users_table_has_quota_column(self):
        self.assertIn("<th>سهمیهٔ تکراری</th>", self.html)


class TestDuplicateDialogWiring(unittest.TestCase):
    def setUp(self):
        self.js = read_ui("app.js")

    def test_fresh_needs_auth_events_open_the_dialog(self):
        self.assertIn("ev.needs_auth && ev.path", self.js)
        self.assertIn("queueDuplicate", self.js)

    def test_yes_reveals_the_credential_form(self):
        self.assertIn("btn-dup-yes", self.js)
        self.assertIn("$('dup-step2').hidden = false", self.js)

    def test_submit_calls_duplicate_print_with_all_arguments(self):
        self.assertIn("call('duplicate_print', ev.path, user, pass, reason, ev.id)",
                      self.js)
        # اعتبارسنجی سمت رابط: رمز و دلیل قبل از فراخوانی
        self.assertIn("دلیل چاپ تکراری الزامی است", self.js)
        self.assertIn("بدون رمز چاپی انجام نمی‌شود", self.js)

    def test_success_shows_the_quota_message(self):
        # پیام سرور («تکراری چاپ شد — X از Y») همان‌طور که می‌آید نمایش داده می‌شود
        self.assertIn("result.message || 'تکراری چاپ شد.'", self.js)

    def test_user_form_sends_quota_and_renders_it(self):
        self.assertIn("dup_quota_daily: $('f-quota').value", self.js)
        self.assertIn("user.dup_quota_daily != null ? user.dup_quota_daily : 0",
                      self.js)
        self.assertIn("user.dup_quota_daily || 0", self.js)

    def test_dialog_is_wired_to_buttons_form_and_keyboard(self):
        for listener in ("$('btn-dup-no').addEventListener",
                         "$('btn-dup-x').addEventListener",
                         "$('btn-dup-back').addEventListener",
                         "$('dup-step2').addEventListener('submit'",
                         "document.addEventListener('keydown', handleDuplicateKeydown, true)",
                         "event.key === 'Escape'", "event.key !== 'Enter'",
                         "$('dup-step2').requestSubmit()"):
            self.assertIn(listener, self.js, listener)

    def test_web_dialog_raises_native_window_and_limits_printer_retry_once(self):
        launcher = open(os.path.join(CODE_DIR, "ui_launcher.py"), encoding="utf-8").read()
        api = open(os.path.join(CODE_DIR, "desktop_api.py"), encoding="utf-8").read()
        self.assertIn("_set_native_window_topmost", launcher)
        self.assertIn("HWND_TOPMOST", launcher)
        self.assertIn("api._duplicate_window_topmost = _set_native_window_topmost", launcher)
        self.assertIn("call('set_duplicate_dialog_topmost', true)", self.js)
        self.assertIn("call('set_duplicate_dialog_topmost', false)", self.js)
        self.assertIn("attempts_used >= 2", self.js)
        self.assertIn("attempt_id=None", api)
        self.assertIn("prior_attempts >= 2", api)

    def test_desktop_duplicate_dialog_is_topmost_and_has_enter_escape(self):
        with open(os.path.join(CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn('win.attributes("-topmost", True)', source)
        self.assertIn('win.bind("<Return>", _key_accept)', source)
        self.assertIn('win.bind("<Escape>", _key_cancel)', source)
    def test_every_duplicate_event_asks_again(self):
        """درخواست صاحب پروژه (۱.۶۶.۴۰): «هر بار که تکراری میاد باید بپرسه» —
        هیچ حافظه‌ای (localStorage و…) جلوی پرسیدن را نمی‌گیرد؛ فقط لاگ ثبت
        می‌شود. (حافظهٔ «تصمیم قبلاً گرفته شد» حذف شد.)"""
        self.assertNotIn("DUP_SEEN", self.js)
        self.assertNotIn("dupSeen", self.js)
        self.assertNotIn("markDupSeen", self.js)
        self.assertNotIn("localStorage", self.js)
        self.assertIn(
            "fresh.filter((ev) => ev && ev.needs_auth && ev.path)"
            ".forEach(queueDuplicate)", self.js)
        # رویدادِ هم‌زمانِ باز بودنِ پنجره صف می‌شود (پشت سر هم می‌پرسد)
        self.assertIn("if (!$('modal-duplicate').hidden) { DUP.pending.push(ev); return; }",
                      self.js)

    def test_quota_is_shown_to_the_user(self):
        """۱.۶۶.۴۱ (درخواست صاحب پروژه): باقی‌ماندهٔ تأییدها باید جایی دیده
        شود — داخل پنجرهٔ تأیید + پیام وسطِ صفحه به مدت ۱۰ ثانیه."""
        self.assertIn("function loadDupQuota", self.js)
        self.assertIn("call('duplicate_quota')", self.js)
        self.assertIn("باقی‌ماندهٔ تأییدهای امروز", self.js)
        self.assertIn("function showCenterNote", self.js)
        self.assertIn("center-note", self.js)
        self.assertIn("ms || 10000", self.js)
        self.assertIn("id=\"dup-quota\"", read_ui("index.html"))

    def test_decline_renames_the_event_and_logs_it(self):
        """«خیر» ← نوشتهٔ «نیاز به تأیید» نباید بماند: «رد شده» + ثبت در لاگ."""
        self.assertIn("function markDuplicateDeclined", self.js)
        self.assertIn("target.result_label = 'تکراری — رد شده'", self.js)
        self.assertIn("call('duplicate_declined', ev.path)", self.js)
        # دکمهٔ «خیر» همین را صدا می‌زند
        self.assertIn("markDuplicateDeclined(ev);", self.js)
        self.assertIn("تکراری — رد شد؛ چاپی انجام نشد.", self.js)


class TestLabelsAndStyles(unittest.TestCase):
    def test_live_duplicate_message_says_awaiting_confirmation(self):
        source = read_ui(os.path.join("..", "Code", "watch_bridge.py"))
        self.assertIn("تکراری — در انتظار تأیید", source)

    def test_catalog_mentions_the_confirmation_flow(self):
        hint = result_labels.hint("duplicate")
        self.assertIn("تأیید", hint)
        self.assertIn("رمز سرپرست", hint)
        self.assertIn("دلیل", hint)
        cards = {c["key"]: c for c in result_labels.stats_info({})}
        self.assertEqual(cards["duplicates"]["label"], "تکراری")

    def test_css_styles_the_dialog(self):
        css = read_ui("style.css")
        self.assertIn("#modal-duplicate .modal-card{", css)
        self.assertIn(".dup-question{", css)
        self.assertIn(".dup-info{", css)


class TestBarcodeHistoryUI(unittest.TestCase):
    def test_trace_fields_are_visible_in_history(self):
        html, js = read_ui("index.html"), read_ui("app.js")
        for field in ("row.test_date", "row.test_time", "row.confirmer", "row.approval_reason", "row.detail"):
            self.assertIn(field, js)
        for title in ("تاریخ تست", "ساعت تست", "تأییدکننده", "دلیل تأیید"):
            self.assertIn(title, html)

    def test_barcode_navigation_and_table(self):
        html = read_ui("index.html")
        js = read_ui("app.js")
        self.assertNotIn('id="nav-barcode"', html)
        for value in ('id="hist-barcode"', 'id="btn-hist-barcode"', '<th>سریال</th>', '<th>اپراتور</th>'):
            self.assertIn(value, html)
        self.assertIn("call('history_barcode'", js)
        self.assertIn('row.serial', js)
        self.assertIn('row.user', js)


if __name__ == "__main__":
    unittest.main()
