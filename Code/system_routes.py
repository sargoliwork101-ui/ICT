# -*- coding: utf-8 -*-
"""مسیرهای سیستمی اپ (اسکن، فایل، دیتابیس، heartbeat) — لایهٔ app (قانون ۴).
از `app.py` جدا شد (ماژولارسازی ۲۰۲۶-۱۲-۱۳)؛ رفتار بدون تغییر.
آدرس‌ها با `url_prefix='/api'` ثبت می‌شوند (همان نشانی‌های قبلی).
"""
import logging
import os
import subprocess
import threading
import time

from flask import Blueprint, jsonify, request

from database_manager import ICTDatabase
import scan_engine
from tracked_folders import TRACKED_FOLDERS, is_tracked_file, load_saved_path
from web_security import csrf_token_ok

system_bp = Blueprint('system', __name__)

# اتصال به دیتابیس
db = ICTDatabase()

db_lock = threading.Lock()
load_saved_path(db)

logger = logging.getLogger(__name__)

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

@system_bp.route('/heartbeat', methods=['POST'])
def heartbeat():
    global LAST_HEARTBEAT
    LAST_HEARTBEAT = time.time()
    return jsonify({'status': 'alive'})

# --- سایر مسیرهای سیستمی (اسکن، فایل، دیتابیس) ---

@system_bp.route('/scan/start', methods=['POST'])
def start_scan():
    if not TRACKED_FOLDERS: 
        return jsonify({'error': 'No folder'}), 400
    
    # فراخوانی موتور اسکن از ماژول جداگانه
    success = scan_engine.start_scan_thread(TRACKED_FOLDERS)
    
    if not success:
        return jsonify({'error': 'Busy'}), 400
    return jsonify({'status': 'started'})

@system_bp.route('/scan/status', methods=['GET'])
def get_scan_status():
    return jsonify(scan_engine.get_scan_status())

@system_bp.route('/scan/incomplete', methods=['GET'])
def scan_incomplete_list():
    """خلاصهٔ گزارش‌های ناقص در انتظار تأیید کاربر"""
    return jsonify({'reports': scan_engine.get_pending_incomplete()})

@system_bp.route('/scan/incomplete/<int:index>', methods=['GET'])
def scan_incomplete_detail(index):
    """جزئیات یک گزارش ناقص: کدام خط، کدام فیلد، چه مقداری و چرا ناقص است"""
    detail = scan_engine.get_pending_incomplete_detail(index)
    if detail is None:
        return jsonify({'error': 'این گزارش ناقص دیگر در صف نیست'}), 404
    return jsonify(detail)

@system_bp.route('/scan/confirm_incomplete', methods=['POST'])
def confirm_incomplete():
    # لایه ۲: فقط با توکن صفحهٔ برنامه
    if not csrf_token_ok():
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

@system_bp.route('/scan/discard_incomplete', methods=['POST'])
def discard_incomplete():
    # لایه ۲: فقط با توکن صفحهٔ برنامه
    if not csrf_token_ok():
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

@system_bp.route('/open_file', methods=['POST'])
def open_file_on_host():
    try:
        data = request.get_json(silent=True) or {}
        filepath = data.get('filepath')
        if not filepath:
            return jsonify({'error': 'File not found'}), 404
        real_path = os.path.realpath(filepath)
        # A8: قبل از بررسی وجود فایل، داخل بودن در پوشه ردیابی‌شده چک شود (جلوگیری از oracle)
        if not is_tracked_file(real_path):
            return jsonify({'error': 'فقط فایل‌های داخل پوشه انتخاب‌شده قابل باز کردن‌اند'}), 403
        if not os.path.exists(real_path):
            return jsonify({'error': 'File not found'}), 404
        if os.name == 'nt':
            os.startfile(real_path)
        elif os.name == 'posix':
            import sys
            opener = 'open' if sys.platform == 'darwin' else 'xdg-open'
            subprocess.call((opener, real_path))
        return jsonify({'status': 'opened'})
    except Exception:
        logger.exception("open_file failed")
        return jsonify({'error': 'خطای غیرمنتظره هنگام باز کردن فایل'}), 500

@system_bp.route('/delete_db', methods=['POST'])
def delete_database():
    # لایه ۲: حتی درخواست محلی هم باید توکن صفحه را همراه داشته باشد
    if not csrf_token_ok():
        return jsonify({'error': 'توکن امنیتی نامعتبر یا مفقود است'}), 403
    try:
        with db_lock: db.clear_all()
        return jsonify({'status': 'cleared'})
    except Exception:
        logger.exception("delete_db failed")
        return jsonify({'error': 'خطای غیرمنتظره هنگام پاک‌سازی دیتابیس'}), 500

@system_bp.route('/choose_folder_dialog', methods=['POST'])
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

@system_bp.route('/get_active_path', methods=['GET'])
def get_active_path():
    path = TRACKED_FOLDERS[0] if TRACKED_FOLDERS else db.get_config('last_path')
    if path and not TRACKED_FOLDERS: TRACKED_FOLDERS.append(path)
    return jsonify({'path': path})
