#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پیش‌نمایش مرورگری — سرور محلی (فقط برای دیدن/آزمودن، بخشی از برنامه نیست)
# Version: 1.37.0
# -------------------------------------------------------------------
"""پیش‌نمایش «ICT Printer» در مرورگر، بدون نیاز به ویندوز یا tkinter.

چرا؟ خودِ برنامه tkinter است و در لینوکس/سندباکس باز نمی‌شود. این سرور همان
منطق واقعی برنامه را صدا می‌زند (auth.UserStore، app_core.build_context،
templates_text.render_template) و یک رابط مرورگری می‌سازد تا بشود:
  • ظاهر و چیدمان پنجرهٔ اصلی و پنجرهٔ «👥 کاربران» را دید؛
  • کاربر ساخت، کد گذاشت و همان لحظه خروجی لیبل با {user} را دید.

اجرا:  python Preview/preview_server.py     →  http://0.0.0.0:5050
هیچ اینترنتی لازم نیست و دیتابیس پیش‌نمایش جدا از دیتابیس اصلی است.
"""
import base64
import json
import os
import posixpath
import sys
import tempfile
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
PRINTER_DIR = os.path.dirname(HERE)                 # …/Printer
CODE_DIR = os.path.join(PRINTER_DIR, "Code")
FONTS_DIR = os.path.join(PRINTER_DIR, "Assets", "fonts")
sys.path.insert(0, CODE_DIR)

import app_core          # noqa: E402
import auth              # noqa: E402
import jalali            # noqa: E402
import backup            # noqa: E402
import dedup  # noqa: E402
import users_search  # noqa: E402
import permissions as perms  # noqa: E402
import storage           # noqa: E402
import templates_text    # noqa: E402
import theme             # noqa: E402

PORT = int(os.environ.get("PORT", "5050"))
# دیتابیس پیش‌نمایش جدا از دیتابیس واقعی برنامه (که در APPDATA ویندوز است)
DB_PATH = os.environ.get(
    "PREVIEW_DB",
    os.path.join(os.path.expanduser("~"), ".ict_printer_preview", "preview.db"))

USERS = auth.UserStore(DB_PATH)
# جدول‌های تنظیمات/تاریخچه را هم می‌سازد تا پشتیبان پیش‌نمایش مثل برنامهٔ واقعی کامل باشد
HISTORY = storage.PrintHistory(DB_PATH)
USERS_LOCK = threading.Lock()

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".ttf": "font/ttf",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}

SAMPLE = {"serial": "123456", "status": "PASS", "filename": "sample_report.txt",
          "unique_id": "123456"}


def _sample_parsed(status="PASS"):
    now = datetime.now()
    parsed = dict(SAMPLE)
    parsed.update({"date": now.strftime("%d/%m/%y"),
                   "time": now.strftime("%H:%M:%S"),
                   "status": status})
    return parsed


def render_label(template, username, status="PASS"):
    """همان کاری که برنامه هنگام چاپ می‌کند — با کدِ کاربر."""
    with USERS_LOCK:
        user = USERS.get_user(username or "")
    code = (user or {}).get("code", "")
    parsed = _sample_parsed(status)
    ctx = app_core.build_context(parsed, user=code, username=username or "")
    return {
        "text": templates_text.render_template(template or "", ctx),
        "context": ctx,
        "code": code,
        "username": username or "",
        "role": (user or {}).get("role", ""),
    }


def users_payload(message="", ok=True):
    with USERS_LOCK:
        rows = USERS.list_users_detailed()
        admins = USERS.count_admins()
    for row in rows:       # نمایش شمسی (منطق مشترک با برنامهٔ ویندوزی)
        row["created_at_text"] = jalali.format_date(row.get("created_at"))
        row["last_login_text"] = (jalali.format_datetime(row["last_login"])
                                  if row.get("last_login") else "—")
        row["dedup_parts"] = list(row.get("dedup_parts") or [])
        row["dedup_text"] = dedup.summary(row["dedup_parts"])
    return {"ok": ok, "message": message, "users": rows, "admins": admins,
            "roles": list(perms.ROLES),
            "role_labels": dict(perms.ROLE_LABELS),
            "defaults_by_role": {role: list(perms.defaults_for(role))
                                 for role in perms.ROLES},
            "permissions_catalog": [{"key": key, "label": label}
                                    for key, label in perms.CATALOG],
            "dedup_catalog": [{"key": key, "label": label}
                              for key, label in dedup.CATALOG],
            "dedup_default": list(dedup.DEFAULT),
            "default_operator_permissions": list(perms.DEFAULT_OPERATOR)}


class PreviewHandler(BaseHTTPRequestHandler):
    server_version = "ICTPrinterPreview/1.37.0"

    # ------------------------------------------------------------ کمکی‌ها
    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path):
        if not os.path.isfile(path):
            self.send_error(404, "Not found")
            return
        ext = os.path.splitext(path)[1].lower()
        with open(path, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):      # لاگ کوتاه و فارسی‌پسند
        sys.stderr.write("[preview] %s - %s\n" % (self.address_string(), fmt % args))

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, TypeError):
            return {}

    # ------------------------------------------------------------------ GET
    def do_GET(self):
        path = unquote(urlparse(self.path).path)

        if path in ("/", "/index.html"):
            self._send_file(os.path.join(HERE, "index.html"))
            return

        if path == "/api/health":
            self._send_json({"ok": True, "version": "1.37.0", "db": DB_PATH})
            return

        if path == "/api/users":
            # جستجوی آنلاین با همان منطق برنامهٔ ویندوزی (users_search.py)
            query = (parse_qs(urlparse(self.path).query).get("q") or [""])[0]
            payload = users_payload()
            if query.strip():
                shown = users_search.filter_users(payload["users"], query)
                payload["visible"] = [row["username"] for row in shown]
            else:
                payload["visible"] = [row["username"] for row in payload["users"]]
            payload["query"] = query
            payload["total"] = len(payload["users"])
            self._send_json(payload)
            return

        if path == "/api/events":
            limit = 500
            with USERS_LOCK:
                rows = USERS.list_events(limit=limit)
            for row in rows:
                row["created_at_text"] = jalali.format_datetime(row.get("created_at"))
                row["action_label"] = auth.action_label(row.get("action"))
            self._send_json({"ok": True, "events": rows,
                             "actions": [{"key": key, "label": auth.action_label(key)}
                                         for key in auth.ACTIONS],
                             "now": jalali.now_text()})
            return

        if path == "/api/palettes":
            self._send_json({"current": theme.current_name(), "palettes": theme.THEMES})
            return

        if path == "/api/variables":
            self._send_json({"variables": list(templates_text.ALLOWED_VARIABLES)})
            return

        if path == "/api/backup":
            name = backup.default_name()
            tmp = os.path.join(tempfile.gettempdir(), name)
            with USERS_LOCK:
                result = backup.create(DB_PATH, tmp)
            if not result.get("ok"):
                self._send_json(result, 400)
                return
            try:
                with open(tmp, "rb") as fh:
                    body = fh.read()
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            self.send_response(200)
            self.send_header("Content-Type", "application/x-sqlite3")
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if path.startswith("/fonts/"):
            name = posixpath.basename(path[len("/fonts/"):])
            self._send_file(os.path.join(FONTS_DIR, name))
            return

        self.send_error(404, "Not found")

    # ----------------------------------------------------------------- POST
    def do_POST(self):
        path = urlparse(self.path).path
        data = self._body()

        if path == "/api/render":
            self._send_json(render_label(data.get("template", ""),
                                         data.get("username", ""),
                                         data.get("status", "PASS")))
            return

        if path == "/api/users/create":
            with USERS_LOCK:
                ok, message = USERS.create_user(
                    data.get("username", ""), data.get("password", ""),
                    data.get("role", "operator"), code=data.get("code", ""),
                    permissions=data.get("permissions"),
                    dedup_parts=data.get("dedup_parts"))
                if ok:
                    USERS.log_event(data.get("username", ""), "user_create",
                                    actor=data.get("current") or "preview",
                                    detail=f"نقش: {auth.role_label(data.get('role', ''))} · "
                                           f"شناسهٔ تکرار: {dedup.summary(data.get('dedup_parts'))}")
            self._send_json(users_payload(message, ok), 200 if ok else 400)
            return

        if path == "/api/users/update":
            with USERS_LOCK:
                ok, message = USERS.update_user(
                    data.get("username", ""), role=data.get("role"),
                    code=data.get("code"), permissions=data.get("permissions"),
                    dedup_parts=data.get("dedup_parts"))
                if ok:
                    USERS.log_event(data.get("username", ""), "user_update",
                                    actor=data.get("current") or "preview",
                                    detail=f"نقش: {auth.role_label(data.get('role', ''))} · "
                                           f"شناسهٔ تکرار: {dedup.summary(data.get('dedup_parts'))}")
            self._send_json(users_payload(message, ok), 200 if ok else 400)
            return

        if path == "/api/users/password":
            with USERS_LOCK:
                problem = auth.validate_password(data.get("password", ""),
                                                 data.get("confirm", data.get("password", "")))
                ok = False if problem else USERS.set_password(data.get("username", ""),
                                                              data.get("password", ""))
                if ok:
                    USERS.log_event(data.get("username", ""), "password_change",
                                    actor=data.get("current") or "preview")
            message = problem or ("رمز عوض شد." if ok else "تغییر رمز انجام نشد.")
            self._send_json(users_payload(message, bool(ok)), 200 if ok else 400)
            return

        if path == "/api/restore":
            raw_text = data.get("data") or ""
            try:
                raw = base64.b64decode(raw_text.split(",")[-1], validate=True)
            except (ValueError, TypeError):
                self._send_json({"ok": False, "message": "فایل ارسالی خوانا نبود."}, 400)
                return
            tmp = os.path.join(tempfile.gettempdir(), backup.default_name("upload"))
            with open(tmp, "wb") as fh:
                fh.write(raw)
            with USERS_LOCK:
                result = backup.restore(DB_PATH, tmp)
            try:
                os.remove(tmp)
            except OSError:
                pass
            payload = users_payload(result.get("message", ""), bool(result.get("ok")))
            payload["restore"] = result
            self._send_json(payload, 200 if result.get("ok") else 400)
            return

        if path == "/api/users/delete":
            with USERS_LOCK:
                ok, message = USERS.delete_user(data.get("username", ""),
                                                current_user=data.get("current") or None)
                if ok:
                    USERS.log_event(data.get("username", ""), "user_delete",
                                    actor=data.get("current") or "preview")
            self._send_json(users_payload(message, ok), 200 if ok else 400)
            return

        self.send_error(404, "Not found")


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), PreviewHandler)
    print(f"[preview] ICT Printer — پیش‌نمایش مرورگری روی http://0.0.0.0:{PORT}")
    print(f"[preview] دیتابیس پیش‌نمایش: {DB_PATH}")
    print("[preview] این ابزار فقط برای دیدن است؛ چاپ واقعی روی ویندوز انجام می‌شود.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
