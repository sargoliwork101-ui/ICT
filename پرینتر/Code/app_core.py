# -------------------------------------------------------------------
# Project: ICT Printer
# Module: هستهٔ برنامه — جریان «فایل جدید → پارس → ضدتکرار → چاپ → ثبت»
# Version: 1.0.1
# -------------------------------------------------------------------

import templates_text
import parser as ict_parser
import printing


def build_context(parsed):
    return {
        "serial": parsed.get("serial", ""),
        "date": parsed.get("date", ""),
        "time": parsed.get("time", ""),
        "status": parsed.get("status", ""),
        "filename": parsed.get("filename", ""),
    }


def process_report(path, history, printer_name, pass_template, fail_template,
                   printer_module=printing):
    """پردازش یک فایل گزارش. خروجی: (result, parsed_or_None)

    result ∈ printed | duplicate | failed | error
    """
    parsed = ict_parser.parse_report_file(path)
    if not parsed.get("ok"):
        history.record_event(parsed.get("unique_id") or "", parsed.get("filename", ""),
                             parsed.get("status") or "", "error", printer_name,
                             parsed.get("error", "unknown"))
        return "error", parsed

    uid = parsed["unique_id"]
    if history.is_printed(uid):
        history.record_event(uid, parsed["filename"], parsed["status"],
                             "duplicate", printer_name, "این شناسه قبلاً چاپ شده است")
        return "duplicate", parsed

    template = pass_template if parsed["status"] == "PASS" else fail_template
    text = templates_text.render_template(template, build_context(parsed))
    try:
        printer_module.print_label(printer_name, text, box=(parsed["status"] == "PASS"))
    except Exception as exc:
        history.record_event(uid, parsed["filename"], parsed["status"],
                             "failed", printer_name, exc)
        return "failed", parsed

    try:
        history.record_printed(uid, parsed["filename"], parsed["status"], printer_name)
    except Exception:
        # اگر ثبت رکورد شکست بخورد (مثلاً due to race)، چاپ تکراریِ بعدی در query بعدی تشخیص داده می‌شود
        history.record_event(uid, parsed["filename"], parsed["status"],
                             "printed", printer_name, "ثبت در جدول چاپ‌ها ناموفق بود")
    return "printed", parsed
