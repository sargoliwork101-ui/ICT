# -*- coding: utf-8 -*-
"""
تست لایهٔ وب ماژول ورود — login_routes.py
اجرا: python -m unittest Tester.test_login_routes -v

پوشش: صفحهٔ ورود، احراز هویت API و فرم، توکن CSRF، تغییر اجباری رمز، نقش‌ها،
نگهبان دسترسی (روشن/خاموش)، جلوگیری از Open Redirect، محدودیت تلاش، خروج،
و اتصال ماژول به app.py واقعی.
"""
import os
import re
import sys
import tempfile
import types
import unittest

# --- Mock کردن tkinter قبل از ایمپورت app (مثل بقیهٔ تست‌ها) ---
if "tkinter" not in sys.modules:
    fake_tk = types.ModuleType("tkinter")
    fake_tk.Tk = object
    fake_tk.filedialog = types.ModuleType("filedialog")
    sys.modules["tkinter"] = fake_tk
    sys.modules["tkinter.filedialog"] = fake_tk.filedialog

TESTER_DIR = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(TESTER_DIR, "..", "Code"))
sys.path.insert(0, CODE_DIR)
sys.path.insert(0, TESTER_DIR)

from flask import Flask, jsonify  # noqa: E402

from login_config import LoginConfig, load_config  # noqa: E402
import login_routes  # noqa: E402

TEMPLATES = os.path.join(CODE_DIR, "templates")
STATIC = os.path.join(CODE_DIR, "static")

CDN_MARKERS = ["cdn.jsdelivr", "cdnjs.cloudflare", "fonts.googleapis",
               "unpkg.com", "maxcdn.bootstrapcdn", "ajax.googleapis"]


class FakeDB:
    """دیتابیس ساختگی فقط برای کلید نشست (بدون وابستگی به ICTDatabase)."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._config = {}

    def get_config(self, key):
        return self._config.get(key)

    def set_config(self, key, value):
        self._config[key] = str(value)


def make_app(enabled=True, **config_overrides):
    tmp = tempfile.mkdtemp(prefix="ict_login_test_")
    db = FakeDB(os.path.join(tmp, "ict_data.db"))
    app = Flask(__name__, template_folder=TEMPLATES, static_folder=STATIC)
    app.config["TESTING"] = True

    overrides = {"enabled": enabled, "min_password_length": 8,
                 "max_failed_attempts": 5, "lockout_seconds": 60}
    overrides.update(config_overrides)
    cfg = LoginConfig(**overrides)
    module = login_routes.install_login(app, db, config=cfg, app_version="27.23")

    @app.route("/")
    def home():
        return "home"

    @app.route("/compare")
    def compare():
        return "compare"

    @app.route("/api/private")
    def private():
        return jsonify({"ok": True})

    @app.route("/api/delete_db", methods=["POST"])
    def delete_db():
        return jsonify({"status": "cleared"})

    @app.route("/api/heartbeat", methods=["POST"])
    def heartbeat():
        return jsonify({"status": "alive"})

    return app, module, db


def extract_token(html):
    match = re.search(r'name="login-token"\s+content="([^"]+)"', html)
    return match.group(1) if match else None


class BaseLoginTest(unittest.TestCase):
    enabled = True

    def setUp(self):
        self.app, self.module, self.db = make_app(enabled=self.enabled)
        self.client = self.app.test_client()

    def token(self):
        response = self.client.get("/login")
        return extract_token(response.get_data(as_text=True))

    def api_login(self, username, password, next_url="", token=None):
        return self.client.post(
            "/api/auth/login",
            json={"username": username, "password": password, "next": next_url},
            headers={"X-Login-Token": token if token is not None else self.token()},
        )

    def login_and_clear_password(self, username, password, new_password="StrongPass123"):
        """ورود + عبور از گام تغییر اجباری رمز (برای تست‌های بعدی)."""
        response = self.api_login(username, password)
        data = response.get_json()
        self.assertEqual(response.status_code, 200, data)
        if data.get("must_change"):
            changed = self.client.post(
                "/api/auth/change_password",
                json={"new_password": new_password, "confirm_password": new_password},
                headers={"X-Login-Token": data["csrf_token"]},
            )
            self.assertEqual(changed.status_code, 200, changed.get_json())
        return data


class TestLoginPage(BaseLoginTest):
    def test_login_page_renders_with_offline_assets(self):
        response = self.client.get("/login")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="loginForm"', html)
        self.assertIn('id="username"', html)
        self.assertIn('id="password"', html)
        self.assertIn("CSS/login.css", html)
        self.assertIn("JS/login.js", html)
        self.assertIn("/static/offline-assets/fonts/vazirmatn/vazirmatn.css", html)
        for marker in CDN_MARKERS:
            self.assertNotIn(marker, html.lower())

    def test_login_page_has_csrf_meta_and_rtl(self):
        html = self.client.get("/login").get_data(as_text=True)
        self.assertIn('name="login-token"', html)
        self.assertIn('dir="rtl"', html)

    def test_login_page_requires_post_for_form_but_serves_get(self):
        html = self.client.get("/login").get_data(as_text=True)
        self.assertIn('method="post"', html)
        self.assertIn('action="/login"', html)

    def test_first_run_hint_shown_once(self):
        html = self.client.get("/login").get_data(as_text=True)
        self.assertIn('id="firstRunNote"', html)

    def test_preview_note_visible_when_disabled(self):
        app, _module, _db = make_app(enabled=False)
        html = app.test_client().get("/login").get_data(as_text=True)
        self.assertIn('id="previewNote"', html)


class TestLoginApi(BaseLoginTest):
    def test_login_requires_csrf_token(self):
        response = self.client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
        self.assertEqual(response.status_code, 403)

    def test_csrf_token_mismatch_rejected(self):
        self.client.get("/login")
        response = self.client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "admin"},
            headers={"X-Login-Token": "deadbeef"},
        )
        self.assertEqual(response.status_code, 403)

    def test_successful_login_returns_role_and_forces_change(self):
        data = self.api_login("admin", "admin").get_json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["role"], "admin")
        self.assertTrue(data["must_change"])
        self.assertEqual(data["redirect"], "/login?step=password")
        self.assertTrue(data["csrf_token"])

    def test_wrong_password_is_generic(self):
        response = self.api_login("admin", "nope")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], login_routes.GENERIC_LOGIN_ERROR)
        self.assertNotIn("nope", response.get_data(as_text=True))

    def test_unknown_user_gets_same_message(self):
        response = self.api_login("ghost", "nope")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], login_routes.GENERIC_LOGIN_ERROR)

    def test_me_endpoint_before_login(self):
        data = self.client.get("/api/auth/me").get_json()
        self.assertFalse(data["authenticated"])
        self.assertTrue(data["login_enabled"])
        self.assertIsNone(data["csrf_token"])

    def test_me_endpoint_after_login(self):
        self.login_and_clear_password("admin", "admin")
        data = self.client.get("/api/auth/me").get_json()
        self.assertTrue(data["authenticated"])
        self.assertEqual(data["username"], "admin")
        self.assertEqual(data["role"], "admin")
        self.assertTrue(data["csrf_token"])

    def test_session_cookie_flags(self):
        response = self.api_login("admin", "admin")
        cookie = response.headers.get("Set-Cookie", "")
        self.assertIn("ict_session=", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)

    def test_logout_clears_session(self):
        self.login_and_clear_password("admin", "admin")
        token = self.client.get("/api/auth/me").get_json()["csrf_token"]
        response = self.client.post("/api/auth/logout", headers={"X-Login-Token": token})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.client.get("/api/auth/me").get_json()["authenticated"])


class TestForcedPasswordChange(BaseLoginTest):
    def test_default_admin_must_change_before_using_app(self):
        self.api_login("admin", "admin")
        self.assertEqual(self.client.get("/").status_code, 302)
        blocked = self.client.get("/api/private")
        self.assertEqual(blocked.status_code, 403)
        self.assertTrue(blocked.get_json()["must_change_password"])

    def test_step_two_page_hides_current_password_when_fresh(self):
        self.api_login("admin", "admin")
        html = self.client.get("/login?step=password").get_data(as_text=True)
        self.assertIn('id="passwordForm"', html)
        self.assertNotIn('id="currentPassword"', html, "بعد از ورود تازه، رمز فعلی نباید دوباره پرسیده شود")

    def test_change_password_rejects_short_password(self):
        data = self.api_login("admin", "admin").get_json()
        response = self.client.post(
            "/api/auth/change_password",
            json={"new_password": "short", "confirm_password": "short"},
            headers={"X-Login-Token": data["csrf_token"]},
        )
        self.assertEqual(response.status_code, 400)

    def test_change_password_rejects_mismatch(self):
        data = self.api_login("admin", "admin").get_json()
        response = self.client.post(
            "/api/auth/change_password",
            json={"new_password": "StrongPass123", "confirm_password": "StrongPass124"},
            headers={"X-Login-Token": data["csrf_token"]},
        )
        self.assertEqual(response.status_code, 400)

    def test_change_password_then_access_granted(self):
        self.login_and_clear_password("admin", "admin")
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/private").status_code, 200)

    def test_old_password_stops_working(self):
        self.login_and_clear_password("admin", "admin")
        token = self.client.get("/api/auth/me").get_json()["csrf_token"]
        self.client.post("/api/auth/logout", headers={"X-Login-Token": token})
        self.assertEqual(self.api_login("admin", "admin").status_code, 401)
        self.assertEqual(self.api_login("admin", "StrongPass123").status_code, 200)

    def test_change_password_requires_current_password_outside_fresh_window(self):
        self.module.store.set_password("admin", "FirstPass123")
        self.module.store.set_password("admin", "FirstPass123", must_change=True)
        self.api_login("admin", "FirstPass123")
        with self.client.session_transaction() as sess:
            sess["login_at"] = 0  # پنجرهٔ ورود تازه بسته شود
        token = self.client.get("/api/auth/me").get_json()["csrf_token"]
        response = self.client.post(
            "/api/auth/change_password",
            json={"new_password": "SecondPass123", "confirm_password": "SecondPass123"},
            headers={"X-Login-Token": token},
        )
        self.assertEqual(response.status_code, 400)

    def test_change_password_rejects_wrong_current(self):
        self.module.store.set_password("admin", "FirstPass123", must_change=False)
        self.api_login("admin", "FirstPass123")
        token = self.client.get("/api/auth/me").get_json()["csrf_token"]
        response = self.client.post(
            "/api/auth/change_password",
            json={"current_password": "wrong", "new_password": "SecondPass123",
                  "confirm_password": "SecondPass123"},
            headers={"X-Login-Token": token},
        )
        self.assertEqual(response.status_code, 403)


class TestGuardAndRoles(BaseLoginTest):
    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_anonymous_api_gets_401_json(self):
        response = self.client.get("/api/private")
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.get_json()["auth_required"])

    def test_heartbeat_is_public(self):
        self.assertEqual(self.client.post("/api/heartbeat").status_code, 200)

    def test_static_is_public(self):
        self.assertEqual(self.client.get("/static/CSS/login.css").status_code, 200)

    def test_operator_cannot_delete_db(self):
        self.login_and_clear_password("operator", "operator")
        response = self.client.post("/api/delete_db")
        self.assertEqual(response.status_code, 403)
        self.assertTrue(response.get_json()["admin_only"])

    def test_admin_can_delete_db(self):
        self.login_and_clear_password("admin", "admin")
        self.assertEqual(self.client.post("/api/delete_db").status_code, 200)

    def test_operator_can_use_normal_api(self):
        self.login_and_clear_password("operator", "operator")
        self.assertEqual(self.client.get("/api/private").status_code, 200)

    def test_users_list_is_admin_only(self):
        self.login_and_clear_password("operator", "operator")
        self.assertEqual(self.client.get("/api/auth/users").status_code, 403)
        self.client.post("/api/auth/logout")
        self.login_and_clear_password("admin", "admin")
        response = self.client.get("/api/auth/users")
        self.assertEqual(response.status_code, 200)
        names = {user["username"] for user in response.get_json()["users"]}
        self.assertEqual(names, {"admin", "operator"})
        self.assertNotIn("password_hash", response.get_data(as_text=True))

    def test_next_url_is_safe(self):
        token = self.token()
        data = self.api_login("admin", "admin", next_url="https://evil.example/x", token=token).get_json()
        self.assertEqual(data["redirect"], "/login?step=password")
        # بعد از تغییر رمز، مسیر خارجی نباید استفاده شود
        self.client.post(
            "/api/auth/change_password",
            json={"new_password": "StrongPass123", "confirm_password": "StrongPass123"},
            headers={"X-Login-Token": data["csrf_token"]},
        )
        self.client.post("/api/auth/logout")
        data = self.api_login("admin", "StrongPass123", next_url="//evil.example").get_json()
        self.assertEqual(data["redirect"], "/")

    def test_local_next_url_is_used(self):
        self.login_and_clear_password("admin", "admin")
        self.client.post("/api/auth/logout")
        data = self.api_login("admin", "StrongPass123", next_url="/compare").get_json()
        self.assertEqual(data["redirect"], "/compare")

    def test_guard_disabled_keeps_app_open(self):
        app, _module, _db = make_app(enabled=False)
        client = app.test_client()
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/api/private").status_code, 200)
        data = client.get("/api/auth/me").get_json()
        self.assertFalse(data["login_enabled"])


class TestSecurityBehaviour(BaseLoginTest):
    def test_rate_limit_locks_after_failures(self):
        # چهار شکست اول پیام عمومی می‌گیرند؛ تلاش پنجم قفل را فعال می‌کند (۴۲۹).
        for _ in range(4):
            self.assertEqual(self.api_login("admin", "bad").status_code, 401)
        locked = self.api_login("admin", "bad")
        self.assertEqual(locked.status_code, 429)
        self.assertIn("Retry-After", locked.headers)
        # حتی رمز درست هم در بازهٔ قفل پذیرفته نمی‌شود.
        self.assertEqual(self.api_login("admin", "admin").status_code, 429)

    def test_audit_log_written_without_password(self):
        self.api_login("admin", "TopSecret99")
        log_path = os.path.join(os.path.dirname(self.db.db_path), "auth_debug.log")
        self.assertTrue(os.path.isfile(log_path))
        with open(log_path, encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("login_failed", content)
        self.assertNotIn("TopSecret99", content)

    def test_form_login_escapes_username_xss(self):
        token = self.token()
        response = self.client.post("/login", data={
            "username": "<script>alert(1)</script>",
            "password": "bad",
            "csrf_token": token,
            "next": "",
        })
        html = response.get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_form_login_works_without_javascript(self):
        token = self.token()
        response = self.client.post("/login", data={
            "username": "admin",
            "password": "admin",
            "csrf_token": token,
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login?step=password", response.headers["Location"])


class TestLoginFrontend(unittest.TestCase):
    """فایل‌های فرانت‌اند ماژول ورود — سینتکس و نبود منبع خارجی."""

    def test_js_files_parse_with_node(self):
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("node در دسترس نیست")
        for name in ("login.js", "login_session.js"):
            path = os.path.join(STATIC, "JS", name)
            result = subprocess.run(["node", "--check", path], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, f"خطای سینتکس {name}: {result.stderr}")

    def test_login_assets_exist_and_are_offline(self):
        css = os.path.join(STATIC, "CSS", "login.css")
        self.assertTrue(os.path.isfile(css))
        with open(css, encoding="utf-8") as fh:
            content = fh.read().lower()
        for marker in CDN_MARKERS:
            self.assertNotIn(marker, content)
        self.assertIn(".login-card", content)
        self.assertIn(".ict-userchip", content)

    def test_index_includes_login_assets_only_by_reference(self):
        with open(os.path.join(TEMPLATES, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("login.css", html)
        self.assertIn("login_session.js", html)


class TestConfig(unittest.TestCase):
    def test_env_flag_enables_login(self):
        old = os.environ.get("ICT_LOGIN_ENABLED")
        os.environ["ICT_LOGIN_ENABLED"] = "1"
        try:
            self.assertTrue(load_config().enabled)
        finally:
            if old is None:
                os.environ.pop("ICT_LOGIN_ENABLED", None)
            else:
                os.environ["ICT_LOGIN_ENABLED"] = old

    def test_default_is_disabled(self):
        old = os.environ.pop("ICT_LOGIN_ENABLED", None)
        try:
            self.assertFalse(load_config().enabled)
        finally:
            if old is not None:
                os.environ["ICT_LOGIN_ENABLED"] = old

    def test_safe_next_url_helper(self):
        self.assertEqual(login_routes.safe_next_url("/compare"), "/compare")
        self.assertIsNone(login_routes.safe_next_url("https://evil.example"))
        self.assertIsNone(login_routes.safe_next_url("//evil.example"))
        self.assertIsNone(login_routes.safe_next_url("javascript:alert(1)"))
        self.assertIsNone(login_routes.safe_next_url(""))


class TestRealAppIntegration(unittest.TestCase):
    """اتصال ماژول ورود به app.py واقعی — بدون تغییر رفتار پیش‌فرض."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.mkdtemp(prefix="ict_login_app_test_")
        cls._old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = cls._tmp
        try:
            import app as app_module  # noqa: E402
        finally:
            if cls._old_appdata is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = cls._old_appdata
        cls.app_module = app_module

    def setUp(self):
        self.app_module.app.config["TESTING"] = True
        self.client = self.app_module.app.test_client()

    def test_login_blueprint_registered(self):
        endpoints = self.app_module.app.view_functions
        self.assertIn("auth.login_page", endpoints)
        self.assertIn("auth.login_api", endpoints)

    def test_login_page_available(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="loginForm"', response.get_data(as_text=True))

    def test_secret_key_configured(self):
        self.assertTrue(self.app_module.app.secret_key)

    def test_default_behaviour_unchanged(self):
        # پیش‌فرض: اجبار ورود خاموش است، پس صفحهٔ اصلی مثل قبل باز می‌شود.
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_existing_csrf_meta_still_present(self):
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn('name="csrf-token"', html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
