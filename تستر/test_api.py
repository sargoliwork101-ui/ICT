# -*- coding: utf-8 -*-
"""
تست API فلاسک — app.py + api_routes.py
اجرا: python -m unittest تستر.test_api -v

نکته: app.py از tkinter استفاده می‌کند که فقط روی ویندوز هست؛
در این تست قبل از ایمپورت، tkinter به‌صورت Mock ساخته می‌شود.
"""
import os
import sys
import tempfile
import types
import unittest

# --- Mock کردن tkinter قبل از ایمپورت app ---
if "tkinter" not in sys.modules:
    fake_tk = types.ModuleType("tkinter")
    fake_tk.Tk = object
    fake_tk.filedialog = types.ModuleType("filedialog")
    sys.modules["tkinter"] = fake_tk
    sys.modules["tkinter.filedialog"] = fake_tk.filedialog

# دیتابیس موقت قبل از ایمپورت app
_tmp = tempfile.mkdtemp(prefix="ict_api_test_")
os.environ["APPDATA"] = _tmp

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code"))

try:
    import app as app_module  # noqa: E402
    FLASK_AVAILABLE = True
except ModuleNotFoundError:
    app_module = None
    FLASK_AVAILABLE = False


@unittest.skipUnless(FLASK_AVAILABLE, "Flask نصب نیست — نصب آن برای اجرای این تست لازم است")
class TestApi(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def test_index_page(self):
        resp = self.client.get("/")
        self.assertIn(resp.status_code, (200, 302))

    def test_compare_page(self):
        resp = self.client.get("/compare")
        self.assertIn(resp.status_code, (200, 302))

    def test_heartbeat(self):
        resp = self.client.post("/api/heartbeat")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json().get("status"), "alive")

    def test_stats(self):
        resp = self.client.get("/api/stats")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("total", data)

    def test_reports(self):
        resp = self.client.get("/api/reports")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("rows", data)
        self.assertIn("total_count", data)

    def test_scan_status(self):
        resp = self.client.get("/api/scan/status")
        self.assertEqual(resp.status_code, 200)

    def test_charts(self):
        for path in ("/api/charts/top-failures", "/api/charts/by-type",
                     "/api/charts/error-dist", "/api/charts/daily-trend"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, path)

    def test_export_csv(self):
        resp = self.client.get("/api/export_csv")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp.content_type)

    def test_optimizer_analyze(self):
        resp = self.client.get("/api/optimizer/analyze")
        self.assertEqual(resp.status_code, 200)

    def test_compare_files_missing(self):
        # بدون فایل باید 400 بدهد، نه 500
        resp = self.client.post("/api/compare_files")
        self.assertEqual(resp.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
