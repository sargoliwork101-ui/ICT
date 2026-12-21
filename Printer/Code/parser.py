# -------------------------------------------------------------------
# Project: ICT Printer
# Module: خواندن و پارس گزارش تست ICT (.txt)
# Version: 1.48.0
# -------------------------------------------------------------------

def parse_ict_text(text):
    """پارس متن گزارش ICT.

    سربرگ‌های پشتیبانی‌شده (بدون توجه به بزرگی/کوچکی حروف و فاصله):
      Serial Number:   (می‌تواند خالی باشد)
      Date:            مثال 01/05/26  (MM/DD/YY)
      Time:            مثال 07:28:43
      Status:          PASS یا FAIL

    خروجی: dict با کلیدهای ok, error, serial, date, time, status
    """
    result = {"ok": False, "error": None,
              "serial": "", "date": "", "time": "", "status": "",
              "rows": []}
    if not text:
        result["error"] = "فایل خالی است"
        return result

    header = {}
    for raw in text.splitlines()[:15]:
        if ":" not in raw:
            if header:   # رد شدن از سربرگ وارد ردیف‌ها شدیم
                break
            continue
        key, _, value = raw.partition(":")
        key = " ".join(key.strip().lower().split())
        value = value.strip()
        if key in ("serial number", "serial"):
            header["serial"] = value
        elif key == "date":
            header["date"] = value
        elif key == "time":
            header["time"] = value
        elif key == "status":
            header["status"] = value.upper()

    result["serial"] = header.get("serial", "")
    result["date"] = header.get("date", "")
    result["time"] = header.get("time", "")
    result["status"] = header.get("status", "")

    if not result["date"] or not result["time"]:
        result["error"] = "تاریخ یا ساعت در سربرگ گزارش یافت نشد"
        return result
    status = result["status"]
    if status not in ("PASS", "FAIL"):
        result["error"] = f"وضعیت نامعتبر یا مفقود: «{status or '؟'}» (تعبیر می‌شود PASS/FAIL)"
        return result

    result["rows"] = _parse_fail_rows(text)
    result["ok"] = True
    return result


# ستون‌های جدول خرابی → کلیدهای داخل رکورد (۱.۶۶.۵۷)
_FAIL_COLUMNS = {
    "step": "step", "board": "board", "type": "type", "device": "device",
    "ideal": "ideal", "ch+": "ch_p", "ch-": "ch_n", "lc": "lc",
    "std": "std", "t+": "t_p", "t-": "t_n", "meas": "meas",
    "error%": "error_pct", "result": "result",
}


def _parse_fail_rows(text):
    """ردیف‌های جدولِ گزارش — «هر خطا یک ردیف جدا» (درخواست صاحب پروژه).

    جدول با خطِ تب‌شروع (Step\tBoard\t...) شناخته می‌شود؛ ردیف‌های بعدِ
    تب‌دار تا پایان جدول ادامه دارند. ستون‌ها با نامِ سربرگ نگاشت می‌شوند.
    """
    rows = []
    header = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if "\t" not in line:
            if header is not None and line.strip():
                break          # جدول تمام شد
            continue
        cells = [cell.strip() for cell in line.split("\t")]
        if header is None:
            mapped = [_FAIL_COLUMNS.get(cell.lower()) for cell in cells]
            if any(mapped):
                header = mapped
            continue
        record = {key: "" for key in header if key}
        for key, value in zip(header, cells):
            if key:
                record[key] = value
        # ستونِ غایب (مثلاً Result در فایل واقعی دستگاه) خالی می‌ماند
        for key in _FAIL_COLUMNS.values():
            record.setdefault(key, "")
        if any(record.values()):
            rows.append(record)
    return rows


def build_unique_id(parsed, filename="", parts=None):
    """شناسهٔ یکتای گزارش برای جلوگیری از چاپ تکراری.

    parts: زیرمجموعه‌ای از ("serial", "date", "time", "filename").
      - None (پیش‌فرض): سریال ← تاریخ+ساعت ← نام فایل (رفتار قدیمی)
      - []          : ضدتکرار خاموش است؛ شناسه فقط برای نمایش/تاریخچه محاسبه می‌شود
      - [..]        : ترکیبِ مقدارهای بخش‌های انتخاب‌شده (خالی‌ها نادیده گرفته می‌شوند)
    """
    serial = (parsed.get("serial") or "").strip()
    date = (parsed.get("date") or "").strip()
    time_ = (parsed.get("time") or "").strip()
    dt = f"{date} {time_}".strip()
    name = (filename or "").strip()

    def _auto():
        return serial or (dt or None) or (name or None)

    if parts is None:
        return _auto()
    values = {"serial": serial, "date": date, "time": time_, "filename": name}
    chosen = [values[part] for part in ("serial", "date", "time", "filename")
              if part in parts and values[part]]
    return " | ".join(chosen) if chosen else _auto()


def read_report_text(path):
    """متن خام گزارش (BOM حذف‌شده) → (text, filename, error).

    ۱.۴۴.۰: تطبیق «بارکد روی برد» با نمونه‌های شاهد به متنِ **کامل** فایل نیاز دارد
    (بارکد ممکن است در سربرگ یا داخل ردیف‌ها باشد). برای همین خواندن فایل از پارس
    جدا شد تا هر فایل یک‌بار خوانده شود و هم پارس و هم تطبیق از همان متن استفاده کنند.
    """
    import os
    name = os.path.basename(str(path))
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        return None, name, f"خواندن فایل ممکن نشد: {exc}"
    return raw.decode("utf-8-sig", errors="replace"), name, None


def parse_report_file(path, unique_parts=None, text=None):
    """خواندن و پارس یک فایل گزارش از مسیر. BOM حذف می‌شود.

    ``text``: متنی که قبلاً با `read_report_text` خوانده شده (اختیاری — فایل دوباره
    خوانده نمی‌شود).
    """
    import os
    if text is None:
        text, name, error = read_report_text(path)
        if text is None:
            return {"ok": False, "error": error,
                    "serial": "", "date": "", "time": "", "status": "",
                    "unique_id": None, "filename": name}
    else:
        name = os.path.basename(str(path))

    parsed = parse_ict_text(text)
    parsed["filename"] = name
    parsed["unique_id"] = build_unique_id(parsed, name, unique_parts)
    return parsed
