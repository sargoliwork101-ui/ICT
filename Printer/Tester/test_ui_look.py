# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست ظاهر رابط تازه (WebView2) — قرارداد «ظاهر مدرن + هم‌رنگ Analyzer»
# Version: 1.48.0
# -------------------------------------------------------------------
"""قوانین ظاهری رابط تازه (قانون ۲ — تست‌اول).

این تست‌ها منطق برنامه را نمی‌سنجند؛ فقط چیزهایی را قفل می‌کنند که «ظاهر» را
مدرن و هم‌رنگ ICT Analyzer نگه می‌دارند و اگر خراب شوند، کاربر آن را می‌بیند:

  ۱) **باگ ۱.۳۹.۰:** کلاس‌های `display:grid/flex` روی ویژگی `hidden` غلبه می‌کردند
     و هر دو نما (چاپ + کاربران) هم‌زمان دیده می‌شدند. تا وقتی `[hidden]` با
     `!important` نیامده، این تست قرمز است.
  ۲) پالت رنگ باید همان توکن‌های `style.css` برنامهٔ ICT Analyzer باشد.
  ۳) فونت وزیرمتن باید از فایل محلی خود پروژه بیاید (آفلاین — قانون ۹).
  ۴) هر کلاسی که `app.js` می‌سازد یا عوض می‌کند باید در CSS استایل داشته باشد.
  ۵) آیکون‌ها داخل خود صفحه‌اند (sprite) و هیچ منبع اینترنتی وجود ندارد.
  ۶) رندر ردیف‌های جدول نباید از `innerHTML` استفاده کند (XSS — قانون ۶).
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))
FONT_DIR = os.path.abspath(os.path.join(HERE, "..", "Assets", "fonts"))


def read(name):
    with open(os.path.join(UI_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def remove_comments(markup):
    """توضیح‌های HTML را برمی‌دارد تا تست‌های «چیزی حذف شد» به کامنت گیر ندهند."""
    return re.sub(r"<!--.*?-->", "", markup, flags=re.S)


class TestOffline(unittest.TestCase):
    """قانون ۹: هیچ منبع اینترنتی در رابط نباشد."""

    def test_no_external_urls(self):
        for name in ("index.html", "style.css", "app.js"):
            text = read(name)
            self.assertIsNone(re.search(r"https?://", text),
                              f"{name}: لینک اینترنتی دارد")
            self.assertNotIn("@import", text, f"{name}: @import خارجی دارد")
            self.assertNotIn("cdn", text.lower(), f"{name}: به CDN اشاره می‌کند")

    def test_no_remote_images_or_scripts(self):
        html = read("index.html")
        self.assertIsNone(re.search(r"<(?:img|iframe|link[^>]+href=\"//)", html),
                          "تصویر/iframe خارجی در صفحه است")


class TestLocalFont(unittest.TestCase):
    """وزیرمتن باید از Assets خود پروژه لود شود، نه از اینترنت و نه از سیستم."""

    def test_font_faces_point_to_existing_local_files(self):
        css = read("style.css")
        faces = re.findall(r"@font-face\s*{([^}]*)}", css)
        self.assertGreaterEqual(len(faces), 3, "فونت محلی تعریف نشده")
        for block in faces:
            self.assertIn("Vazirmatn", block)
            match = re.search(r"url\(\s*[\"']?([^\"')]+)", block)
            self.assertIsNotNone(match, f"بدون url: {block!r}")
            path = os.path.normpath(os.path.join(UI_DIR, match.group(1)))
            self.assertTrue(os.path.isfile(path), f"فایل فونت نیست: {path}")

    def test_body_uses_vazirmatn_first(self):
        css = read("style.css")
        family = re.search(r"body\s*{[^}]*font-family\s*:\s*([^;]+);", css, re.S)
        self.assertIsNotNone(family, "بدنهٔ صفحه فونت مشخصی ندارد")
        self.assertIn("Vazirmatn", family.group(1))

    def test_bundled_font_files_exist(self):
        for name in ("Vazirmatn-Regular.ttf", "Vazirmatn-Medium.ttf", "Vazirmatn-Bold.ttf"):
            self.assertTrue(os.path.isfile(os.path.join(FONT_DIR, name)), name)


class TestAnalyzerPalette(unittest.TestCase):
    """توکن‌های رنگ باید همان مقادیر برنامهٔ ICT Analyzer باشند."""

    TOKENS = {
        "--bg": "#0b1120",            # --bg-main
        "--panel-solid": "#1e293b",   # --glass-panel
        "--primary": "#00f2ff",       # --primary
        "--success": "#00ff99",       # --success
        "--danger": "#ff0055",        # --danger
        "--warning": "#ffcc00",       # --warning
        "--text": "#f8fafc",          # --text-main
        "--muted": "#94a3b8",         # --text-muted
        "--deep": "#0072ff",          # انتهای گرادیان دکمهٔ اصلی
    }

    def test_tokens_match_analyzer(self):
        css = read("style.css")
        root = re.search(r":root\s*{([^}]*)}", css, re.S)
        self.assertIsNotNone(root, ":root پیدا نشد")
        block = root.group(1)
        for name, value in self.TOKENS.items():
            self.assertRegex(block, rf"{re.escape(name)}\s*:\s*{re.escape(value)}\s*;",
                             f"توکن {name} باید {value} باشد")

    def test_primary_button_uses_analyzer_gradient(self):
        css = read("style.css")
        self.assertRegex(css, r"linear-gradient\(135deg\s*,\s*#00c6ff\s*,\s*#0072ff\)",
                         "گرادیان دکمهٔ اصلی باید همان Analyzer باشد")

    def test_dark_color_scheme_is_declared(self):
        """تا فهرست‌های کشویی و اسکرول‌بار بومی هم تیره رندر شوند."""
        css = read("style.css")
        root = re.search(r":root\s*{([^}]*)}", css, re.S).group(1)
        self.assertRegex(root, r"color-scheme\s*:\s*dark")


class TestHiddenGuard(unittest.TestCase):
    """باگ ۱.۳۹.۰: ویژگی hidden باید همیشه برنده باشد."""

    def test_hidden_attribute_wins_over_layout_classes(self):
        css = read("style.css")
        self.assertRegex(css, r"\[hidden\]\s*{[^}]*display\s*:\s*none\s*!important",
                         "بدون این قاعده، نمای چاپ و کاربران هم‌زمان دیده می‌شوند")

    def test_views_start_hidden_in_markup(self):
        html = read("index.html")
        self.assertRegex(html, r'id="view-users"[^>]*hidden')
        self.assertRegex(html, r'id="toolbar-users"[^>]*hidden')


class TestClassContract(unittest.TestCase):
    """هر کلاسی که app.js می‌سازد/عوض می‌کند باید در CSS استایل داشته باشد."""

    REQUIRED = (
        ".tab", ".tab.active", ".tab:hover",
        ".pill", ".pill.on", ".pill .dot", ".pill.on .dot",
        ".role-tag", ".code-tag", ".chip-var",
        ".toast", ".toast.ok", ".toast.err",
        "tbody tr.selected", "tbody tr:hover",
        ".btn", ".btn-primary", ".btn-ghost", ".btn-danger", ".btn[disabled]",
        ".muted", ".empty",
    )

    def test_every_js_class_is_styled(self):
        css = read("style.css")
        for selector in self.REQUIRED:
            self.assertIn(selector, css, f"استایل «{selector}» در CSS نیست")

    def test_toast_is_positioned_and_animated(self):
        css = read("style.css")
        toast = re.search(r"\.toast\s*{([^}]*)}", css, re.S)
        self.assertIsNotNone(toast)
        self.assertIn("position:fixed", toast.group(1).replace(" ", ""))


class TestModernStructure(unittest.TestCase):
    """ساختار مدرن: نوار کناری + ناوبری + کارت + آیکون‌های درون‌صفحه‌ای."""

    def test_sidebar_navigation_exists(self):
        html = read("index.html")
        self.assertRegex(html, r'<aside[^>]*class="[^"]*sidebar[^"]*"')
        self.assertRegex(html, r'<nav[^>]*id="tabs"')
        self.assertEqual(
            sorted(re.findall(r'class="tab(?:\s+active)?"[^>]*data-view="([a-z]+)"', html)),
            ["guide", "history", "logs", "print", "settings", "users", "witness"],
            "نوار کناری باید هر هفت نمای برنامه را داشته باشد (۱.۴۳.۰: «پیش‌نمایش» تب جدا نیست؛ "
            "۱.۴۵.۰: «درایور» زیرتبِ تنظیمات شد و «راهنما» تب تازه گرفت)")

    def test_icons_are_inline_sprite(self):
        html = read("index.html")
        used = set(re.findall(r'<use[^>]+href="#([^"]+)"', html))
        defined = set(re.findall(r'<symbol[^>]+id="([^"]+)"', html))
        self.assertTrue(used, "هیچ آیکونی در صفحه نیست")
        self.assertEqual(used - defined, set(), "آیکون تعریف‌نشده در صفحه هست")
        self.assertGreaterEqual(len(used), 10, "آیکون‌های کافی برای ظاهر مدرن نیست")

    def test_cards_and_page_headers_exist(self):
        html = read("index.html")
        self.assertGreaterEqual(html.count('class="card'), 4)
        self.assertGreaterEqual(html.count("page-head"), 2)
        self.assertIn("statusbar", html)

    def test_responsive_and_reduced_motion_rules(self):
        css = read("style.css")
        self.assertIn("@media", css)
        self.assertIn("prefers-reduced-motion", css)


class TestPrintPageLayout(unittest.TestCase):
    """۱.۴۲.۳ — ۱۵ رویداد آخر، دکمه‌ٔ آیکونی، و پیام/تأیید فارسی با ظاهر برنامه."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    def test_watch_limit_defaults_to_fifteen_and_is_configurable(self):
        """۱.۴۲.۴: پیش‌فرض ۱۵، ولی از «⚙ تنظیمات» قابل تغییر است."""
        self.assertIn("const WATCH_LIMIT_DEFAULT = 15;", self.js)
        self.assertIn("const shown = WATCH.events.slice(0, limit);", self.js)
        self.assertIn("slice(0, WATCH_EVENTS_MAX)", self.js)   # کش محلی به سقف نمایش بریده نشود
        self.assertIn("if (data.limit) WATCH.limit = data.limit;", self.js)
        self.assertIn('id="set-watch-limit"', self.html)
        self.assertIn("watch_limit: $('set-watch-limit').value.trim()", self.js)
        self.assertIn("$('set-watch-limit').value = data.watch_limit", self.js)

    def test_the_crowding_note_is_gone_148(self):
        """۱.۴۸.۰: «این یادداشت را بردار — تعدادش را در تنظیمات عوض می‌کنم»."""
        self.assertNotIn('id="watch-note"', self.html)
        self.assertNotIn("رویداد آخر همین نشست", remove_comments(self.html))
        self.assertNotIn("$('watch-note')", self.js)
        # سقف نمایش همچنان از تنظیمات خوانده و روی فهرست اعمال می‌شود
        self.assertIn("const shown = WATCH.events.slice(0, limit);", self.js)

    def test_first_page_buttons_are_icon_only_with_tooltips(self):
        for element in ("btn-test-text", "btn-save-tpl", "btn-folder",
                        "btn-print-pass", "btn-print-fail"):
            block = re.search(r'<button[^>]*id="%s"[^>]*>.*?</button>' % element,
                              self.html, re.S)
            self.assertIsNotNone(block, element)
            markup = block.group(0)
            self.assertIn("btn-icon", markup, element + " باید آیکونی باشد")
            self.assertIn("title=", markup, element + " باید تولتیپ داشته باشد")
            self.assertIn("aria-label=", markup, element + " باید برچسب دسترسی‌پذیری داشته باشد")
            self.assertNotIn("<span>", markup, element + " دیگر متن دکمه ندارد")

    def test_no_native_browser_dialogs(self):
        self.assertNotIn("window.confirm(", self.js)
        self.assertNotIn("window.alert(", self.js)
        self.assertNotIn("confirm(", self.js.replace("askConfirm(", "").replace("closeConfirm(", ""))

    def test_confirm_dialog_is_in_app_and_persian(self):
        self.assertIn('id="modal-confirm"', self.html)
        for element in ("confirm-title-text", "confirm-message", "btn-confirm-ok",
                        "btn-confirm-cancel"):
            self.assertIn(f'id="{element}"', self.html, element)
        self.assertIn(">تأیید</button>", self.html)
        self.assertIn(">انصراف</button>", self.html)
        self.assertIn("function askConfirm(", self.js)
        self.assertIn("function closeConfirm(", self.js)
        # همان فونت و ظاهر برنامه
        self.assertIn(".confirm-message", self.css)
        self.assertIn("white-space:pre-line", self.css)


class TestWitnessEditing(unittest.TestCase):
    """۱.۴۲.۲ — «نمی‌شود نمونه‌های شاهد را انتخاب و ویرایش کرد»."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")

    def test_every_row_has_an_explicit_edit_button(self):
        """۱.۴۵.۰: دکمهٔ «ویرایش» متن ندارد و آیکون است — همان کنش، با تولتیپ."""
        self.assertIn("const iconButton = (icon, title, label, handler) =>", self.js)
        self.assertIn("iconButton('pencil', 'باز کردن این کد برای ویرایش'", self.js)
        self.assertIn("() => selectWitness(key))", self.js)

    def test_row_click_opens_the_code_for_editing(self):
        self.assertIn("tr.addEventListener('click', () => selectWitness(key));", self.js)

    def test_selecting_scrolls_to_the_form_and_focuses_the_code(self):
        self.assertIn("function focusWitnessForm()", self.js)
        self.assertIn("card.scrollIntoView", self.js)
        self.assertIn("code.focus(", self.js)
        self.assertIn("focusWitnessForm();", self.js)

    def test_selecting_is_confirmed_in_the_status_bar(self):
        self.assertIn("برای ویرایش باز شد", self.js)
        self.assertIn("id=\"wit-form-card\"", self.html)

    def test_sheet_text_is_never_wiped_on_select(self):
        self.assertIn("if (row.template !== undefined && row.template !== null)", self.js)

    def test_page_tells_the_user_how_to_edit(self):
        # کاربر خواسته متن راهنمای زیر عنوان «نمونه‌های شاهد» حذف شود؛
        # توضیح ویرایش روی عنوان کارت جدول باقی می‌ماند.
        self.assertNotIn("روی ردیف کلیک کنید یا آیکون مدادِ همان ردیف", self.html)
        self.assertNotIn("هر کد شاهد برگهٔ چاپ مخصوص خودش را دارد", self.html)
        self.assertIn("برای ویرایش روی ردیف بزنید", self.html)


class TestWitnessLayout145(unittest.TestCase):
    """۱.۴۵.۰ — «جایگاه X/Y یک متن خواندنی کنار خودِ کادر باشد» و ردیف‌ها آیکونی."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    def test_no_separate_xy_inputs_on_the_witness_page(self):
        self.assertNotIn('id="wit-x"', self.html)
        self.assertNotIn('id="wit-y"', self.html)
        self.assertNotIn("$('wit-x')", self.js)
        self.assertNotIn("$('wit-y')", self.js)

    def test_offset_is_a_read_only_line_next_to_the_text_box(self):
        self.assertIn('id="off-wit"', self.html)
        start = self.html.index('id="wit-meta"')
        block = self.html[start:self.html.index('class="form-actions wit-actions"', start)]
        self.assertIn('class="foot-left"', block)
        self.assertIn('id="wit-font"', block)
        self.assertIn('id="btn-wit-preview"', block)
        self.assertIn(".sheet-meta{", self.css)
        self.assertIn(".offset{", self.css)

    def test_saving_the_text_keeps_the_stored_offset(self):
        """ذخیرهٔ فرم نباید جایگاهِ ثبت‌شده را صفر کند (چون کادر ورودی نیست)."""
        self.assertIn("offset_x_mm: String(WITNESS.offset[0]),", self.js)
        self.assertIn("offset_y_mm: String(WITNESS.offset[1]),", self.js)

    def test_row_actions_are_icon_only_with_tooltips(self):
        self.assertIn("const iconButton = (icon, title, label, handler) =>", self.js)
        for icon, title in (("pencil", "باز کردن این کد برای ویرایش"),
                            ("copy", "ساخت یک کد شاهد تازه با همین تنظیمات"),
                            ("printer", "چاپ برگهٔ همین کد")):
            self.assertIn("iconButton('%s', '%s'" % (icon, title), self.js)
        self.assertIn("button.setAttribute('aria-label', label);", self.js)
        self.assertIn("row-actions--icons", self.js)
        self.assertIn(".row-actions--icons", self.css)
        # دیگر هیچ‌کدام از این دکمه‌ها متن ندارند
        for label in ("'ویرایش');", "'چاپ برگه');", "'کپی');"):
            self.assertNotIn("btn btn-ghost btn-sm', " + label, self.js)

    def test_witness_commands_are_in_a_dedicated_section(self):
        section = self.html[self.html.index('id="view-witness"'):self.html.index('id="view-settings"')]
        self.assertNotIn('id="wit-slice-note"', section)
        self.assertIn('id="wit-vars"', section)


class TestSettingsDriverTab(unittest.TestCase):
    """۱.۴۵.۰ — «تنظیمات درایو هم بزار توی همون تب تنظیمات»."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")

    def test_driver_is_a_settings_sub_tab(self):
        self.assertNotIn('data-view="driver"', self.html)
        self.assertNotIn('id="view-driver"', self.html)
        self.assertIn('data-sub="driver"', self.html)
        self.assertIn('id="set-driver"', self.html)
        # ۱.۶۶.۱۳۷: تبِ «ورود ادمین» (security) بین «theme» و «print» نشست
        self.assertIn("const SUBS = ['theme', 'security', 'print', 'text', 'backup', "
                      "'driver', 'db'];", self.js)

    def test_driver_controls_live_inside_that_pane(self):
        pane = re.search(r'<div class="subpanel subpanel-stack" id="set-driver".*?\n      </div>',
                         self.html, re.S).group(0)
        for element in ("drv-rows", "drv-forms", "btn-drv-prefs", "btn-drv-props",
                        "btn-drv-test", "btn-drv-refresh", "drv-name"):
            self.assertIn('id="%s"' % element, pane, element)

    def test_driver_data_loads_when_the_sub_tab_opens(self):
        self.assertIn("if (name === 'driver') loadDriver();", self.js)
        self.assertNotIn("else if (name === 'driver') loadDriver();", self.js)


class TestWitnessSelectionIdentity(unittest.TestCase):
    """۱.۴۲.۵ — «هر دو ردیف انتخاب می‌شد و تغییرش نمی‌داد».

    ریشه: انتخاب با «شناسهٔ داخلی» مقایسه می‌شد؛ اگر شناسه به رابط نرسد (یا تکراری
    باشد) `row.id === selected` برای همهٔ ردیف‌ها درست می‌شود. حالا «کد» یکتا مرجع است.
    """

    def setUp(self):
        self.js = read("app.js")
        self.css = read("style.css")

    def test_identity_is_the_unique_code(self):
        self.assertIn("function witnessKey(row)", self.js)
        self.assertIn("return 'c:' + code;", self.js)
        self.assertIn("function witnessRowByKey(key)", self.js)
        self.assertNotIn("item.id === WITNESS.selected", self.js)

    def test_duplicate_or_idless_rows_cannot_both_light_up(self):
        self.assertIn("const seen = new Set();", self.js)
        self.assertIn("if (!key || seen.has(key)) return false;", self.js)
        self.assertIn("const isSelected = Boolean(key) && key === WITNESS.selected;", self.js)
        self.assertIn("tr.className = isSelected ? 'selected' : '';", self.js)

    def test_every_click_lands_on_its_own_row(self):
        for needle in ("witnessRowByKey(wanted)",
                       "String(item.id) === wanted",
                       "String(item.code || '').trim().toLowerCase() === lowered"):
            self.assertIn(needle, self.js)

    def test_saving_sends_the_numeric_id_and_the_code(self):
        self.assertIn("id: witnessIdOf(current),", self.js)
        self.assertIn("sample_code: current ? (current.code || '') : '',", self.js)

    def test_print_and_delete_stay_on_the_clicked_row(self):
        self.assertIn("call('witness_print', witnessIdOf(row), row.code || '',", self.js)
        self.assertIn("call('witness_delete', witnessIdOf(row), row.code || '')", self.js)

    def test_selected_row_looks_different_from_hover(self):
        self.assertIn("tbody tr.selected{background:rgba(var(--accent-rgb),.16)", self.css)
        self.assertIn("tbody tr:hover{background:rgba(var(--accent-rgb),.05)}", self.css)
        self.assertIn("tbody tr.selected td:first-child{box-shadow:inset -3px 0 0 var(--primary)}",
                      self.css)


class TestPrintPageFeedback(unittest.TestCase):
    """۱.۴۲.۱ — «متن/فونت ذخیره نمی‌شود و چاپ نمی‌شود»: چه چیزهایی باید تضمین شود."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")

    def test_footer_has_no_webview_or_server_badge(self):
        self.assertNotIn('id="mode"', self.html)
        self.assertNotIn("WebView2 — بدون سرور", self.html)
        self.assertNotIn("بدون سرور", self.html)
        self.assertNotIn("$('mode')", self.js)

    def test_preview_is_not_a_sidebar_tab_but_an_icon_next_to_each_box(self):
        """۱.۴۳.۰: «صفحهٔ پیش‌نمایش رو کلا جدا کن و از توی منوی سمت راست بردار و یک
        آیکون کنار هر کادر باشه» — نه تبی در منو، بلکه 🎯 کنار هر کادر."""
        order = re.findall(r'data-view="([a-z]+)"', self.html)
        self.assertEqual(order[:2], ["print", "history"])
        self.assertNotIn("position", order, "تب «پیش‌نمایش» باید از منو برداشته شود")
        for element in ("btn-pos-pass", "btn-pos-fail", "btn-wit-preview"):
            self.assertIn(f'id="{element}"', self.html, f"{element} نیست")
        self.assertRegex(self.html, r'id="modal-position"[^>]*hidden')

    def test_save_shows_a_persistent_state_next_to_the_buttons(self):
        self.assertIn('id="tpl-state"', self.html)
        self.assertIn("function tplState(", self.js)
        self.assertIn("say(message", self.js)

    def test_print_sends_what_is_on_screen(self):
        self.assertIn("call('print_test', kind, box.value, font.value.trim(), styleGet(kind))",
                      self.js)
        self.assertIn("call('print_test_text'", self.js)

    def test_edits_are_saved_automatically(self):
        self.assertIn("function queueTemplateSave()", self.js)
        for element in ("tpl-pass", "tpl-fail", "font-pass", "font-fail"):
            self.assertIn(f"'{element}'", self.js)
        self.assertIn("saveTemplates({ quiet: true })", self.js)

    def test_persian_digits_and_font_limits_are_checked_in_the_ui(self):
        self.assertIn("function latinDigits(", self.js)
        self.assertIn("function fontIsValid(", self.js)
        self.assertIn("size >= 6 && size <= 120", self.js)
        # فونت نامعتبر نباید ذخیرهٔ خودکار متن را متوقف کند
        self.assertIn("if (quiet && !fontIsValid(payload[key])) delete payload[key];", self.js)

    def test_render_does_not_overwrite_the_field_being_typed(self):
        self.assertIn("node !== document.activeElement", self.js)


class TestPositionFlow(unittest.TestCase):
    """موارد ۱ تا ۳ درخواست ۱.۴۲.۰ — رفتار دکمه‌های «پیش‌نمایش جایگاه».

    ۱) «ثبت جایگاه» = ذخیره و بستن پیش‌نمایش · ۲) «بستن» = بستن بدون ذخیره و بدون
    پرسش · ۳) «چاپ همین» = چاپ با جایگاه روی صفحه، ماندن در صفحه و هیچ ذخیره‌ای.
    """

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")

    def test_save_button_saves_and_closes(self):
        self.assertIn("if (await commitPosition()) closePosition();", self.js)

    def test_close_button_exists_and_closes_without_a_question(self):
        self.assertIn('id="btn-pos-close"', self.html)
        self.assertIn("$('btn-pos-close').addEventListener('click', closePosition);", self.js)
        self.assertNotIn("جایگاه هنوز ثبت نشده است. ثبت شود؟", self.js)
        self.assertNotIn("جایگاه هنوز ثبت نشده است؛ بدون ثبت خارج می‌شوید؟", self.js)

    def test_print_stays_on_the_page_and_saves_nothing(self):
        self.assertIn("$('btn-pos-print').addEventListener('click', printPositionCurrent);",
                      self.js)
        self.assertIn("call('position_print', target.kind, POS.x, POS.y", self.js)
        self.assertNotIn("if (await commitPosition()) printTest(POS.kind);", self.js)


class TestPerBoxFontAndKeys(unittest.TestCase):
    """۱.۴۳.۱ — فونت هر کادر کنار خودش، آیکون خطیِ چشم، و کلیدهای مکان‌نما در مودال."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    def test_preview_icon_is_a_standard_line_eye(self):
        self.assertIn('id="i-eye"', self.html)
        self.assertRegex(self.html, r'<symbol id="i-eye"[^>]*>.*<circle', )
        for element in ("btn-pos-pass", "btn-pos-fail", "btn-wit-preview"):
            block = self.html[self.html.index(f'id="{element}"'):]
            block = block[:block.index("</button>")]
            self.assertIn('href="#i-eye"', block, f"{element} آیکون چشم ندارد")
            self.assertNotIn('href="#i-target"', block, f"{element} هنوز آیکون هدف دارد")

    def test_font_editor_is_in_preview(self):
        for element in ("font-pass", "font-fail", "wit-font"):
            self.assertRegex(self.html, rf'id="{element}" type="hidden"')
        modal = self.html[self.html.index('id="modal-position"'):]
        modal = modal[:modal.index('class="pos-actions"')]
        # ۱.۶۶.۱۰۱: ویرایشگر فونت داخل ستون چپِ گزینه‌های همان پنجره است
        self.assertIn('class="pos-side"', modal)
        self.assertIn('id="pos-font"', modal[modal.index('class="pos-side"'):])

    def test_arrow_pad_is_gone_148(self):
        """۱.۴۸.۰: «فلش‌های جابه‌جایی را بردار» — فقط کلیدهای جهت‌دار می‌مانند."""
        self.assertNotIn('id="pos-pad"', self.html)
        for direction in ("up", "down", "left", "right"):
            self.assertNotIn(f'data-nudge="{direction}"', self.html)
        self.assertNotIn(".pos-pad-btn", self.css)
        self.assertIn("function nudgeLocal(", self.js)      # کلیدها سرِ جایشان

    def test_arrow_keys_are_handled_in_capture_phase(self):
        self.assertIn("window.addEventListener('keydown'", self.js)
        key_block = self.js[self.js.index("window.addEventListener('keydown'"):]
        key_block = key_block[:key_block.index("}, true);") + len("}, true);")]
        self.assertIn("nudgeLocal(", key_block)
        self.assertIn("nudgeElement(", key_block)
        self.assertIn("function nudgeLocal(", self.js)
        # دیگر از مسیر سرور و «بین دکمه‌ها» جابه‌جا نمی‌شود
        self.assertNotIn("call('position_nudge'", self.js)

    def test_font_is_sent_with_every_position_call(self):
        for call in ("position_preview", "position_commit", "position_print"):
            index = self.js.index(f"call('{call}'")
            block = self.js[index:index + 260]
            self.assertIn("positionFont(target)", block, f"{call} فونت را نمی‌فرستد")
        self.assertIn("function positionFont(target)", self.js)
        self.assertIn("applyFontToBox(", self.js)

    def test_font_field_does_not_hijack_arrows(self):
        """۱.۶۶.۱۰۴: کلیدهای جهت‌دار فقط در کادرهای متنی برای خودِ کادر می‌مانند؛
        منوها و کادرهای عددی دیگر جایگاه را نمی‌دزدند (گزارش «چپ می‌زنم می‌ره پایین»)."""
        self.assertIn("const keepsArrows = tag === 'TEXTAREA'", self.js)
        self.assertIn("['number', 'range', 'checkbox', 'radio'].includes(targetType)", self.js)
        self.assertIn("if (keepsArrows) return;", self.js)
        self.assertNotIn("if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;",
                         self.js)


class TestOffsetFontSummaryAndBarcode(unittest.TestCase):
    """۱.۴۴.۰ — «آفست و سایز فونت هر کادر زیرش نوشته شود» + «بارکد قطعه» با بارکدخوان."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    # ---------- ۱) خطِ آفست/فونت زیر هر کادر ----------
    def test_every_box_has_a_summary_beside_its_offset(self):
        for kind in ("pass", "fail"):
            start = self.html.index('class="card panel panel--' + kind + '"')
            foot = self.html[self.html.index('class="foot-left"', start):self.html.index('class="foot-actions"', start)]
            self.assertIn('id="off-' + kind + '"', foot)
            self.assertIn('class="offset panel-summary" id="sum-' + kind + '"', foot)
        self.assertIn(".panel-summary", self.css)

    def test_summary_is_built_from_offset_and_font(self):
        # ۱.۴۸.۰: «دوجا X و Y را می‌نویسی، یکی‌اش کن» — خطِ خلاصه فقط فونت و سبک
        self.assertIn("function summaryText(font, style)", self.js)
        self.assertIn("`فونت: ${fontText} · سبک: ${styleLabel(style)}`", self.js)
        self.assertNotIn("آفست: X=", self.js)
        self.assertIn("function updatePanelSummaries()", self.js)
        self.assertIn("function updateWitnessSummary()", self.js)
        # بعد از هر تغییر فونت، خطِ همان کادر تازه می‌شود
        self.assertIn("updatePanelSummaries();\n  queueTemplateSave();", self.js)
        self.assertIn("['font-pass', 'font-fail'].forEach((id) => {", self.js)
        # ۱.۴۵.۰: کادر X/Y نیست — فقط فونت و جایگاهِ خواندنی
        self.assertIn("['wit-font'].forEach((id) => {", self.js)

    def test_summary_says_auto_when_the_font_is_empty(self):
        self.assertIn(": 'خودکار';", self.js)

    # ---------- ۲) بارکد قطعه ----------
    def test_barcode_field_exists_next_to_the_sample_code(self):
        self.assertIn('id="wit-barcode"', self.html)
        block = self.html[self.html.index('id="wit-barcode"') - 260:
                          self.html.index('id="wit-barcode"') + 260]
        self.assertIn('dir="ltr"', block)
        self.assertIn("بارکد قطعه", block)
        self.assertIn("بارکدخوان", block)

    def test_table_shows_the_barcode_column(self):
        head = self.html[self.html.index("کد شاهد</th>"):]
        self.assertIn("بارکد قطعه</th>", head[:200])
        self.assertIn("row.part_barcode ? 'barcode-cell' : 'muted'", self.js)

    def test_barcode_is_normalized_like_python(self):
        self.assertIn("function normalizeBarcode(value)", self.js)
        self.assertIn("function cleanBarcode(value)", self.js)
        self.assertIn(".toUpperCase()", self.js)

    def test_scanner_enter_looks_the_sample_up(self):
        self.assertIn('id="btn-wit-scan"', self.html)
        self.assertIn("$('wit-barcode').addEventListener('keydown'", self.js)
        self.assertIn("lookupBarcode()", self.js)
        self.assertIn("call('witness_by_barcode'", self.js)
        # Enter/Tab جاافتاده از بارکدخوان همان لحظه پاک می‌شود
        self.assertIn("replace(/[\\r\\n\\t]/g, '')", self.js)

    def test_barcode_is_saved_with_the_sheet(self):
        self.assertIn("part_barcode: cleanBarcode($('wit-barcode').value)", self.js)
        self.assertIn("$('wit-barcode').value = row.part_barcode || ''", self.js)


class TestWitnessPage(unittest.TestCase):
    """مورد ۴ درخواست ۱.۴۲.۰ — صفحهٔ «نمونه‌های شاهد» با دسترسی قابل تنظیم."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")

    def test_tab_is_gated_by_the_witness_permission(self):
        self.assertIn('data-view="witness" data-perm="witness"', self.html)

    def test_page_is_hidden_in_the_markup(self):
        self.assertRegex(self.html, r'id="view-witness"[^>]*hidden')

    def test_form_and_table_elements_exist(self):
        for element in ("view-witness", "wit-code", "wit-title", "wit-font",
                        "wit-template", "wit-rows", "wit-empty", "btn-wit-save",
                        "btn-wit-print", "btn-wit-delete"):
            self.assertIn(f'id="{element}"', self.html, element)

    def test_global_switch_removed_in_favor_of_roles(self):
        self.assertNotIn('id="set-witness"', self.html)

    def test_rows_are_rendered_without_innerhtml(self):
        start = self.js.index("function renderWitness")
        end = self.js.index("function selectWitness", start)
        block = self.js[start:end]
        self.assertIn("textContent", block)
        self.assertNotIn("innerHTML", block)

    def test_print_goes_through_the_bridge(self):
        self.assertIn("call('witness_print', witnessIdOf(row), row.code || '',", self.js)
        self.assertIn("call('witness_save'", self.js)
        self.assertIn("call('witness_delete', witnessIdOf(row), row.code || '')", self.js)


class TestSafeRendering(unittest.TestCase):
    """قانون ۶: دادهٔ کاربر (نام کاربری/کد) نباید به HTML تزریق شود."""

    def test_no_innerhtml_anywhere(self):
        js = read("app.js")
        self.assertNotIn("innerHTML", js,
                         "رندر با innerHTML راه تزریق HTML از کد کاربر است")

    def test_rows_use_text_content(self):
        js = read("app.js")
        start = js.index("function renderRows")
        end = js.index("function buildRoleOptions", start)
        block = js[start:end]
        self.assertIn("textContent", block)
        self.assertIn("role-tag", block)
        self.assertIn("code-tag", block)

    def test_click_behaviour_is_preserved(self):
        js = read("app.js")
        start = js.index("function renderRows")
        end = js.index("function buildRoleOptions", start)
        block = js[start:end]
        self.assertIn("selectUser(user.username)", block)


class TestTextStyleIcons145(unittest.TestCase):
    """۱.۴۵.۰ — «کنار اندازهٔ فونت، آیکون ضخیم/مورب/زیرخط/خط‌خورده.»

    هر چهار جای رابط باید همین گروه آیکون را داشته باشند: کادر PASS، کادر FAIL،
    برگهٔ شاهد و مودال «پیش‌نمایش و جایگاه» — چون هر کدام سبک خودش را دارد.
    """

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    def test_all_four_sprite_icons_exist(self):
        for key in ("bold", "italic", "underline", "strike"):
            self.assertIn('<symbol id="i-%s"' % key, self.html)

    def test_style_group_sits_in_preview(self):
        for prefix in ("pass", "fail", "witness"):
            self.assertNotIn('id="style-%s"' % prefix, self.html)
        self.assertGreater(self.html.index('id="style-pos"'), self.html.index('id="modal-position"'))

    def test_buttons_have_data_attributes_and_persian_labels(self):
        for key in ("bold", "italic", "underline", "strike"):
            self.assertIn('data-style="%s"' % key, self.html)
        self.assertIn('aria-label="ضخیم"', self.html)
        self.assertIn('aria-label="مورب"', self.html)
        self.assertIn('aria-label="زیرخط"', self.html)
        self.assertIn('aria-label="خط‌خورده"', self.html)
        self.assertEqual(self.html.count('class="style-btn"'), 4)

    def test_toggle_wiring(self):
        self.assertIn("document.querySelectorAll('.style-btn')", self.js)
        self.assertIn("flags[btn.dataset.style] = !flags[btn.dataset.style];", self.js)
        self.assertIn("function styleString(value)", self.js)
        self.assertIn("function styleLabel(value)", self.js)
        self.assertIn("btn.setAttribute('aria-pressed', on ? 'true' : 'false');", self.js)

    def test_style_is_sent_with_every_print_and_save(self):
        self.assertIn("call('print_test', kind, box.value, font.value.trim(), styleGet(kind))",
                      self.js)
        self.assertIn("pass_style: styleGet('pass'),", self.js)
        self.assertIn("fail_style: styleGet('fail'),", self.js)
        self.assertIn("styleString(POS.style));", self.js)
        self.assertIn("style: styleString(WITNESS.style),", self.js)

    def test_preview_lines_show_the_style(self):
        self.assertIn("styleCss(data.style === undefined ? POS.style : data.style)", self.js)

    def test_summary_line_names_the_style(self):
        self.assertIn("· سبک: ${styleLabel(style)}", self.js)

    def test_css_styles_the_buttons(self):
        for rule in (".style-group{", ".style-btn{", ".style-btn.on{", ".style-btn .ico{"):
            self.assertIn(rule, self.css)

    def test_stale_state_never_wipes_a_fresh_click(self):
        """باگ تست سرتاسری: پاسخ state نباید انتخاب تازه را برگرداند."""
        self.assertIn("let stylesPending = false;", self.js)
        self.assertIn("styles: stylesPending ? PRINT.styles : (data.styles || PRINT.styles),",
                      self.js)


class TestUsersFormCatalogs(unittest.TestCase):
    """فرم کاربران باید گزینه‌های نقش و تیک‌های مجوز/تکرار را از payload واقعی بسازد.

    رگرسیون ۱.۴۱.۰: شرط‌ها برعکس نوشته شده بود (`if (!STATE.roles.length)`) و چون
    payload واقعی همیشه فهرست‌ها را دارد، فرم خالی می‌ماند و ساخت کاربر با
    «نقش انتخاب‌شده معتبر نیست» شکست می‌خورد.
    """

    def setUp(self):
        self.js = read("app.js")

    def test_catalogs_are_built_when_present(self):
        self.assertIn("if (STATE.roles.length && !$('f-role').options.length) buildRoleOptions();", self.js)
        self.assertIn("if (STATE.permCatalog.length && !$('perms').children.length) buildCheckboxes();", self.js)

    def test_inverted_conditions_are_gone(self):
        self.assertNotIn("if (!STATE.roles.length) buildRoleOptions()", self.js)
        self.assertNotIn("if (!STATE.permCatalog.length) buildCheckboxes()", self.js)

    def test_demo_search_returns_the_same_catalogs(self):
        """حالت نمایش طراحی هم باید مثل پل واقعی کل payload را برگرداند."""
        self.assertIn("list_users: (query) => Object.assign(usersPayload(), {", self.js)


class TestRecursiveFolder145(unittest.TestCase):
    """۱.۴۶.۰ — «تیک زیرپوشه‌ها هم بررسی شوند» در بخش انتخاب پوشهٔ صفحهٔ چاپ."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    def test_checkbox_sits_inside_the_folder_window(self):
        # ۱.۴۸.۰: «این تیک را بگذار توی همان پنجره که آدرس مسیر را انتخاب می‌کنیم»
        at_box = self.html.index('id="folder-recursive"')
        at_modal = self.html.index('id="modal-folder"')
        at_modal_end = self.html.index('id="modal-profile"')
        self.assertGreater(at_box, at_modal)
        self.assertLess(at_box, at_modal_end)     # داخل همان پنجرهٔ پوشه
        # و از خودِ کارت پوشه در صفحهٔ چاپ برداشته شده است
        cards = self.html[self.html.index('id="view-print"'):self.html.index('id="view-history"')]
        self.assertNotIn('id="folder-recursive"', cards)
        self.assertIn("زیرپوشه‌های این مسیر هم بررسی شوند", self.html)

    def test_checkbox_is_a_real_checkbox_with_persian_hint(self):
        at_box = self.html.index('id="folder-recursive"')
        snippet = self.html[at_box - 220:at_box + 260]
        self.assertIn('type="checkbox"', snippet)
        self.assertIn('class="check', snippet)
        self.assertIn('id="folder-recursive-note"', self.html)
        # توضیح باید بگوید روشن/خاموش چه تفاوتی دارد
        self.assertIn("فقط خودِ همین پوشه", self.html)
        self.assertIn("زیرپوشه", self.html)

    def test_tick_is_sent_to_the_backend_and_state_is_rendered(self):
        self.assertIn("async function saveFolderModal()", self.js)
        self.assertIn("call('watch_set_recursive', wanted)", self.js)
        self.assertIn("recursive: data.recursive === undefined ? PRINT.recursive", self.js)
        self.assertIn("if (recursive) recursive.checked = Boolean(PRINT.recursive);", self.js)
        self.assertIn("$('btn-folder-save').addEventListener('click', saveFolderModal);", self.js)
        self.assertIn("$('folder-recursive').addEventListener('change', updateRecursiveNote);",
                      self.js)
        # خطای بک‌اند باید تیک را به حالت قبلی برگرداند (نه اینکه دروغ بگوید)
        self.assertIn("if (box) box.checked = !wanted;", self.js)

    def test_hint_text_switches_with_the_tick(self):
        self.assertIn("function updateRecursiveNote()", self.js)
        self.assertIn("روشن است: هر گزارش تازه در هر زیرپوشهٔ این مسیر هم پیدا و چاپ می‌شود.",
                      self.js)
        self.assertIn("خاموش است: فقط خودِ همین پوشه بررسی می‌شود.", self.js)
        self.assertIn("note.classList.toggle('is-on', box.checked);", self.js)

    def test_style_exists_for_the_new_row(self):
        self.assertIn(".check-recursive", self.css)
        self.assertIn("#folder-recursive-note.is-on", self.css)



class TestFolderWindow148(unittest.TestCase):
    """۱.۴۸.۰ — «تیک زیرپوشه‌ها را بگذار توی پنجرهٔ انتخاب مسیر تا صفحه شلوغ نشه»."""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    def test_the_window_exists_with_path_picker_and_tick(self):
        at = self.html.index('id="modal-folder"')
        block = self.html[at:self.html.index('id="modal-profile"')]
        for needed in ('id="folder-path"', 'id="btn-folder-browse"', 'id="folder-recursive"',
                       'id="folder-recursive-note"', 'id="btn-folder-save"',
                       'id="btn-folder-cancel"', 'id="btn-folder-close"'):
            self.assertIn(needed, block)
        self.assertIn("پوشهٔ گزارش‌های تست", block)

    def test_the_page_button_opens_the_window_instead_of_picking_at_once(self):
        self.assertIn("$('btn-folder').addEventListener('click', openFolderModal);", self.js)
        self.assertIn("function openFolderModal()", self.js)
        self.assertIn("function closeFolderModal()", self.js)
        self.assertIn("$('folder-path').value = PRINT.folder || '';", self.js)

    def test_save_persists_the_tick_and_closes(self):
        at = self.js.index("async function saveFolderModal()")
        body = self.js[at:at + 900]
        self.assertIn("call('watch_set_recursive', wanted)", body)
        self.assertIn("closeFolderModal();", body)
        self.assertIn("await loadPrint();", body)

    def test_escape_and_backdrop_close_only_this_window(self):
        self.assertIn("if (event.key === 'Escape' && !$('modal-folder').hidden) { closeFolderModal(); return; }",
                      self.js)
        self.assertIn("if (event.target === $('modal-folder')) closeFolderModal();", self.js)
        # ترتیب Esc: پروندهٔ کاربر اول، بعد پوشه
        profile = self.js.index("!$('modal-profile').hidden")
        folder = self.js.index("!$('modal-folder').hidden")
        self.assertLess(profile, folder)

    def test_styles_for_the_window(self):
        for rule in (".folder-card", ".folder-pick", "#folder-recursive-row", "#modal-folder .note"):
            self.assertIn(rule, self.css)


class TestPanelTitles148(unittest.TestCase):
    """۱.۴۸.۰ — ««داخل کادر» و «بدون کادر» را از سرِ دو کادر بردار، فقط PASS/FAIL بماند»."""

    def setUp(self):
        self.html = read("index.html")

    def test_headers_say_only_pass_and_fail(self):
        for kind in ("pass", "fail"):
            block = re.search(r'<section class="card panel panel--%s">.*?<div class="card-head">'
                              r'.*?</div>' % kind, self.html, re.S)
            self.assertIsNotNone(block, kind)
            head = block.group(0)
            self.assertIn("متن چاپ", head)
            self.assertNotIn("داخل کادر", head)
            self.assertNotIn("بدون کادر", head)

    def test_the_words_are_gone_from_the_whole_page(self):
        markup = remove_comments(self.html)
        self.assertNotIn("داخل کادر", markup)
        self.assertNotIn("بدون کادر", markup)


class TestPositionFootTidy148(unittest.TestCase):
    """۱.۴۸.۰ — «متن‌های پنجرهٔ جایگاه را به خط بعد ببر، مرتب»."""

    def setUp(self):
        self.html = read("index.html")
        self.css = read("style.css")

    def test_readout_is_the_only_content(self):
        """۱.۶۶.۱۰۳: «اون متن پیشنهادیتم پاک کن» — فقط خواندنِ جایگاه می‌ماند."""
        at = self.html.index('class="pos-foot"')
        block = self.html[at:self.html.index('class="pos-actions"', at)]
        self.assertIn('id="pos-readout"', block)
        self.assertNotIn('id="pos-room"', block, "خطِ بازهٔ پیشنهادی نباید بماند")
        self.assertNotIn('class="pos-meta"', block)

    def test_no_description_texts_in_the_preview(self):
        modal = self.html[self.html.index('id="modal-position"'):]
        modal = modal[:modal.index('class="pos-actions"')]
        markup = remove_comments(modal)
        self.assertNotIn('id="pos-note"', markup, "توضیح کلیدهای جهت‌دار نباید بماند")
        self.assertNotIn('id="pos-room"', markup, "بازهٔ پیشنهادی نباید بماند")
        self.assertNotIn("pos-hint", markup, "پاراگراف توضیح نباید بماند")
        self.assertNotIn('class="muted">محتوا را', markup)
        self.assertNotIn("pos-room", read("app.js"), "کد هم نباید به آن اشاره کند")

    def test_styles_stack_the_foot(self):
        self.assertIn(".pos-foot{display:flex;flex-direction:column;align-items:flex-start;gap:5px}",
                      self.css)
        self.assertIn(".pos-meta{display:flex;flex-wrap:wrap;", self.css)

    def test_option_groups_are_even(self):
        css = self.css
        self.assertIn(".pos-group-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));", css)
        self.assertIn(".pos-group .style-group{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));", css)
        self.assertIn(".pos-group .pos-mode-switch{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));", css)
        self.assertIn(".pos-group .pos-el-editor>*{flex:1 1 110px;", css)


class TestUnsavedChangesWarning146(unittest.TestCase):
    """۱.۴۶.۰ — «اگر تنظیمات/نمونه‌های شاهد ذخیره نشده بود، موقع رفتن هشدار بده.»"""

    def setUp(self):
        self.js = read("app.js")
        self.html = read("index.html")
        self.css = read("style.css")

    def test_warning_dialog_exists_with_three_ways_out(self):
        self.assertIn('id="modal-unsaved"', self.html)
        self.assertIn('id="unsaved-message"', self.html)
        self.assertIn('id="btn-unsaved-save"', self.html)
        self.assertIn('id="btn-unsaved-discard"', self.html)
        self.assertIn('id="btn-unsaved-stay"', self.html)
        self.assertIn("تغییرات ذخیره نشده", self.html)
        self.assertIn("همین‌جا می‌مانم", self.html)
        self.assertIn("بدون ذخیره بروم", self.html)

    def test_message_names_both_sections_and_what_is_lost(self):
        self.assertIn("«نمونه‌های شاهد» انجام داده‌اید ذخیره نشده است", self.js)
        self.assertIn("«تنظیمات» انجام داده‌اید ذخیره نشده است", self.js)
        self.assertIn("از دست می‌رود", self.js)

    def test_dirty_tracking_is_signature_based(self):
        self.assertIn("const DIRTY = { settings: null, witness: null };", self.js)
        self.assertIn("function settingsSignature()", self.js)
        self.assertIn("function witnessSignature()", self.js)
        self.assertIn("function markSaved(area)", self.js)
        self.assertIn("function isDirty(area)", self.js)
        # بارگذاری از دیتابیس نباید فرم را «کثیف» کند
        self.assertIn("markSaved('settings');", self.js)
        self.assertIn("markSaved('witness');", self.js)

    def test_witness_fields_are_part_of_the_signature(self):
        at = self.js.index("function witnessSignature()")
        snippet = self.js[at:at + 700]
        for field in ('wit-code', 'wit-title', 'wit-font', 'wit-barcode', 'wit-template'):
            self.assertIn(field, snippet)
        self.assertIn("styleString(WITNESS.style)", snippet)

    def test_navigation_asks_before_leaving(self):
        self.assertIn("async function showView(name)", self.js)
        self.assertIn("if (!(await allowLeavingCurrent())) return;", self.js)
        self.assertIn("async function allowLeavingCurrent()", self.js)
        self.assertIn("if (answer === 'stay') return false;", self.js)
        # ذخیرهٔ ناموفق = ماندن در همان صفحه (نه رفتن با تغییرِ ازدست‌رفته)
        self.assertIn("if (!saved) return false;", self.js)

    def test_save_paths_report_success_and_support_quiet_mode(self):
        self.assertIn("async function saveSettings(options)", self.js)
        self.assertIn("async function saveWitness(event, options)", self.js)
        self.assertIn("if (!data.ok) return false;", self.js)
        self.assertIn("if (opts.quiet) return true;", self.js)

    def test_escape_means_stay(self):
        self.assertIn("$('btn-unsaved-stay').addEventListener('click', () => closeUnsaved('stay'));",
                      self.js)
        self.assertIn("if (event.key === 'Escape' && !$('modal-unsaved').hidden) "
                      "{ closeUnsaved('stay'); return; }", self.js)
        self.assertIn(".check{", self.css)      # استایل پایه دست‌نخورده
        self.assertIn("#modal-unsaved .modal-card{max-width:520px}", self.css)

class TestStatsAndProfile147(unittest.TestCase):
    """۱.۴۷.۰ (پنج مورد درخواست صاحب پروژه):

      ۱) کارت آمار: «چند تاش PASS، چند تاش FAIL، چند تاش شاهد» — سه عدد جدا.
      ۲) بازهٔ شمارش در تنظیمات، پیش‌فرض ۱ روز، روزبه‌روز از نیمه‌شب صفر می‌شود.
      ۳) ستون «جایگاه چاپ» از جدول شاهدها برداشته شود (آب رفته بود).
      ۴) یک کلیک روی لاگ یک کاربر ← پروندهٔ کاملش.
      ۵) دیتابیس در اولین اجرا خودش ساخته می‌شود (تست جدا: test_db_setup.py).
    """

    def setUp(self):
        self.html = read("index.html")
        self.js = read("app.js")
        self.css = read("style.css")

    # ---------------------------------------------------------- ۱) سه عدد جدا
    def test_three_split_stat_cards_exist(self):
        for element_id in ("stat-pass", "stat-fail", "stat-witness"):
            self.assertIn(f'id="{element_id}"', self.html, f"کارت {element_id} نیست")
        self.assertIn('>چاپ PASS</span>', self.html)
        self.assertIn('>چاپ FAIL</span>', self.html)
        self.assertIn('>برگهٔ شاهد</span>', self.html)

    def test_split_cards_come_before_the_old_ones(self):
        order = [self.html.index(f'id="{name}"')
                 for name in ("stat-pass", "stat-fail", "stat-witness",
                              "stat-failed", "stat-duplicates")]
        self.assertEqual(order, sorted(order), "ترتیب کارت‌ها به‌هم خورده")
        self.assertEqual(len({self.html[name - 40:name] for name in []}), 0)

    def test_split_cards_have_their_own_tone(self):
        for tone in (".stat--pass", ".stat--fail", ".stat--witness"):
            self.assertIn(tone + " strong{color:", self.css)
        self.assertIn(".stat--pass strong{color:var(--success)}", self.css)
        self.assertIn(".stat--fail strong{color:var(--danger)}", self.css)

    def test_each_card_has_a_persian_tooltip(self):
        for element_id in ("stat-pass", "stat-fail", "stat-witness"):
            head = self.html[:self.html.index(f'id="{element_id}"')]
            block = head[head.rindex('<div class="stat'):]
            self.assertIn("title=", block, f"کارت {element_id} راهنما ندارد")
            self.assertNotIn("→", block)

    def test_js_paints_the_three_numbers_from_the_server(self):
        self.assertIn("$('stat-pass').textContent", self.js)
        self.assertIn("$('stat-fail').textContent", self.js)
        self.assertIn("$('stat-witness').textContent", self.js)
        for key in ("pass_printed", "fail_printed", "witness"):
            self.assertIn(key, self.js)
        self.assertNotIn("innerHTML", self.js)

    # ---------------------------------------------------------- ۲) بازه در تنظیمات
    def test_period_select_lives_in_settings(self):
        self.assertIn('id="stats-period-row"', self.html)
        self.assertIn('<select id="set-stats-period"></select>', self.html)
        self.assertIn('class="select-wrap"', self.html)
        self.assertIn("پیش‌فرض «۱ روز»", self.html)

    def test_period_select_is_themed_and_not_a_raw_control(self):
        self.assertIn(".select-wrap select{", self.css)
        self.assertIn("-webkit-appearance:none", self.css)
        self.assertIn(".select-wrap select:focus{", self.css)
        self.assertIn("height:40px", self.css)
        self.assertIn(".select-wrap .chevron", self.css)

    def test_period_is_sent_with_the_settings_save(self):
        self.assertIn("stats_period: $('set-stats-period').value", self.js)
        self.assertIn("data.stats_periods.forEach", self.js)
        # انتخاب بازه هم بخشی از «تغییرات ذخیره‌نشده» است
        self.assertIn("$('set-stats-period').value,", self.js)

    def test_extra_method_and_period_explanations_are_not_shown(self):
        self.assertNotIn('id="watch-method-line"', self.html)
        self.assertNotIn('id="stats-period"', self.html)
        self.assertNotIn("watch-method-line", self.js)
        self.assertNotIn("periodNote.textContent", self.js)
        self.assertNotIn("شمارش: ${period.label}", self.js)

    def test_history_has_the_same_period_note(self):
        self.assertIn('id="hist-period"', self.html)
        self.assertIn("$('hist-period').textContent", self.js)

    # ---------------------------------------------------------- ۳) ستون حذف‌شده
    def test_witness_table_has_no_print_position_column(self):
        start = self.html.index('<tbody id="wit-rows">')
        begin = self.html.rindex("<thead>", 0, start)
        head = self.html[begin:self.html.index("</thead>", begin)]
        head = re.sub(r"<!--.*?-->", "", head, flags=re.S)   # توضیح‌های ۱.۴۷.۰ در ستون حساب نمی‌شوند
        cells = [text.strip() for _attr, text in
                 re.findall(r"<th(\s[^>]*)?>(.*?)</th>", head, re.S)]
        self.assertEqual(cells, ["کد شاهد", "بارکد قطعه", "عنوان",
                                 "آخرین ویرایش", "عملیات"],
                         "ستون‌های جدول نمونه‌های شاهد عوض شده")
        self.assertNotIn("جایگاه چاپ", "".join(cells))
        self.assertIn("بارکد", head)
        for name in ("جایگاه", "آفست", "offset"):
            self.assertNotIn(name, "".join(cells))

    def test_witness_rows_no_longer_render_the_offset(self):
        self.assertNotIn("witness_position", self.js)
        self.assertNotIn("چاپ در جای", self.js)

    # ---------------------------------------------------------- ۴) پروندهٔ کاربر
    def test_profile_modal_exists_and_is_hidden_by_default(self):
        self.assertIn('id="modal-profile" hidden', self.html)
        self.assertIn('id="prof-title"', self.html)

    def test_profile_modal_has_identity_stats_days_and_two_tables(self):
        for element_id in ("prof-identity", "prof-stats", "prof-account",
                           "prof-from", "prof-to", "prof-prints", "prof-account-rows"):
            self.assertIn(f'id="{element_id}"', self.html, f"{element_id} نیست")
        self.assertIn("آخرین چاپ‌های این کاربر", self.html)
        self.assertIn("هنوز چاپی برای این کاربر ثبت نشده است.", self.html)

    def test_profile_rows_are_clickable_and_call_the_server(self):
        self.assertIn("profile-row", self.js)
        self.assertIn("'log_user_profile'", self.js)
        self.assertIn("openUserProfile(", self.js)
        self.assertIn("tbody tr.profile-row{cursor:pointer}", self.css)

    def test_profile_cards_and_tables_are_styled(self):
        for selector in (".profile-card", ".prof-stats", ".prof-stat-label",
                         ".prof-days", ".prof-day-count", ".prof-table", ".user-link"):
            self.assertIn(selector, self.css, f"{selector} استایل ندارد")

    def test_escape_closes_the_profile_first(self):
        self.assertIn("closeUserProfile()", self.js)
        self.assertIn("!$('modal-profile').hidden", self.js)
        marker = "document.addEventListener('keydown', async (event) => {"
        block = self.js[self.js.index(marker):]
        block = block[:block.index("});")]
        escape_lines = [line.strip() for line in block.splitlines()
                        if "event.key === 'Escape'" in line]
        profile_first = [i for i, line in enumerate(escape_lines)
                         if "modal-profile" in line]
        self.assertEqual(profile_first, [0], "پروندهٔ کاربر باید اولین بستهٔ Esc باشد")
        self.assertGreater(len(escape_lines), 1)

    def test_profile_cards_reuse_the_stat_colours(self):
        self.assertIn(".prof-stat.stat--pass strong", self.css)
        self.assertIn(".prof-stat.stat--fail strong", self.css)
        self.assertIn(".prof-stat.stat--witness strong", self.css)

    def test_demo_backend_also_has_the_profile(self):
        self.assertIn("log_user_profile:", self.js)


class TestSheetFooterTidy148(unittest.TestCase):
    """۱.۴۸.۰ (درخواست صاحب پروژه): «نظم این قسمت را بهتر کن و دسته‌بندی کن —
    دوجا X و Y را می‌نویسی، یکی‌اش کن» و «B و سایز فونت در این صفحه فقط نمایش
    باشد، تغییراتش در صفحهٔ پیش‌نمایش کافی است»."""

    def setUp(self):
        self.html = read("index.html")
        self.js = read("app.js")
        self.css = read("style.css")

    # ---------------------------------------------- ۱) حذف بج «جایگاه» از برگهٔ شاهد
    def test_offset_is_written_only_once_on_the_witness_page(self):
        start = self.html.index('id="view-witness"')
        block = self.html[start:self.html.index('id="view-settings"')]
        self.assertEqual(block.count('id="off-wit"'), 1)
        self.assertNotIn('id="wit-sum"', block, "خطِ تکراری آفست باید رفته باشد")

    def test_no_offset_prefix_in_the_summary_anywhere(self):
        self.assertNotIn("آفست: X=", self.js)
        self.assertNotIn("آفست: X=", self.html)

    def test_print_boxes_also_keep_a_single_offset(self):
        start = self.html.index('id="view-print"')
        block = self.html[start:self.html.index('id="view-history"')]
        self.assertEqual(block.count('id="off-pass"'), 1)
        self.assertEqual(block.count('id="off-fail"'), 1)
        self.assertIn("فونت:", self.js)        # خطِ خلاصه فقط فونت/سبک
        self.assertIn("· سبک:", self.js)

    # ---------------------------------------------- ۲) دسته‌بندی پاورقی (۱.۵۵.۵: هم‌شکل با تب چاپ)
    def test_footer_is_grouped_in_three_named_parts(self):
        start = self.html.index('id="wit-meta"')
        block = self.html[start:self.html.index('id="btn-wit-print"', start) + 200]
        self.assertIn('id="wit-font"', block)
        self.assertNotIn('id="style-witness"', block)
        self.assertIn('id="off-wit"', block)
        self.assertIn('id="sum-wit"', block)

    def test_actions_sit_in_their_own_row_with_labels(self):
        start = self.html.index('id="wit-meta"')
        block = self.html[start:self.html.index('class="form-actions wit-actions"', start)]
        self.assertIn('class="foot-actions"', block)
        self.assertIn('id="btn-wit-preview"', block)
        self.assertIn('id="btn-wit-print"', block)

    def test_meta_row_has_its_own_style(self):
        for selector in (".panel-foot{", ".foot-left{", ".foot-actions{"):
            self.assertIn(selector, self.css, selector)

    # ---------------------------------------------- ۳) فونت/سبک فقط نمایش
    def test_witness_font_field_is_internal_state(self):
        start = self.html.index('id="wit-font"')
        opening = self.html.rindex("<input", 0, start)
        tag = self.html[opening:self.html.index(">", opening)]
        self.assertIn('type="hidden"', tag)

    def test_preview_style_buttons_are_editable(self):
        start = self.html.index('id="style-pos"')
        opening = self.html.rindex("<div", 0, start)
        block = self.html[opening:self.html.index(">", opening)]
        self.assertNotIn("style-group--readonly", block)
        self.assertNotIn('aria-disabled="true"', block)

    def test_print_boxes_keep_hidden_font_state(self):
        for element in ("font-pass", "font-fail"):
            start = self.html.index(f'id="{element}"')
            opening = self.html.rindex("<input", 0, start)
            tag = self.html[opening:self.html.index(">", opening)]
            self.assertIn('type="hidden"', tag, element)


if __name__ == "__main__":
    unittest.main(verbosity=2)



class TestFailReportWindow(unittest.TestCase):
    """گزارش بارکد داخل خود برنامه نمایش داده می‌شود، نه در پنجره/تب جدا."""

    @staticmethod
    def _code(name):
        with open(os.path.join(UI_DIR, "..", "Code", name),
                  encoding="utf-8") as fh:
            return fh.read()

    def test_web_barcode_report_is_an_in_app_modal(self):
        js = read("app.js")
        html = read("index.html")
        self.assertIn('id="hist-barcode"', html)
        self.assertIn('id="modal-fail-report"', html)
        self.assertIn("openFailReport", js)
        self.assertIn("call('history_fail_lines', value)", js)
        self.assertNotIn("window.open", js)
        self.assertIn("گزارش خطاها", js)
        self.assertIn("آخرین دور:", js)
        self.assertNotIn("'زمان دور'", js)
        self.assertIn("'قطعه'", js)

    def test_tk_barcode_report_is_embedded_in_history_window(self):
        app = self._code("printer_app.py")
        self.assertIn("_show_fail_report(barcode, parent=win)", app)
        self.assertIn("def _show_fail_report(self, barcode, parent=None)", app)
        self.assertIn("frame = tk.Frame(parent", app)
        self.assertNotIn("def _show_fail_window", app)

    def test_api_storage_and_ingest_contract_uses_new_table_without_backfill(self):
        api = self._code("desktop_api.py")
        self.assertIn('def history_fail_lines(self, barcode="")', api)
        self.assertIn("self._history_bridge.fail_lines(barcode)", api)
        store = self._code("storage.py")
        # ۱.۶۶.۱۱۱: هر دور گزارش = یک سربرگ (fail_runs) + خط‌هایش (fail_report_lines)
        self.assertIn("CREATE TABLE IF NOT EXISTS fail_runs", store)
        self.assertIn("CREATE TABLE IF NOT EXISTS fail_report_lines", store)
        # جدول خامِ نسل‌های قبل (fail_lines) هنوز ساخته نمی‌شود و دست‌نخورده می‌ماند
        self.assertNotIn("CREATE TABLE IF NOT EXISTS fail_lines", store)
        self.assertIn("def record_fail_lines", store)
        self.assertIn("def fail_lines_for_serial", store)
        self.assertIn("FROM fail_report_lines l JOIN fail_runs", store)
        # مهاجرتِ بررسی‌شده: تا برابری تأیید نشود جدول قدیمی کنار نمی‌رود
        self.assertIn("fail_run_lines_old", store)
        self.assertIn("_same_line_counts", store)
        core = self._code("app_core.py")
        self.assertIn("record_fail_lines", core)
        bridge = self._code("history_bridge.py")
        self.assertIn("def fail_lines(self, barcode)", bridge)
