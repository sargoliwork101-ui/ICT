# -*- coding: utf-8 -*-
"""
تست API فلاسک — app.py + api_routes.py
اجرا: python -m unittest Tester.test_api -v

نکته‌ها:
- app.py از tkinter استفاده می‌کند که فقط روی ویندوز هست؛
  در این تست قبل از ایمپورت، tkinter به‌صورت Mock ساخته می‌شود.
- دیتابیس اپ در همان پوشه موقت APPDATA تست ساخته می‌شود؛
  هر تست دادهٔ اختصاصی خودش را با نام فایل یکتا seed می‌کند تا مستقل از ترتیب اجرا باشد.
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
APP_DB_DIR = _tmp
os.environ["APPDATA"] = _tmp

TESTER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(TESTER_DIR, "..", "Code"))
sys.path.insert(0, TESTER_DIR)

from helpers import make_row, make_report  # noqa: E402

try:
    import app as app_module  # noqa: E402
    from database_manager import ICTDatabase  # noqa: E402
    FLASK_AVAILABLE = True
except ModuleNotFoundError:
    app_module = None
    ICTDatabase = None
    FLASK_AVAILABLE = False

_seed_counter = [0]


def _bind_app_db_and_restore(old_appdata, fn):
    """اجرای fn با APPDATA اپ؛ مقدار قبلی APPDATA بعد از آن برگردانده می‌شود."""
    os.environ["APPDATA"] = APP_DB_DIR
    try:
        return fn()
    finally:
        if old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = old_appdata


def seed_unique_report(tag, status="FAIL", date="2025-12-05", time="10:00:00",
                        rows=None):
    """یک گزارش با نام فایل یکتا در دیتابیس اپ seed می‌کند و filename را برمی‌گرداند."""
    _seed_counter[0] += 1
    filename = f"{tag}_{_seed_counter[0]}.txt"
    if rows is None:
        rows = [make_row("1", "R1", "FAIL", 1.0),
                make_row("2", "C1", "FAIL", 15.0, rtype="C", ch_plus="125", ch_minus="126",
                         ideal="100n", ideal_val=1e-7, meas="85n", meas_val=8.5e-8)]
    old = os.environ.get("APPDATA")

    def _seed():
        db = ICTDatabase()
        db.insert_batch_transactions([(make_report(filename, status, date, time, rows), rows)])

    _bind_app_db_and_restore(old, _seed)
    return filename


def seeded_report_ids(filename):
    old = os.environ.get("APPDATA")
    return _bind_app_db_and_restore(
        old, lambda: [r["id"] for r in ICTDatabase().get_reports_for_api({"filename": filename})])


def _get_csrf_token(client):
    """توکن CSRF را از meta tag صفحه اصلی استخراج می‌کند."""
    import re
    resp = client.get("/")
    match = re.search(rb'name="csrf-token"\s+content="([^"]+)"', resp.data)
    return match.group(1).decode("utf-8") if match else None


REPO_ROOT = os.path.abspath(os.path.join(TESTER_DIR, ".."))


@unittest.skipUnless(FLASK_AVAILABLE, "Flask نصب نیست — نصب آن برای اجرای این تست لازم است")
class TestApi(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    # --- صفحات و Endpointهای پایه ---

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
        filename = seed_unique_report("stats")
        resp = self.client.get(f"/api/stats?filename={filename}")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["failed"], 1)

    def test_reports(self):
        filename = seed_unique_report("reports")
        resp = self.client.get(f"/api/reports?filename={filename}")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("rows", data)
        self.assertIn("total_count", data)
        self.assertEqual(data["total_count"], 1)

    def test_details(self):
        filename = seed_unique_report("details")
        report_id = seeded_report_ids(filename)[0]
        resp = self.client.get(f"/api/details/{report_id}")
        self.assertEqual(resp.status_code, 200)
        devices = [r["device"] for r in resp.get_json()]
        self.assertIn("R1", devices)
        self.assertIn("C1", devices)

    def test_scan_status(self):
        resp = self.client.get("/api/scan/status")
        self.assertEqual(resp.status_code, 200)
        for key in ("is_scanning", "total_files", "processed_files", "new_files", "message"):
            self.assertIn(key, resp.get_json())

    def test_scan_start_without_folder_returns_400(self):
        resp = self.client.post("/api/scan/start")
        self.assertEqual(resp.status_code, 400)

    def test_get_active_path(self):
        resp = self.client.get("/api/get_active_path")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("path", resp.get_json())

    # --- نمودارها (با داده) ---

    def test_chart_top_failures(self):
        filename = seed_unique_report("topfail")
        resp = self.client.get(f"/api/charts/top-failures?filename={filename}")
        devices = [r["device"] for r in resp.get_json()]
        self.assertIn("R1", devices)

    def test_chart_by_type(self):
        filename = seed_unique_report("bytype")
        resp = self.client.get(f"/api/charts/by-type?filename={filename}")
        types = [r["type"] for r in resp.get_json()]
        self.assertIn("R", types)

    def test_chart_error_dist(self):
        filename = seed_unique_report("errdist")
        resp = self.client.get(f"/api/charts/error-dist?filename={filename}")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("labels", data)
        self.assertIn("datasets", data)

    def test_chart_date_fails(self):
        filename = seed_unique_report("datefails", date="2025-12-06")
        resp = self.client.get(f"/api/charts/date-fails?filename={filename}")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(r["date"] == "2025-12-06" for r in resp.get_json()))

    def test_chart_daily_trend(self):
        filename = seed_unique_report("dailytrend", date="2025-12-07")
        resp = self.client.get(f"/api/charts/daily-trend?filename={filename}")
        self.assertTrue(any(r["date"] == "2025-12-07" for r in resp.get_json()))

    def test_chart_error_details(self):
        filename = seed_unique_report("errdet")
        resp = self.client.get(f"/api/charts/error-details?filename={filename}&bin=10-20%")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any(r["type"] == "C" for r in resp.get_json()))

    def test_chart_error_details_missing_bin(self):
        resp = self.client.get("/api/charts/error-details")
        self.assertEqual(resp.get_json(), [])

    def test_chart_pin_stats(self):
        filename = seed_unique_report("pinstats")
        resp = self.client.get(f"/api/charts/pin-stats?filename={filename}")
        self.assertTrue(any(r["pin"] == "123" for r in resp.get_json()))

    def test_chart_pin_daily_trend(self):
        filename = seed_unique_report("pindaily", date="2025-12-08")
        resp = self.client.get(f"/api/charts/pin-daily-trend?filename={filename}&pin=123")
        self.assertTrue(any(r["date"] == "2025-12-08" for r in resp.get_json()))

    def test_chart_pin_daily_trend_missing_pin(self):
        resp = self.client.get("/api/charts/pin-daily-trend")
        self.assertEqual(resp.get_json(), [])

    # --- خروجی CSV ---

    def test_export_csv(self):
        filename = seed_unique_report("csv")
        resp = self.client.get(f"/api/export_csv?filename={filename}")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp.content_type)
        body = resp.data.decode("utf-8-sig")
        self.assertIn("Filename", body)
        self.assertIn(filename, body)

    # --- بهینه‌ساز ---

    def test_optimizer_analyze_with_explicit_sampling(self):
        seed_unique_report("opt", status="PASS",
                           rows=[make_row("1", "R1", "PASS", 0.3)])
        resp = self.client.get("/api/optimizer/analyze?sampling_mode=newest")
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.get_json(), list)

    def test_optimizer_analyze_without_sampling_documents_known_bug(self):
        # باگ شناخته‌شده: get_filters_from_req مقدار sampling_mode را None می‌گذارد
        # و در get_optimization_data فراخوانی None.lower() خطا می‌دهد؛
        # route خطا را می‌گیرد و {'error': ...} برمی‌گرداند.
        # وقتی کد اصلی اصلاح شد، این تست باید به‌روز شود.
        resp = self.client.get("/api/optimizer/analyze")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("error", resp.get_json())

    def test_optimizer_trend_documents_known_bug(self):
        # باگ شناخته‌شده: db.get_trend_data در هیچ ماژولی تعریف نشده است؛
        # در حالت TESTING استثنا مستقیم به بیرون پرتاب می‌شود.
        # وقتی get_trend_data پیاده‌سازی شد، این تست را با رفتار واقعی جایگزین کنید.
        with self.assertRaises(AttributeError):
            self.client.get("/api/optimizer/trend?device=R1&step=1")

    # --- مقایسه پترن ---

    def test_compare_files_missing(self):
        # بدون فایل باید 400 بدهد، نه 500
        resp = self.client.post("/api/compare_files")
        self.assertEqual(resp.status_code, 400)

    def test_compare_files_with_sample_patterns(self):
        old_path = os.path.join(REPO_ROOT, "Tester", "sample_data", "sample_pattern_old.txt")
        new_path = os.path.join(REPO_ROOT, "Tester", "sample_data", "sample_pattern_new.txt")
        with open(old_path, "rb") as f_old, open(new_path, "rb") as f_new:
            resp = self.client.post(
                "/api/compare_files",
                data={
                    "old_file": (f_old, "old.txt"),
                    "new_file": (f_new, "new.txt"),
                    "ignored_columns": "",
                },
                content_type="multipart/form-data",
            )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data.get("success"))
        devices = {d["device"] for d in data["diffs"]}
        self.assertEqual(devices, {"R1", "R3", "R4"})

    # --- گزارش‌های ناقص (B4) ---

    def _seed_incomplete_pending(self, tag):
        """یک گزارش ناقص در صف انتظار سرور می‌نشاند و filename آن را برمی‌گرداند."""
        import scan_engine
        from helpers import make_temp_db
        _seed_counter[0] += 1
        filename = f"{tag}_{_seed_counter[0]}.txt"
        rows = [make_row("1", "R1", "PASS", 0.5), make_row("3", "Q2", "FAIL", "??")]
        report = make_report(filename, "FAIL", "2025-12-07", "09:30:00", rows)
        pending = []
        tmp_db = make_temp_db()  # فقط برای تبدیل دسته به فرم «گزارش ناقص»
        tmp_db.insert_batch_transactions([(report, rows)], incomplete_out=pending)
        scan_engine.PENDING_INCOMPLETE.extend(pending)
        self.addCleanup(lambda: scan_engine.PENDING_INCOMPLETE.clear())
        return filename

    def test_confirm_incomplete_requires_csrf(self):
        resp = self.client.post("/api/scan/confirm_incomplete", json={})
        self.assertEqual(resp.status_code, 403)

    def test_discard_incomplete_requires_csrf(self):
        resp = self.client.post("/api/scan/discard_incomplete", json={})
        self.assertEqual(resp.status_code, 403)

    def test_confirm_incomplete_single(self):
        self._seed_incomplete_pending("b4confirm")
        token = _get_csrf_token(self.client)
        resp = self.client.post("/api/scan/confirm_incomplete",
                                json={"index": 0},
                                headers={"X-CSRF-Token": token})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json().get("inserted"), 1)
        # صف خالی شد و گزارش با ردیف‌های سالم در دیتابیس اپ ثبت شد
        reports = self.client.get("/api/scan/incomplete").get_json().get("reports")
        self.assertEqual(reports, [])

    def test_confirm_incomplete_all_and_discard(self):
        self._seed_incomplete_pending("b4all1")
        self._seed_incomplete_pending("b4all2")
        token = _get_csrf_token(self.client)
        resp = self.client.post("/api/scan/confirm_incomplete",
                                json={},
                                headers={"X-CSRF-Token": token})
        self.assertEqual(resp.get_json().get("inserted"), 2)

        self._seed_incomplete_pending("b4disc")
        resp = self.client.post("/api/scan/discard_incomplete",
                                json={},
                                headers={"X-CSRF-Token": token})
        self.assertEqual(resp.get_json().get("discarded"), 1)
        reports = self.client.get("/api/scan/incomplete").get_json().get("reports")
        self.assertEqual(reports, [])

    # --- حذف دیتابیس ---

    def test_delete_db_clears_data(self):
        filename = seed_unique_report("deleteme")
        token = _get_csrf_token(self.client)
        self.assertIsNotNone(token)
        resp = self.client.post("/api/delete_db", headers={"X-CSRF-Token": token})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json().get("status"), "cleared")
        stats = self.client.get(f"/api/stats?filename={filename}").get_json()
        self.assertEqual(stats["total"], 0)
        # دیتابیس را دوباره پر می‌کنیم تا تست‌های بعدی (ترتیب الفبایی) دست‌نخورده نمانند
        seed_unique_report("deleteme")


if __name__ == "__main__":
    unittest.main(verbosity=2)
