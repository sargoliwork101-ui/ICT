# -------------------------------------------------------------------
# Project: ICT Printer
# Module: برچسب و توضیح نتیجهٔ رویدادهای چاپ — یک منبع برای هر دو رابط
# Version: 1.48.0
# -------------------------------------------------------------------
"""«این «چاپ شاهد» یعنی چه؟» — درخواست صاحب پروژه (۱.۴۵.۰، مورد ۲ و ۳).

تا ۱.۴۴.۰ هر پل، برچسب‌های خودش را داشت: `history_bridge.RESULT_LABELS` و
`watch_bridge.RESULT_LABELS`؛ رابط Tk هم اصلاً کلید انگلیسی (`printed`,
`witness`) را نشان می‌داد. نتیجه: یک رویداد در سه جا سه اسم داشت و کاربر
نمی‌دانست «چاپ‌شده» با «چاپ شاهد» چه تفاوتی دارد.

این‌جا یک منبع واحد است:

  * ``LABELS`` — برچسب کوتاهِ ستون «نتیجه» (برای جدول و رویدادها)
  * ``HINTS``  — یک جملهٔ روشن: «این نتیجه دقیقاً یعنی چه»
  * ``TONES``  — رنگ/حالت نمایش: ``ok`` / ``warn`` / ``err``
  * ``STATS``  — کارت‌های آماری («ناموفق» یعنی چه؟)

هر دو رابط (HTML و Tk) از همین ماژول می‌خوانند تا دیگر واژه‌های متناقض نباشد.
"""
# ۱.۴۵.۰: کلیدها همین‌جا تکرار شده‌اند تا `result_labels` هیچ ماژول چاپی را
# ایمپورت نکند (app_core ← witness_bridge ← … ← این ماژول می‌شد حلقهٔ ایمپورت).
# تست `test_text_style.py::TestResultLabelsSync` برابری با `app_core.RESULT_*`
# را تضمین می‌کند.
RESULT_PRINTED = "printed"
RESULT_WITNESS = "witness"
RESULT_DUPLICATE = "duplicate"
RESULT_FAILED = "failed"
RESULT_ERROR = "error"
RESULT_SKIPPED_EMPTY = "skipped_empty"
RESULT_MISSING_FIELD = "missing_field"   # ۱.۶۶.۸۲: شرط تیک‌خورده در گزارش خالی است
RESULT_INCOMPLETE = "incomplete"         # ۱.۶۶.۸۳: گزارش هنوز کامل نوشته نشده است

# ترتیب نمایش در راهنما — همان ترتیب «خوب ← بد»
KEYS = (RESULT_PRINTED, RESULT_WITNESS, RESULT_DUPLICATE,
        RESULT_FAILED, RESULT_ERROR, RESULT_SKIPPED_EMPTY, RESULT_MISSING_FIELD,
        RESULT_INCOMPLETE)

# برچسب کوتاه: در جدول تاریخچه و کارت پایش خوانده می‌شود
LABELS = {
    RESULT_PRINTED: "چاپ PASS",
    RESULT_WITNESS: "چاپ برگهٔ شاهد",
    RESULT_DUPLICATE: "تکراری — چاپ نشد",
    RESULT_FAILED: "چاپ نشد — خطای پرینتر",
    RESULT_ERROR: "چاپ نشد — فایل خوانده نشد",
    RESULT_SKIPPED_EMPTY: "چاپ نشد — متن خالی",
    RESULT_MISSING_FIELD: "چاپ نشد — بارکد خالی",
    RESULT_INCOMPLETE: "چاپ نشد — فایل ناقص",
}

# یک جملهٔ روشن برای تولتیپ/راهنما
HINTS = {
    RESULT_PRINTED: "گزارش خوانده شد و متن کادر PASS روی لیبل چاپ شد.",
    RESULT_WITNESS: ("این فایل به یک کد شاهد شناخته‌شده تعلق داشت؛ برگهٔ همان کد "
                     "چاپ شد، نه کادر PASS."),
    RESULT_DUPLICATE: ("همین کد/شناسهٔ برگه قبلاً چاپ شده است؛ دوباره چاپ نمی‌شود. "
                       "پنجرهٔ «تأیید چاپ تکراری» با «بله» باز می‌شود و رمز سرپرست "
                       "به‌همراه دلیل الزامی می‌خواهد."),
    RESULT_FAILED: ("فایل سالم بود، ولی پرینتر خطا داد یا آماده نبود؛ چاپ انجام نشد. "
                    "دلیلش در ستون «وضعیت چاپ» ثبت می‌شود — پرینتر را درست کنید و برد را "
                    "دوباره بفرستید؛ فایل تازه خودکار چاپ می‌شود."),
    RESULT_ERROR: "فایل گزارش خوانده یا پردازش نشد (ناقص، قفل‌شده یا فرمت نامعتبر).",
    RESULT_SKIPPED_EMPTY: ("مقادیر لازم در گزارش نبود و متن چاپ خالی می‌شد؛ برای همین "
                           "هیچ چیز چاپ نشد."),
    RESULT_MISSING_FIELD: ("شرط ضدتکرار روی «سریال/بارکد» تیک خورده، ولی مقدارش در گزارش "
                           "خالی است؛ لیبلِ بدون بارکد چاپ نشد. با رسیدن فایلِ بعدی که بارکد "
                           "دارد، چاپ انجام می‌شود."),
    RESULT_INCOMPLETE: ("فایل گزارش هنوز کامل نوشته نشده است (آخرین خط ناتمام است یا "
                        "برنامهٔ دیگر آن را باز دارد)؛ لیبلی چاپ نشد. به‌محض کامل‌شدن "
                        "همان فایل، خودکار چاپ می‌شود."),
}

# رنگ/حالت نمایش در هر دو رابط
TONES = {
    RESULT_PRINTED: "ok",
    RESULT_WITNESS: "ok",
    RESULT_DUPLICATE: "warn",
    RESULT_FAILED: "err",
    RESULT_ERROR: "err",
    RESULT_SKIPPED_EMPTY: "warn",
    RESULT_MISSING_FIELD: "warn",
    RESULT_INCOMPLETE: "warn",
}

# کارت‌های آماری نوار پایین — (کلید در stats، برچسب، توضیح یک‌خطی)
# ۱.۴۷.۰ (درخواست صاحب پروژه): «چند تاش PASS بوده، چند تاش FAIL، چند تاش نمونهٔ
# شاهد» — پس کارت «چاپ‌شده» به سه کارت روشن شکسته شد.
STATS = (
    ("pass_printed", "چاپ PASS",
     "تعداد لیبل‌های PASS که در همین بازه با موفقیت چاپ شدند."),
    ("fail_printed", "چاپ FAIL",
     "تعداد لیبل‌های FAIL که در همین بازه چاپ شدند (FAIL تکرار برایش مهم نیست و هر بار چاپ می‌شود)."),
    ("witness", "برگهٔ شاهد",
     "تعداد برگه‌های نمونهٔ شاهد که در همین بازه چاپ شدند (جدا از PASS/FAIL)."),
    ("failed", "ناموفق — خطای پرینتر",
     "یعنی چاپ انجام نشد چون پرینتر خطا داد یا آماده نبود — فایل سالم بود؛ دلیلش "
     "در ستون «وضعیت چاپ» ثبت شده و با رسیدن فایل بعدی دوباره چاپ می‌شود."),
    ("duplicates", "تکراری",
     "شناسه‌ای که قبلاً چاپ شده بود؛ با پنجرهٔ تأیید (رمز سرپرست + دلیل) "
     "تصمیم می‌گیرید چاپ شود یا نه — بدون تأیید چاپ نمی‌شود."),
)


def label(result):
    """برچسب فارسیِ کوتاه؛ کلید ناشناخته همان‌طور که هست برمی‌گردد."""
    key = str(result or "").strip()
    return LABELS.get(key) or key


def hint(result):
    """جملهٔ توضیحی؛ برای کلید ناشناخته رشتهٔ خالی."""
    return HINTS.get(str(result or "").strip(), "")


def tone(result):
    """``ok`` / ``warn`` / ``err`` — رنگ برچسب."""
    return TONES.get(str(result or "").strip(), "")


def item(result):
    """همه‌چیزِ یک نتیجه در یک دیکشنری (برای جدول/رویدادِ رابط)."""
    key = str(result or "").strip()
    return {"key": key, "label": label(key), "hint": hint(key), "tone": tone(key)}


def history_item(result, status=""):
    """برچسب تاریخچه با توجه به PASS/FAIL گزارش.

    قالب خالی برای FAIL هنوز یک FAIL واقعی است؛ آن را به‌جای «چاپ نشد»
    با متن روشن و قرمز نشان می‌دهیم تا از نتیجهٔ PASS با قالب خالی جدا بماند.
    چاپِ موفق FAIL هم باید «چاپ FAIL» برچسب بخورد نه «چاپ PASS».
    """
    info = item(result)
    status_upper = str(status or "").strip().upper()
    if info["key"] == RESULT_PRINTED and status_upper == "FAIL":
        info["label"] = "چاپ FAIL"
        info["hint"] = "گزارش FAIL خوانده شد و متن کادر FAIL روی لیبل چاپ شد."
        info["tone"] = "ok"
    elif info["key"] == RESULT_SKIPPED_EMPTY and status_upper == "FAIL":
        info["label"] = "FAIL — متن خالی"
        info["hint"] = "تست FAIL بود، اما متن کادر FAIL خالی بود؛ چیزی برای چاپ وجود نداشت."
        info["tone"] = "err"
    return info


def legend():
    """راهنمای کاملِ نتیجه‌ها — یک ردیف زیر جدول تاریخچه."""
    return [item(key) for key in KEYS]


def stats_info(stats):
    """کارت‌های آماری با برچسب و توضیح («ناموفق» یعنی چه؟)."""
    stats = stats if isinstance(stats, dict) else {}
    out = []
    for key, label_text, hint_text in STATS:
        try:
            value = int(stats.get(key) or 0)
        except (TypeError, ValueError):
            value = 0
        out.append({"key": key, "label": label_text, "hint": hint_text, "value": value})
    return out
