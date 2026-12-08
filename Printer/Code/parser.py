# -------------------------------------------------------------------
# Project: ICT Printer
# Module: خواندن و پارس گزارش تست ICT (.txt)
# Version: 1.22.1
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
              "serial": "", "date": "", "time": "", "status": ""}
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
        key = key.strip().lower().replace("  ", " ")
        value = value.strip()
        if key in ("serial number", "serial number "):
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

    result["ok"] = True
    return result


def build_unique_id(parsed, filename=""):
    """شناسهٔ یکتای گزارش برای جلوگیری از چاپ تکراری.

    اولویت: Serial Number پرشده → تاریخ+ساعت (که با نام فایل هم‌راستاست) → نام فایل.
    """
    serial = (parsed.get("serial") or "").strip()
    if serial:
        return serial
    date = (parsed.get("date") or "").strip()
    time_ = (parsed.get("time") or "").strip()
    if date and time_:
        return f"{date} {time_}"
    return (filename or "").strip() or None


def parse_report_file(path):
    """خواندن و پارس یک فایل گزارش از مسیر. BOM حذف می‌شود."""
    import os
    name = os.path.basename(path)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        return {"ok": False, "error": f"خواندن فایل ممکن نشد: {exc}",
                "serial": "", "date": "", "time": "", "status": "",
                "unique_id": None, "filename": name}

    text = raw.decode("utf-8-sig", errors="replace")
    parsed = parse_ict_text(text)
    parsed["filename"] = name
    parsed["unique_id"] = build_unique_id(parsed, name)
    return parsed
