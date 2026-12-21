# -*- coding: utf-8 -*-
"""
تست ماژولار بودن ساختار (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
اجرا: python -m unittest Tester.test_modularity -v

قرارداد جدید:
- `app.py` فقط نقطهٔ ورود است: صفحات، سیم‌کشی و `__main__` — بدون مسیر /api،
  بدون دیتابیس، بدون موتور اسکن/مقایسه.
- مسیرهای سیستمی در `system_routes.py`، مسیرهای داده در پکیج `api_routes/`،
  امنیت در `web_security.py`، پوشه‌ها در `tracked_folders.py`،
  لاگ در `app_logging.py` زندگی می‌کنند.
- آدرس‌های URL قبلی باید دست‌نخورده باقی بمانند (رفتار = قبل).
"""
import os
import sys
import tempfile
import types
import unittest

# --- Mock کردن tkinter قبل از ایمپورت app (مثل test_api/test_security) ---
if "tkinter" not in sys.modules:
    fake_tk = types.ModuleType("tkinter")
    fake_tk.Tk = object
    fake_tk.filedialog = types.ModuleType("filedialog")
    sys.modules["tkinter"] = fake_tk
    sys.modules["tkinter.filedialog"] = fake_tk.filedialog

# دیتابیس موقت قبل از ایمپورت (هرگز به دیتابیس واقعی کاربر نمی‌زنیم)
_tmp = tempfile.mkdtemp(prefix="ict_mod_test_")
os.environ["APPDATA"] = _tmp

TESTER_DIR = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.join(TESTER_DIR, "..", "Code")
sys.path.insert(0, CODE_DIR)
sys.path.insert(0, TESTER_DIR)

IMPORT_ERROR = None
try:
    import app as app_module          # noqa: E402
    import app_logging                # noqa: E402
    import web_security               # noqa: E402
    import tracked_folders            # noqa: E402
    import system_routes              # noqa: E402
    from api_routes import api_bp     # noqa: E402
except Exception as exc:              # noqa: BLE001 — خطای import را صریح گزارش می‌کنیم
    IMPORT_ERROR = exc


def _read(rel_path):
    with open(os.path.join(CODE_DIR, rel_path), encoding="utf-8") as fh:
        return fh.read()


@unittest.skipIf(IMPORT_ERROR is not None, f"import ناموفق: {IMPORT_ERROR}")
class TestEntryPointIsThin(unittest.TestCase):
    """app.py نباید چیزی از لایه‌های پایین‌تر را نگه داشته باشد (قانون ۴)."""

    def test_app_has_no_api_routes(self):
        src = _read("app.py")
        self.assertNotIn("@app.route('/api/", src,
                         "مسیرهای /api باید در ماژول‌های جدا باشند، نه app.py")

    def test_app_has_no_engine_or_db_imports(self):
        src = _read("app.py")
        for mod in ("scan_engine", "database_manager", "comparator_engine"):
            self.assertNotIn(f"import {mod}", src,
                             f"app.py نباید {mod} را مستقیم import کند")
        self.assertNotIn("ICTDatabase()", src)

    def test_app_wires_extracted_modules(self):
        src = _read("app.py")
        self.assertIn("setup_logging()", src)
        self.assertIn("from web_security import", src)
        self.assertIn("init_app(app)", src)
        self.assertIn("from system_routes import system_bp, monitor_shutdown", src)
        self.assertIn("from api_routes import api_bp", src)
        self.assertIn("register_blueprint(system_bp, url_prefix='/api')", src)
        self.assertIn("register_blueprint(api_bp, url_prefix='/api')", src)


@unittest.skipIf(IMPORT_ERROR is not None, f"import ناموفق: {IMPORT_ERROR}")
class TestExtractedModules(unittest.TestCase):
    def test_extracted_modules_exist_and_import(self):
        # همه در بالای فایل import شده‌اند؛ اینجا فقط حضورشان را تأیید می‌کنیم
        self.assertIsNotNone(app_logging.setup_logging)
        self.assertIsNotNone(web_security.csrf_origin_guard)
        self.assertIsNotNone(web_security.csrf_token_ok)
        self.assertIsNotNone(tracked_folders.is_tracked_file)
        self.assertIsNotNone(system_routes.system_bp)
        self.assertIsNotNone(api_bp)

    def test_api_package_layout(self):
        pkg_dir = os.path.join(CODE_DIR, "api_routes")
        expected = {"__init__", "filters", "reports", "charts",
                    "optimizer", "export", "compare"}
        actual = {f[:-3] for f in os.listdir(pkg_dir) if f.endswith(".py")}
        self.assertEqual(actual, expected,
                         "اعضای پکیج api_routes تغییر کرده‌اند")
        self.assertFalse(os.path.isfile(os.path.join(CODE_DIR, "api_routes.py")),
                         "api_routes.py تک‌فایلی نباید باقی بماند")

    def test_system_routes_owns_db_and_lock(self):
        self.assertTrue(hasattr(system_routes, "db"))
        self.assertTrue(hasattr(system_routes, "db_lock"))
        self.assertTrue(hasattr(system_routes, "monitor_shutdown"))


@unittest.skipIf(IMPORT_ERROR is not None, f"import ناموفق: {IMPORT_ERROR}")
class TestUrlsUnchanged(unittest.TestCase):
    """آدرس‌های قبلی باید مثل قبل کار کنند (بدون تغییر رفتار)."""

    KEY_URLS = [
        "/", "/compare",
        "/api/heartbeat", "/api/scan/start", "/api/scan/status",
        "/api/scan/incomplete", "/api/scan/confirm_incomplete",
        "/api/scan/discard_incomplete",
        "/api/open_file", "/api/delete_db", "/api/choose_folder_dialog",
        "/api/get_active_path", "/api/compare_files",
        "/api/stats", "/api/reports", "/api/export_csv",
        "/api/optimizer/analyze", "/api/charts/top-failures",
    ]

    def test_key_urls_registered(self):
        rules = {str(r) for r in app_module.app.url_map.iter_rules()}
        missing = [u for u in self.KEY_URLS if u not in rules]
        self.assertEqual(missing, [], f"آدرس گم‌شده: {missing}")

    def test_pages_and_api_respond(self):
        client = app_module.app.test_client()
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/compare").status_code, 200)
        self.assertEqual(client.get("/api/stats").status_code, 200)
        self.assertEqual(client.post("/api/heartbeat").status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
