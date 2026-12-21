# -------------------------------------------------------------------
# Module: API Compare Files (از app.py جدا شد)
# Description: ICT Analyzer Pro — api_routes package (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# -------------------------------------------------------------------

import logging

from flask import jsonify, request

import comparator_engine

from . import api_bp

logger = logging.getLogger(__name__)


MAX_COMPARE_FILE_BYTES = 10 * 1024 * 1024  # 10 MB


@api_bp.route('/compare_files', methods=['POST'])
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
        
        # خواندن با سقف حجم برای جلوگیری از مصرف بیش از حد حافظه
        old_bytes = old_file.read(MAX_COMPARE_FILE_BYTES + 1)
        new_bytes = new_file.read(MAX_COMPARE_FILE_BYTES + 1)
        if len(old_bytes) > MAX_COMPARE_FILE_BYTES or len(new_bytes) > MAX_COMPARE_FILE_BYTES:
            return jsonify({'error': 'حجم هر فایل حداکثر ۱۰ مگابایت می‌تواند باشد'}), 413
        old_content = old_bytes.decode('utf-8', errors='replace')
        new_content = new_bytes.decode('utf-8', errors='replace')
        
        # ارسال به انجین مقایسه
        result = comparator_engine.compare_patterns(old_content, new_content, ignored_list)
        return jsonify(result)
        
    except Exception:
        logger.exception("compare_files failed")
        return jsonify({'error': 'خطای غیرمنتظره هنگام مقایسه فایل‌ها'}), 500
