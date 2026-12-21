# -------------------------------------------------------------------
# Module: Pattern Comparator Engine
# Description: Logic for smart comparison with column selection
# -------------------------------------------------------------------

import io
import csv
import logging

logger = logging.getLogger(__name__)

def parse_pattern_content(file_content_str):
    """
    تبدیل محتوای متنی به دیکشنری با کلید Device
    خروجی: (patterns_dict, headers_list)
    """
    if not isinstance(file_content_str, str):
        return None, None
    patterns = {}
    headers = []
    header_indices = []
    try:
        f = io.StringIO(file_content_str)
        reader = csv.reader(f)
        
        for row in reader:
            if not row: continue
            # حذف فاصله‌های اضافی و کاراکترهای BOM (سلول‌های خالی برای هم‌ترازی ستون‌ها حفظ می‌شوند)
            clean_row = [c.strip().replace('\ufeff', '') for c in row]
            if not any(clean_row):
                continue
            
            # تشخیص هدر (اولین خط غیر خالی که Device داشته باشد)
            if not headers:
                if 'Device' in clean_row:
                    header_indices = [(i, h) for i, h in enumerate(clean_row) if h]
                    headers = [h for _, h in header_indices]
                continue
            
            # خواندن دیتا بر اساس اندیس واقعی هر ستون
            if len(clean_row) > max(i for i, _ in header_indices):
                item = {h: clean_row[i] for i, h in header_indices}
                
                dev_key = item.get('Device', '')
                if dev_key:
                    key = dev_key
                    suffix = 2
                    while key in patterns:
                        key = f"{dev_key}#{suffix}"
                        suffix += 1
                    patterns[key] = item
    except Exception:
        logger.exception("parse_pattern_content failed")
        return None, None
    return patterns, headers

def compare_patterns(old_content, new_content, ignored_columns=None):
    """
    مقایسه دو فایل پترن.
    ignored_columns: لیستی از نام ستون‌هایی که کاربر تیک آن‌ها را برداشته است.
    """
    if ignored_columns is None:
        ignored_columns = []

    old_data, old_headers = parse_pattern_content(old_content)
    new_data, new_headers = parse_pattern_content(new_content)
    
    if old_data is None or new_data is None:
        return {'error': 'فرمت فایل‌ها صحیح نیست یا قابل خواندن نمی‌باشند.'}

    # استفاده از هدرهای فایل جدید به عنوان مرجع ترتیب ستون‌ها
    # اگر فایل جدید خالی بود، از قدیمی استفاده کن
    final_headers = new_headers if new_headers else old_headers

    results = []
    
    # ستون‌هایی که هرگز نباید نادیده گرفته شوند (کلید اصلی)
    ALWAYS_KEEP = ['Device']

    # 1. موارد حذف شده
    for device, data in old_data.items():
        if device not in new_data:
            results.append({
                'status': 'REMOVED',
                'device': device,
                'details': data
            })

    # 2. موارد اضافه شده و تغییر یافته
    for device, new_row in new_data.items():
        if device not in old_data:
            results.append({
                'status': 'ADDED',
                'device': device,
                'details': new_row
            })
        else:
            old_row = old_data[device]
            diffs = {}
            is_modified = False
            
            all_keys = set(old_row.keys()) | set(new_row.keys())
            for key in all_keys:
                # اگر ستون در لیست نادیده گرفته شده‌ها باشد و جزو ستون‌های حیاتی نباشد
                if key in ignored_columns and key not in ALWAYS_KEEP: 
                    continue
                
                # همیشه Device را رد می‌کنیم چون کلید است و تغییر نمی‌کند
                if key == 'Device': continue

                val_old = old_row.get(key, "N/A")
                val_new = new_row.get(key, "N/A")
                
                if val_old != val_new:
                    is_modified = True
                    diffs[key] = f"{val_old} ➝ {val_new}"
            
            if is_modified:
                results.append({
                    'status': 'MODIFIED',
                    'device': device,
                    'changes': diffs,
                    'full_new': new_row
                })

    def sort_key(x):
        priority = {'MODIFIED': 1, 'ADDED': 2, 'REMOVED': 3}
        return (priority.get(x['status'], 4), x['device'])

    results.sort(key=sort_key)
    
    return {
        'success': True,
        'headers': final_headers, # ارسال لیست مرتب ستون‌ها به فرانت
        'summary': {
            'total_changes': len(results),
            'old_count': len(old_data),
            'new_count': len(new_data)
        },
        'diffs': results
    }