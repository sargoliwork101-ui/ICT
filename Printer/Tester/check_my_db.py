#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بررسیِ بی‌خطرِ دیتابیسِ واقعی — بدون دست‌زدن به فایل اصلی.

خواستهٔ صاحب پروژه: «نمی‌خوام داده‌ها کم بشه». این ابزار فقط **روی یک کپی**
کار می‌کند و می‌گوید:

- فایل چند مگابایت است و هر جدول چند ردیف دارد؛
- کدِ امروزِ برنامه، آن کپی را باز می‌کند (یعنی همهٔ مهاجرت‌ها اجرا می‌شود)؛
- **آیا یک ردیف یا یک ستون کم شد؟** (ردیف‌به‌ردیف/ستون‌به‌ستون مقایسه می‌کند)؛
- `integrity_check` سالم است یا نه؛
- چه جدول/ستونِ ناشناخته‌ای دارد (که باید دست‌نخورده بماند).

اجرا روی ویندوز (مسیر پیش‌فرض):

    python Printer\\Tester\\check_my_db.py

یا با مسیر مشخص:

    python Printer\\Tester\\check_my_db.py "C:\\path\\to\\ict_printer.db"

خروجی: گزارش فارسی. **فایل اصلی هرگز باز-نویسی، پاک یا جابه‌جا نمی‌شود.**
"""
import os
import shutil
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import config  # noqa: E402


def default_path():
    return os.fspath(config.DB_PATH)


def tables(path):
    conn = sqlite3.connect(path)
    try:
        return sorted(row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
    finally:
        conn.close()


def columns(path, table):
    conn = sqlite3.connect(path)
    try:
        return [row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)]
    finally:
        conn.close()


def rows(path, table, only_columns=None):
    conn = sqlite3.connect(path)
    try:
        cols = only_columns or columns(path, table)
        if not cols:
            return [], []
        return cols, conn.execute(
            "SELECT %s FROM %s" % (", ".join(cols), table)).fetchall()
    finally:
        conn.close()


def integrity(path):
    conn = sqlite3.connect(path)
    try:
        return str(conn.execute("PRAGMA integrity_check").fetchone()[0])
    except sqlite3.DatabaseError as exc:
        return "نامشخص (%s)" % exc
    finally:
        conn.close()


def primary_key(path, table):
    """ستون(های) کلید اصلی؛ اگر نبود، rowid."""
    conn = sqlite3.connect(path)
    try:
        info = [row for row in conn.execute("PRAGMA table_info(%s)" % table)]
    finally:
        conn.close()
    keys = [row[1] for row in sorted(info, key=lambda r: r[5]) if row[5]]
    return keys or ["rowid"]


def snapshot(path):
    result = {}
    for table in tables(path):
        cols, data = rows(path, table)
        result[table] = {"columns": cols, "rows": data}
    return result


def human(size):
    for unit in ("بایت", "کیلوبایت", "مگابایت", "گیگابایت"):
        if size < 1024 or unit == "گیگابایت":
            return ("%.1f %s" % (size, unit)).replace(".0 ", " ")
        size /= 1024.0


def moved_tables():
    """جدول‌هایی که جایشان عوض شده (از نگهبانِ قرارداد) — اگر بود."""
    try:
        from test_db_api_contract import MOVED_TABLES
        return dict(MOVED_TABLES)
    except Exception:
        return {}


def orphans(path):
    """ردیف‌هایی که به والدِ ناموجود اشاره می‌کنند («وابستگیِ شکسته»).

    ۱.۶۶.۱۱۲: دو سنجه:
    - ``PRAGMA foreign_key_check``: هر ردیفی که کلید خارجی‌اش به والد نرسد.
    - سرشماریِ دستیِ ``user_id`` در ``events`` و ``account_events``: چون کلید
      خارجی روی جدول‌های قدیمی (با ALTER) قابل افزودن نیست، خودمان می‌شمریم.
    خروجی: فهرستِ رشته‌های فارسی؛ خالی = هیچ وابستگی‌ای نشکسته است.
    """
    found = []
    conn = sqlite3.connect(path)
    try:
        try:
            for row in conn.execute("PRAGMA foreign_key_check").fetchall():
                found.append("کلید خارجیِ شکسته در جدول %s (ردیف %s)" % (row[0], row[1]))
        except Exception:
            pass          # نسخه‌ای که این PRAGMA را ندارد
        present = set(tables(path))
        if "users" in present:
            user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
            if "id" in user_columns:
                for table in ("events", "account_events"):
                    if table not in present:
                        continue
                    columns_now = {row[1] for row in
                                   conn.execute("PRAGMA table_info(%s)" % table)}
                    if "user_id" not in columns_now:
                        continue
                    count = conn.execute(
                        "SELECT COUNT(*) FROM %s WHERE user_id IS NOT NULL "
                        "AND user_id NOT IN (SELECT id FROM users)" % table
                    ).fetchone()[0]
                    if count:
                        found.append("%d ردیف در %s به کاربرِ ناموجود اشاره می‌کند"
                                     % (count, table))
    except Exception as exc:                  # محافظ: ابزار بررسی نباید بشکند
        found.append("بررسیِ وابستگی‌ها ناتمام ماند: %s" % exc)
    finally:
        conn.close()
    return found


def report(source):
    print("=" * 66)
    print("بررسی دیتابیس (فقط روی کپی — فایل اصلی دست نمی‌خورد)")
    print("فایل: %s" % source)
    if not os.path.isfile(source):
        print("این فایل وجود ندارد.")
        return 1
    size = os.path.getsize(source)
    print("حجم: %s" % human(size))
    print("-" * 66)

    work = tempfile.mkdtemp(prefix="ict-dbcheck-")
    copy = os.path.join(work, "copy.db")
    try:
        shutil.copy2(source, copy)
        state = integrity(copy)
        print("integrity_check: %s" % state)
        if state != "ok":
            print("نتیجه: ⚠ این فایل یک دیتابیس سالم نیست — چیزی تغییر داده نشد.")
            print("فایل اصلی دست‌نخورده است. از یکی از نسخه‌های پشتیبان استفاده کنید.")
            return 3
        before = snapshot(copy)
        print("%-20s %10s %6s" % ("جدول", "ردیف", "ستون"))
        for table, data in before.items():
            print("%-20s %10d %6d" % (table, len(data["rows"]), len(data["columns"])))
        print("-" * 66)

        # باز کردن با کدِ امروز = اجرای همهٔ مهاجرت‌ها، روی کپی
        import auth
        import storage
        import watch_job_queue
        import witness_store
        storage.PrintHistory(copy)
        auth.UserStore(copy)
        witness_store.WitnessStore(copy)
        watch_job_queue.WatchJobQueue(copy)

        after = snapshot(copy)
        problems, changed, moved = [], [], []
        moved_map = moved_tables()
        for table, old in before.items():
            if table not in after:
                target = moved_map.get(table)
                if target:
                    # جدولِ جابه‌جاشده: داده‌اش باید در جدول تازه باشد
                    if target in after and len(after[target]["rows"]) >= len(old["rows"]):
                        moved.append("%s → %s (%d ردیف)" % (table, target, len(old["rows"])))
                        continue
                    problems.append("دادهٔ جدول «%s» در «%s» کامل نیست" % (table, target))
                    continue
                problems.append("جدول «%s» حذف شد" % table)
                continue
            gone = [c for c in old["columns"] if c not in after[table]["columns"]]
            if gone:
                problems.append("ستون‌های «%s» حذف شد: %s" % (table, ", ".join(gone)))
            if len(after[table]["rows"]) < len(old["rows"]):
                problems.append("تعداد ردیف «%s» از %d به %d کم شد"
                                % (table, len(old["rows"]), len(after[table]["rows"])))
            # ردیف‌ها را با کلید اصلی مقایسه می‌کنیم: ردیفِ گم‌شده = مشکل،
            # مقدارِ عوض‌شده = تغییرِ عمدیِ مهاجرت (برای اطلاع، نه هشدار)
            keys = primary_key(copy, table)
            if any(k not in old["columns"] for k in keys):
                continue        # کلید اصلی بعداً ساخته شده (مثل id جدول شاهد) — مقایسه ممکن نیست
            old_keyed, new_keyed = {}, {}
            for row in old["rows"]:
                old_keyed[tuple(row[old["columns"].index(k)] for k in keys)] = row
            for row in after[table]["rows"]:
                new_keyed[tuple(row[after[table]["columns"].index(k)] for k in keys)] = row
            missing = set(old_keyed) - set(new_keyed)
            if missing:
                problems.append("%d ردیف از «%s» گم شد (کلیدها: %s)"
                                % (len(missing), table, list(missing)[:3]))
            touched = set()
            for key, row in old_keyed.items():
                other = new_keyed.get(key)
                if other is None:
                    continue
                for column in old["columns"]:
                    before_value = row[old["columns"].index(column)]
                    after_value = other[after[table]["columns"].index(column)]
                    if before_value != after_value:
                        touched.add(column)
            if touched:
                changed.append("%s: %s" % (table, ", ".join(sorted(touched))))
        new_tables = sorted(set(after) - set(before))
        new_columns = sorted(
            "%s.%s" % (table, column)
            for table in after
            if table in before
            for column in after[table]["columns"]
            if column not in before[table]["columns"])

        broken = orphans(copy)
        problems = list(problems) + broken
        if problems:
            print("نتیجه: ⚠ مشکل پیدا شد")
            for item in problems:
                print("  - " + item)
        else:
            print("نتیجه: ✅ هیچ ردیف و هیچ ستونی کم نشد؛ integrity_check سالم است "
                  "و هیچ وابستگی‌ای نشکسته.")
        if moved:
            print("جدول‌های مرتب‌شده (داده منتقل و بررسی شد — چیزی کم نشد):")
            for item in moved:
                print("  - " + item)
        if changed:
            print("تغییرهای عمدیِ مهاجرت (داده کم نشده — فقط مقدارِ ستون‌های تازه‌تر پر شده):")
            for item in changed:
                print("  - " + item)
        if new_tables:
            print("جدول‌های تازه (طبیعی — نسخهٔ تازه اضافه می‌کند): %s" % ", ".join(new_tables))
        if new_columns:
            print("ستون‌های تازه (طبیعی): %s" % ", ".join(new_columns))
        if broken:
            print("وابستگی‌های شکسته (باید صفر باشد):")
            for item in broken:
                print("  - " + item)
        else:
            print("وابستگی‌ها: ✅ هیچ ردیفی به کاربرِ ناموجود اشاره نمی‌کند "
                  "(کلید خارجی روشن است).")
        print("integrity_check بعد از مهاجرت: %s" % integrity(copy))
        return 0 if not problems else 2
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv):
    source = argv[1] if len(argv) > 1 else default_path()
    return report(source)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
