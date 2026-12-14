# -------------------------------------------------------------------
# Project: ICT Analyzer Pro (Web Edition)
# Version: 27.24
# Description: Text File Parser (Full Column Extraction: Board, LC)
# -------------------------------------------------------------------

import os
import re
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

RE_REMOVE_UNITS = re.compile(r'[fvω\s]|ohm', re.IGNORECASE)
RE_NUM_UNIT = re.compile(r"([0-9\.-]+)([a-z]*)", re.IGNORECASE)
RE_NUMERIC_DATE = re.compile(r"^(\d{1,2})([/.\-])(\d{1,2})\2(\d{2}|\d{4})$")
RE_YEAR_FIRST_DATE = re.compile(r"^(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})$")

# فرمت‌های تاریخ بدون ابهام: سال اول + نام ماه
DATE_FORMATS_ISO = (
    "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d",
)
DATE_FORMATS_MONTH_NAME = (
    "%d %B %Y", "%d %b %Y",
    "%B %d, %Y", "%b %d, %Y",
    "%d-%b-%Y",
)

def parse_ict_date(date_str):
    """
    تاریخ خط Date: را با فرمت‌های استاندارد پارس می‌کند و isoformat برمی‌گرداند.
    - فرمت‌های سال-اول و نام‌ماه: بدون ابهام
    - فرمت‌های عددی مثل 01/02/2025: اگر یک طرف > 12 باشد همان سرِ قضیه تعیین می‌شود
      (روز-اول یا ماه-اول)، وگرنه پیش‌فرض ماه-اول (سبک آمریکایی) اعمال می‌شود.
    - اگر هیچ فرمتی نخورد، None برمی‌گردد (و کد قدیمی متن خام را ذخیره می‌کند).
    """
    date_str = (date_str or "").strip()
    if not date_str:
        return None

    for fmt in DATE_FORMATS_ISO + DATE_FORMATS_MONTH_NAME:
        try:
            return datetime.strptime(date_str, fmt).date().isoformat()
        except ValueError:
            pass

    match = RE_YEAR_FIRST_DATE.match(date_str)
    if match:
        year, month, day = (int(g) for g in match.groups())
        try:
            return datetime(year, month, day).date().isoformat()
        except ValueError:
            return None

    match = RE_NUMERIC_DATE.match(date_str)
    if match:
        first, sep, second, year = match.groups()
        a, b = int(first), int(second)
        year = int(year)
        if year < 100:
            year += 2000 if year <= 68 else 1900
        # رفع ابهام بر اساس دامنهٔ عدد
        if a > 12 and b <= 12:
            day, month = a, b          # روز-اول (مثلاً 25/12/2025)
        elif b > 12 and a <= 12:
            day, month = b, a          # ماه-اول (مثلاً 01/25/2025)
        else:
            month, day = a, b          # پیش‌فرض: ماه-اول (US) — هر دو ≤ 12
        try:
            return datetime(year, month, day).date().isoformat()
        except ValueError:
            return None

    return None

MULTIPLIERS = {
    'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'm': 1e-3, 
    'k': 1e3, 'meg': 1e6, 'g': 1e9,
    '%': 0.01 
}

def convert_to_numeric(val_str):
    if not val_str: return 0.0
    s = str(val_str).strip().lower()
    if not s: return 0.0
    s = RE_REMOVE_UNITS.sub('', s)
    match = RE_NUM_UNIT.match(s)
    if match:
        num_part, unit_part = match.groups()
        try:
            val = float(num_part)
            if unit_part in MULTIPLIERS: 
                val *= MULTIPLIERS[unit_part]
            return val
        except ValueError: 
            return 0.0
    return 0.0

def parse_ict_file(file_path):
    data = {
        "filename": os.path.basename(file_path),
        "filepath": file_path, 
        "date": None, "time": "", "status": "UNKNOWN", "rows": []
    }
    encodings = ['utf-8', 'latin-1', 'cp1252']
    lines = []
    for enc in encodings:
        try:
            with open(file_path, 'r', encoding=enc) as f:
                lines = f.readlines()
            break
        except UnicodeDecodeError: continue
    if not lines: return None

    try:
        header_found = False
        for line in lines:
            ls = line.strip()
            if not ls: continue
            
            if not header_found:
                if ls.startswith("Date:"):
                    date_str = ls[5:].strip()
                    parsed_date = parse_ict_date(date_str)
                    data["date"] = parsed_date if parsed_date else date_str
                    continue
                if ls.startswith("Time:"):
                    data["time"] = ls[5:].strip()
                    continue
                if ls.startswith("Status:"):
                    data["status"] = ls[7:].strip().upper()
                    continue
            
            if "Step" in ls and "Device" in ls:
                header_found = True
                continue
            
            if header_found:
                parts = ls.split()
                if len(parts) >= 14:
                    try:
                        # Map indices based on user file:
                        # 0:Step, 1:Board, 2:Type, 3:Device, 
                        # 4:Ideal, 5:CH+, 6:CH-, 7:LC, 
                        # 8:STD, 9:T+, 10:T-, 
                        # 11:Meas, 12:Error%, 13:Result
                        
                        row = {
                            "Step": parts[0], 
                            "Board": parts[1], # Captured
                            "Type": parts[2], 
                            "Device": parts[3],
                            
                            "Ideal": parts[4], 
                            "Ideal_Val": convert_to_numeric(parts[4]),
                            
                            "CH_Plus": parts[5],
                            "CH_Minus": parts[6],
                            "LC": parts[7],    # Captured
                            
                            "STD": parts[8],
                            "STD_Val": convert_to_numeric(parts[8]),

                            "T_Plus": parts[9],
                            "T_Plus_Val": convert_to_numeric(parts[9]),

                            "T_Minus": parts[10],
                            "T_Minus_Val": convert_to_numeric(parts[10]),
                            
                            "Meas": parts[11],
                            "Meas_Val": convert_to_numeric(parts[11]),
                            
                            "Error": parts[12].replace("%", ""), 
                            "Result": parts[13]
                        }
                        data["rows"].append(row)
                    except Exception:
                        logger.debug("parse_ict_file: row conversion failed", exc_info=True)
        return data
    except Exception:
        logger.warning("parse_ict_file failed: %s", file_path, exc_info=True)
        return None
