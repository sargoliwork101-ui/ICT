# -------------------------------------------------------------------
# Project: ICT Printer
# Module: هستهٔ برنامه — جریان «فایل جدید ← پارس ← ضدتکرار ← چاپ ← ثبت»
# Version: 1.48.0
# -------------------------------------------------------------------

import os

import templates_text
import datetime_text
import parser as ict_parser
import printing
import witness_bridge
import witness_match
import dedup as dedup_rules
import print_reasons
import report_integrity

RESULT_PRINTED = "printed"
RESULT_DUPLICATE = "duplicate"
RESULT_FAILED = "failed"
RESULT_ERROR = "error"
RESULT_SKIPPED_EMPTY = "skipped_empty"
RESULT_MISSING_FIELD = "missing_field"   # ۱.۶۶.۸۲: شرط تیک‌خورده در گزارش خالی است
RESULT_INCOMPLETE = "incomplete"         # ۱.۶۶.۸۳: گزارش هنوز کامل نوشته نشده است
RESULT_WITNESS = "witness"               # ۱.۴۴.۰: برگهٔ نمونهٔ شاهد چاپ شد


import logging

logger = logging.getLogger(__name__)

def build_context(parsed, user=None, username=None):
    """مقادیر متغیرهای متن چاپ.

    ۱.۴۹.۰:
      {USER} / {user}           = نام کاربری اپراتور (username؛ در نبودش user_code)
      {USER-CODE} / {user-code} = کد کاربر تعیین‌شده در صفحهٔ کاربران (user)
    """
    user_code = (user or "").strip()
    login_name = (username or "").strip()
    return {
        "serial": parsed.get("serial", ""),
        # ۱.۴۵.۰: «بارکد» روی لیبل = همان سریال گزارش (برای {barcode,2,10})
        "barcode": parsed.get("serial", ""),
        "date": parsed.get("date", ""),
        "time": parsed.get("time", ""),
        "status": parsed.get("status", ""),
        "filename": parsed.get("filename", ""),
        "id": parsed.get("unique_id", "") or "",
        "user": login_name or user_code,
        "user-code": user_code,
        "username": login_name,
        "user_code": user_code,
    }


def _paper_kwargs(paper_width_mm=None, paper_height_mm=None):
    paper = {}
    if paper_width_mm is not None:
        paper["paper_width_mm"] = paper_width_mm
    if paper_height_mm is not None:
        paper["paper_height_mm"] = paper_height_mm
    return paper


def _trace_fields(parsed, approval=None):
    approval = approval or {}
    return {"test_date": parsed.get("date", ""), "test_time": parsed.get("time", ""),
            "test_status": parsed.get("status", ""),
            "confirmer": approval.get("confirmer", ""),
            "approval_reason": approval.get("reason", "")}


def print_witness_report(hit, history, printer_name, filename="", user=None, username=None,
                         printer_module=printing, default_font_px=None,
                         paper_width_mm=None, paper_height_mm=None, datetime_mode=None, serial="", trace=None):
    """۱.۴۴.۰: برگهٔ کد شاهدِ منطبق با بارکد را چاپ و در تاریخچه ثبت می‌کند.

    ضدتکرار اعمال **نمی‌شود**: هر بار برد با همین بارکد بیاید، متن خودش چاپ می‌شود.
    خروجی: (result, detail)
    """
    sample = dict(hit.get("sample") or {})
    code = str(sample.get("code") or "")
    try:
        data = witness_bridge.print_sheet(
            printer_name, sample,
            witness_bridge.sheet_context(code, sample.get("title", ""),
                                         user_code=user, username=username,
                                         barcode=sample.get("part_barcode", ""),
                                         datetime_mode=datetime_mode),
            paper=_paper_kwargs(paper_width_mm, paper_height_mm),
            default_font_px=default_font_px, printer_module=printer_module,
            shift_mm=printing.print_shift(history.get_kv))
    except Exception as exc:
        try:
            history.record_event(code, filename, witness_bridge.STATUS,
                                 RESULT_FAILED, printer_name, exc, user=username, serial=serial,
                                 print_error=print_reasons.explain(exc), **(trace or {}))
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        return RESULT_FAILED, f"چاپ برگهٔ شاهد «{code}» ناموفق بود: {exc}"

    barcode = str(sample.get("part_barcode") or "").strip()
    how = witness_match.HOW_LABELS.get(hit.get("how", ""), "")
    detail = f"بارکد قطعه «{barcode}»{(' (' + how + ')') if how else ''} ← برگهٔ شاهد «{code}»"
    if sample.get("title"):
        detail += f" — {sample['title']}"
    if filename:
        detail += f" · فایل {filename}"
    detail += f" · تعداد {data.get('copies', 1)} · فونت {data.get('font_px')}px"
    try:
        history.record_event(unique_id=code, filename=filename,
                             status=witness_bridge.STATUS, result=witness_bridge.RESULT,
                             printer=printer_name, detail=detail, user=username, serial=serial,
                             printed=True, **(trace or {}))
    except Exception:      # ثبت تاریخچه نباید چاپ موفق را «ناموفق» نشان دهد
        logger.debug("exception swallowed (A14)", exc_info=True)
        pass
    sample["font_px_used"] = data.get("font_px")
    return RESULT_WITNESS, detail


def process_report(path, history, printer_name, pass_template, fail_template,
                   offset_x_mm=0.0, offset_y_mm=0.0, font_height_px=None,
                   pass_font_px=None, fail_font_px=None,
                   pass_style=None, fail_style=None,
                   pass_render_mode="text", fail_render_mode="text",
                   pass_elements=None, fail_elements=None,
                   printer_module=printing,
                   paper_width_mm=None, paper_height_mm=None,
                   pass_offset_x_mm=None, pass_offset_y_mm=None,
                   fail_offset_x_mm=None, fail_offset_y_mm=None,
                   user=None, dedup_parts=None, username=None,
                   witness_store=None, witness_default_font_px=None,
                   datetime_mode=None, dup_auth=None, allow_incomplete=False):
    """پردازش یک فایل گزارش. خروجی: (result, parsed_or_None)

    result ∈ printed | duplicate | failed | error | skipped_empty | witness |
             missing_field | incomplete

    قانون‌های چاپ (به خواست صاحب پروژه):
    - **خروجی چاپ فقط با رسیدن فایل**؛ هیچ چاپ دستی‌ای در این لایه نیست.
    - ضدتکرار **فقط برای PASS** و **فقط وقتی برای آن حساب تیک‌ها خورده باشد**:
      شرط‌های تیک‌خوردهٔ هر کاربر مثل قبل، به‌علاوهٔ شرط «یک‌بار چاپ برچسب» — با
      چاپ موفق، «کد» برگه ثبت می‌شود و دیگر برای همان کد برچسبی چاپ نمی‌شود.
      بدون هیچ تیک، لیبل هر بار چاپ می‌شود. چاپ تکراری فقط با تأیید سرپرستِ
      سهمیه‌دار انجام می‌شود.
    - **FAIL** تکرار برایش مهم نیست (خواستهٔ صاحب پروژه): هر بار گزارشش برسد چاپ
      می‌شود. خطای چاپ هم هیچ قفلی نمی‌سازد.
    - اگر متن چاپِ متناظر با وضعیت فایل خالی/سفید باشد، **هیچ‌چیز چاپ نمی‌شود**
      و شناسه «چاپ‌شده» ثبت نمی‌شود (تا پس از پر شدن متن، با پردازش دوباره چاپ شود).
    - ۱.۴۴.۰: اگر «بارکد روی برد» در گزارش با «بارکد قطعهٔ» یک نمونهٔ شاهد بخواند،
      برگهٔ همان کد شاهد چاپ می‌شود — پیش از هر ضدتکرار و بدون توجه به PASS/FAIL.
    - ۱.۴۸.۰: ``datetime_mode`` حالت تاریخ/ساعت روی لیبل است («مثل حالا» یا
      «شمسی و فارسی»). فقط متن نمایشی عوض می‌شود؛ شناسهٔ ضدتکرار و ثبت تاریخچه
      با مقدار اصلیِ گزارش کار می‌کنند.
    """
    text, filename, read_error = ict_parser.read_report_text(path)
    # ۱.۶۶.۸۳ (خواستهٔ صاحب پروژه): گزارشِ نیمه‌نوشته هیچ لیبلی چاپ نکند.
    # نشانه‌ها: آخرین خطِ ناتمام یا فایلِ هنوز‌باز. هیچ مکثی اضافه نمی‌شود؛ فایل
    # کامل بی‌درنگ چاپ می‌شود. ``allow_incomplete`` فقط برای تلاشِ دوبارهٔ مسیر
    # پایش است تا فایلی که دیگر تغییر نمی‌کند هیچ‌وقت بی‌چاپ نماند.
    if text is not None and not allow_incomplete:
        problem = report_integrity.incomplete_reason(text, path)
        if problem:
            parsed = {"ok": False, "error": problem, "serial": "", "date": "",
                      "time": "", "status": "", "unique_id": None,
                      "filename": filename, "print_reason": problem}
            history.record_event("", filename, "", RESULT_INCOMPLETE, printer_name,
                                 problem, user=username, print_error=problem)
            return RESULT_INCOMPLETE, parsed
    if text is None:
        parsed = {"ok": False, "error": read_error, "serial": "", "date": "", "time": "",
                  "status": "", "unique_id": None, "filename": filename}
        history.record_event("", filename, "", RESULT_ERROR, printer_name, read_error,
                             user=username, print_error=print_reasons.explain(read_error))
        return RESULT_ERROR, parsed

    # ۱.۴۴.۰: «این برد نمونهٔ شاهد است؟» — از بارکد روی برد
    if witness_store is not None:
        probe = ict_parser.parse_ict_text(text)
        probe["filename"] = filename
        # وضعیت در دسترس پیش از تطبیق شاهد است تا انتخاب نمونه با PASS/FAIL سازگار باشد.
        hit = witness_match.match_text(text, probe, witness_store, status=probe.get("status"))
        if hit is not None:
            result, detail = print_witness_report(
                hit, history, printer_name, filename=filename, user=user, username=username,
                printer_module=printer_module, default_font_px=witness_default_font_px,
                paper_width_mm=paper_width_mm, paper_height_mm=paper_height_mm,
                datetime_mode=datetime_mode, serial=probe.get("serial", ""),
                trace=_trace_fields(probe))
            sample = dict(hit.get("sample") or {})
            probe.update({"ok": result == RESULT_WITNESS, "status": witness_bridge.STATUS,
                          "unique_id": str(sample.get("part_barcode") or ""),
                          "witness_code": sample.get("code", ""),
                          "witness_title": sample.get("title", ""),
                          "witness_how": hit.get("how", ""),
                          "detail": detail})
            return result, probe

    parsed = ict_parser.parse_report_file(path, unique_parts=dedup_parts, text=text)
    if not parsed.get("ok"):
        history.record_event(parsed.get("unique_id") or "", parsed.get("filename", ""),
                             parsed.get("status") or "", RESULT_ERROR, printer_name,
                             parsed.get("error", "unknown"), user=username, serial=parsed.get("serial", ""), **_trace_fields(parsed, dup_auth))
        return RESULT_ERROR, parsed

    uid = parsed["unique_id"]
    status = parsed["status"]
    is_pass = status == "PASS"
    # ۱.۶۶.۶۳: نام پوشهٔ منبع کنار سریال/تاریخ/ساعت ذخیره شود؛ خودِ فایل‌های
    # قدیمی بازنویسی یا backfill نمی‌شوند.
    parsed["source_folder"] = os.path.basename(
        os.path.dirname(os.path.abspath(str(path))))
    # ۱.۶۶.۵۷ (درخواست صاحب پروژه): «هر بار که تست گرفته میشه لاگش ذخیره
    # بشه» — هر خطای FAIL یک رکورد جدا؛ اتصال به تاریخچه با نام فایل.
    if not is_pass:
        history.record_fail_lines(parsed, parsed.get("rows") or [])

    # پروفایل جابجایی جدا برای PASS و FAIL (با fallback به آفست عمومی)
    if is_pass:
        ox = offset_x_mm if pass_offset_x_mm is None else pass_offset_x_mm
        oy = offset_y_mm if pass_offset_y_mm is None else pass_offset_y_mm
    else:
        ox = offset_x_mm if fail_offset_x_mm is None else fail_offset_x_mm
        oy = offset_y_mm if fail_offset_y_mm is None else fail_offset_y_mm

    # ضدچاپ تکراری فقط برای PASS؛ حالت خاموش: هیچ گزینه‌ای تیک نخورده است
    parts = ("serial", "date", "time") if dedup_parts is None else list(dedup_parts)
    # شرط‌های مستقل (درخواست صاحب پروژه): هر بخشِ تیک‌خورده یک شرط است و
    # مقادیرش بعد از چاپ در دیتابیس می‌ماند — «اگر یکیشون تکراری بود پرینت نده».
    cond_keys = dedup_rules.condition_keys(parsed, parts)
    # ۱.۶۶.۸۲ (خواستهٔ صاحب پروژه): «اگر شرط روی هر چی باشه و خالی باشه نباید لیبل بده» —
    # اگر برای این حساب شرطی تیک خورده باشد و مقدارش در گزارش خالی باشد، هیچ لیبلی
    # چاپ نمی‌شود (PASS و FAIL هر دو). بدون تیک، مثل قبل چاپ می‌شود.
    missing = dedup_rules.missing_parts(parsed, parts)
    if missing and dedup_parts is not None:
        names = "، ".join(dedup_rules.SHORT.get(part, part) for part in missing)
        reason = f"چاپ نشد — «{names}» در گزارش خالی است و شرط ضدتکرار روی آن تیک خورده است"
        parsed["print_reason"] = reason
        history.record_event(uid or "", parsed["filename"], status, RESULT_MISSING_FIELD,
                             printer_name, reason, user=username,
                             serial=parsed.get("serial", ""), print_error=reason,
                             **_trace_fields(parsed, dup_auth))
        return RESULT_MISSING_FIELD, parsed

    # ضدتکرار فقط برای PASS (خواستهٔ صاحب پروژه: «برای فیل تکرار مهم نیست و نبوده»؛
    # FAIL مثل قبل هر بار چاپ می‌شود).
    #   ۱) هیچ تیکی نخورده (parts خالی) ⇒ ضدتکرار خاموش است و لیبل چاپ می‌شود.
    #   ۲) تیک‌ها خورده ⇒ شرط‌های قبلی (سریال/تاریخ/ساعت/نام فایل) به‌علاوهٔ شرط
    #      «یک‌بار چاپ برچسب»: با چاپ موفق «کد» برگه ثبت می‌شود و دیگر برای همان کد
    #      برچسبی چاپ نمی‌شود (خواستهٔ صاحب پروژه — ۱.۶۶.۸۰).
    dedup_on = bool(parts)
    code_locked = bool(is_pass and dedup_on and uid and history.is_printed(uid))
    cond_locked = bool(is_pass and dedup_on and history.is_duplicate(None, cond_keys))
    if code_locked or cond_locked:
        if dup_auth:
            # چاپِ تکراریِ «تأییدشده» (درخواست صاحب پروژه): رمزِ کاربرِ دارای
            # سهمیه + دلیل قبلاً در لایهٔ API تأیید شده (dup_auth.authorize) —
            # از دروازهٔ ضدتکرار می‌گذرد؛ شمارش سهمیه فقط با چاپِ موفق همان‌جا
            # انجام می‌شود. بدون dup_auth، رفتار قبلی دست‌نخورده است.
            pass
        else:
            already = "این برگه قبلاً چاپ شده است"
            history.record_event(uid, parsed["filename"], status,
                                 RESULT_DUPLICATE, printer_name, already,
                                 user=username, serial=parsed.get("serial", ""),
                                 print_error=already, **_trace_fields(parsed, dup_auth))
            return RESULT_DUPLICATE, parsed

    template = pass_template if is_pass else fail_template
    if not template or not str(template).strip():
        empty_reason = "متن چاپ این وضعیت خالی است — چیزی چاپ نشد"
        history.record_event(uid, parsed["filename"], status, RESULT_SKIPPED_EMPTY,
                             printer_name, empty_reason, user=username,
                             serial=parsed.get("serial", ""), print_error=empty_reason,
                             **_trace_fields(parsed, dup_auth))
        return RESULT_SKIPPED_EMPTY, parsed

    # ۱.۴۸.۰: تاریخ/ساعتِ روی لیبل — شمسی و فارسی یا همان‌طور که در گزارش است
    # ۱.۶۶.۴۱ (درخواست صاحب پروژه): «توی تاریخچه باید بگی پرینت شده اما با
    # تأیید سرپرست» — یادداشتِ چاپِ تأییدشده در ستون «توضیح»ِ تاریخچه ثبت می‌شود.
    dup_note = (f"با تأیید سرپرست «{dup_auth.get('confirmer') or ''}» — "
                f"{dup_auth.get('reason') or ''}") if dup_auth else ""
    shown = datetime_text.convert(parsed, datetime_mode)
    ctx = build_context(shown, user=user, username=username)
    text = templates_text.render_template(template, ctx)
    effective_font = printing.resolve_font_px(pass_font_px if is_pass else fail_font_px,
                                              font_height_px)
    try:
        chosen_mode = pass_render_mode if is_pass else fail_render_mode
        chosen_els = pass_elements if is_pass else fail_elements
        extra_kw = {"render_mode": chosen_mode} if chosen_mode and chosen_mode != "text" else {}
        if chosen_els:
            import label_elements
            extra_kw["elements"] = label_elements.apply_label_style(
                label_elements.link_template_elements(chosen_els, template),
                pass_style if is_pass else fail_style)
            extra_kw["context"] = ctx
        printing.print_copies(printer_module, history.get_kv("pass_copies" if is_pass else "fail_copies", "1"), printer_name, text, box=is_pass,
                                   offset_x_mm=ox, offset_y_mm=oy,
                                   font_height_px=effective_font,
                                   shift_mm=printing.print_shift(history.get_kv),
                                   # ۱.۴۵.۰: سبکِ همان کادر (ضخیم/مورب/زیرخط/خط‌خورده)
                                   style=pass_style if is_pass else fail_style,
                                   paper_width_mm=paper_width_mm,
                                   paper_height_mm=paper_height_mm,
                                   **extra_kw)
    except Exception as exc:
        # جلوگیری از تکرار خودکار نسخه‌هایی که پیش از خطا ارسال شده‌اند.
        if isinstance(exc, printing.PartialPrintError):
            parsed["print_completed"] = int(exc.completed)
        # چاپ جزئی: اگر حتی یک نسخه از یک PASS به پرینتر رسیده باشد و ضدتکرار روشن
        # باشد، برگه قفل می‌شود تا لیبل اضافه ساخته نشود.
        if is_pass and dedup_on and isinstance(exc, printing.PartialPrintError) and exc.completed:
            try:
                history.record_printed(uid, parsed["filename"], status, printer_name,
                                       user=username, keys=cond_keys, detail=dup_note, serial=parsed.get("serial", ""), **_trace_fields(parsed, dup_auth))
            except Exception:
                parsed["print_error"] = f"{exc} — ثبت ضدتکرار ناموفق بود؛ خطر چاپ تکراری وجود دارد"
        # ۱.۶۶.۵۱: دلیلِ شکستِ چاپ همیشه به رابط می‌رسد (پرینتر خاموش/آفلاین،
        # کاغذ تمام، خطای درایور و…) — قبلاً فقط برای PartialPrintError بود و
        # نوار وضعیت پیامِ کلیِ «دوباره تلاش کنید» نشان می‌داد.
        reason = print_reasons.explain(exc)
        parsed["print_reason"] = reason          # جملهٔ فارسی برای پیام ۱۰ ثانیه‌ای رابط
        if not parsed.get("print_error"):
            parsed["print_error"] = str(exc)     # متن خام برای عیب‌یابی
        history.record_event(uid, parsed["filename"], status,
                             RESULT_FAILED, printer_name, exc, user=username,
                             serial=parsed.get("serial", ""), print_error=reason,
                             **_trace_fields(parsed, dup_auth))
        return RESULT_FAILED, parsed

    if is_pass and dedup_on:
        # با چاپ موفق، «کد» برگه ثبت می‌شود (به‌همراه شرط‌های تیک‌خوردهٔ حساب) تا
        # دوباره برای همان کد برچسبی چاپ نشود.
        try:
            history.record_printed(uid, parsed["filename"], status, printer_name,
                                   user=username, keys=cond_keys, detail=dup_note,
                                   serial=parsed.get("serial", ""), **_trace_fields(parsed, dup_auth))
        except Exception:
            # اگر ثبت رکورد شکست بخورد، چاپ تکراریِ بعدی در query بعدی تشخیص داده می‌شود
            history.record_event(uid, parsed["filename"], status,
                                 RESULT_PRINTED, printer_name,
                                 "ثبت در جدول چاپ‌ها ناموفق بود", user=username,
                                 serial=parsed.get("serial", ""), **_trace_fields(parsed, dup_auth))
    else:
        # FAIL و PASSِ «بدون تیک» قفل نمی‌شوند: هر بار که گزارش برسد چاپ می‌شود
        # (فقط در تاریخچه با وضعیت «چاپ شد» ثبت است)
        history.record_event(uid, parsed["filename"], status,
                             RESULT_PRINTED, printer_name, "",
                             user=username, serial=parsed.get("serial", ""),
                             printed=True, **_trace_fields(parsed, dup_auth))
    return RESULT_PRINTED, parsed
