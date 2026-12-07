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
    APPDATA به پوشه موقت هدایت می‌شود تا دیتابیس واقعی تغییر نکند.
    """
    tmp = tempfile.mkdtemp(prefix="ict_test_")
    os.environ["APPDATA"] = tmp
    # اگر ماژول قبلاً ایمپورت شده، دوباره ایمپورت نکن؛ فقط نمونه جدید بساز
    from database_manager import ICTDatabase
    db = ICTDatabase()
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
