# -------------------------------------------------------------------
# Project: ICT Analyzer Pro (Web Edition)
# Version: 27.23
# Description: Main Entry Point
# -------------------------------------------------------------------

from flask import Flask, render_template, jsonify, request, Response
import os
import hmac
import secrets
import threading
import webbrowser
import time
import subprocess
import multiprocessing
import sys
import urllib.parse
import logging
from logging.handlers import RotatingFileHandler

# --- لاگ فایلی برنامه (A13) — قبل از ایمپورت ماژول‌ها تا همه به همان فایل لاگ کنند ---
def _setup_logging():
    """لاگ برنامه در %APPDATA%/ICTAnalyzerPro/app.log (چرخشی)؛ فقط یک‌بار تنظیم می‌شود."""
    log_dir = os.path.join(os.getenv('APPDATA', os.path.expanduser("~")), "ICTAnalyzerPro")
    try:
        os.makedirs(log_dir, exist_ok=True)
    except OSError:
        return
    root_logger = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        return
    root_logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(os.path.join(log_dir, "app.log"),
                                  maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"))
    root_logger.addHandler(handler)

_setup_logging()
logger = logging.getLogger(__name__)

# --- ایمپورت ماژول‌ها (حالت استاندارد) ---
# بلوک try-except حذف شد تا اگر خطایی هست، نمایش داده شود
from database_manager import ICTDatabase
import scan_engine
from api_routes import api_bp
import comparator_engine

app = Flask(__name__, template_folder='templates')

# --- محافظ CSRF ---
# توکن تصادفی در هر اجرای برنامه ساخته می‌شود؛ فقط همان صفحهٔ برنامه از آن خبر دارد.
CSRF_TOKEN = secrets.token_urlsafe(32)
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

@app.before_request
def csrf_origin_guard():
    """لایه ۱: درخواست‌های تغییر‌دهنده فقط از مبدأ محلی (سایت خود برنامه) قبول می‌شوند."""
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        fetch_site = (request.headers.get("Sec-Fetch-Site") or "").lower()
        if fetch_site and fetch_site not in ("same-origin", "same-site", "none"):
            return jsonify({"error": "درخواست از مبدأ غیرمجاز رد شد"}), 403
        source = request.headers.get("Origin") or request.headers.get("Referer")
        if source:
            host = (urllib.parse.urlparse(source).hostname or "").lower()
            if host not in LOCAL_HOSTS:
                return jsonify({"error": "درخواست از مبدأ غیرمجاز رد شد"}), 403
    return None

# اتصال به دیتابیس
db = ICTDatabase()

# ثبت مسیرهای API جدا شده
app.register_blueprint(api_bp, url_prefix='/api')

# --- مکانیزم خاموشی خودکار (Heartbeat) ---
LAST_HEARTBEAT = 0
SHUTDOWN_TIMEOUT = 70 

def monitor_shutdown():
    """نظارت بر وضعیت مرورگر برای بستن سرور در صورت عدم فعالیت"""
    global LAST_HEARTBEAT
    time.sleep(10) # مهلت اولیه برای لود شدن صفحه
    if LAST_HEARTBEAT == 0:
        LAST_HEARTBEAT = time.time()
    
    while True:
        if time.time() - LAST_HEARTBEAT > SHUTDOWN_TIMEOUT:
            os._exit(0)
        time.sleep(5) 

@app.route('/api/heartbeat', methods=['POST'])
def heartbeat():
    global LAST_HEARTBEAT
    LAST_HEARTBEAT = time.time()
    return jsonify({'status': 'alive'})

# --- مدیریت پوشه‌ها (وضعیت در سطح برنامه) ---
TRACKED_FOLDERS = []
db_lock = threading.Lock()


def is_tracked_file(filepath, folders=None):
    """آیا فایل داخل یکی از پوشه‌های ردیابی‌شده است؟ (A8 — منطق خالص و قابل تست)

    با `os.path.commonpath` از حملهٔ پیشوندی جلوگیری می‌شود
    (مثلاً `/d/reports_evil` در برابر پوشهٔ `/d/reports` پذیرفته نمی‌شود).
    """
    folders = TRACKED_FOLDERS if folders is None else folders
    if not filepath or not folders:
        return False
    abs_path = os.path.abspath(filepath)
    for folder in folders:
        base = os.path.abspath(folder)
        try:
            if os.path.commonpath([abs_path, base]) == base:
                return True
        except ValueError:
            continue  # درایوهای مختلف در ویندوز
    return False

def load_saved_path():
    try:
        saved_path = db.get_config('last_path')
        if saved_path and os.path.exists(saved_path):
            TRACKED_FOLDERS.clear()
            TRACKED_FOLDERS.append(saved_path)
    except Exception:
        logger.exception("load_saved_path failed")

load_saved_path()

# --------------------------------------------------------------
# System Routes
# --------------------------------------------------------------

# نسخهٔ برنامه — هماهنگ با هِدر «# Version:» همین فایل و همهٔ فایل‌های نسخه‌دار (قانون ۱۰)
APP_VERSION = "27.23"

@app.route('/')
def index():
    return render_template('index.html', csrf_token=CSRF_TOKEN, app_version=APP_VERSION)

# --- مسیرهای ابزار مقایسه ---
@app.route('/compare')
def compare_page():
    return render_template('compare.html', app_version=APP_VERSION)

@app.route('/api/compare_files', methods=['POST'])
def api_compare_files():
    try:
        if 'old_file' not in request.files or 'new_file' not in request.files:
            return jsonify({'error': 'هر دو فایل باید ارسال شوند'}), 400
            
        old_file = request.files['old_file']
        new_file = request.files['new_file']
        
        # دریافت لیست ستون‌های نادیده گرفته شده از سمت کلاینت
        ignored_str = request.form.get('ignored_columns', '')
        # تبدیل رشته به لیست و حذف فاصله‌های اضافی
        ignored_list = [x.strip() for x in ignored_str.split(',') if x.strip()]
        
        # خواندن محتوای فایل‌ها
        old_content = old_file.read().decode('utf-8', errors='ignore')
        new_content = new_file.read().decode('utf-8', errors='ignore')
        
        # ارسال به انجین مقایسه
        result = comparator_engine.compare_patterns(old_content, new_content, ignored_list)
        return jsonify(result)
        
    except Exception:
        logger.exception("compare_files failed")
        return jsonify({'error': 'خطای غیرمنتظره هنگام مقایسه فایل‌ها'}), 500

# --- سایر مسیرهای سیستمی (اسکن، فایل، دیتابیس) ---

@app.route('/api/scan/start', methods=['POST'])
def start_scan():
    if not TRACKED_FOLDERS: 
        return jsonify({'error': 'No folder'}), 400
    
    # فراخوانی موتور اسکن از ماژول جداگانه
    success = scan_engine.start_scan_thread(TRACKED_FOLDERS)
    
    if not success:
        return jsonify({'error': 'Busy'}), 400
    return jsonify({'status': 'started'})

@app.route('/api/scan/status', methods=['GET'])
def get_scan_status():
    return jsonify(scan_engine.get_scan_status())

@app.route('/api/scan/incomplete', methods=['GET'])
def scan_incomplete_list():
    """خلاصهٔ گزارش‌های ناقص در انتظار تأیید کاربر"""
    return jsonify({'reports': scan_engine.get_pending_incomplete()})

@app.route('/api/scan/incomplete/<int:index>', methods=['GET'])
def scan_incomplete_detail(index):
    """جزئیات یک گزارش ناقص: کدام خط، کدام فیلد، چه مقداری و چرا ناقص است"""
    detail = scan_engine.get_pending_incomplete_detail(index)
    if detail is None:
        return jsonify({'error': 'این گزارش ناقص دیگر در صف نیست'}), 404
    return jsonify(detail)

def _csrf_ok():
    token = request.headers.get('X-CSRF-Token') or ''
    return bool(token) and hmac.compare_digest(token, CSRF_TOKEN)

@app.route('/api/scan/confirm_incomplete', methods=['POST'])
def confirm_incomplete():
    # لایه ۲: فقط با توکن صفحهٔ برنامه
    if not _csrf_ok():
        return jsonify({'error': 'توکن امنیتی نامعتبر یا مفقود است'}), 403
    data = request.get_json(silent=True) or {}
    index = data.get('index')
    if index is not None:
        try:
            index = int(index)
        except (TypeError, ValueError):
            return jsonify({'error': 'index نامعتبر است'}), 400
    try:
        with db_lock:
            result = scan_engine.confirm_pending_incomplete(index=index)
    except ValueError:
        return jsonify({'error': 'این گزارش ناقص دیگر در صف نیست'}), 400
    return jsonify({'status': 'ok', **result})

@app.route('/api/scan/discard_incomplete', methods=['POST'])
def discard_incomplete():
    # لایه ۲: فقط با توکن صفحهٔ برنامه
    if not _csrf_ok():
        return jsonify({'error': 'توکن امنیتی نامعتبر یا مفقود است'}), 403
    data = request.get_json(silent=True) or {}
    index = data.get('index')
    if index is not None:
        try:
            index = int(index)
        except (TypeError, ValueError):
            return jsonify({'error': 'index نامعتبر است'}), 400
    try:
        result = scan_engine.discard_pending_incomplete(index=index)
    except ValueError:
        return jsonify({'error': 'این گزارش ناقص دیگر در صف نیست'}), 400
    return jsonify({'status': 'ok', **result})

@app.route('/api/open_file', methods=['POST'])
def open_file_on_host():
    try:
        data = request.json
        filepath = data.get('filepath')
        if filepath and os.path.exists(filepath):
            abs_path = os.path.abspath(filepath)
            # A8: فقط فایل‌های داخل پوشه‌های ردیابی‌شده قابل باز کردن‌اند
            if not is_tracked_file(abs_path):
                return jsonify({'error': 'فقط فایل‌های داخل پوشه انتخاب‌شده قابل باز کردن‌اند'}), 403
            if os.name == 'nt': os.startfile(abs_path)
            elif os.name == 'posix': subprocess.call(('open', abs_path))
            return jsonify({'status': 'opened'})
        return jsonify({'error': 'File not found'}), 404
    except Exception:
        logger.exception("open_file failed")
        return jsonify({'error': 'خطای غیرمنتظره هنگام باز کردن فایل'}), 500

@app.route('/api/delete_db', methods=['POST'])
def delete_database():
    # لایه ۲: حتی درخواست محلی هم باید توکن صفحه را همراه داشته باشد
    token = request.headers.get('X-CSRF-Token') or ''
    if not token or not hmac.compare_digest(token, CSRF_TOKEN):
        return jsonify({'error': 'توکن امنیتی نامعتبر یا مفقود است'}), 403
    try:
        with db_lock: db.clear_all()
        return jsonify({'status': 'cleared'})
    except Exception:
        logger.exception("delete_db failed")
        return jsonify({'error': 'خطای غیرمنتظره هنگام پاک‌سازی دیتابیس'}), 500

@app.route('/api/choose_folder_dialog', methods=['GET'])
def choose_folder_dialog():
    try:
        import tkinter as tk          # A16: فقط همین‌جا لازم است — در شروع برنامه بار نمی‌شود
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        path = filedialog.askdirectory()
        root.destroy()
        if path:
            norm_path = os.path.normpath(path)
            TRACKED_FOLDERS.clear()
            TRACKED_FOLDERS.append(norm_path)
            db.set_config('last_path', norm_path)
            return jsonify({'path': norm_path, 'folders': TRACKED_FOLDERS})
        return jsonify({'path': None})
    except Exception:
        logger.exception("choose_folder_dialog failed")
        return jsonify({'error': 'Dialog failed'}), 500

@app.route('/api/get_active_path', methods=['GET'])
def get_active_path():
    path = TRACKED_FOLDERS[0] if TRACKED_FOLDERS else db.get_config('last_path')
    if path and not TRACKED_FOLDERS: TRACKED_FOLDERS.append(path)
    return jsonify({'path': path})

if __name__ == '__main__':
    multiprocessing.freeze_support()
    threading.Thread(target=monitor_shutdown, daemon=True).start()
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=False, use_reloader=False)