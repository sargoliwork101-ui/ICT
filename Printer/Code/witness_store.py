# -------------------------------------------------------------------
# Project: ICT Printer
# Module: انبار «نمونه‌های شاهد» — کد، عنوان، متن/فونت/جایگاه برگهٔ هر کد (SQLite محلی)
# Version: 1.42.2
# -------------------------------------------------------------------
"""منبع واحد دادهٔ «نمونه‌های شاهد» (قانون ۴ — ماژولار و لایه‌بندی‌شده).

چرا جدول جدا و نه `kv`؟
- هر کد شاهد **برگهٔ چاپ مخصوص خودش** را دارد (متن، فونت، جایگاه X/Y)؛ در `kv` فقط
  یک مقدار برای هر کلید جا می‌شود و تعداد کدها هم نامعلوم است.
- تعداد کدها **محدود نیست**؛ SQLite این را بدون هیچ هزینه‌ای می‌دهد.

این ماژول فقط «ذخیره/خواندن/اعتبارسنجی» است: نه tkinter، نه webview، نه چاپ.
اعتبارسنجی عددها از توابع موجود `printing` می‌آید (`parse_font_px`, `parse_offset`) تا
پیام‌های فارسی و بازه‌ها یک‌جا و یک‌دست بمانند. تغییر ساختار دیتابیس با
`CREATE TABLE IF NOT EXISTS` انجام می‌شود — هیچ داده‌ای پاک نمی‌شود (قانون ۵).
"""
import sqlite3
from datetime import datetime

import jalali
import printing

CODE_MAX_LEN = 32
TITLE_MAX_LEN = 120
TEMPLATE_MAX_LEN = 4000

# متن پیش‌فرض برگه — متغیرها با templates_text.render_template جایگزین می‌شوند
_DEFAULT_TEMPLATE = (
    "نمونهٔ شاهد ICT\n"
    "کد: {code}\n"
    "{title}\n"
    "تاریخ: {date}   ساعت: {time}\n"
    "اپراتور: {user}"
)


def default_template():
    """متن پیش‌فرض برگهٔ شاهد (قابل ویرایش برای هر کد)."""
    return _DEFAULT_TEMPLATE


def _connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _number(value, parser):
    """عدد ورودی (فارسی/عربی، ممیز «٫») → خروجی اعتبارسنجی‌شدهٔ `printing`."""
    raw = str(value if value is not None else "").strip().translate(_DIGITS)
    return parser(raw.replace("٫", ".").replace("٬", "").replace(",", "."))


def _text(value, limit, label, required=False):
    """متن ورودی → رشتهٔ تمیز؛ پیام فارسی در صورت تخلف (بدون SQL رشته‌ای)."""
    raw = str(value if value is not None else "").strip()
    if required and not raw:
        raise ValueError(f"{label} نمی‌تواند خالی باشد.")
    if any(ord(ch) < 32 for ch in raw):
        raise ValueError(f"{label} نباید خط جدید یا تب داشته باشد.")
    if len(raw) > limit:
        raise ValueError(f"{label} حداکثر {jalali.fa_digits(limit)} کاراکتر است.")
    return raw


def _template(value):
    raw = str(value if value is not None else "").strip()
    if not raw:
        raise ValueError("متن برگهٔ شاهد نمی‌تواند خالی باشد.")
    if len(raw) > TEMPLATE_MAX_LEN:
        raise ValueError(f"متن برگهٔ شاهد حداکثر {jalali.fa_digits(TEMPLATE_MAX_LEN)} کاراکتر است.")
    return raw


def clean(data):
    """ورودی فرم → ردیف آمادهٔ ذخیره (بدون side-effect؛ برای تست مستقیم).

    خروجی: ``{"id": int|None, "code": ..., "title": ..., "template": ...,
    "font_px": ..., "offset_x_mm": ..., "offset_y_mm": ...}``
    """
    data = data if isinstance(data, dict) else {}
    try:
        sample_id = int(str(data.get("id") or "").strip())
    except (TypeError, ValueError):
        sample_id = None
    font_raw = str(data.get("font_px") if data.get("font_px") is not None else "").strip()
    font_px = str(_number(font_raw, printing.parse_font_px)) if font_raw else ""
    return {
        "id": sample_id,
        "code": _text(data.get("code"), CODE_MAX_LEN, "کد شاهد", required=True),
        "title": _text(data.get("title"), TITLE_MAX_LEN, "عنوان"),
        "template": _template(data.get("template")),
        "font_px": font_px,
        "offset_x_mm": f"{_number(data.get('offset_x_mm'), printing.parse_offset):g}",
        "offset_y_mm": f"{_number(data.get('offset_y_mm'), printing.parse_offset):g}",
    }


class WitnessStore:
    """کدهای نمونهٔ شاهد — بدون سقف تعداد، کد یکتا، هر کد یک برگهٔ چاپ."""

    def __init__(self, db_path):
        self.db_path = str(db_path)
        self._ensure()

    # ------------------------------------------------------------ ساخت
    def _ensure(self):
        with _connect(self.db_path) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS witness_samples(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL COLLATE NOCASE UNIQUE,
                title TEXT NOT NULL DEFAULT '',
                template TEXT NOT NULL,
                font_px TEXT NOT NULL DEFAULT '',
                offset_x_mm TEXT NOT NULL DEFAULT '0',
                offset_y_mm TEXT NOT NULL DEFAULT '0',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL)""")

    # ------------------------------------------------------------ خواندن
    def count(self):
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) c FROM witness_samples").fetchone()
        return int(row["c"])

    def list(self, search=""):
        """همهٔ کدها (مرتب بر اساس کد) — با جستجوی ساده در کد/عنوان/متن."""
        query = str(search or "").strip()
        sql = "SELECT * FROM witness_samples"
        params = []
        if query:
            sql += " WHERE code LIKE ? OR title LIKE ? OR template LIKE ?"
            params = [f"%{query}%"] * 3
        sql += " ORDER BY code COLLATE NOCASE"
        with _connect(self.db_path) as conn:
            return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def get(self, sample_id):
        try:
            key = int(str(sample_id).strip())
        except (TypeError, ValueError):
            return None
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM witness_samples WHERE id=?", (key,)).fetchone()
        return dict(row) if row else None

    def by_code(self, code):
        """کد یکتاست (بدون حساسیت به بزرگ/کوچک‌نویسی)."""
        text = str(code or "").strip()
        if not text:
            return None
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM witness_samples WHERE code=? COLLATE NOCASE",
                               (text,)).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------ نوشتن
    def save(self, data):
        """ساخت یا به‌روزرسانی یک کد شاهد؛ خروجی: ok/message/created/sample."""
        try:
            row = clean(data)
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "sample": None}
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with _connect(self.db_path) as conn:
                if row["id"]:
                    exists = conn.execute("SELECT 1 FROM witness_samples WHERE id=?",
                                          (row["id"],)).fetchone()
                    if not exists:
                        return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
                    conn.execute(
                        "UPDATE witness_samples SET code=?, title=?, template=?, font_px=?, "
                        "offset_x_mm=?, offset_y_mm=?, updated_at=? WHERE id=?",
                        (row["code"], row["title"], row["template"], row["font_px"],
                         row["offset_x_mm"], row["offset_y_mm"], now, row["id"]))
                    sample_id = row["id"]
                    created = False
                else:
                    cursor = conn.execute(
                        "INSERT INTO witness_samples(code, title, template, font_px, "
                        "offset_x_mm, offset_y_mm, created_at, updated_at) "
                        "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                        (row["code"], row["title"], row["template"], row["font_px"],
                         row["offset_x_mm"], row["offset_y_mm"], now, now))
                    sample_id = int(cursor.lastrowid)
                    created = True
        except sqlite3.IntegrityError:
            return {"ok": False, "sample": None,
                    "message": f"کد «{row['code']}» قبلاً ثبت شده است — کدهای شاهد یکتا هستند."}
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"ذخیرهٔ کد شاهد ممکن نشد: {exc}", "sample": None}
        action = "ساخته" if created else "به‌روز"
        return {"ok": True, "created": created, "sample": self.get(sample_id),
                "message": f"برگهٔ شاهد «{row['code']}» {action} شد."}

    def delete(self, sample_id):
        """حذف یک کد شاهد (بازگشت‌ناپذیر — فقط خودِ همان ردیف)."""
        sample = self.get(sample_id)
        if sample is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
        try:
            with _connect(self.db_path) as conn:
                conn.execute("DELETE FROM witness_samples WHERE id=?", (sample["id"],))
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"حذف ممکن نشد: {exc}", "sample": None}
        return {"ok": True, "sample": sample, "message": f"کد شاهد «{sample['code']}» حذف شد."}
