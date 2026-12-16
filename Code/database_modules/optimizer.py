# -------------------------------------------------------------------
# Project: ICT Analyzer Pro
# Module: Database Optimizer (High Performance Edition)
# Version: 27.25
# Description: موتور تحلیل آماری پیشرفته برای بهینه‌سازی حدود تست
# Author: ICT Analyzer Team
# Last Updated: 2026-02-11
# -------------------------------------------------------------------

import re
import math
import sqlite3
import random
import statistics

class DatabaseOptimizer:
    """
    کلاس مسئول انجام محاسبات آماری و پیشنهادات بهینه‌سازی.
    ویژگی‌های کلیدی:
    1. نمونه‌برداری هوشمند (Random / Newest / Oldest).
    2. حذف هوشمند داده‌های پرت با فیلتر IQR قابل تنظیم.
    3. محاسبه حدود نامتقارن (Asymmetric Limits) برای T+ و T-.
    """

    # --- تنظیمات کلاس (Class Attributes) ---
    DEFAULT_MAX_SAMPLES = 100000 
    DEFAULT_IQR_MULT = 1.5

    def __init__(self, db_core):
        """
        مقداردهی اولیه کلاس.
        :param db_core: ارجاع به هسته اصلی دیتابیس برای مدیریت اتصالات.
        """
        self.db_core = db_core

    def get_connection(self):
        """دریافت یک کانکشن از استخر اتصالات هسته."""
        if hasattr(self, 'db_core') and self.db_core:
            return self.db_core.get_connection()
        elif hasattr(super(), 'get_connection'):
            return super().get_connection()
        else:
            return getattr(self, 'get_connection', lambda: None)()

    def _parse_ict_value(self, val_str):
        """
        تبدیل مقادیر رشته‌ای مهندسی (مثل 4.7u) به اعداد اعشاری (float).
        """
        if not val_str: return 0.0
        
        try:
            return float(val_str)
        except ValueError:
            pass

        s = str(val_str).strip()
        if not s: return 0.0
        
        multipliers = {
            'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'm': 1e-3,
            'k': 1e3, 'K': 1e3, 'M': 1e6, 'meg': 1e6, 'G': 1e9, '%': 0.01
        }
        
        match = re.search(r"([-+]?\d*\.?\d+)([a-zA-Z%]*)", s)
        if match:
            num = float(match.group(1))
            unit = match.group(2)
            if unit:
                unit_lower = unit.lower()
                for k, v in multipliers.items():
                    if k.lower() == unit_lower:
                        return num * v
            return num
        return 0.0

    def _calculate_tukey_biweight(self, data, c=6.0):
        """
        محاسبه میانگین مقاوم با روش Tukey's Biweight.
        """
        if not data: return 0.0
        
        median = statistics.median(data)
        deviations = [abs(x - median) for x in data]
        mad = statistics.median(deviations)
        
        if mad == 0:
            return median
            
        numerator = 0.0
        denominator = 0.0
        epsilon = 1e-5
        
        for x in data:
            u = (x - median) / (c * mad + epsilon)
            if abs(u) < 1:
                w = (1 - u**2) ** 2
                numerator += w * x
                denominator += w
                
        if denominator == 0:
            return median
            
        return numerator / denominator

    def _calculate_stats_optimized(self, data, sigma_target, nominal_val=None, iqr_low=1.5, iqr_high=1.5):
        """
        محاسبه آمارهای توصیفی و حدود نامتقارن (Asymmetric Limits).
        """
        n = len(data)
        if n < 2: return None

        # --- فاز 1: حذف داده‌های پرت با IQR ---
        data.sort()
        
        q1_idx = int(n * 0.25)
        q3_idx = int(n * 0.75)
        
        q1 = data[q1_idx]
        q3 = data[q3_idx]
        iqr = q3 - q1
        
        lower_bound = q1 - (iqr_low * iqr)
        upper_bound = q3 + (iqr_high * iqr)
        
        clean_data = [x for x in data if lower_bound <= x <= upper_bound]
        
        clean_count = len(clean_data)
        if clean_count < 2: return None

        # --- فاز 2: محاسبات آماری ---
        mean_val = sum(clean_data) / clean_count
        tukey_val = self._calculate_tukey_biweight(clean_data)
        
        var_sum = sum((x - mean_val) ** 2 for x in clean_data)
        stdev_total = math.sqrt(var_sum / (clean_count - 1))

        # --- فاز 3: محاسبه سیگمای نامتقارن (Semi-Deviation) ---
        # محاسبه پراکندگی برای سمت بالا و پایین میانگین به صورت جداگانه
        upper_diffs = [x - mean_val for x in clean_data if x >= mean_val]
        lower_diffs = [mean_val - x for x in clean_data if x < mean_val]

        # سیگمای سمت بالا
        if len(upper_diffs) > 1:
            stdev_upper = math.sqrt(sum(d**2 for d in upper_diffs) / len(upper_diffs))
        else:
            stdev_upper = stdev_total

        # سیگمای سمت پایین
        if len(lower_diffs) > 1:
            stdev_lower = math.sqrt(sum(d**2 for d in lower_diffs) / len(lower_diffs))
        else:
            stdev_lower = stdev_total
        
        # اگر اختلاف خیلی فاحش نبود، همان سیگمای کل را استفاده کن (برای پایداری)
        # اما چون کاربر خواسته جدا باشد، اولویت با محاسبه جداگانه است.

        # --- فاز 4: محاسبه خطاها ---
        calc_min_err = 0.0
        calc_max_err = 0.0
        if nominal_val and abs(nominal_val) > 1e-12:
            clean_errors = [((x - nominal_val) / nominal_val) * 100 for x in clean_data]
            if clean_errors:
                calc_min_err = min(clean_errors)
                calc_max_err = max(clean_errors)

        # --- فاز 5: تولید پیشنهادات ---
        proposed_center = mean_val
        
        if stdev_total > 0:
            # محاسبه حدود به صورت نامتقارن
            # حد بالا = مرکز + (هدف * سیگمای بالا)
            limit_high = proposed_center + (stdev_upper * sigma_target)
            
            # حد پایین = مرکز - (هدف * سیگمای پایین)
            limit_low = proposed_center - (stdev_lower * sigma_target)
            
            if abs(proposed_center) > 1e-12: 
                sugg_tol_plus = abs((limit_high - proposed_center) / proposed_center) * 100
                sugg_tol_minus = abs((proposed_center - limit_low) / proposed_center) * 100
            else:
                sugg_tol_plus = 0.0
                sugg_tol_minus = 0.0
        else:
            sugg_tol_plus = 0.1
            sugg_tol_minus = 0.1

        sugg_tol_plus = max(sugg_tol_plus, 0.5)
        sugg_tol_minus = max(sugg_tol_minus, 0.5)

        return {
            "avg": tukey_val,
            "std": stdev_total,
            "min": clean_data[0],
            "max": clean_data[-1],
            "calc_min_err": calc_min_err, 
            "calc_max_err": calc_max_err, 
            "cpk_std": proposed_center,
            "cpk_tp": sugg_tol_plus, 
            "cpk_tm": sugg_tol_minus,
            "clean_n": clean_count
        }

    def get_optimization_data(self, filters):
        """
        متد اصلی با پشتیبانی از حالت‌های مختلف نمونه‌گیری.
        """
        with self.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            sigma_mult = float(filters.get('sigma', 4.0))
            
            try:
                max_samples = int(filters.get('max_samples') or self.DEFAULT_MAX_SAMPLES)
            except ValueError:
                max_samples = self.DEFAULT_MAX_SAMPLES
                
            try:
                iqr_low_mult = float(filters.get('iqr_low') or self.DEFAULT_IQR_MULT)
                iqr_high_mult = float(filters.get('iqr_high') or self.DEFAULT_IQR_MULT)
            except ValueError:
                iqr_low_mult = self.DEFAULT_IQR_MULT
                iqr_high_mult = self.DEFAULT_IQR_MULT

            # دریافت متد نمونه‌گیری (A2: بدون sampling_mode مثل newest رفتار کند)
            sampling_mode = (filters.get('sampling_mode') or 'newest').lower()

            # --- ساخت کوئری ---
            where = ["1=1"]
            params = []
            
            where.append("r.status = 'PASS'")
            where.append("t.result = 'PASS'")

            if filters.get('date_from'):
                where.append("(r.report_date || ' ' || r.report_time) >= ?")
                params.append(f"{filters['date_from']} {filters.get('time_from', '00:00:00')}")
            if filters.get('date_to'):
                where.append("(r.report_date || ' ' || r.report_time) <= ?")
                params.append(f"{filters['date_to']} {filters.get('time_to', '23:59:59')}")

            for keys, col in [
                (('device', 'dev'), 't.device'),
                (('type', 'typ'), 't.type'),
                (('step', 'stp'), 't.step'),
                (('filename',), 'r.filename'),
            ]:
                val = next((filters.get(k) for k in keys if filters.get(k)), None)
                if val:
                    where.append(f"{col} LIKE ?")
                    params.append(f"%{val.strip()}%")

            # تنظیم ترتیب مرتب‌سازی بر اساس متد نمونه‌گیری
            # اگر 'newest' باشد، جدیدترین‌ها اول می‌آیند.
            # اگر 'oldest' باشد، قدیمی‌ترین‌ها اول می‌آیند.
            # اگر 'random' باشد، ترتیب دیتابیس (معمولاً درج) استفاده می‌شود تا در پایتون رندوم شود.
            
            order_clause = "t.device, t.step"
            if sampling_mode == 'newest':
                order_clause += ", r.report_date DESC, r.report_time DESC"
            elif sampling_mode == 'oldest':
                order_clause += ", r.report_date ASC, r.report_time ASC"
            
            query = f"""
                SELECT t.device, t.step, t.meas_val
                FROM test_rows t JOIN reports r ON t.report_id = r.id
                WHERE {' AND '.join(where)}
                ORDER BY {order_clause}
            """
            
            # --- رفرنس ---
            ref_cursor = conn.execute("""
                SELECT device, step, std, std_val, t_plus, t_minus 
                FROM test_rows WHERE result='PASS' GROUP BY device, step ORDER BY id DESC
            """)
            ref_map = {}
            for r in ref_cursor:
                nominal_val = r['std_val']
                if nominal_val is None or nominal_val == 0:
                    nominal_val = self._parse_ict_value(r['std'])

                ref_map[(r['device'], r['step'])] = {
                    'std': nominal_val,
                    'tp': float(r['t_plus']) if r['t_plus'] else 0.0,
                    'tm': float(r['t_minus']) if r['t_minus'] else 0.0
                }

            # --- پردازش ---
            cursor.execute(query, params)
            
            results = []
            curr_key = None
            meas_buf = []
            
            def process_group(key, m_buf, limit, mode):
                if not m_buf: return
                
                # اعمال محدودیت نمونه‌گیری
                if len(m_buf) > limit:
                    if mode == 'random':
                        m_buf = random.sample(m_buf, limit)
                    else:
                        # برای newest و oldest چون در SQL مرتب شده‌اند، فقط N تای اول را برمی‌داریم
                        m_buf = m_buf[:limit]

                ref = ref_map.get(key, {'std':0, 'tp':0, 'tm':0})
                nominal = ref['std']

                stats = self._calculate_stats_optimized(m_buf, sigma_mult, nominal, iqr_low_mult, iqr_high_mult)
                
                if stats:
                    status = "Stable"
                    if stats['clean_n'] < 5: status = "Low Data"
                    elif stats['std'] == 0: status = "Fixed"
                    elif stats['avg'] != 0 and (stats['std'] / abs(stats['avg'])) > 0.1: 
                        status = "High Var"

                    results.append({
                        "device": key[0], "step": key[1],
                        "total_samples": len(m_buf),
                        "clean_samples": stats['clean_n'],
                        "status": status,
                        "ref_std": nominal, "ref_tp": ref['tp'], "ref_tm": ref['tm'],
                        "avg": stats['avg'], "std": stats['std'],
                        "min": stats['min'], "max": stats['max'],
                        "min_err": stats['calc_min_err'], 
                        "max_err": stats['calc_max_err'],
                        "cpk_std": stats['cpk_std'],
                        "cpk_tp": stats['cpk_tp'], "cpk_tm": stats['cpk_tm']
                    })

            for row in cursor:
                key = (row['device'], row['step'])
                if key != curr_key:
                    if curr_key: process_group(curr_key, meas_buf, max_samples, sampling_mode)
                    curr_key = key
                    meas_buf = []
                
                if row['meas_val'] is not None: meas_buf.append(float(row['meas_val']))

            if curr_key: process_group(curr_key, meas_buf, max_samples, sampling_mode)
            
            return results