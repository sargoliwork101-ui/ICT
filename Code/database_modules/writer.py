# -------------------------------------------------------------------
# Module: Database Writer
# Description: Handling Insertions (Updated with Board & LC)
# -------------------------------------------------------------------

import logging

logger = logging.getLogger(__name__)


def _safe_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default

def _blank(v):
    return v is None or (isinstance(v, str) and not str(v).strip())

def _validate_row(r):
    """
    یک ردیف را بررسی می‌کند و فهرست ایرادهایش را برمی‌گرداند
    (خالی یعنی ردیف سالم است). هر ایراد: {step, device, field, value, reason}
    """
    issues = []
    step = str(r.get("Step", "?")) if not _blank(r.get("Step")) else "?"
    device = str(r.get("Device", "?")) if not _blank(r.get("Device")) else "?"
    label = {"step": step, "device": device}

    for f in ("Step", "Type", "Device", "Ideal", "Meas", "Result"):
        if _blank(r.get(f)):
            issues.append({**label, "field": f, "value": "", "reason": "مقدار گم شده"})

    for f in ("Ideal_Val", "Meas_Val", "Error"):
        v = r.get(f)
        if _blank(v):
            issues.append({**label, "field": f, "value": "", "reason": "مقدار گم شده"})
            continue
        try:
            float(v)
        except (TypeError, ValueError):
            issues.append({**label, "field": f, "value": str(v), "reason": "عدد نیست"})

    for f in ("STD_Val", "T_Plus_Val", "T_Minus_Val"):
        v = r.get(f)
        if _blank(v):
            continue
        try:
            float(v)
        except (TypeError, ValueError):
            issues.append({**label, "field": f, "value": str(v), "reason": "عدد نیست"})

    return issues


def _row_to_tuple(r, report_id):
    return (report_id, r['Step'], r.get('Board', ''), r['Type'], r['Device'],
            r['Ideal'], _safe_float(r.get('Ideal_Val')),
            r.get('STD', ''), _safe_float(r.get('STD_Val')),
            r.get('LC', ''),
            r.get('CH_Plus', ''), r.get('CH_Minus', ''),
            r.get('T_Plus', ''), _safe_float(r.get('T_Plus_Val')),
            r.get('T_Minus', ''), _safe_float(r.get('T_Minus_Val')),
            r['Meas'], _safe_float(r.get('Meas_Val')), _safe_float(r.get('Error')), r['Result'])


class DatabaseWriter:
    def clear_all(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM test_rows")
            cursor.execute("DELETE FROM reports")
            conn.commit()
            cursor.execute("VACUUM")

    def insert_batch_transactions(self, batch_data, incomplete_out=None):
        """
        درج دسته‌ای گزارش‌ها — یک گزارش فقط وقتی سالم "همه" ردیف‌هایش کامل باشد درج می‌شود.
        اگر incomplete_out (یک لیست) بدهید، گزارش‌های ناقص دور ریخته نمی‌شوند؛ به‌جای آن
        {report_data, rows (ردیف‌های سالم), ok_rows, total_rows, issues} داخل آن لیست گذاشته
        می‌شوند تا کاربر در پایان اسکن تصمیم بگیرد (ثبت / رد).
        سربرگ یتیم هیچ‌وقت باقی نمی‌ماند.
        """
        if not batch_data: return 0
        inserted_count = 0
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                for report_data, rows in batch_data:
                    try:
                        rows = rows or []
                        ok_rows = []
                        issues = []
                        for r in rows:
                            row_issues = _validate_row(r)
                            if row_issues:
                                issues.extend(row_issues)
                            else:
                                ok_rows.append(r)

                        if not ok_rows or issues:
                            if incomplete_out is not None:
                                incomplete_out.append({
                                    "report_data": report_data,
                                    "rows": ok_rows,
                                    "ok_rows": len(ok_rows),
                                    "total_rows": len(rows),
                                    "issues": issues,
                                })
                            continue

                        inserted = self._insert_one_report(cursor, report_data, ok_rows)
                        conn.commit()  # هر گزارش جدا: شکست یک گزارش بقیه را و خودش را نیمه‌کاره نمی‌گذارد
                        if inserted:
                            inserted_count += 1
                    except Exception:
                        conn.rollback()  # هدرِ نیمه‌کاره برمی‌گردد؛ سربرگ یتیم ممکن نیست
                        # یک گزارش مشکل‌دار نباید بقیهٔ دسته را خراب کند
                        continue
        except Exception:
            logger.exception("insert_batch_transactions failed")
        return inserted_count

    def _insert_one_report(self, cursor, report_data, ok_rows):
        """درج یک گزارش با ردیف‌های از قبل سالم؛ True اگر رد شده یا درج شد شمارش شود"""
        fail_count = sum(1 for r in ok_rows if str(r.get('Result', '')).upper() == 'FAIL')
        cursor.execute('''
            INSERT OR IGNORE INTO reports (filename, filepath, report_date, report_time, status, count)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (report_data['filename'], report_data['filepath'],
              report_data['date'], report_data['time'],
              report_data['status'], fail_count))

        if cursor.rowcount <= 0:
            return False
        report_id = cursor.lastrowid
        row_batch = [_row_to_tuple(r, report_id) for r in ok_rows]
        if row_batch:
            cursor.executemany('''
                INSERT INTO test_rows (
                    report_id, step, board, type, device,
                    ideal, ideal_val, std, std_val, lc,
                    ch_plus, ch_minus,
                    t_plus, t_plus_val, t_minus, t_minus_val,
                    meas, meas_val, error_pct, result
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', row_batch)
        return True

    def insert_ready_report(self, report_data, ok_rows):
        """
        درج یک گزارش با ردیف‌های سالم (مسیر «تأیید کاربر»).
        خروجی: {"inserted": 0|1, "skipped_empty": 0|1, "duplicates": 0|1}
        """
        if not ok_rows:
            return {"inserted": 0, "skipped_empty": 1, "duplicates": 0}
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                ok = self._insert_one_report(cursor, report_data, ok_rows)
                if ok:
                    conn.commit()
                    return {"inserted": 1, "skipped_empty": 0, "duplicates": 0}
                conn.commit()
                return {"inserted": 0, "skipped_empty": 0, "duplicates": 1}
        except Exception:
            logger.exception("insert_ready_report failed")
            return {"inserted": 0, "skipped_empty": 0, "duplicates": 0}