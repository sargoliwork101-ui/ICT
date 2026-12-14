# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست‌های پل رابط وب — بدون tkinter، بدون مرورگر، بدون سرور
# Version: 1.48.0
# -------------------------------------------------------------------
"""پل «رابط مدرن» ↔ منطق برنامه.

قانون ۲ (تست‌اول): این تست‌ها قبل از `users_view.py` و `ui_bridge.py` نوشته شدند.
چرا این‌جا هیچ tkinter و هیچ webview وارد نمی‌شود؟ چون پل باید «خالص» بماند تا
هم در ویندوز و هم در لینوکس (CI) تست شود و منطق برنامه دست‌نخورده بماند.
"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
sys.path.insert(0, CODE_DIR)

import auth  # noqa: E402
import permissions as perms  # noqa: E402
import ui_bridge  # noqa: E402
import users_view  # noqa: E402


class BridgeTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "ui.db")
        self.store = auth.UserStore(self.db)
        self.bridge = ui_bridge.UsersBridge(self.store, current_user="admin")

    def tearDown(self):
        self.tmp.cleanup()


class TestSnapshot(BridgeTestBase):
    def test_snapshot_has_everything_the_window_needs(self):
        data = self.bridge.snapshot()
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(len(data["users"]), 2)      # admin + operator پیش‌فرض
        first = data["users"][0]
        for key in ("username", "role", "code", "permissions", "dedup_parts",
                    "dup_quota_daily", "created_at_text", "last_login_text",
                    "dedup_text"):
            self.assertIn(key, first)
        self.assertIn("roles", data)
        self.assertIn("role_labels", data)
        self.assertIn("permissions_catalog", data)
        self.assertIn("dedup_catalog", data)
        self.assertEqual(data["current"], "admin")

    def test_dates_are_jalali_texts(self):
        data = self.bridge.snapshot()
        created = data["users"][0]["created_at_text"]
        self.assertRegex(created, r"^[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2}$")

    def test_payload_is_json_safe(self):
        import json
        data = self.bridge.snapshot()
        json.dumps(data, ensure_ascii=False)     # نباید شیء غیرقابل‌سریال‌سازی داشته باشد


class TestSearch(BridgeTestBase):
    def test_search_returns_visible_usernames(self):
        data = self.bridge.list_users("adm")
        self.assertEqual(data["visible"], ["admin"])
        self.assertEqual(data["total"], len(data["users"]))

    def test_empty_search_shows_all(self):
        data = self.bridge.list_users("")
        self.assertEqual(sorted(data["visible"]), sorted(u["username"] for u in data["users"]))

    def test_search_matches_persian_role(self):
        # «نت» زیررشتهٔ «انتخاب پرینتر» هم هست؛ برای همین عبارتِ یکتای «کیفیت» را می‌سنجیم
        self.assertTrue(self.store.create_user("qa1", "pass1234", "quality")[0])
        data = self.bridge.list_users("کیفیت")
        self.assertEqual(data["visible"], ["qa1"])


class TestMutations(BridgeTestBase):
    def test_create_user_returns_fresh_snapshot(self):
        result = self.bridge.create_user({
            "username": "nina", "password": "pass1234", "role": "operator",
            "code": "N-9", "permissions": ["print"], "dedup_parts": ["date"]})
        self.assertTrue(result["ok"], result.get("message"))
        names = [u["username"] for u in result["users"]]
        self.assertIn("nina", names)
        user = next(u for u in result["users"] if u["username"] == "nina")
        self.assertEqual(user["code"], "N-9")
        self.assertEqual(user["permissions"], ["print"])
        self.assertEqual(user["dedup_parts"], ["date"])

    def test_create_duplicate_fails_with_message(self):
        self.bridge.create_user({"username": "nina", "password": "pass1234", "role": "operator"})
        again = self.bridge.create_user({"username": "nina", "password": "pass1234", "role": "operator"})
        self.assertFalse(again["ok"])
        self.assertTrue(again["message"])

    def test_update_user_changes_role_permissions_and_dedup(self):
        self.bridge.create_user({"username": "nina", "password": "pass1234", "role": "operator"})
        result = self.bridge.update_user({"username": "nina", "role": "quality", "code": "Q-1",
                                          "permissions": ["print", "history"],
                                          "dedup_parts": ["serial", "time"]})
        self.assertTrue(result["ok"], result.get("message"))
        user = next(u for u in result["users"] if u["username"] == "nina")
        self.assertEqual(user["role"], "quality")
        self.assertEqual(user["code"], "Q-1")
        self.assertEqual(sorted(user["permissions"]), ["history", "print"])
        self.assertEqual(sorted(user["dedup_parts"]), ["serial", "time"])

    def test_quota_is_passed_through_and_defaults_to_zero(self):
        """سهمیهٔ چاپ تکراری (درخواست صاحب پروژه): از فرمِ کاربران می‌آید؛
        بدون کلید ← صفر (کاربرِ تازه بدون اجازه)."""
        result = self.bridge.create_user({
            "username": "nina", "password": "pass1234", "role": "operator",
            "dup_quota_daily": "5"})
        self.assertTrue(result["ok"], result.get("message"))
        user = next(u for u in result["users"] if u["username"] == "nina")
        self.assertEqual(user["dup_quota_daily"], 5)
        result = self.bridge.create_user({
            "username": "omid", "password": "pass1234", "role": "operator"})
        self.assertTrue(result["ok"], result.get("message"))
        user = next(u for u in result["users"] if u["username"] == "omid")
        self.assertEqual(user["dup_quota_daily"], 0)

    def test_update_quota_changes_clears_and_rejects_invalid(self):
        self.bridge.create_user({"username": "nina", "password": "pass1234",
                                 "role": "operator", "dup_quota_daily": "7"})
        # رقم فارسی قبول است
        result = self.bridge.update_user({"username": "nina",
                                          "dup_quota_daily": "۳"})
        self.assertTrue(result["ok"], result.get("message"))
        user = next(u for u in result["users"] if u["username"] == "nina")
        self.assertEqual(user["dup_quota_daily"], 3)
        # بدون کلیدِ سهمیه ← دست نمی‌خورد
        result = self.bridge.update_user({
            "username": "nina", "role": "quality", "permissions": ["print"],
            "dedup_parts": ["serial"]})
        self.assertTrue(result["ok"], result.get("message"))
        user = next(u for u in result["users"] if u["username"] == "nina")
        self.assertEqual(user["dup_quota_daily"], 3)
        # خالی ← صفر (بی‌سهمیه)
        result = self.bridge.update_user({"username": "nina",
                                          "dup_quota_daily": ""})
        self.assertTrue(result["ok"], result.get("message"))
        user = next(u for u in result["users"] if u["username"] == "nina")
        self.assertEqual(user["dup_quota_daily"], 0)
        # نامعتبر ← پیام فارسی، بدون تغییر
        result = self.bridge.update_user({"username": "nina",
                                          "dup_quota_daily": "زیاد"})
        self.assertFalse(result["ok"])
        self.assertIn("سهمیه", result.get("message", ""))
        user = next(u for u in self.bridge.snapshot()["users"]
                    if u["username"] == "nina")
        self.assertEqual(user["dup_quota_daily"], 0)

    def test_admin_role_gets_all_permissions(self):
        self.bridge.create_user({"username": "boss", "password": "pass1234", "role": "admin"})
        user = next(u for u in self.bridge.snapshot()["users"] if u["username"] == "boss")
        self.assertEqual(len(user["permissions"]), len(perms.KEYS))

    def test_password_change_works_and_validates(self):
        self.bridge.create_user({"username": "nina", "password": "pass1234", "role": "operator"})
        bad = self.bridge.change_password({"username": "nina", "password": "12", "confirm": "12"})
        self.assertFalse(bad["ok"])
        mismatch = self.bridge.change_password({"username": "nina", "password": "newpass9",
                                                "confirm": "other"})
        self.assertFalse(mismatch["ok"])
        good = self.bridge.change_password({"username": "nina", "password": "newpass9",
                                            "confirm": "newpass9"})
        self.assertTrue(good["ok"])
        self.assertEqual(self.store.verify("nina", "newpass9"), "operator")

    def test_cannot_delete_yourself(self):
        result = self.bridge.delete_user({"username": "admin"})
        self.assertFalse(result["ok"])
        self.assertIsNotNone(self.store.get_user("admin"))

    def test_delete_other_user_works(self):
        self.bridge.create_user({"username": "nina", "password": "pass1234", "role": "operator"})
        result = self.bridge.delete_user({"username": "nina"})
        self.assertTrue(result["ok"], result.get("message"))
        self.assertNotIn("nina", [u["username"] for u in result["users"]])

    def test_mutations_are_logged(self):
        self.bridge.create_user({"username": "nina", "password": "pass1234", "role": "operator"})
        events = self.store.list_events(limit=20)
        self.assertTrue(any(e["action"] == "user_create" for e in events))


class TestBridgeIsPure(BridgeTestBase):
    def test_no_tkinter_or_webview_in_bridge(self):
        for name in ("ui_bridge.py", "users_view.py"):
            src = open(os.path.join(CODE_DIR, name), encoding="utf-8").read()
            self.assertNotIn("import tkinter", src, f"{name} نباید tkinter داشته باشد")
            self.assertNotIn("import webview", src, f"{name} نباید webview داشته باشد")
            self.assertNotIn("http.server", src, f"{name} نباید سرور داشته باشد")

    def test_bridge_works_without_any_gui(self):
        self.assertTrue(users_view.payload(self.store)["users"])


class TestUiContract(unittest.TestCase):
    """قرارداد HTML ↔ JS: هر شناسه‌ای که JS صدا می‌زند باید در صفحه باشد."""

    def test_every_referenced_element_exists(self):
        import re
        ui_dir = os.path.join(HERE, "..", "ui")
        html = open(os.path.join(ui_dir, "index.html"), encoding="utf-8").read()
        js = open(os.path.join(ui_dir, "app.js"), encoding="utf-8").read()
        ids = set(re.findall(r'id="([^"]+)"', html))
        used = set(re.findall(r"\$\('([^']+)'\)", js))
        self.assertEqual(sorted(used - ids), [], "JS به شناسه‌ای اشاره می‌کند که در HTML نیست")

    def test_every_bridge_method_in_js_exists_in_python(self):
        """هر api.<method> در JS باید در UsersBridge باشد — وگرنه کلیک بی‌صدا می‌میرد."""
        import re
        js = open(os.path.join(HERE, "..", "ui", "app.js"), encoding="utf-8").read()
        called = set(re.findall(r"call\('([a-z_]+)'", js)) | set(re.findall(r"api\.([a-z_]+)", js))
        called.discard("push")          # متدهای خود آرایه، نه پل
        import ui_launcher
        available = {m for m in dir(ui_launcher.DesktopApi) if not m.startswith("_")}
        available |= {m for m in dir(ui_bridge.UsersBridge) if not m.startswith("_")}
        self.assertEqual(sorted(called - available), [], "متد پل در پایتون نیست")


class TestDesktopLauncher(unittest.TestCase):
    """برنامهٔ دسکتاپ: نه مرورگر، نه سرور — فقط پنجرهٔ WebView2."""

    def setUp(self):
        self.src = open(os.path.join(CODE_DIR, "ui_launcher.py"), encoding="utf-8").read()

    def test_never_opens_a_browser(self):
        # «import webbrowser» و «webbrowser.open» ممنوع — نه اینکه واژه در توضیحات نباشد
        self.assertNotIn("import webbrowser", self.src)
        self.assertNotIn("webbrowser.open", self.src)
        self.assertNotIn("http://localhost", self.src)
        self.assertNotIn("http://127.0.0.1", self.src)
        self.assertNotIn("serve_forever", self.src, "نباید سروری بالا بیاید")

    def test_uses_webview2_not_mshtml(self):
        self.assertIn("create_window", self.src)
        self.assertIn("js_api", self.src)
        self.assertIn("edgechromium", self.src)

    def test_file_dialog_filters_use_the_pywebview_format(self):
        """pywebview فقط «توضیح (*.پسوند)» را می‌پذیرد؛ «*.csv» تنها با ValueError رد می‌شود."""
        self.assertIn('f"ICT Printer (*{extension})"', self.src)
        self.assertNotIn('(f"*{extension}",)', self.src)
        self.assertNotIn("webview.SAVE_DIALOG", self.src)
        self.assertNotIn("webview.OPEN_DIALOG", self.src)
        self.assertNotIn("webview.FOLDER_DIALOG", self.src)

    def test_loads_local_ui_files(self):
        self.assertIn("ui", self.src)
        self.assertIn("index.html", self.src)

    def test_ui_assets_exist_and_are_offline(self):
        ui_dir = os.path.join(HERE, "..", "ui")
        for name in ("index.html", "style.css", "app.js"):
            path = os.path.join(ui_dir, name)
            self.assertTrue(os.path.isfile(path), f"{name} ساخته نشده")
        html = open(os.path.join(ui_dir, "index.html"), encoding="utf-8").read()
        js = open(os.path.join(ui_dir, "app.js"), encoding="utf-8").read()
        # پل در لایهٔ JS است (app.js) — همان‌جا باید pywebview.api صدا زده شود
        self.assertIn("pywebview", js, "صفحه به پل pywebview وصل نیست")
        self.assertIn("api", js)
        for asset, text in (("index.html", html), ("app.js", js)):
            self.assertNotIn("http://", text, f"{asset} نباید منبع اینترنتی داشته باشد")
            self.assertNotIn("https://", text, f"{asset} نباید منبع اینترنتی داشته باشد")


if __name__ == "__main__":
    unittest.main()
