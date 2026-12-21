# -*- coding: utf-8 -*-
"""لایه‌های امنیتی اپ (A11/A12): CSRF مبدأ + توکن صفحه.
از `app.py` جدا شد (ماژولارسازی ۲۰۲۶-۱۲-۱۳)؛ رفتار بدون کوچک‌ترین تغییر.
"""
import hmac
import secrets
import urllib.parse

from flask import jsonify, request

# توکن تصادفی در هر اجرای برنامه ساخته می‌شود؛ فقط همان صفحهٔ برنامه از آن خبر دارد.
CSRF_TOKEN = secrets.token_urlsafe(32)
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def csrf_origin_guard():
    """لایه ۱: درخواست‌های تغییر‌دهنده فقط از مبدأ محلی و همان پورت (سایت خود برنامه) قبول می‌شوند."""
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        fetch_site = (request.headers.get("Sec-Fetch-Site") or "").lower()
        if fetch_site and fetch_site not in ("same-origin", "same-site", "none"):
            return jsonify({"error": "درخواست از مبدأ غیرمجاز رد شد"}), 403
        source = request.headers.get("Origin") or request.headers.get("Referer")
        if source:
            parsed = urllib.parse.urlparse(source)
            host = (parsed.hostname or "").lower()
            if host not in LOCAL_HOSTS:
                return jsonify({"error": "درخواست از مبدأ غیرمجاز رد شد"}), 403
            req_port = request.host.split(":")[-1] if ":" in (request.host or "") else ""
            if parsed.port and req_port.isdigit() and str(parsed.port) != req_port:
                return jsonify({"error": "درخواست از مبدأ غیرمجاز رد شد"}), 403
    return None


def csrf_token_ok():
    """لایه ۲: توکن هدر X-CSRF-Token با توکن صفحه تطابق دارد؟"""
    token = request.headers.get('X-CSRF-Token') or ''
    return bool(token) and hmac.compare_digest(token, CSRF_TOKEN)


def init_app(app):
    """ثبت لایهٔ ۱ روی اپ — فقط یک‌بار از app.py فراخوانی می‌شود."""
    app.before_request(csrf_origin_guard)
