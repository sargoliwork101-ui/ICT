# -------------------------------------------------------------------
# Module: API Compare Files (از app.py جدا شد)
# Description: ICT Analyzer Pro — api_routes package (ماژولارسازی ۲۰۲۶-۱۲-۱۳)
# -------------------------------------------------------------------

import logging

from flask import jsonify, request

import comparator_engine

from . import api_bp

logger = logging.getLogger(__name__)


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
        
        # خواندن محتوای فایل‌ها
        old_content = old_file.read().decode('utf-8', errors='ignore')
        new_content = new_file.read().decode('utf-8', errors='ignore')
        
        # ارسال به انجین مقایسه
        result = comparator_engine.compare_patterns(old_content, new_content, ignored_list)
        return jsonify(result)
        
    except Exception:
        logger.exception("compare_files failed")
        return jsonify({'error': 'خطای غیرمنتظره هنگام مقایسه فایل‌ها'}), 500
