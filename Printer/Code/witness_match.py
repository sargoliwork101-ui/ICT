# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تطبیق «بارکد روی برد» گزارش با «بارکد قطعهٔ» نمونه‌های شاهد
# Version: 1.48.0
# -------------------------------------------------------------------
"""از کجا بفهمیم این برد «نمونهٔ شاهد» است؟ (درخواست صاحب پروژه، ۱.۴۴.۰)

پاسخ: **از بارکد روی خودِ برد** که در گزارش تست نوشته می‌شود. هر نمونهٔ شاهد یک
«بارکد قطعه» دارد (جدا از «کد شاهد»)؛ اگر بارکد گزارش با بارکد یکی از نمونه‌ها
بخواند، به‌جای متن PASS/FAIL، **برگهٔ همان کد شاهد** چاپ می‌شود.

قاعده‌ها:
- بارکد ممکن است در سربرگ گزارش باشد (`Serial Number:` یا هر `کلید: مقدار` دیگر
  مثل `Barcode:`/`Part No:`) یا داخل ردیف‌های جدول؛ هر سه بررسی می‌شوند.
- تطبیق **بدون حساسیت** به بزرگ/کوچک‌نویسی، فاصله و خط جدید است
  (`witness_store.normalize_barcode`) — خروجی بارکدخوان اغلب Enter/Tab دارد.
- ضدتکرار روی نمونهٔ شاهد **اعمال نمی‌شود**: هر بار برد با همان بارکد بیاید، متن
  خودش چاپ می‌شود (تکراری‌بودن بارکد برای شاهد مهم نیست).
- اگر چند نمونه همان بارکد را داشته باشند، قدیمی‌ترین (کوچک‌ترین شناسه) برنده است.
- اولویت تطبیق: ۱) سریالِ سربرگ، ۲) بقیهٔ مقدارهای سربرگ، ۳) کل متن.

این ماژول فقط محاسبه است: نه چاپ، نه دیتابیس، نه tkinter — راحت و مستقل تست می‌شود.
"""
import witness_store

MIN_TOKEN_LEN = 3          # بارکد کوتاه‌تر از این، تصادفی با متن جور می‌شود
MAX_TOKENS = 4000          # سقف توکن‌های اسکن‌شدهٔ متن (گزارش‌ها کوچک‌اند)
HEADER_LINES = 20          # خط‌هایی که به‌عنوان سربرگ «کلید: مقدار» خوانده می‌شوند

# نام‌های محتمل کلیدِ بارکد در سربرگ گزارش‌های ICT (برای اولویت‌بندی، نه شرط)
BARCODE_KEYS = ("serial number", "serial", "barcode", "bar code", "part barcode",
                "part number", "part no", "partno", "board barcode", "sn")

HOW_LABELS = {
    "serial": "سریال گزارش",
    "header": "سربرگ گزارش",
    "body": "متن گزارش",
}


def header_pairs(text):
    """همهٔ جفت‌های (کلید، مقدار) سربرگ گزارش → لیست dict با کلید و مقدار خام."""
    pairs = []
    for raw in str(text or "").splitlines()[:HEADER_LINES]:
        if ":" not in raw:
            continue
        key, _, value = raw.partition(":")
        pairs.append({"key": " ".join(str(key).lower().split()),
                      "raw": str(value).strip()})
    return pairs


def header_values(text):
    """مقدارهای سربرگ به شکل مقایسه (بدون خط جدید/فاصله، حروف بزرگ)."""
    values = []
    for pair in header_pairs(text):
        token = witness_store.normalize_barcode(pair["raw"])
        if len(token) >= MIN_TOKEN_LEN:
            values.append(token)
    return values


def body_tokens(text):
    """توکن‌های کل متن به شکل مقایسه (برای بارکدی که داخل ردیف‌ها نوشته شده)."""
    tokens = set()
    for line in str(text or "").splitlines():
        # خانهٔ کامل TSV را نیز نگه داریم: بارکد ممکن است درون خودش فاصله داشته باشد.
        # تطبیق همچنان دقیق است، نه جست‌وجوی زیررشته در کل گزارش.
        chunks = line.split("\t") + line.split()
        for chunk in chunks:
            token = witness_store.normalize_barcode(chunk)
            if len(token) >= MIN_TOKEN_LEN:
                tokens.add(token)
            if len(tokens) >= MAX_TOKENS:
                return tokens
    return tokens


def find_match(text, parsed, samples):
    """بهترین تطبیق بین بارکدهای نمونه‌ها و متن گزارش.

    خروجی: ``{"sample": row, "how": serial|header|body, "barcode": "..."}`` یا None.
    """
    serial = witness_store.normalize_barcode((parsed or {}).get("serial", ""))
    header = header_values(text)
    tokens = None                      # تنبل ساخته می‌شود (فقط اگر لازم شود)
    best = None
    for sample in samples or []:
        barcode = witness_store.normalize_barcode((sample or {}).get("part_barcode"))
        if len(barcode) < MIN_TOKEN_LEN:
            continue
        if serial and barcode == serial:
            how, rank = "serial", 0
        elif barcode in header:
            how, rank = "header", 1
        else:
            if tokens is None:
                tokens = body_tokens(text)
            if barcode not in tokens:
                continue
            how, rank = "body", 2
        try:
            sample_id = int((sample or {}).get("id") or 0)
        except (TypeError, ValueError):
            sample_id = 0
        key = (rank, sample_id, str((sample or {}).get("code") or ""))
        if best is None or key < best[0]:
            best = (key, sample, how)
    if best is None:
        return None
    _key, sample, how = best
    return {"sample": sample, "how": how,
            "barcode": str((sample or {}).get("part_barcode") or "").strip()}


def match_text(text, parsed, store, status=None):
    """متن گزارش را با نمونه‌های شاهدِ همین انبار مقایسه می‌کند.

    `status` در صورت تعیین، نمونه‌هایی را نگه می‌دارد که چاپشان برای همان نتیجه
    فعال است. ردیف‌های قدیمیِ فاقد این فیلدها رفتار قبلی را حفظ می‌کنند.
    """
    if store is None:
        return None
    try:
        samples = store.list("")
    except Exception:          # هر خطای دیتابیس نباید چاپ خودکار را بخواباند
        return None
    normalized = str(status or "").strip().upper()
    if normalized in ("PASS", "FAIL"):
        flag = "print_on_pass" if normalized == "PASS" else "print_on_fail"
        samples = [sample for sample in samples
                   if bool(int(sample.get(flag, 1) or 0))]
    return find_match(text, parsed, samples)
