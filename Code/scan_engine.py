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

# متغیرهای وضعیت اسکن
SCAN_STATUS = {
    'is_scanning': False,
    'total_files': 0,
    'processed_files': 0,
    'new_files': 0,
    'message': 'آماده'
}

def get_scan_status():
    """بازگرداندن وضعیت فعلی اسکن به API"""
    return SCAN_STATUS

def write_buffer_to_db(buffer, local_db):
    """نوشتن دسته‌ای داده‌ها در دیتابیس"""
    if not buffer: return 0
    try:
        count = local_db.insert_batch_transactions(buffer)
        return count
    except Exception as e:
        print(f"Write DB Error: {e}")
        return 0

def dedicated_writer_worker(result_queue, counter_queue):
    """کارگر مخصوص نوشتن در دیتابیس"""
    local_db = ICTDatabase()
    buffer = []
    BUFFER_SIZE = 50
    
    while True:
        try:
            item = result_queue.get(timeout=0.5)
            
            if item == "DONE":
                if buffer:
                    c = write_buffer_to_db(buffer, local_db)
                    counter_queue.put(c)
                break
            
            buffer.append(item)
            if len(buffer) >= BUFFER_SIZE:
                c = write_buffer_to_db(buffer, local_db)
                counter_queue.put(c)
                buffer = []
                
        except Empty:
            continue
        except Exception:
            continue

def dynamic_worker(file_queue, result_queue, counter_queue, can_shift):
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
                    c = write_buffer_to_db(buffer, local_db)
                    counter_queue.put(c)
                    buffer = []
                    continue 
            except Exception:
                pass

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
            pass

def orchestrate_scan(tracked_folders):
    """مدیریت ارکستراسیون کارگرها و فرآیند اسکن"""
    global SCAN_STATUS
    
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
        p = multiprocessing.Process(target=dedicated_writer_worker, args=(result_queue, counter_queue))
        p.start()
        processes.append(p)
        
    # شروع شیفترها (پویا)
    for _ in range(num_shifters):
        p = multiprocessing.Process(target=dynamic_worker, args=(file_queue, result_queue, counter_queue, True))
        p.start()
        processes.append(p)
        
    # شروع پارسرهای خالص
    for _ in range(num_parsers - num_shifters):
        p = multiprocessing.Process(target=dynamic_worker, args=(file_queue, result_queue, counter_queue, False))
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
    
    while not counter_queue.empty():
        try:
            SCAN_STATUS['new_files'] += counter_queue.get_nowait()
        except: break

    if SCAN_STATUS['new_files'] == 0:
        SCAN_STATUS['message'] = 'هیچ فایل جدیدی اضافه نشد (همه تکراری بودند).'
    else:
        SCAN_STATUS['message'] = f'عملیات تمام شد. {SCAN_STATUS["new_files"]} فایل جدید اضافه شد.'
    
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
        'new_files': 0 
    })
    
    threading.Thread(target=orchestrate_scan, args=(tracked_folders,), daemon=True).start()
    return True