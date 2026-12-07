# -------------------------------------------------------------------
# Module: Database Writer
# Description: Handling Insertions (Updated with Board & LC)
# -------------------------------------------------------------------

class DatabaseWriter:
    def clear_all(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM test_rows")
            cursor.execute("DELETE FROM reports")
            conn.commit()
            cursor.execute("VACUUM")

    def insert_batch_transactions(self, batch_data):
        if not batch_data: return 0
        inserted_count = 0
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                for report_data, rows in batch_data:
                    try:
                        fail_count = sum(1 for r in rows if r.get('Result', '').upper() == 'FAIL')
                        cursor.execute('''
                            INSERT OR IGNORE INTO reports (filename, filepath, report_date, report_time, status, count)
                            VALUES (?, ?, ?, ?, ?, ?)
                        ''', (report_data['filename'], report_data['filepath'], 
                              report_data['date'], report_data['time'], 
                              report_data['status'], fail_count))
                        
                        if cursor.rowcount > 0:
                            inserted_count += 1
                            report_id = cursor.lastrowid
                            row_batch = [
                                (report_id, r['Step'], r.get('Board', ''), r['Type'], r['Device'], 
                                 r['Ideal'], r['Ideal_Val'], 
                                 r.get('STD', ''), r.get('STD_Val', 0),
                                 r.get('LC', ''),
                                 r.get('CH_Plus', ''), r.get('CH_Minus', ''),
                                 r.get('T_Plus', ''), r.get('T_Plus_Val', 0),
                                 r.get('T_Minus', ''), r.get('T_Minus_Val', 0),
                                 r['Meas'], r['Meas_Val'], float(r['Error']), r['Result']) 
                                for r in rows
                            ]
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
                    except Exception: continue
                conn.commit()
        except Exception as e: print(f"DB Error: {e}")
        return inserted_count