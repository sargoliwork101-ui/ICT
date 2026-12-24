# -*- coding: utf-8 -*-
"""
تست فایل‌های ایستا (فرانت‌اند، بیلد، مخزن) — بدون مرورگر
- وجود همه فایل‌های کلیدی پروژه
- عدم وجود لینک CDN در تمپلیت‌ها (برنامه باید کاملاً آفلاین باشد)
- وجود و غیرخالی بودن دارایی‌های آفلاین
- سینتکس JS با node --check
- فایل‌های پترن نمونه با پارسر مقایسه خوانده می‌شوند

اجرا: python -m unittest Tester.test_frontend_static -v
"""
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from comparator_engine import parse_pattern_content

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
# ۱.۶۶.۱۳۰: `WORK_RULES.md` و `.gitignore` سندِ مشترکِ کل مخزن‌اند و در ریشهٔ
# مخزن (یک سطح بالاتر از پوشهٔ `Analyzer/`) می‌مانند.
WORKSPACE_ROOT = os.path.abspath(os.path.join(REPO_ROOT, ".."))
SHARED_FILES = ("WORK_RULES.md", ".gitignore")


def repo_path(*parts):
    path = os.path.join(REPO_ROOT, *parts)
    if not os.path.exists(path) and len(parts) == 1 and parts[0] in SHARED_FILES:
        path = os.path.join(WORKSPACE_ROOT, *parts)
    return path


class TestProjectFilesExist(unittest.TestCase):
    def test_key_files(self):
        files = [
            "README.md", "HISTORY.md", "WORK_RULES.md", ".gitignore",
            # ماژولارسازی ۲۰۲۶-۱۲-۱۳: api_routes پکیج شد و ماژول‌های
            # app.py به فایل‌های جدا رفتند
            "Code/app.py", "Code/app_logging.py", "Code/web_security.py",
            "Code/tracked_folders.py", "Code/system_routes.py",
            "Code/api_routes/__init__.py", "Code/api_routes/filters.py",
            "Code/api_routes/reports.py", "Code/api_routes/charts.py",
            "Code/api_routes/optimizer.py", "Code/api_routes/export.py",
            "Code/api_routes/compare.py",
            "Code/scan_engine.py",
            "Code/file_parser.py", "Code/comparator_engine.py",
            "Code/database_manager.py",
            "Code/database_modules/core.py", "Code/database_modules/writer.py",
            "Code/database_modules/reader.py", "Code/database_modules/analytics.py",
            "Code/database_modules/optimizer.py",
            "Code/build_exe.py", "Code/fix.py", "Code/app_icon.ico",
            "Code/ICT Analyzer Pro.spec", "Code/Installer/setup.iss",
            "Code/templates/index.html", "Code/templates/compare.html",
            "Code/templates/components/dashboard.html",
            "Code/templates/components/maintenance.html",
            "Code/templates/components/help.html",
            "Pattern/pat1.txt", "Pattern/pat2.txt",
            "Tester/README.md", "Tester/run_all_tests.py",
        ]
        for f in files:
            self.assertTrue(os.path.isfile(repo_path(f)), f"فایل مفقود: {f}")


class TestNoCdnInTemplates(unittest.TestCase):
    CDN_MARKERS = [
        "cdn.jsdelivr", "cdnjs.cloudflare", "fonts.googleapis",
        "unpkg.com", "maxcdn.bootstrapcdn", "ajax.googleapis",
    ]

    def test_templates_have_no_cdn(self):
        template_dir = repo_path("Code", "templates")
        html_files = []
        for root, _, names in os.walk(template_dir):
            for n in names:
                if n.endswith(".html"):
                    html_files.append(os.path.join(root, n))
        self.assertTrue(html_files)
        for path in html_files:
            with open(path, encoding="utf-8", errors="ignore") as f:
                content = f.read().lower()
            for marker in self.CDN_MARKERS:
                self.assertNotIn(marker, content, f"{marker} در {path} یافت شد")


class TestOfflineAssets(unittest.TestCase):
    def test_assets_nonempty(self):
        assets = [
            "Code/static/offline-assets/ag-grid-community.min.js",
            "Code/static/offline-assets/ag-grid.min.css",
            "Code/static/offline-assets/chart.min.js",
            "Code/static/offline-assets/chartjs-plugin-datalabels.min.js",
            "Code/static/offline-assets/font-awesome/css/all.min.css",
            "Code/static/offline-assets/fonts/vazirmatn/vazirmatn.css",
            "Code/static/offline-assets/fonts/vazirmatn/Vazirmatn-Regular.woff2",
        ]
        for a in assets:
            path = repo_path(a)
            self.assertTrue(os.path.isfile(path), a)
            self.assertGreater(os.path.getsize(path), 500, f"{a} خیلی کوچک است")

    def test_static_css_js_exist(self):
        for f in os.listdir(repo_path("Code", "static", "CSS")):
            if f.endswith(".css"):
                self.assertGreater(os.path.getsize(repo_path("Code", "static", "CSS", f)), 100, f)
        for f in os.listdir(repo_path("Code", "static", "JS")):
            if f.endswith(".js"):
                self.assertGreater(os.path.getsize(repo_path("Code", "static", "JS", f)), 100, f)


@unittest.skipUnless(shutil.which("node"), "node در دسترس نیست — تست سینتکس JS رد شد")
class TestJsSyntax(unittest.TestCase):
    def test_js_files_parse(self):
        js_dir = repo_path("Code", "static", "JS")
        js_files = [f for f in os.listdir(js_dir) if f.endswith(".js")]
        self.assertTrue(js_files)
        for f in js_files:
            path = os.path.join(js_dir, f)
            result = subprocess.run(["node", "--check", path],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, f"خطای سینتکس در {f}: {result.stderr}")


class TestJsEscapeHygiene(unittest.TestCase):
    """ایمنی XSS: مقادیر آمده از فایل گزارش باید escape شوند (بازبینی ۲۰۲۶-۱۲-۱۳)."""

    def _read(self, *parts):
        with open(repo_path(*parts), encoding="utf-8") as fh:
            return fh.read()

    def test_dashboard_escapes_file_sourced_values(self):
        src = self._read("Code", "static", "JS", "dashboard.js")
        self.assertIn("function escapeCell", src)
        self.assertIn("${escapeCell(group.type)}", src)
        self.assertIn("${escapeCell(d.device)}", src)

    def test_showmodal_escapes_dynamic_messages(self):
        src = self._read("Code", "static", "JS", "main.js")
        self.assertIn("escapeHtmlLocal(msg)", src)


class TestOfflineAssetsSingleSource(unittest.TestCase):
    """A15 (27.23): فقط یک منبع offline-assets — نسخهٔ تکراری ریشه حذف شد."""

    def test_root_duplicate_removed(self):
        self.assertFalse(os.path.exists(repo_path("offline-assets")),
                         "پوشهٔ تکراری offline-assets در ریشه برگشته است")


class TestPatternSamples(unittest.TestCase):
    def test_pattern_files_parse(self):
        for name in ("pat1.txt", "pat2.txt"):
            with open(repo_path("Pattern", name), encoding="utf-8", errors="ignore") as f:
                content = f.read()
            patterns, headers = parse_pattern_content(content)
            self.assertIsNotNone(patterns, name)
            self.assertGreater(len(patterns), 500, name)

    def test_sample_data_files(self):
        for f in ("sample_report.txt", "sample_report_fail.txt",
                  "sample_pattern_old.txt", "sample_pattern_new.txt"):
            path = repo_path("Tester", "sample_data", f)
            self.assertTrue(os.path.isfile(path), path)
            self.assertGreater(os.path.getsize(path), 10, path)


class TestHelpPage(unittest.TestCase):
    """صفحهٔ راهنمای برنامه (بازشدن با F1) — فایل‌ها، اتصال‌ها و بهبودها"""

    def test_help_js_exists(self):
        self.assertTrue(os.path.isfile(repo_path("Code", "static", "JS", "help.js")),
                        "help.js موجود نیست")

    def test_help_overlay_in_shared_include(self):
        path = repo_path("Code", "templates", "components", "help.html")
        self.assertTrue(os.path.isfile(path), "فایل include راهنما (components/help.html) موجود نیست")
        inc = open(path, encoding="utf-8").read()
        for marker in ['id="helpOverlay"', 'id="helpButton"', 'helpSearch',
                       'helpSidebar', 'helpContent', 'help-print', 'helpSearchInfo']:
            self.assertIn(marker, inc, f"{marker} در components/help.html نیست")

    def test_index_includes_help(self):
        html = open(repo_path("Code", "templates", "index.html"), encoding="utf-8").read()
        self.assertIn("components/help.html", html, "index.html include راهنما را لود نمی‌کند")
        self.assertIn("JS/help.js", html, "اسکریپت help.js در index.html لود نشده")
        # کمک صفحه‌ها از پوشهٔ واقعی JS/ بارگذاری می‌شود (سازگار با لینوکس)
        self.assertIn("ICT_APP_VERSION", html, "نسخهٔ زنده برنامه به صفحه تزریق نمی‌شود")

    def test_compare_page_includes_help(self):
        html = open(repo_path("Code", "templates", "compare.html"), encoding="utf-8").read()
        self.assertIn("components/help.html", html, "صفحهٔ مقایسه include راهنما را لود نمی‌کند")
        self.assertIn("JS/help.js", html, "اسکریپت help.js در compare.html لود نشده")
        self.assertIn("ICT_APP_VERSION", html, "نسخهٔ زنده برنامه به صفحهٔ مقایسه تزریق نمی‌شود")

    def test_help_js_has_f1_escape_and_features(self):
        js = open(repo_path("Code", "static", "JS", "help.js"), encoding="utf-8").read()
        for marker in ["F1", "helpSections", "help-mark",
                       "ICT_APP_VERSION", "localStorage", "activeHelpSectionId"]:
            self.assertIn(marker, js, f"{marker} در help.js پیاده نشده")

    def test_help_js_syntax_node(self):
        js_path = repo_path("Code", "static", "JS", "help.js")
        if shutil.which("node") and os.path.isfile(js_path):
            result = subprocess.run(["node", "--check", js_path],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, f"خطای سینتکس help.js: {result.stderr}")

    def test_app_passes_app_version_to_templates(self):
        src = open(repo_path("Code", "app.py"), encoding="utf-8").read()
        self.assertIn("APP_VERSION", src, "ثابت APP_VERSION در app.py نیست")
        self.assertGreaterEqual(src.count("app_version=APP_VERSION"), 2,
                                "هر دو render_template باید app_version بدهند")

    def test_help_styles(self):
        css = open(repo_path("Code", "static", "CSS", "style.css"), encoding="utf-8").read()
        for marker in ["help-fab", "help-mark", "@media print", "body.help-open"]:
            self.assertIn(marker, css, f"{marker} در style.css نیست")


class TestDashboardLayout(unittest.TestCase):
    """چیدمان نمودارهای داشبورد: توزیع خطا تنها و تمام‌عرض؛ Type کنار روزهای خرابی"""

    def test_panel_order_and_full_width_error(self):
        html = open(repo_path("Code", "templates", "components", "dashboard.html"), encoding="utf-8").read()
        typ = html.index('chartByType')
        days = html.index('chartDateFail')
        err = html.index('chartError')
        top = html.index('chartTopFail')
        trend = html.index('chartDailyTrend')
        self.assertLess(typ, days, "«تفکیک خرابی‌ها (Type)» باید کنار «روزهای دارای بیشترین خرابی» باشد")
        self.assertLess(days, err, "«توزیع درصد خطا» باید زیر ردیف Type/روزهای خرابی باشد")
        self.assertLess(err, top)
        self.assertLess(top, trend)
        panel_start = html.rfind('<div class="chart-panel"', 0, err)
        self.assertIn('1 / -1', html[panel_start:err],
                      "«توزیع درصد خطا» باید تمام‌عرض (grid-column: 1 / -1) باشد")
        # «روزهای دارای بیشترین خرابی» باید دو ستون بگیرد تا فضای خالی ردیف پر شود
        days_start = html.rfind('<div class="chart-panel"', 0, days)
        days_tag_end = html.index('>', days_start)
        days_tag = html[days_start:days_tag_end]
        self.assertIn('span 2', days_tag,
                      "پنل «روزهای دارای بیشترین خرابی» باید grid-column: span 2 داشته باشد (پرکردن فضای خالی ردیف)")


class TestStatCardsCompact(unittest.TestCase):
    """کارت‌های آماری بالا (Total/Passed/...) باید جمع‌وجور باشند (ارتفاع ≤ ۶۲px)"""

    def test_stat_card_height_is_compact(self):
        css = open(repo_path("Code", "static", "CSS", "style.css"), encoding="utf-8").read()
        match = re.search(r"\.stat-card\s*\{([^}]*)\}", css)
        self.assertIsNotNone(match, "بلاک .stat-card در style.css پیدا نشد")
        block = match.group(1)
        hm = re.search(r"height:\s*(\d+)px", block)
        self.assertIsNotNone(hm, "height برای .stat-card تعریف نشده")
        self.assertLessEqual(int(hm.group(1)), 62,
                             "ارتفاع کارت‌ها نباید بزرگتر از ۶۲px باشد (فشرده‌تر شده‌اند)")


class TestFilterButtonsInline(unittest.TestCase):
    """دکمه‌های جستجو/پاک‌کردن باید هم‌خط آخرین سطر فیلترها (Dev…Res) باشند"""

    def test_device_row_uses_zero_flex_basis(self):
        html = open(repo_path("Code", "templates", "index.html"), encoding="utf-8").read()
        idx = html.index('id="f_result"')
        start = html.rfind('<div class="filter-section"', 0, idx)
        end = html.index('>', start)
        tag = html[start:end]
        self.assertIn('flex-basis: 0', tag,
                      "سطر Dev…Res باید flex-basis: 0 داشته باشد تا دو آیکون به انتهای همان خط بچسبند")

    def test_buttons_inside_dev_row_and_compact_inputs(self):
        html = open(repo_path("Code", "templates", "index.html"), encoding="utf-8").read()
        res_idx = html.index('id="f_result"')
        search_idx = html.index('id="btnSearch"')
        tabs_idx = html.index('<!-- Tabs')
        self.assertLess(res_idx, search_idx,
                        "دکمهٔ جستجو باید داخل همان سطر Dev…Res باشد (بعد از فیلد Res)")
        self.assertLess(search_idx, tabs_idx,
                        "دکمهٔ جستجو باید داخل سطر فیلترها باشد، نه سطر جدا")
        self.assertEqual(html.count('id="btnSearch"'), 1, "دکمهٔ جستجو تکراری است")
        dev_start = html.rindex('<div class="filter-section"', 0, res_idx)
        dev_end = html.index('</div>', res_idx)
        dev_block = html[dev_start:dev_end]
        self.assertIn('flex: 1 1 40px', dev_block, "کادرهای Dev…Res باید پایه flex کوچک (40px) داشته باشند")
        self.assertIn('min-width: 26px', dev_block, "حداقل عرض کادرهای Dev…Res باید 26px باشد")
        css = open(repo_path("Code", "static", "CSS", "style.css"), encoding="utf-8").read()
        m = re.search(r"\.filter-input\s*\{([^}]*)\}", css)
        self.assertIsNotNone(m)
        self.assertIn('flex: 1 1 70px', m.group(1),
                      "فیلترهای بزرگ (Time/Report) هم باید کوچکتر شوند (flex-basis: 70px)")


class TestFailRateCardColor(unittest.TestCase):
    """کارت Fail Rate باید رنگی متمایز از FAILED داشته باشد (نارنجی نئون)"""

    def test_fail_rate_card_is_orange(self):
        html = open(repo_path("Code", "templates", "index.html"), encoding="utf-8").read()
        idx = html.index('id="lbl-rate"')
        start = html.rfind('<div class="stat-card', 0, idx)
        end = html.index('>', start)
        tag = html[start:end]
        self.assertIn('c-orange', tag, "کارت Fail Rate باید کلاس c-orange داشته باشد")
        css = open(repo_path("Code", "static", "CSS", "style.css"), encoding="utf-8").read()
        self.assertIn('.stat-card.c-orange::after', css, "استایل c-orange::after در style.css نیست")


if __name__ == "__main__":
    unittest.main(verbosity=2)
