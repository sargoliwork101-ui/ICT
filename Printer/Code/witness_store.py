# -------------------------------------------------------------------
# Project: ICT Printer
# Module: انبار «نمونه‌های شاهد» — کد، عنوان، متن/فونت/جایگاه برگهٔ هر کد (SQLite محلی)
# Version: 1.48.0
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
from contextlib import contextmanager
import re
import sqlite3

import db
from datetime import datetime

import jalali
import printing
import text_style

CODE_MAX_LEN = 32
TITLE_MAX_LEN = 120
TEMPLATE_MAX_LEN = 4000
# ۱.۴۴.۰: «بارکد قطعه» — بارکدی که روی خودِ برد است و ICT در گزارش می‌نویسد.
BARCODE_MAX_LEN = 256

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


@contextmanager
def _connect(db_path):
    # ۱.۶۶.۵۵: از دروازهٔ واحد — محلی SQLite یا سرور در حالت سرور
    conn = db.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_barcode(value):
    """بارکد → شکل مقایسه: بدون خط جدید/تب/فاصله، حروف بزرگ.

    بارکدخوان‌ها معمولاً ته مقدار یک Enter یا Tab می‌گذارند و کاربر هم ممکن است
    بارکد را با فاصله یا حروف کوچک بچسباند؛ مقایسه باید همهٔ این‌ها را یکی ببیند.
    """
    text = str(value if value is not None else "")
    text = "".join(" " if ord(ch) < 32 else ch for ch in text)
    return "".join(text.split()).upper()


def _barcode(value):
    """«بارکد قطعه» → رشتهٔ تمیز: خط جدید/تب/کاراکتر کنترلی حذف، دو سرِ متن trim.

    فاصله‌های **داخل** بارکد دست‌نخورده می‌مانند، چون برشِ کاراکتری
    (`{barcode,2,10}`) بر اساس همین شمارش کار می‌کند و باید با لیبل بخواند.
    """
    raw = "".join(" " if ord(ch) < 32 else ch for ch in str(value if value is not None else ""))
    raw = raw.strip()
    if len(raw) > BARCODE_MAX_LEN:
        raise ValueError(f"بارکد قطعه حداکثر {jalali.fa_digits(BARCODE_MAX_LEN)} کاراکتر است.")
    return raw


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


def _ensure_id_column(conn):
    """۱.۴۲.۵: تضمین ستون «id» — جدولِ ساخته‌شده با ساختار قدیمی/دستی هم درست می‌شود.

    اگر جدولی از قبل بوده و ستون یکتای عددی ندارد، همان داده‌ها (کد، عنوان، متن، فونت،
    جایگاه، تاریخ‌ها) به جدولِ تازه منتقل می‌شوند؛ هیچ ردیفی دور ریخته نمی‌شود (قانون ۵).
    """
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(witness_samples)")]
    if not columns or "id" in columns:
        return
    if "code" not in columns or "template" not in columns:
        return                      # ساختار ناشناخته — دست نمی‌زنیم
    old_rows = [dict(row) for row in conn.execute("SELECT * FROM witness_samples").fetchall()]
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute("ALTER TABLE witness_samples RENAME TO witness_samples_old")
    conn.execute("""CREATE TABLE witness_samples(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL DEFAULT '',
        template TEXT NOT NULL,
        font_px TEXT NOT NULL DEFAULT '',
        offset_x_mm TEXT NOT NULL DEFAULT '0',
        offset_y_mm TEXT NOT NULL DEFAULT '0',
        part_barcode TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""")
    defaults = {"title": "", "font_px": "", "offset_x_mm": "0", "offset_y_mm": "0",
                "created_at": now, "updated_at": now}
    for row in old_rows:
        values = {name: str(row.get(name) if row.get(name) is not None else default).strip()
                  for name, default in defaults.items()}
        if not values["created_at"]:
            values["created_at"] = now
        if not values["updated_at"]:
            values["updated_at"] = now
        conn.execute(
            "INSERT INTO witness_samples(code, title, template, font_px, offset_x_mm, "
            "offset_y_mm, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
            (str(row.get("code") or "").strip(), values["title"],
             str(row.get("template") or ""), values["font_px"], values["offset_x_mm"],
             values["offset_y_mm"], values["created_at"], values["updated_at"]))
    conn.execute("DROP TABLE witness_samples_old")


def _ensure_barcode_column(conn):
    """۱.۴۴.۰: ستون «بارکد قطعه» را به جدول‌های قدیمی هم اضافه می‌کند (بدون از دست‌دادن داده)."""
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(witness_samples)")]
    if columns and "part_barcode" not in columns:
        conn.execute("ALTER TABLE witness_samples "
                     "ADD COLUMN part_barcode TEXT NOT NULL DEFAULT ''")


def _ensure_style_column(conn):
    """۱.۴۵.۰: ستون «سبک متن» (ضخیم/مورب/زیرخط/خط‌خورده) برای جدول‌های قدیمی."""
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(witness_samples)")]
    if columns and "style" not in columns:
        conn.execute("ALTER TABLE witness_samples "
                     "ADD COLUMN style TEXT NOT NULL DEFAULT ''")


def _ensure_status_print_columns(conn):
    """گزینه‌های چاپ PASS/FAIL؛ نمونه‌های قدیمی هر دو را فعال نگه می‌دارند."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(witness_samples)")}
    for name in ("print_on_pass", "print_on_fail"):
        if columns and name not in columns:
            conn.execute(f"ALTER TABLE witness_samples ADD COLUMN {name} INTEGER NOT NULL DEFAULT 1")


def _checkbox(value, default=1):
    if value is None:
        return int(default)
    if isinstance(value, str):
        return int(value.strip().lower() not in ("", "0", "false", "off", "no"))
    return int(bool(value))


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
        "part_barcode": _barcode(data.get("part_barcode")),
        "print_on_pass": _checkbox(data.get("print_on_pass"), 1),
        "print_on_fail": _checkbox(data.get("print_on_fail"), 1),
        # ۱.۴۵.۰: سبک متن — «bold,italic»؛ ناشناخته‌ها بی‌صدا کنار گذاشته می‌شوند
        "style": text_style.to_string(data.get("style")),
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
                code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL DEFAULT '',
                template TEXT NOT NULL,
                font_px TEXT NOT NULL DEFAULT '',
                offset_x_mm TEXT NOT NULL DEFAULT '0',
                offset_y_mm TEXT NOT NULL DEFAULT '0',
                part_barcode TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL)""")
            _ensure_id_column(conn)
            _ensure_barcode_column(conn)
            _ensure_style_column(conn)
            _ensure_status_print_columns(conn)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(witness_samples)")}
            if "elements" not in columns:
                conn.execute("ALTER TABLE witness_samples ADD COLUMN elements TEXT NOT NULL DEFAULT ''")
            if "render_mode" not in columns:
                conn.execute("ALTER TABLE witness_samples ADD COLUMN render_mode TEXT NOT NULL DEFAULT 'text'")
            if "copies" not in columns:
                conn.execute("ALTER TABLE witness_samples ADD COLUMN copies INTEGER NOT NULL DEFAULT 1")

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
            sql += " WHERE code LIKE ? OR title LIKE ? OR template LIKE ? OR part_barcode LIKE ?"
            params = [f"%{query}%"] * 4
        sql += " ORDER BY LOWER(code)"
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

    def find(self, sample_id=None, code=""):
        """ردیف هدف با «شناسه» یا «کد» — کد مرجع انسانی و یکتاست.

        اگر شناسه با کد نخواند (مثلاً کدِ عددی با شناسهٔ عددیِ دیگری اشتباه شود)،
        کد برنده است؛ این‌طور ویرایش هرگز روی ردیف اشتباه نمی‌افتد.
        """
        code_text = str(code or "").strip()
        sample = self.get(sample_id) if sample_id not in (None, "") else None
        if sample is not None and code_text:
            if str(sample.get("code") or "").strip().lower() != code_text.lower():
                sample = None
        if sample is None and code_text:
            sample = self.by_code(code_text)
        return sample

    def by_code(self, code):
        """کد یکتاست (بدون حساسیت به بزرگ/کوچک‌نویسی)."""
        text = str(code or "").strip()
        if not text:
            return None
        with _connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM witness_samples WHERE LOWER(code)=LOWER(?)",
                               (text,)).fetchone()
        return dict(row) if row else None

    def by_barcode(self, barcode):
        """۱.۴۴.۰: اولین نمونه‌ای که «بارکد قطعهٔ» آن با این بارکد بخواند.

        مقایسه بدون حساسیت به فاصله/بزرگی حروف است (`normalize_barcode`)؛ اگر چند
        نمونه همان بارکد را داشته باشند، قدیمی‌ترین (کوچک‌ترین شناسه) برگردانده می‌شود
        — بارکد تکراری برای نمونه‌های شاهد مجاز است (خواست صاحب پروژه).
        """
        wanted = normalize_barcode(barcode)
        if not wanted:
            return None
        with _connect(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM witness_samples "
                                "WHERE TRIM(part_barcode) <> '' ORDER BY id").fetchall()
        for row in rows:
            if normalize_barcode(row["part_barcode"]) == wanted:
                return dict(row)
        return None

    def barcode_owner(self, barcode, sample_id=None):
        """اگر این بارکد مال **نمونهٔ دیگری** است، همان ردیف را برمی‌گرداند (هشدار در فرم).

        `sample_id` = ردیفی که همین حالا ویرایش می‌شود؛ خودش «مالک» حساب نمی‌شود.
        """
        wanted = normalize_barcode(barcode)
        if not wanted:
            return None
        with _connect(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM witness_samples "
                                "WHERE TRIM(part_barcode) <> '' ORDER BY id").fetchall()
        for row in rows:
            if normalize_barcode(row["part_barcode"]) != wanted:
                continue
            if sample_id not in (None, ""):
                try:
                    if int(row["id"]) == int(sample_id):
                        continue
                except (TypeError, ValueError):
                    pass
            return dict(row)
        return None

    # ------------------------------------------------------------ نوشتن
    def save(self, data):
        """ساخت یا به‌روزرسانی یک کد شاهد؛ خروجی: ok/message/created/sample."""
        try:
            row = clean(data)
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "sample": None}
        now = datetime.now().isoformat(timespec="seconds")
        # ۱.۴۲.۵: اگر رابط «شناسه» نداشته باشد، ردیف با «کدِ انتخاب‌شده» پیدا می‌شود
        # (درخواست صاحب پروژه: ویرایش همیشه کار کند، حتی وقتی شناسه به رابط نرسیده است)
        reference = data.get("sample_code") if isinstance(data, dict) else ""
        target = self.find(row["id"], reference)
        if target is not None:
            row["id"] = int(target["id"])
        for flag in ("print_on_pass", "print_on_fail"):
            if flag not in data:
                row[flag] = _checkbox((target or {}).get(flag), 1)
        mode = str(data.get("render_mode", (target or {}).get("render_mode", "text")) or "text").lower()
        if mode not in ("text", "qr", "barcode"):
            return {"ok": False, "message": "نوع چاپ نامعتبر است.", "sample": None}
        try:
            copies = printing.parse_copies(data.get("copies", (target or {}).get("copies", 1)))
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "sample": None}
        import label_elements
        elements = label_elements.serialize_elements(data.get("elements", (target or {}).get("elements", "")))
        try:
            with _connect(self.db_path) as conn:
                if row["id"]:
                    exists = conn.execute("SELECT 1 FROM witness_samples WHERE id=?",
                                          (row["id"],)).fetchone()
                    if not exists:
                        return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
                    conflict = conn.execute(
                        "SELECT id FROM witness_samples WHERE LOWER(code)=LOWER(?) AND id<>?",
                        (row["code"], row["id"])).fetchone()
                    if conflict:
                        return {"ok": False,
                                "message": f"کد «{row['code']}» قبلاً ثبت شده است.",
                                "sample": None}
                    conn.execute(
                        "UPDATE witness_samples SET code=?, title=?, template=?, font_px=?, "
                        "offset_x_mm=?, offset_y_mm=?, part_barcode=?, style=?, "
                        "print_on_pass=?, print_on_fail=?, updated_at=? WHERE id=?",
                        (row["code"], row["title"], row["template"], row["font_px"],
                         row["offset_x_mm"], row["offset_y_mm"], row["part_barcode"],
                         row["style"], row["print_on_pass"], row["print_on_fail"],
                         now, row["id"]))
                    sample_id = row["id"]
                    created = False
                else:
                    conflict = conn.execute(
                        "SELECT id FROM witness_samples WHERE LOWER(code)=LOWER(?)",
                        (row["code"],)).fetchone()
                    if conflict:
                        return {"ok": False,
                                "message": f"کد «{row['code']}» قبلاً ثبت شده است.",
                                "sample": None}
                    cursor = conn.execute(
                        "INSERT INTO witness_samples(code, title, template, font_px, "
                        "offset_x_mm, offset_y_mm, part_barcode, style, print_on_pass, "
                        "print_on_fail, created_at, updated_at) "
                        "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (row["code"], row["title"], row["template"], row["font_px"],
                         row["offset_x_mm"], row["offset_y_mm"], row["part_barcode"],
                         row["style"], row["print_on_pass"], row["print_on_fail"], now, now))
                    sample_id = int(cursor.lastrowid)
                    created = True
                conn.execute("UPDATE witness_samples SET elements=?, render_mode=?, copies=? WHERE id=?", (elements, mode, copies, sample_id))
        except sqlite3.IntegrityError:
            return {"ok": False, "sample": None,
                    "message": f"کد «{row['code']}» قبلاً ثبت شده است — کدهای شاهد یکتا هستند."}
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"ذخیرهٔ کد شاهد ممکن نشد: {exc}", "sample": None}
        action = "ساخته" if created else "به‌روز"
        return {"ok": True, "created": created, "sample": self.get(sample_id),
                "message": f"برگهٔ شاهد «{row['code']}» {action} شد."}

    def update_offsets(self, sample_id=None, code="", x=None, y=None):
        """۱.۴۳.۰: فقط جایگاه (X/Y) همان ردیف را عوض می‌کند — بقیهٔ برگه دست نمی‌خورد."""
        sample = self.find(sample_id, code)
        if sample is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
        try:
            offset_x = f"{_number(x, printing.parse_offset):g}"
            offset_y = f"{_number(y, printing.parse_offset):g}"
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "sample": None}
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with _connect(self.db_path) as conn:
                conn.execute("UPDATE witness_samples SET offset_x_mm=?, offset_y_mm=?, "
                             "updated_at=? WHERE id=?",
                             (offset_x, offset_y, now, int(sample["id"])))
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"ثبت جایگاه ممکن نشد: {exc}", "sample": None}
        row = self.get(sample["id"])
        return {"ok": True, "sample": row,
                "message": f"جایگاه برگهٔ «{row['code']}» ثبت شد: "
                           f"X={offset_x}mm Y={offset_y}mm"}

    def update_font(self, sample_id=None, code="", font_px=None):
        """۱.۴۳.۱: فقط فونتِ برگهٔ همان ردیف را عوض می‌کند (بقیه دست نمی‌خورد).

        مقدار خالی = «خودکار» (همان قاعدهٔ فرم). ارقام فارسی پذیرفته می‌شود و مقدار
        نامعتبر با پیام روشن رد می‌شود، نه بازگشت بی‌صدا به پیش‌فرض.
        """
        sample = self.find(sample_id, code)
        if sample is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
        raw = str("" if font_px is None else font_px).strip()
        if raw:
            try:
                raw = str(printing.parse_font_px(raw))
            except (ValueError, TypeError) as exc:
                return {"ok": False, "message": f"فونت برگه: {exc}", "sample": None}
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with _connect(self.db_path) as conn:
                conn.execute("UPDATE witness_samples SET font_px=?, updated_at=? WHERE id=?",
                             (raw, now, int(sample["id"])))
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"ثبت فونت ممکن نشد: {exc}", "sample": None}
        row = self.get(sample["id"])
        return {"ok": True, "sample": row,
                "message": (f"فونت برگهٔ «{row['code']}» ثبت شد: {raw}px" if raw
                            else f"فونت برگهٔ «{row['code']}» روی «خودکار» گذاشته شد.")}

    def update_style(self, sample_id=None, code="", style=None):
        """۱.۴۵.۰: فقط سبکِ متنِ برگهٔ همان ردیف را عوض می‌کند (بقیه دست نمی‌خورد)."""
        sample = self.find(sample_id, code)
        if sample is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
        value = text_style.to_string(style)
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with _connect(self.db_path) as conn:
                conn.execute("UPDATE witness_samples SET style=?, updated_at=? WHERE id=?",
                             (value, now, int(sample["id"])))
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"ثبت سبک متن ممکن نشد: {exc}", "sample": None}
        row = self.get(sample["id"])
        return {"ok": True, "sample": row,
                "message": f"سبک متن برگهٔ «{row['code']}» ثبت شد: {text_style.label(value)}"}

    def update_barcode(self, sample_id=None, code="", barcode=None):
        """۱.۴۴.۰: فقط «بارکد قطعهٔ» همان ردیف را عوض می‌کند (خالی = حذف بارکد)."""
        sample = self.find(sample_id, code)
        if sample is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
        try:
            value = _barcode(barcode)
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "sample": None}
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with _connect(self.db_path) as conn:
                conn.execute("UPDATE witness_samples SET part_barcode=?, updated_at=? WHERE id=?",
                             (value, now, int(sample["id"])))
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"ثبت بارکد ممکن نشد: {exc}", "sample": None}
        row = self.get(sample["id"])
        return {"ok": True, "sample": row,
                "message": (f"بارکد قطعهٔ «{row['code']}» ثبت شد: {value}" if value
                            else f"بارکد قطعهٔ «{row['code']}» پاک شد.")}

    def next_code(self, code, suffix_start=None):
        """کد آزادِ بعدی برای کپی: «کد-۲»، «کد-۳»، …

        اگر خودِ مبدأ از قبل پسوندِ کپی دارد (`W-2` آنجا که `W` هم هست)، شماره ادامه
        پیدا می‌کند (`W-3`) تا کپیِ کپی هم خوانا بماند. ولی `W-100` یک کدِ کامل است
        (نه `W` با شمارهٔ ۱۰۰) و کپی‌اش `W-100-2` می‌شود — همان قاعدهٔ درخواست صاحب
        پروژه (`123222` → `123222-2`). یکتایی دیتابیس همیشه حفظ می‌شود.
        """
        text = str(code or "").strip() or "کپی"
        match = re.search(r"-(\d+)$", text)
        base_part = text[:match.start()] if match else text
        # پسوند عددی فقط وقتی «پسوند کپی» است که خودِ پایه هم کد شناخته‌شده‌ای باشد
        continues = bool(match) and base_part and self.by_code(base_part) is not None
        if continues:
            base, number = base_part, int(match.group(1)) + 1
        else:
            base, number = text, 2
        if suffix_start is not None:
            number = max(number, int(suffix_start))
        while number < 1000:
            candidate = f"{base}-{number}"
            if self.by_code(candidate) is None:
                return candidate[:CODE_MAX_LEN]
            number += 1
        raise ValueError("کد آزادی برای کپی پیدا نشد — چند کد را پاک کنید.")

    def update_render_mode(self, sample_id=None, code="", render_mode=None):
        if render_mode not in ("text", "qr", "barcode"):
            return {"ok": False, "message": "نوع چاپ نامعتبر است."}
        sample = self.find(sample_id, code)
        if not sample:
            return {"ok": False, "message": "این کد شاهد پیدا نشد."}
        with _connect(self.db_path) as conn:
            conn.execute("UPDATE witness_samples SET render_mode=?, updated_at=? WHERE id=?",
                         (render_mode, datetime.now().isoformat(timespec="seconds"), sample["id"]))
        return {"ok": True, "sample": self.get(sample["id"]), "message": "نوع چاپ ذخیره شد."}

    def update_copies(self, sample_id=None, code="", copies=1):
        try:
            value = printing.parse_copies(copies)
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        sample = self.find(sample_id, code)
        if not sample:
            return {"ok": False, "message": "این کد شاهد پیدا نشد."}
        with _connect(self.db_path) as conn:
            conn.execute("UPDATE witness_samples SET copies=?, updated_at=? WHERE id=?",
                         (value, datetime.now().isoformat(timespec="seconds"), sample["id"]))
        return {"ok": True, "sample": self.get(sample["id"]), "message": "تعداد چاپ ثبت شد."}

    def update_elements(self, sample_id=None, code="", elements=None):
        import label_elements
        sample = self.find(sample_id, code)
        if not sample:
            return {"ok": False, "message": "این کد شاهد پیدا نشد."}
        serialized = label_elements.serialize_elements(elements or [])
        with _connect(self.db_path) as conn:
            conn.execute("UPDATE witness_samples SET elements=? WHERE id=?", (serialized, sample["id"]))
        return {"ok": True, "sample": self.get(sample["id"]), "message": "چیدمان شاهد ذخیره شد."}

    def copy(self, sample_id=None, code="", new_code=None):
        """۱.۴۳.۰: یک کد شاهد را با همهٔ جزئیاتش کپی می‌کند (مبدأ دست نمی‌خورد)."""
        source = self.find(sample_id, code)
        if source is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
        try:
            target = (str(new_code or "").strip() or self.next_code(source["code"]))
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "sample": None}
        # «بارکد قطعه» کپی نمی‌شود: بارکد شناسهٔ همان قطعه است و دو نمونهٔ هم‌بارکد
        # فقط چاپِ خودکارِ مبهم می‌سازند؛ متن/فونت/جایگاه کپی می‌شوند.
        result = self.save({"code": target,
                            "title": source.get("title") or "",
                            "template": source.get("template") or "",
                            "font_px": source.get("font_px") or "",
                            "offset_x_mm": source.get("offset_x_mm") or "0",
                            "offset_y_mm": source.get("offset_y_mm") or "0",
                            "part_barcode": "",
                            "style": source.get("style") or "",
                            "elements": source.get("elements") or "",
                            "render_mode": source.get("render_mode") or "text",
                            "copies": source.get("copies", 1),
                            "print_on_pass": source.get("print_on_pass", 1),
                            "print_on_fail": source.get("print_on_fail", 1)})
        if not result.get("ok"):
            return result
        row = result.get("sample") or {}
        extra = (" — بارکد قطعه کپی نشد؛ اگر همین قطعه است، بارکدش را جدا وارد کنید."
                 if str(source.get("part_barcode") or "").strip() else "")
        return {"ok": True, "created": True, "source": source, "sample": row,
                "message": f"از «{source['code']}» کپی ساخته شد — کد تازه: «{row.get('code', target)}» "
                           f"(قابل ویرایش){extra}"}

    def delete(self, sample_id=None, code=""):
        """حذف یک کد شاهد (بازگشت‌ناپذیر — فقط خودِ همان ردیف)."""
        sample = self.find(sample_id, code)
        if sample is None:
            return {"ok": False, "message": "این کد شاهد پیدا نشد.", "sample": None}
        try:
            with _connect(self.db_path) as conn:
                conn.execute("DELETE FROM witness_samples WHERE id=?", (sample["id"],))
        except sqlite3.Error as exc:
            return {"ok": False, "message": f"حذف ممکن نشد: {exc}", "sample": None}
        return {"ok": True, "sample": sample, "message": f"کد شاهد «{sample['code']}» حذف شد."}
