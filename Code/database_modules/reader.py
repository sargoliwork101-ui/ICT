# -------------------------------------------------------------------
# Module: Database Reader
# Description: Report fetching and SQL generation logic
# -------------------------------------------------------------------

import sqlite3
import re

class DatabaseReader:
    def _build_filter_sql(self, filters):
        where_clauses = ["1=1"]
        params = []
        
        if filters.get('date_from'):
            d_from = (filters.get('date_from') or '').strip()
            t_from = (filters.get('time_from') or '').strip() or "00:00:00"
            where_clauses.append("(r.report_date || ' ' || r.report_time) >= ?")
            params.append(f"{d_from} {t_from}")
        elif filters.get('time_from'):
            where_clauses.append("r.report_time >= ?")
            params.append((filters.get('time_from') or '').strip())

        if filters.get('date_to'):
            d_to = (filters.get('date_to') or '').strip()
            t_to = (filters.get('time_to') or '').strip() or "23:59:59"
            where_clauses.append("(r.report_date || ' ' || r.report_time) <= ?")
            params.append(f"{d_to} {t_to}")
        elif filters.get('time_to'):
            where_clauses.append("r.report_time <= ?")
            params.append((filters.get('time_to') or '').strip())

        if filters.get('status'):
            sql_s, p_s = self._generate_smart_condition(filters['status'], 'r.status', None)
            if sql_s:
                where_clauses.append(sql_s)
                params.extend(p_s)

        if filters.get('count'):
            sql_cnt, p_cnt = self._generate_smart_condition(filters['count'], 'CAST(r.count AS TEXT)', 'r.count')
            if sql_cnt:
                where_clauses.append(sql_cnt)
                params.extend(p_cnt)

        if filters.get('filename'):
            sql_f, p_f = self._generate_smart_condition(filters['filename'], 'r.filename', None)
            if sql_f:
                where_clauses.append(sql_f)
                params.extend(p_f)

        fields_map = {
            'device': ('t.device', None), 'type': ('t.type', None), 'step': ('t.step', None),
            'ideal': ('t.ideal', 't.ideal_val'), 'meas': ('t.meas', 't.meas_val'),
            'error': ('CAST(t.error_pct AS TEXT)', 't.error_pct'), 'result': ('t.result', None),
            'ch_plus': ('t.ch_plus', None), 'ch_minus': ('t.ch_minus', None),
            't_plus': ('t.t_plus', None), 't_minus': ('t.t_minus', None)
        }
        
        sub_conds = []
        sub_params = []
        for key, (txt_col, num_col) in fields_map.items():
            if filters.get(key):
                sql_f, p_f = self._generate_smart_condition(filters[key], txt_col, num_col)
                if sql_f:
                    sub_conds.append(sql_f)
                    sub_params.extend(p_f)

        base_where = " AND ".join(where_clauses)
        if sub_conds:
            sub_where = " AND ".join(sub_conds)
            master_sql = f"{base_where} AND r.id IN (SELECT report_id FROM test_rows t WHERE {sub_where})"
            return master_sql, params + sub_params
        return base_where, params

    def _generate_smart_condition(self, user_input, db_col_text, db_col_num):
        if not user_input: return None, []
        
        or_parts = re.split(r'\s+OR\s+', user_input, flags=re.IGNORECASE)
        or_sqls, all_params = [], []

        for or_part in or_parts:
            if not or_part.strip(): continue
            
            and_parts = re.split(r'\s+AND\s+', or_part, flags=re.IGNORECASE)
            and_sqls = []
            
            for part in and_parts:
                part = part.strip()
                if not part: continue
                
                match = re.match(r'^\s*(>=|<=|>|<|=)\s*([-\d\.]+)\s*$', part)
                if match and db_col_num:
                    op, num_str = match.groups()
                    target_val = float(num_str)
                    if op == "=":
                        if target_val == 0:
                            and_sqls.append(f"{db_col_num} = 0")
                        else:
                            tolerance = abs(target_val) * 0.02
                            and_sqls.append(f"{db_col_num} BETWEEN ? AND ?")
                            all_params.extend([target_val - tolerance, target_val + tolerance])
                    else:
                        and_sqls.append(f"{db_col_num} {op} ?")
                        all_params.append(target_val)
                else:
                    if part.startswith('='):
                         clean_val = part[1:].strip()
                         and_sqls.append(f"UPPER({db_col_text}) = ?")
                         all_params.append(clean_val.upper())
                    else:
                         and_sqls.append(f"UPPER({db_col_text}) LIKE ?")
                         all_params.append(f"%{part.upper()}%")

            if and_sqls: or_sqls.append(f"({' AND '.join(and_sqls)})")
            
        if or_sqls: return f"({' OR '.join(or_sqls)})", all_params
    
    def get_reports_for_api(self, filters, limit=100, offset=0, sort_col=None, sort_order=None):
        with self.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            where, params = self._build_filter_sql(filters)
            
            order_clause = "report_date DESC, report_time DESC"
            
            if sort_col and sort_order:
                direction = "DESC" if sort_order == "desc" else "ASC"
                if sort_col == "date_time":
                    order_clause = f"report_date {direction}, report_time {direction}"
                elif sort_col == "filename":
                    order_clause = f"filename {direction}"
                elif sort_col == "status":
                    order_clause = f"status {direction}"
                elif sort_col == "count":
                    order_clause = f"count {direction}"

            sql = f"SELECT id, filename, filepath, report_date, report_time, status, count FROM reports r WHERE {where} ORDER BY {order_clause} LIMIT ? OFFSET ?"
            cursor.execute(sql, params + [limit, offset])
            return [dict(row) for row in cursor.fetchall()]

    def get_reports_count(self, filters):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            where, params = self._build_filter_sql(filters)
            cursor.execute(f"SELECT COUNT(*) FROM reports r WHERE {where}", params)
            return cursor.fetchone()[0]

    def get_reports_rows(self, filters):
        """ژنراتور ردیف‌های گزارش برای خروجی CSV — اتصال را خودش می‌بندد (A20).

        جایگزین `get_reports_cursor` شد تا کانکشن SQLite تا پایان خروجی باز نماند.
        """
        where, params = self._build_filter_sql(filters)
        with self.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(f"SELECT id, filename, report_date, report_time, status, count FROM reports r WHERE {where} ORDER BY report_date DESC", params)
            for row in cursor:
                yield row

    def get_tests_for_report(self, report_id):
        with self.get_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT step, type, device, ideal, ch_plus, ch_minus, t_plus, t_minus, meas, error_pct, result FROM test_rows WHERE report_id = ? ORDER BY id ASC", (report_id,))
            return [dict(row) for row in cursor.fetchall()]