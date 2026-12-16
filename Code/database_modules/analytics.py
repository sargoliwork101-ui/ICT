# -------------------------------------------------------------------
# Module: Database Analytics
# Description: Charts, Dashboard Stats, and Maintenance Logic
# -------------------------------------------------------------------

from collections import defaultdict, Counter
import logging

logger = logging.getLogger(__name__)

class DatabaseAnalytics:
    def get_dashboard_stats(self, filters):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            where, params = self._build_filter_sql(filters)
            cursor.execute(f"SELECT COUNT(*), SUM(CASE WHEN status='PASS' THEN 1 ELSE 0 END) FROM reports r WHERE {where}", params)
            r = cursor.fetchone()
            total = r[0] or 0
            passed = r[1] or 0
            return {"total": total, "passed": passed, "failed": total - passed}

    def get_top_failures(self, filters):
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            cursor.execute(f"SELECT t.device, COUNT(*) as c FROM test_rows t JOIN reports r ON t.report_id=r.id WHERE {where} AND t.result='FAIL' GROUP BY t.device ORDER BY c DESC LIMIT 20", params)
            return [{"device": r[0], "count": r[1]} for r in cursor.fetchall()]

    def get_fail_by_type(self, filters):
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            cursor.execute(f"SELECT t.type, COUNT(*) as c FROM test_rows t JOIN reports r ON t.report_id=r.id WHERE {where} AND t.result='FAIL' GROUP BY t.type ORDER BY c DESC LIMIT 15", params)
            return [{"type": r[0], "count": r[1]} for r in cursor.fetchall()]

    def get_error_dist(self, filters):
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            cursor.execute(f"SELECT t.error_pct, t.type FROM test_rows t JOIN reports r ON t.report_id=r.id WHERE {where} AND t.result='FAIL' LIMIT 15000", params)
            rows = cursor.fetchall()
            
            # نمایش برعکس: شدیدترین بازه (بالای ۵۰٪) سمت چپ باشد
            bin_defs = [">50%", "20-50%", "10-20%", "5-10%", "2-5%", "0-2%"]
            data_map = {b: defaultdict(int) for b in bin_defs}

            for (val, t_type) in rows:
                try: 
                    v = abs(float(val))
                    t_clean = t_type.strip().upper() if t_type and t_type.strip() else "N/A"
                    found_bin = None
                    if v <= 2: found_bin = "0-2%"
                    elif v <= 5: found_bin = "2-5%"
                    elif v <= 10: found_bin = "5-10%"
                    elif v <= 20: found_bin = "10-20%"
                    elif v <= 50: found_bin = "20-50%"
                    else: found_bin = ">50%"
                    data_map[found_bin][t_clean] += 1
                except Exception:
                    logger.debug("get_error_dist: value conversion failed", exc_info=True)
            
            total_type_counts = defaultdict(int)
            for b in bin_defs:
                for t, c in data_map[b].items():
                    total_type_counts[t] += c
            
            top_types = [t for t, c in sorted(total_type_counts.items(), key=lambda item: item[1], reverse=True)[:6]]
            datasets = []
            
            def add_dataset(label, type_keys):
                data_points = []
                for b in bin_defs:
                    count = 0
                    for t in type_keys:
                        count += data_map[b].get(t, 0)
                    data_points.append(count)
                return {"label": label, "data": data_points}

            for t in top_types:
                datasets.append(add_dataset(t, [t]))
            
            other_types = [t for t in total_type_counts if t not in top_types]
            if other_types:
                datasets.append(add_dataset("OTHER", other_types))

            return {"labels": bin_defs, "datasets": datasets}
            
    def get_date_fail_counts(self, filters):
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            sql = f"SELECT report_date, COUNT(*) as fail_count FROM reports r WHERE {where} AND status='FAIL' GROUP BY report_date ORDER BY fail_count DESC LIMIT 10"
            cursor.execute(sql, params)
            return [{"date": r[0], "count": r[1]} for r in cursor.fetchall()]

    def get_daily_trend(self, filters):
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            sql = f"""
                SELECT 
                    report_date,
                    SUM(CASE WHEN status='PASS' THEN 1 ELSE 0 END) as pass_count,
                    SUM(CASE WHEN status='FAIL' THEN 1 ELSE 0 END) as fail_count
                FROM reports r 
                WHERE {where} 
                GROUP BY report_date 
                ORDER BY report_date ASC
            """
            cursor.execute(sql, params)
            return [{"date": r[0], "pass": r[1], "fail": r[2]} for r in cursor.fetchall()]

    def get_error_breakdown(self, filters, bin_label):
        min_v, max_v = 0, 999999
        if bin_label == "0-2%": min_v, max_v = 0, 2
        elif bin_label == "2-5%": min_v, max_v = 2, 5
        elif bin_label == "5-10%": min_v, max_v = 5, 10
        elif bin_label == "10-20%": min_v, max_v = 10, 20
        elif bin_label == "20-50%": min_v, max_v = 20, 50
        elif bin_label == ">50%": min_v, max_v = 50, 999999
        
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            lower_op = ">=" if bin_label == "0-2%" else ">"
            sql = f"""
                SELECT t.type, t.device
                FROM test_rows t 
                JOIN reports r ON t.report_id=r.id 
                WHERE {where} 
                AND t.result='FAIL' 
                AND ABS(t.error_pct) {lower_op} ? AND ABS(t.error_pct) <= ?
            """
            cursor.execute(sql, params + [min_v, max_v])
            rows = cursor.fetchall()
            grouped = defaultdict(Counter)
            for r_type, r_device in rows:
                if not r_type: r_type = "Unknown"
                grouped[r_type][r_device] += 1
            result = []
            for r_type, counts in grouped.items():
                top_devices = counts.most_common(10)
                total_for_type = sum(counts.values())
                result.append({
                    "type": r_type,
                    "count": total_for_type,
                    "top_devices": [{"device": d, "count": c} for d, c in top_devices]
                })
            result.sort(key=lambda x: x['count'], reverse=True)
            return result
        
    def get_pin_stats(self, filters):
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            sql = f"""
                SELECT pin, COUNT(DISTINCT report_id) as fail_count
                FROM (
                    SELECT t.report_id, t.ch_plus as pin FROM test_rows t WHERE t.result = 'FAIL' AND t.ch_plus != ''
                    UNION ALL
                    SELECT t.report_id, t.ch_minus as pin FROM test_rows t WHERE t.result = 'FAIL' AND t.ch_minus != ''
                ) temp
                JOIN reports r ON temp.report_id = r.id
                WHERE {where}
                GROUP BY pin
                ORDER BY fail_count DESC
                LIMIT 20
            """
            cursor.execute(sql, params)
            return [{"pin": r[0], "count": r[1]} for r in cursor.fetchall()]

    def get_pin_daily_trend(self, filters, pin):
        with self.get_connection() as conn:
            where, params = self._build_filter_sql(filters)
            cursor = conn.cursor()
            sql = f"""
                SELECT r.report_date, COUNT(DISTINCT r.id) as fail_count
                FROM test_rows t
                JOIN reports r ON t.report_id = r.id
                WHERE {where} 
                AND t.result = 'FAIL'
                AND (t.ch_plus = ? OR t.ch_minus = ?)
                GROUP BY r.report_date
                ORDER BY r.report_date ASC
            """
            cursor.execute(sql, params + [pin, pin])
            return [{"date": r[0], "count": r[1]} for r in cursor.fetchall()]