# -*- coding: utf-8 -*-
"""
تست امنیت — محافظ CSRF برای درخواست‌های تغییر‌دهنده (B1/B2)
اجرا: python -m unittest Tester.test_security -v

لایه ۱: فقط درخواست‌های تغییر‌دهنده (POST و …) با Origin/Referer/Sec-Fetch-Site
         محلی قبول می‌شوند؛ درخواست از مبدأ خارجی رد می‌شود (403).
لایه ۲: /api/delete_db علاوه بر آن، به توکن تصادفی صادرشده در صفحه نیاز دارد.

نکته: همه تعامل با دیتابیس از همان نمونه `system_routes.db` انجام می‌شود تا
      تست در هر دو حالت (تکی و کشف کامل unittest) به همان فایل دیتابیس اپ وصل شود.
      (ماژولارسازی ۲۰۲۶-۱۲-۱۳: دیتابیس و مسیرهای سیستمی اکنون در system_routes.)
"""
import os
import re
import sys
import tempfile
import types
import unittest

if "tkinter" not in sys.modules:
    fake_tk = types.ModuleType("tkinter")
    fake_tk.Tk = object
    fake_tk.filedialog = types.ModuleType("filedialog")
    sys.modules["tkinter"] = fake_tk
    sys.modules["tkinter.filedialog"] = fake_tk.filedialog

_tmp = tempfile.mkdtemp(prefix="ict_sec_test_")
# همیشه پوشه موقت را اجبار می‌کنیم تا اجرای تکی تست روی دیتابیس واقعی کاربر اثر نگذارد.
# (تعامل دیتابیسی این تست فقط از طریق system_routes.db انجام می‌شود، پس در حالت کتابخانه‌ای بی‌اثر است.)
os.environ["APPDATA"] = _tmp

TESTER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(TESTER_DIR, "..", "Code"))
sys.path.insert(0, TESTER_DIR)

from helpers import make_row, make_report  # noqa: E402

try:
    import app as app_module  # noqa: E402
    import tracked_folders  # noqa: E402 — ماژولارسازی ۲۰۲۶-۱۲-۱۳ (پوشه‌ها از app.py جدا شد)
    import system_routes  # noqa: E402 — ماژولارسازی ۲۰۲۶-۱۲-۱۳ (دیتابیس و مسیرهای سیستمی از app.py جدا شد)
    FLASK_AVAILABLE = True
except ModuleNotFoundError:
    app_module = None
    tracked_folders = None
    system_routes = None
    FLASK_AVAILABLE = False

_seed_counter = [100]


def seed_unique_report(tag):
    _seed_counter[0] += 1
    filename = f"{tag}_{_seed_counter[0]}.txt"
    rows = [make_row("1", "R1", "FAIL", 1.0)]
    system_routes.db.insert_batch_transactions(
        [(make_report(filename, "FAIL", "2025-12-09", "10:00:00", rows), rows)])
    return filename


def db_count(filename):
    return system_routes.db.get_reports_count({"filename": filename})


def get_csrf_token(client):
    resp = client.get("/")
    match = re.search(rb'name="csrf-token"\s+content="([^"]+)"', resp.data)
    return match.group(1).decode("utf-8") if match else None


@unittest.skipUnless(FLASK_AVAILABLE, "Flask نصب نیست — نصب آن برای اجرای این تست لازم است")
class TestSecurityGuards(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def test_index_contains_csrf_token_meta(self):
        resp = self.client.get("/")
        self.assertIn(b'name="csrf-token"', resp.data)

    def test_delete_db_rejects_cross_site_origin(self):
        filename = seed_unique_report("sec_origin")
        resp = self.client.post("/api/delete_db", headers={"Origin": "https://evil.example.com"})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(db_count(filename), 1)  # داده پاک نشده

    def test_delete_db_rejects_cross_site_fetch_metadata(self):
        filename = seed_unique_report("sec_fetch")
        resp = self.client.post("/api/delete_db", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(db_count(filename), 1)

    def test_delete_db_rejects_missing_token(self):
        filename = seed_unique_report("sec_notoken")
        resp = self.client.post("/api/delete_db")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(db_count(filename), 1)

    def test_delete_db_rejects_wrong_token(self):
        filename = seed_unique_report("sec_wrongtoken")
        resp = self.client.post("/api/delete_db", headers={"X-CSRF-Token": "deadbeefdeadbeef"})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(db_count(filename), 1)

    def test_delete_db_with_valid_token_clears(self):
        seed_unique_report("sec_valid")
        token = get_csrf_token(self.client)
        self.assertIsNotNone(token)
        resp = self.client.post("/api/delete_db", headers={"X-CSRF-Token": token})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json().get("status"), "cleared")
        seed_unique_report("sec_valid_restore")  # دادهٔ تست را برمی‌گردانیم

    def test_scan_start_rejects_cross_site_origin(self):
        resp = self.client.post("/api/scan/start", headers={"Origin": "https://evil.example.com"})
        self.assertEqual(resp.status_code, 403)

    def test_get_requests_not_blocked(self):
        resp = self.client.get("/", headers={"Origin": "https://evil.example.com"})
        self.assertEqual(resp.status_code, 200)

    def test_heartbeat_still_works(self):
        resp = self.client.post("/api/heartbeat")
        self.assertEqual(resp.status_code, 200)


@unittest.skipUnless(FLASK_AVAILABLE, "flask نصب نیست")
class TestOpenFileRestriction(unittest.TestCase):
    """A8 (27.23): باز کردن فایل فقط برای فایل‌های داخل پوشه‌های ردیابی‌شده."""

    def setUp(self):
        # پوشه‌های ردیابی‌شده اکنون در tracked_folders زندگی می‌کنند (همان نمونهٔ مشترک).
        self._saved = list(tracked_folders.TRACKED_FOLDERS)
        tracked_folders.TRACKED_FOLDERS.clear()

    def tearDown(self):
        tracked_folders.TRACKED_FOLDERS.clear()
        tracked_folders.TRACKED_FOLDERS.extend(self._saved)

    def test_is_tracked_file_pure_helper(self):
        base = tempfile.mkdtemp(prefix="ict_tracked_")
        inside_dir = os.path.join(base, "sub")
        os.makedirs(inside_dir, exist_ok=True)
        inside = os.path.join(inside_dir, "a.txt")
        open(inside, "w").close()
        evil_sibling = base + "_evil"
        os.makedirs(evil_sibling, exist_ok=True)
        evil_file = os.path.join(evil_sibling, "b.txt")
        open(evil_file, "w").close()

        self.assertTrue(tracked_folders.is_tracked_file(inside, [base]))
        self.assertFalse(tracked_folders.is_tracked_file(evil_file, [base]))
        self.assertFalse(tracked_folders.is_tracked_file(inside, []))
        self.assertFalse(tracked_folders.is_tracked_file("", [base]))

    def test_open_file_rejects_outside_tracked_folders(self):
        outside = tempfile.mkdtemp(prefix="ict_outside_")
        target = os.path.join(outside, "x.txt")
        open(target, "w").close()
        client = app_module.app.test_client()
        resp = client.post("/api/open_file", json={"filepath": target})
        self.assertEqual(resp.status_code, 403)
        self.assertIn("پوشه", resp.get_json()["error"])

    def test_open_file_rejects_when_no_folder_tracked(self):
        client = app_module.app.test_client()
        resp = client.post("/api/open_file", json={"filepath": __file__})
        self.assertEqual(resp.status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
