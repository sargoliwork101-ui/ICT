# -*- coding: utf-8 -*-
"""تست پیش‌نمایش مرورگری پرینتر (`Preview/preview_server.py`).

پیش‌نمایش باید همان منطق واقعی برنامه را صدا بزند؛ پس این تست بررسی می‌کند که
{user} واقعاً کدِ کاربر را برگرداند، fallback نام کاربری درست باشد و APIها
(کاربران، رندر، محافظت آخرین ادمین) همان چیزهایی را بدهند که رابط مرورگری می‌خواهد.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402

PREVIEW_DIR = os.path.abspath(os.path.join(HERE, "..", "Preview"))
sys.path.insert(0, PREVIEW_DIR)

_TMP = tempfile.mkdtemp(prefix="ict_preview_db_")
os.environ["PREVIEW_DB"] = os.path.join(_TMP, "preview.db")

import preview_server  # noqa: E402


class TestRenderLogic(unittest.TestCase):
    def setUp(self):
        self.users = preview_server.USERS
        for name in ("ali", "sara"):
            self.users.delete_user(name, current_user="admin")

    def tearDown(self):
        for name in ("ali", "sara"):
            self.users.delete_user(name, current_user="admin")

    def test_user_variable_prints_code(self):
        self.assertTrue(self.users.create_user("ali", "pass1234", "operator", code="1024")[0])
        out = preview_server.render_label("User: {USER} Code: {USER-CODE}", "ali", "PASS")
        self.assertEqual(out["text"], "User: ali Code: 1024")
        self.assertEqual(out["code"], "1024")

    def test_user_variable_falls_back_to_username(self):
        self.assertTrue(self.users.create_user("sara", "pass1234", "operator")[0])
        out = preview_server.render_label("{user}|{username}|{user_code}", "sara")
        self.assertEqual(out["text"], "sara|sara|")

    def test_unknown_user_falls_back_to_name(self):
        # کاربری که در دیتابیس نیست، کد ندارد؛ پس {user} همان نام می‌شود (مثل برنامه)
        out = preview_server.render_label("U=[{user}]", "ghost")
        self.assertEqual(out["text"], "U=[ghost]")
        self.assertEqual(out["code"], "")

    def test_sample_context_is_filled(self):
        ctx = preview_server.render_label("{serial} {status} {date}", "admin")["context"]
        self.assertEqual(ctx["serial"], "123456")
        self.assertEqual(ctx["status"], "PASS")
        self.assertRegex(ctx["date"], r"^\d{2}/\d{2}/\d{2}$")


class TestPreviewApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), preview_server.PreviewHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    # ------------------------------------------------------------ کمکی‌ها
    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as res:
            return res.status, res.read()

    def post(self, path, payload):
        request = urllib.request.Request(
            self.base + path, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=10) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def tearDown(self):
        preview_server.USERS.delete_user("omid", current_user="admin")

    # ------------------------------------------------------------ تست‌ها
    def test_index_page_served(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        text = body.decode("utf-8")
        self.assertIn("ICT Printer", text)
        self.assertIn("پیش‌نمایش", text)
        self.assertIn("/api/render", text)

    def test_health(self):
        status, body = self.get("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_palettes_are_the_real_themes(self):
        status, body = self.get("/api/palettes")
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertIn("teal", data["palettes"])
        self.assertIn("analyzer", data["palettes"])
        self.assertEqual(len(data["palettes"]), 6)
        self.assertIn("BG", data["palettes"]["teal"])

    def test_font_is_served(self):
        status, body = self.get("/fonts/Vazirmatn-Regular.ttf")
        self.assertEqual(status, 200)
        self.assertGreater(len(body), 1000)

    def test_create_user_and_render(self):
        status, data = self.post("/api/users/create",
                                 {"username": "omid", "password": "pass1234",
                                  "role": "operator", "code": "OM-3"})
        self.assertEqual(status, 200, data.get("message"))
        self.assertEqual(len(data["users"]), 3)
        status, rendered = self.post("/api/render",
                                     {"template": "U={USER} C={USER-CODE}", "username": "omid"})
        self.assertEqual(rendered["text"], "U=omid C=OM-3")

    def test_duplicate_username_rejected(self):
        status, data = self.post("/api/users/create",
                                 {"username": "admin", "password": "pass1234",
                                  "role": "operator"})
        self.assertEqual(status, 400)
        self.assertIn("وجود دارد", data["message"])

    def test_last_admin_guard_via_api(self):
        status, data = self.post("/api/users/delete",
                                 {"username": "admin", "current": "operator"})
        self.assertEqual(status, 400)
        self.assertIn("آخرین ادمین", data["message"])

    def test_users_payload_has_new_roles_and_jalali(self):
        status, body = self.get("/api/users")
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(data["roles"],
                         ["admin", "operator", "maintenance", "network", "quality"])
        self.assertEqual(data["role_labels"]["quality"], "کیفیت")
        self.assertEqual(data["defaults_by_role"]["maintenance"], [])
        admin = [u for u in data["users"] if u["username"] == "admin"][0]
        self.assertIn("۱۴۰", admin["created_at_text"])
        self.assertIn("last_login_text", admin)

    def test_create_new_role_user_via_api(self):
        status, data = self.post("/api/users/create",
                                 {"username": "tech1", "password": "pass1234",
                                  "role": "maintenance", "permissions": [],
                                  "current": "admin"})
        try:
            self.assertEqual(status, 200, data.get("message"))
            user = [u for u in data["users"] if u["username"] == "tech1"][0]
            self.assertEqual(user["role"], "maintenance")
            self.assertEqual(user["permissions"], [])
        finally:
            preview_server.USERS.delete_user("tech1", current_user="admin")

    def test_events_endpoint_reports_actions_in_jalali(self):
        self.post("/api/users/create", {"username": "ev1", "password": "pass1234",
                                        "role": "operator", "current": "admin"})
        try:
            status, body = self.get("/api/events")
            data = json.loads(body)
            self.assertEqual(status, 200)
            import auth as _auth
            self.assertEqual(len(data["actions"]), len(_auth.ACTION_LABELS))
            action_keys = {item["key"] for item in data["actions"]}
            self.assertTrue({"dup_denied", "dup_printed", "dup_print_failed"} <= action_keys)
            self.assertEqual(data["actions"][0]["label"], "ورود موفق")
            self.assertIn("۱۴۰", data["now"])
            labels = [e["action_label"] for e in data["events"]]
            self.assertIn("ساخت کاربر", labels)
            first = data["events"][0]
            self.assertIn("۱۴۰", first["created_at_text"])
            self.assertEqual(first["actor"], "admin")
        finally:
            preview_server.USERS.delete_user("ev1", current_user="admin")

    def test_dedup_parts_catalog_and_summary(self):
        status, body = self.get("/api/users")
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual([item["key"] for item in data["dedup_catalog"]],
                         ["serial", "date", "time", "filename"])
        self.assertEqual(data["dedup_default"], ["serial", "date", "time"])
        admin = [u for u in data["users"] if u["username"] == "admin"][0]
        self.assertEqual(admin["dedup_text"], "سریال + تاریخ + ساعت")

    def test_create_and_update_dedup_parts_via_api(self):
        status, data = self.post("/api/users/create",
                                 {"username": "net7", "password": "pass1234",
                                  "role": "network", "permissions": [],
                                  "dedup_parts": ["date"], "current": "admin"})
        try:
            self.assertEqual(status, 200, data.get("message"))
            user = [u for u in data["users"] if u["username"] == "net7"][0]
            self.assertEqual(user["dedup_parts"], ["date"])
            self.assertEqual(user["dedup_text"], "تاریخ")
            status, data = self.post("/api/users/update",
                                     {"username": "net7", "role": "network",
                                      "dedup_parts": [], "current": "admin"})
            user = [u for u in data["users"] if u["username"] == "net7"][0]
            self.assertEqual(user["dedup_parts"], [])
            self.assertEqual(user["dedup_text"], "خاموش")
            labels = [e["action_label"] for e in json.loads(self.get("/api/events")[1])["events"]]
            self.assertIn("ویرایش کاربر", labels)
        finally:
            preview_server.USERS.delete_user("net7", current_user="admin")

    def test_delete_unknown_user(self):
        status, data = self.post("/api/users/delete", {"username": "nobody"})
        self.assertEqual(status, 400)
        self.assertIn("پیدا نشد", data["message"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
