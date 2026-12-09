# -------------------------------------------------------------------
# Project: ICT Printer
# Module: هستهٔ برنامه — جریان «فایل جدید ← پارس ← ضدتکرار ← چاپ ← ثبت»
# Version: 1.31.12
# -------------------------------------------------------------------

import templates_text
import parser as ict_parser
import printing

RESULT_PRINTED = "printed"
RESULT_DUPLICATE = "duplicate"
RESULT_FAILED = "failed"
RESULT_ERROR = "error"
RESULT_SKIPPED_EMPTY = "skipped_empty"   # متن چاپ خالی بود ← هیچی چاپ نشد


def build_context(parsed, user=None, username=None):
    """مقادیر متغیرهای متن چاپ.

    user     = کدِ کاربرِ نشست (چیزی که روی لیبل با {user} چاپ می‌شود)
    username = نام کاربریِ نشست
    """
    user_code = (user or "").strip()
    login_name = (username or "").strip()
    return {
        "serial": parsed.get("serial", ""),
        "date": parsed.get("date", ""),
        "time": parsed.get("time", ""),
        "status": parsed.get("status", ""),
        "filename": parsed.get("filename", ""),
        "id": parsed.get("unique_id", "") or "",
        # {user} = کد کاربر؛ اگر کد تعریف نشده باشد نام کاربری تا لیبل خالی نماند
        "user": user_code or login_name,
        "username": login_name,
        "user_code": user_code,
    }


def process_report(path, history, printer_name, pass_template, fail_template,
                   offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                   pass_font_px=None, fail_font_px=None,
                   printer_module=printing,
                   paper_width_mm=None, paper_height_mm=None,
                   pass_offset_x_mm=None, pass_offset_y_mm=None,
                   fail_offset_x_mm=None, fail_offset_y_mm=None,
                   user=None, dedup_parts=None, username=None):
    """پردازش یک فایل گزارش. خروجی: (result, parsed_or_None)

    result ∈ printed | duplicate | failed | error | skipped_empty

    قانون‌های چاپ (به خواست صاحب پروژه):
    - ضدچاپ تکراری فقط برای PASS اعمال می‌شود (یک شناسه = یک‌بار چاپ تا ابد).
    - FAIL هیچ‌وقت «تکراری» نیست — هر بار فایل پردازش شود چاپ می‌شود.
    - اگر متن چاپِ متناظر با وضعیت فایل خالی/سفید باشد، **هیچ‌چیز چاپ نمی‌شود**
      و شناسه «چاپ‌شده» ثبت نمی‌شود (تا پس از پر شدن متن، با پردازش دوباره چاپ شود).
    """
    parsed = ict_parser.parse_report_file(path, unique_parts=dedup_parts)
    if not parsed.get("ok"):
        history.record_event(parsed.get("unique_id") or "", parsed.get("filename", ""),
                             parsed.get("status") or "", RESULT_ERROR, printer_name,
                             parsed.get("error", "unknown"))
        return RESULT_ERROR, parsed

    uid = parsed["unique_id"]
    status = parsed["status"]
    is_pass = status == "PASS"

    # پروفایل جابجایی جدا برای PASS و FAIL (با fallback به آفست عمومی)
    if is_pass:
        ox = offset_x_mm if pass_offset_x_mm is None else pass_offset_x_mm
        oy = offset_y_mm if pass_offset_y_mm is None else pass_offset_y_mm
    else:
        ox = offset_x_mm if fail_offset_x_mm is None else fail_offset_x_mm
        oy = offset_y_mm if fail_offset_y_mm is None else fail_offset_y_mm

    # ضدچاپ تکراری — فقط PASS
    # ضدچاپ تکراری — فقط PASS؛ حالت خاموش: هیچ گزینه‌ای تیک نخورده است
    parts = ("serial", "date", "time") if dedup_parts is None else list(dedup_parts)
    if is_pass and parts and history.is_printed(uid):
        history.record_event(uid, parsed["filename"], status,
                             RESULT_DUPLICATE, printer_name, "این شناسهٔ PASS قبلاً چاپ شده است")
        return RESULT_DUPLICATE, parsed

    template = pass_template if is_pass else fail_template
    if not template or not str(template).strip():
        history.record_event(uid, parsed["filename"], status, RESULT_SKIPPED_EMPTY,
                             printer_name,
                             "متن چاپ این وضعیت خالی است — چیزی چاپ نشد")
        return RESULT_SKIPPED_EMPTY, parsed

    text = templates_text.render_template(
        template, build_context(parsed, user=user, username=username))
    effective_font = printing.resolve_font_px(pass_font_px if is_pass else fail_font_px,
                                              font_height_px)
    try:
        printer_module.print_label(printer_name, text, box=is_pass,
                                   offset_x_mm=ox, offset_y_mm=oy,
                                   font_height_px=effective_font,
                                   paper_width_mm=paper_width_mm,
                                   paper_height_mm=paper_height_mm)
    except Exception as exc:
        history.record_event(uid, parsed["filename"], status,
                             RESULT_FAILED, printer_name, exc)
        return RESULT_FAILED, parsed

    if is_pass:
        try:
            history.record_printed(uid, parsed["filename"], status, printer_name)
        except Exception:
            # اگر ثبت رکورد شکست بخورد، چاپ تکراریِ بعدی در query بعدی تشخیص داده می‌شود
            history.record_event(uid, parsed["filename"], status,
                                 RESULT_PRINTED, printer_name, "ثبت در جدول چاپ‌ها ناموفق بود")
    else:
        # FAIL چاپ شد ولی «چاپ‌شدهٔ یکتا» ثبت نمی‌شود — FAIL همیشه قابل چاپ دوباره است
        history.record_event(uid, parsed["filename"], status,
                             RESULT_PRINTED, printer_name, "FAIL — چاپ آزاد (بدون ضدتکرار)")
    return RESULT_PRINTED, parsed
