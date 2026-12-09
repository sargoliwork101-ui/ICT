# -*- coding: utf-8 -*-
"""
ابزار مشترک تست‌ها — ICT Analyzer Pro
- ساخت دیتابیس موقت (بدون دست زدن به دیتابیس واقعی)
- ساخت گزارش ICT نمونه
"""
import os
import sys
import tempfile

# مسیر پوشه Code را به sys.path اضافه کن
CODE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Code")
CODE_DIR = os.path.abspath(CODE_DIR)
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

SAMPLE_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_data")


def make_temp_db():
    """
    دیتابیس موقت می‌سازد و نمونه ICTDatabase برمی‌گرداند.
    APPDATA به پوشه موقت هدایت می‌شود؛ بعد از ساخت، مقدار قبلی APPDATA برگردانده می‌شود
    تا تست‌های این ماژول روی مسیر دیتابیس همدیگر اثر نگذارند (مسیر در __init__ ذخیره می‌شود).
    """
    tmp = tempfile.mkdtemp(prefix="ict_test_")
    old = os.environ.get("APPDATA")
    os.environ["APPDATA"] = tmp
    try:
        from database_manager import ICTDatabase
        db = ICTDatabase()
    finally:
        if old is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = old
    return db


SAMPLE_REPORT_PASS = """Date: 2025-12-01
Time: 14:30:00
Status: PASS
Step Board Type Device Ideal CH+ CH- LC STD T+ T- Meas Error% Result
1 B1 R R1 10K 123 124 A1 20 20 20 10.02K 0.2 PASS
2 B1 R R2 4.7K 123 124 A1 20 20 20 4.68K 0.4 PASS
3 B1 C C1 100n 123 124 A1 20 20 20 99n 1.0 PASS
"""

SAMPLE_REPORT_FAIL = """Date: 2025-12-01
Time: 15:00:00
Status: FAIL
Step Board Type Device Ideal CH+ CH- LC STD T+ T- Meas Error% Result
1 B1 R R1 10K 123 124 A1 20 20 20 12K 20.0 FAIL
2 B1 R R2 4.7K 123 124 A1 20 20 20 4.68K 0.4 PASS
3 B1 C C1 100n 123 124 A1 20 20 20 50n 50.0 FAIL
"""

SAMPLE_PATTERN_OLD = """Device,Gon,LC,Ideal,CH+,CH-,Std.,T+,T-,Meas.
R1,N,A1,10K,123,124,10.01K,20,20,10.02K,
R2,N,A1,4.7K,123,124,4.71K,20,20,4.68K,
R3,N,A1,1K,123,124,1.01K,20,20,1.02K,
"""

SAMPLE_PATTERN_NEW = """Device,Gon,LC,Ideal,CH+,CH-,Std.,T+,T-,Meas.
R1,N,A1,10K,123,124,10.01K,20,20,10.05K,
R2,N,A1,4.7K,123,124,4.71K,20,20,4.68K,
R4,N,A1,2K,123,124,2.01K,20,20,2.02K,
"""


def write_sample_report(tmpdir, name="report.txt", content=SAMPLE_REPORT_PASS):
    path = os.path.join(tmpdir, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def make_row(step, device, result, err, meas="10K", rtype="R",
             ch_plus="123", ch_minus="124", ideal="10K", ideal_val=10000.0,
             meas_val=10000.0):
    return {
        "Step": step, "Board": "B1", "Type": rtype, "Device": device,
        "Ideal": ideal, "Ideal_Val": ideal_val,
        "CH_Plus": ch_plus, "CH_Minus": ch_minus, "LC": "A1",
        "STD": "20", "STD_Val": 20.0,
        "T_Plus": "20", "T_Plus_Val": 20.0,
        "T_Minus": "20", "T_Minus_Val": 20.0,
        "Meas": meas, "Meas_Val": meas_val,
        "Error": str(err), "Result": result,
    }


def make_report(filename, status, date, time, rows):
    return {
        "filename": filename, "filepath": f"/tmp/{filename}",
        "date": date, "time": time, "status": status, "rows": rows,
    }


def seed_analytics_db(db=None):
    """
    دیتاست مرجع برای تست‌های Analytics/Reader/Writer:
      A.txt  2025-12-01  FAIL → ردیف‌های R1(R, err=1.0, ch 123/124), C1(C, err=7.5, ch 125/126), R2(R, PASS)
      B.txt  2025-12-02  PASS → ردیف‌های R1(R, PASS), L1(L, err=30.0, ch 123/127)
    """
    if db is None:
        db = make_temp_db()
    rows_a = [
        make_row("1", "R1", "FAIL", 1.0, rtype="R", ch_plus="123", ch_minus="124"),
        make_row("2", "C1", "FAIL", 7.5, rtype="C", ch_plus="125", ch_minus="126",
                 ideal="100n", ideal_val=1e-7, meas="93n", meas_val=9.3e-8),
        make_row("3", "R2", "PASS", 0.5, rtype="R"),
    ]
    rows_b = [
        make_row("1", "R1", "PASS", 0.3, rtype="R", ch_plus="123", ch_minus="124"),
        make_row("2", "L1", "FAIL", 30.0, rtype="L", ch_plus="123", ch_minus="127",
                 ideal="1m", ideal_val=1e-3, meas="1.3m", meas_val=1.3e-3),
    ]
    batch = [
        (make_report("A.txt", "FAIL", "2025-12-01", "10:00:00", rows_a), rows_a),
        (make_report("B.txt", "PASS", "2025-12-02", "11:00:00", rows_b), rows_b),
    ]
    db.insert_batch_transactions(batch)
    return db
