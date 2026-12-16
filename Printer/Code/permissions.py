# -------------------------------------------------------------------
# Project: ICT Printer
# Module: سطوح دسترسی — فهرست مجوزها، پیش‌فرض نقش‌ها و تبدیل‌ها (منبع واحد)
# Version: 1.48.0
# -------------------------------------------------------------------
"""منبع واحد «سطح دسترسی» کاربران (قانون ۴ — ماژولار).

مدل: **نقش + مجوزهای ریز**
- `admin` همیشه همهٔ مجوزها را دارد (قابل محدودشدن نیست؛ محافظت از قفل‌شدن برنامه).
- `operator` فقط مجوزهایی را دارد که ادمین برایش تیک زده باشد.
- ذخیره‌سازی: یک ستون متنی در جدول `users` با کلیدهای جداشده با کاما.

این فایل هیچ وابستگی‌ای به tkinter/دیتابیس ندارد تا تست‌پذیر و سبک بماند.
"""

# (کلید، برچسب فارسی) — ترتیب همین است که در پنجرهٔ کاربران دیده می‌شود
CATALOG = (
    ("print", "چاپ و چاپ تست"),
    ("preview", "پیش‌نمایش جایگاه"),
    ("printer", "انتخاب پرینتر"),
    ("folder", "انتخاب پوشهٔ گزارش‌ها"),
    ("templates", "ویرایش متن PASS/FAIL"),
    ("witness", "نمونه‌های شاهد"),
    ("settings", "تنظیمات برنامه"),
    ("driver_settings", "تنظیمات درایور پرینتر"),
    ("guide", "راهنما"),
    ("history", "تاریخچهٔ چاپ"),
    ("export_csv", "خروجی CSV تاریخچه"),
    ("manage_users", "مدیریت کاربران"),
    ("manage_users_dedup", "تغییر تشخیص تکرار کاربران"),
    ("view_codes", "دیدن کد کاربران"),
)

KEYS = tuple(key for key, _label in CATALOG)
LABELS = dict(CATALOG)
ALL = frozenset(KEYS)

# پیش‌فرض اپراتور (۱.۶۶.۵۴، درخواست صاحب پروژه): فقط دیدن — «چاپ» دیگر
# پیش‌فرض نیست؛ ادمین می‌تواند چاپ/پیش‌نمایش/راهنما را جداگانه به فرد بدهد.
DEFAULT_OPERATOR = ("history", "view_codes")

# نقش‌های برنامه (ترتیب = ترتیب نمایش در کمبوباکس). از ۱.۳۲.۰ سه نقش تازه اضافه شد.
ROLES = ("admin", "operator", "maintenance", "network", "quality")
ROLE_LABELS = {
    "admin": "ادمین",
    "operator": "اپراتور",
    "maintenance": "تعمیرات",
    "network": "نت",
    "quality": "کیفیت",
}
# فقط «اپراتور» پیش‌فرض دارد؛ نقش‌های تازه با هیچ مجوزی شروع می‌شوند (ادمین تیک می‌زند)
PRESET_ROLES = ("admin", "operator")


def label(key):
    """برچسب فارسی مجوز (برای UI)."""
    return LABELS.get(key, key)


def normalize(values):
    """مجوزها را به ترتیب استاندارد و بدون تکرار/ناشناس برمی‌گرداند."""
    chosen = set()
    for value in values or ():
        text = str(value or "").strip()
        if text:
            chosen.add(text)
    return tuple(key for key in KEYS if key in chosen)


def unknown(values):
    """کلیدهای ناشناخته (برای پیام خطا هنگام ذخیره)."""
    return [str(v).strip() for v in (values or ()) if str(v).strip() not in ALL]


def parse(text):
    """متن ذخیره‌شده در دیتابیس → تاپل مجوزها."""
    return normalize(str(text or "").replace(";", ",").split(","))


def serialize(values):
    """تاپل/فهرست مجوزها → متن ذخیره‌شدنی در دیتابیس."""
    return ",".join(normalize(values))


def role_label(role):
    """برچسب فارسی نقش."""
    return ROLE_LABELS.get(role, role or "")


def defaults_for(role):
    """مجوزهای پیش‌فرض هر نقش.

    admin = همه · operator = پیش‌فرض تاریخی · نقش‌های تازه (تعمیرات/نت/کیفیت) = هیچ
    （ادمین خودش تیک می‌زند تا هیچ دسترسی‌ای ناخواسته داده نشود).
    """
    if role == "admin":
        return tuple(KEYS)
    if role == "operator":
        return tuple(DEFAULT_OPERATOR)
    return ()


def effective(role, raw=None):
    """مجموعهٔ مجوزهای مؤثر.

    role: یکی از ``ROLES`` (admin/operator/maintenance/network/quality)
    raw : مقدار ذخیره‌شده (None = پیش‌فرض نقش · '' = هیچ مجوزی)
    """
    if role == "admin":
        return ALL
    if raw is None:
        return frozenset(defaults_for(role))
    if isinstance(raw, str):
        return frozenset(parse(raw))
    return frozenset(normalize(raw))


def summary(values, limit=None):
    """خلاصهٔ فارسی مجوزها برای نمایش در جدول («چاپ و چاپ تست، تاریخچه…»)."""
    labels = [label(key) for key in normalize(values)]
    if limit and len(labels) > limit:
        return "، ".join(labels[:limit]) + f" و {len(labels) - limit} مورد دیگر"
    return "، ".join(labels) if labels else "—"
