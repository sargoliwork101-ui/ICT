# -------------------------------------------------------------------
# Module: Scan Engine (Refactored)
# Description: Handles multiprocessing logic for file scanning
# -------------------------------------------------------------------

import os
import time
import threading
import multiprocessing
import queue
from queue import Empty
from database_manager import ICTDatabase
from file_parser import parse_ict_file
import logging

logger = logging.getLogger(__name__)

# متغیرهای وضعیت اسکن
SCAN_STATUS = {
    'is_scanning': False,
    'total_files': 0,
    'processed_files': 0,
    'new_files': 0,
    'message': 'آماده',
    'incomplete_reports': []
}

# لیست گزارش‌های ناقص در حافظه (تا کاربر در پایان اسکن تصمیم بگیرد)
PENDING_INCOMPLETE = []

def get_pending_incomplete():
    """خلاصهٔ گزارش‌های ناقص در انتظار تأیید کاربر"""
    summaries = []
    for p in PENDING_INCOMPLETE:
        rd = p.get("report_data", {})
        summaries.append({
            "filename": rd.get("filename"),
            "filepath": rd.get("filepath"),
            "date": rd.get("date"),
            "time": rd.get("time"),
            "status": rd.get("status"),
            "total_rows": p.get("total_rows", 0),
            "ok_rows": p.get("ok_rows", 0),
            "rejected_rows": p.get("total_rows", 0) - p.get("ok_rows", 0),
        })
    return summaries

def get_pending_incomplete_detail(index):
    """جزئیات یک گزارش ناقص (جدول ایرادها برای نمایش به کاربر)؛ None اگر بازه اشتباه باشد"""
    if index is None or index < 0 or index >= len(PENDING_INCOMPLETE):
        return None
    p = PENDING_INCOMPLETE[index]
    rd = p.get("report_data", {})
    return {
        "index": index,
        "filename": rd.get("filename"),
        "filepath": rd.get("filepath"),
        "date": rd.get("date"),
        "time": rd.get("time"),
        "status": rd.get("status"),
        "total_rows": p.get("total_rows", 0),
        "ok_rows": p.get("ok_rows", 0),
        "rejected_rows": p.get("total_rows", 0) - p.get("ok_rows", 0),
        "issues": p.get("issues", []),
    }

def _refresh_pending_status():
    SCAN_STATUS['incomplete_reports'] = get_pending_incomplete()

def confirm_pending_incomplete(index=None, db=None):
    """
    ثبت گزارش‌های ناقص بعد از تأیید کاربر.
    index: شماره یک گزارش برای تأیید تکی؛ None یعنی همه.
    خروجی: {inserted, skipped_empty, duplicates}
    """
    if index is not None and (index < 0 or index >= len(PENDING_INCOMPLETE)):
        raise ValueError("index out of range")
    if db is None:
        db = ICTDatabase()
    items = list(PENDING_INCOMPLETE) if index is None else [PENDING_INCOMPLETE[index]]
    inserted = skipped_empty = duplicates = 0
    for p in items:
        res = db.insert_ready_report(p.get("report_data", {}), p.get("rows", []))
        inserted += res.get("inserted", 0)
        skipped_empty += res.get("skipped_empty", 0)
        duplicates += res.get("duplicates", 0)
    if index is None:
        PENDING_INCOMPLETE.clear()
    else:
        PENDING_INCOMPLETE.pop(index)
    SCAN_STATUS['new_files'] = SCAN_STATUS.get('new_files', 0) + inserted
    _refresh_pending_status()
    return {"inserted": inserted, "skipped_empty": skipped_empty, "duplicates": duplicates}

def discard_pending_incomplete(index=None):
    """رد گزارش‌های ناقص (ثبت نمی‌شوند)."""
    if index is not None and (index < 0 or index >= len(PENDING_INCOMPLETE)):
        raise ValueError("index out of range")
    discarded = len(PENDING_INCOMPLETE) if index is None else 1
    if index is None:
        PENDING_INCOMPLETE.clear()
    else:
        PENDING_INCOMPLETE.pop(index)
    _refresh_pending_status()
    return {"discarded": discarded}


def get_scan_status():
    """بازگرداندن وضعیت فعلی اسکن به API"""
    return SCAN_STATUS

def write_buffer_to_db(buffer, local_db, incomplete_out=None):
    """نوشتن دسته‌ای داده‌ها در دیتابیس (گزارش‌های ناقص در incomplete_out نگه‌داشته می‌شوند)"""
    if not buffer: return 0
    try:
        count = local_db.insert_batch_transactions(buffer, incomplete_out=incomplete_out)
        return count
    except Exception:
        logger.exception("write_buffer_to_db failed")
        return 0

def dedicated_writer_worker(result_queue, counter_queue, pending_list=None):
    """کارگر مخصوص نوشتن در دیتابیس"""
    local_db = ICTDatabase()
    buffer = []
    BUFFER_SIZE = 50
    
    while True:
        try:
            item = result_queue.get(timeout=0.5)
            
            if item == "DONE":
                if buffer:
                    c = write_buffer_to_db(buffer, local_db, incomplete_out=pending_list)
                    counter_queue.put(c)
                break
            
            buffer.append(item)
            if len(buffer) >= BUFFER_SIZE:
                c = write_buffer_to_db(buffer, local_db, incomplete_out=pending_list)
                counter_queue.put(c)
                buffer = []
                
        except Empty:
            continue
        except Exception:
            logger.exception("dedicated_writer_worker iteration failed")
            continue

def dynamic_worker(file_queue, result_queue, counter_queue, can_shift, pending_list=None):
    """کارگر پویا (قابلیت تغییر نقش بین پارسر و رایتر)"""
    local_db = ICTDatabase() if can_shift else None
    buffer = []
    
    while True:
        # 1. استراتژی شیفت دادن به رایتر (اگر صف نتایج شلوغ باشد)
        if can_shift and result_queue.qsize() > 80:
            try:
                for _ in range(10):
                    try:
                        item = result_queue.get_nowait()
                        if item == "DONE":
                            result_queue.put("DONE")
                            break
                        buffer.append(item)
                    except Empty:
                        break
                
                if buffer:
                    c = write_buffer_to_db(buffer, local_db, incomplete_out=pending_list)
                    counter_queue.put(c)
                    buffer = []
                continue 
            except Exception:
                logger.exception("dynamic_worker shift-to-writer failed")

        # 2. استراتژی پارس کردن فایل
        try:
            file_path = file_queue.get(timeout=0.5)
            if file_path == "DONE":
                file_queue.put("DONE") 
                break 
            
            result = parse_ict_file(file_path)
            if result:
                result_queue.put((result, result['rows']))
                
        except Empty:
            if can_shift and not result_queue.empty():
                continue
            break 
        except Exception:
            logger.exception("dynamic_worker parse iteration failed")

def orchestrate_scan(tracked_folders):
    """مدیریت ارکستراسیون کارگرها و فرآیند اسکن"""
    global SCAN_STATUS
    
    PENDING_INCOMPLETE.clear()
    SCAN_STATUS['incomplete_reports'] = []

    files_to_parse = []
    for folder in tracked_folders:
        for r, _, fls in os.walk(folder):
            for f in fls:
                if f.lower().endswith('.txt'): files_to_parse.append(os.path.join(r, f))
    
    total = len(files_to_parse)
    SCAN_STATUS['total_files'] = total
    
    if total == 0:
        SCAN_STATUS['message'] = 'هیچ فایلی یافت نشد.'
        SCAN_STATUS['is_scanning'] = False
        return

    m = multiprocessing.Manager()
    pending_list = m.list()
    file_queue = m.Queue()
    for f in files_to_parse:
        file_queue.put(f)
    file_queue.put("DONE") 
    
    result_queue = m.Queue(maxsize=100)
    counter_queue = m.Queue()
    
    total_cores = os.cpu_count() or 1
    # تخصیص هوشمند منابع (پیش‌فرض 70/30)
    num_writers = max(1, int(total_cores * 0.30))
    num_parsers = max(1, int(total_cores * 0.70))
    num_shifters = max(1, num_parsers // 2)
    
    processes = []
    
    # شروع رایترها
    for _ in range(num_writers):
        p = multiprocessing.Process(target=dedicated_writer_worker, args=(result_queue, counter_queue, pending_list))
        p.start()
        processes.append(p)
        
    # شروع شیفترها (پویا)
    for _ in range(num_shifters):
        p = multiprocessing.Process(target=dynamic_worker, args=(file_queue, result_queue, counter_queue, True, pending_list))
        p.start()
        processes.append(p)
        
    # شروع پارسرهای خالص
    for _ in range(num_parsers - num_shifters):
        p = multiprocessing.Process(target=dynamic_worker, args=(file_queue, result_queue, counter_queue, False, pending_list))
        p.start()
        processes.append(p)

    # مانیتورینگ اصلی
    while any(p.is_alive() for p in processes):
        remaining = file_queue.qsize()
        if remaining > 0: remaining -= 1 
        current_processed = total - remaining
        
        while not counter_queue.empty():
            try:
                SCAN_STATUS['new_files'] += counter_queue.get_nowait()
            except Empty: break
            
        SCAN_STATUS['processed_files'] = current_processed
        SCAN_STATUS['message'] = f"در حال پردازش: {current_processed} از {total}"
        
        time.sleep(1) 
        
        # شرط پایان کار (جلوگیری از قفل شدن)
        if current_processed >= total:
            if not result_queue.empty():
                continue
            
            SCAN_STATUS['message'] = "ذخیره نهایی در دیتابیس..."
            for _ in range(num_writers):
                result_queue.put("DONE")
            break

    for p in processes:
        p.join()

    try:
        drained = list(pending_list)
    except Exception:
        drained = []
    PENDING_INCOMPLETE.clear()
    PENDING_INCOMPLETE.extend(drained)
    _refresh_pending_status()
    
    while not counter_queue.empty():
        try:
            SCAN_STATUS['new_files'] += counter_queue.get_nowait()
        except Empty:
            break

    if SCAN_STATUS['new_files'] == 0:
        SCAN_STATUS['message'] = 'هیچ فایل جدیدی اضافه نشد (همه تکراری بودند).'
    else:
        SCAN_STATUS['message'] = f'عملیات تمام شد. {SCAN_STATUS["new_files"]} فایل جدید اضافه شد.'
    if PENDING_INCOMPLETE:
        SCAN_STATUS['message'] += f' | {len(PENDING_INCOMPLETE)} گزارش ناقص منتظر تأیید شما است.'
    
    SCAN_STATUS['is_scanning'] = False

def start_scan_thread(tracked_folders):
    """شروع اسکن در یک ترد پس‌زمینه"""
    global SCAN_STATUS
    if SCAN_STATUS['is_scanning']: return False
    
    SCAN_STATUS.update({
        'is_scanning': True, 
        'message': 'در حال آماده‌سازی و تخصیص هوشمند منابع (70/30)...', 
        'processed_files': 0, 
        'total_files': 0,
        'new_files': 0,
        'incomplete_reports': []
    })
    
    threading.Thread(target=orchestrate_scan, args=(tracked_folders,), daemon=True).start()
    return True