#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نگهبانِ نمایش — «عملکرد، منطق و ظاهر نباید عوض شود».

خواستهٔ صاحب پروژه (۱.۶۶.۱۱۰): «ظاهر فعلی و داده‌هایی که نشون می‌دی نمی‌خوام بهم بریزه ·
عملکرد، منطق و ظاهر اصلاً نباید تغییر کنه · فقط باید دیتابیس رو بهینه کنیم».

روش کار: یک دیتابیس با دادهٔ **ثابت و قابل‌تکرار** ساخته می‌شود، بعد خروجیِ **همهٔ
تابع‌های خواندنی** که هر چیزی را در برنامه نشان می‌دهند (تاریخچه، آمار، پروندهٔ کاربر،
خطاها، کاربران، لاگ ورود، شاهدها، صف) به فایلِ مرجع
`Printer/Tester/fixtures/read_api_snapshot.json` مقایسه می‌شود.

هر بهینه‌سازی‌ای که حتی یک عدد یا یک ردیفِ نمایشی را عوض کند، این تست را قرمز می‌کند.
اگر تغییر **عمدی** باشد، باید مرجع را با `ICT_REGEN_SNAPSHOT=1` از نو ساخت و تفاوتش را
در همان پوش توضیح داد.

اجرا:  python3 Printer/Tester/test_db_read_api_unchanged.py -v
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.abspath(os.path.join(HERE, "..", "Code"))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import auth            # noqa: E402
import storage         # noqa: E402
import watch_job_queue  # noqa: E402
import witness_store    # noqa: E402

SNAPSHOT = os.path.join(HERE, "fixtures", "read_api_snapshot.json")


def _rows(conn, sql, params=()):
    conn.row_factory = sqlite3.Row
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def build_dataset(path):
    """دادهٔ ثابت: هیچ چیزی به «الان» وابسته نیست (تاریخ‌ها قفل‌اند)."""
    # ۱) ساخت ساختار با خودِ برنامه
    history = storage.PrintHistory(path)
    users = auth.UserStore(path)
    witness_store.WitnessStore(path)
    watch_job_queue.WatchJobQueue(path)

    def _line(step, board, kind, device, ideal, ch_p, ch_n, lc, std, t_p, t_n, meas,
              error_pct, result):
        return {"step": step, "board": board, "type": kind, "device": device,
                "ideal": ideal, "ch_p": ch_p, "ch_n": ch_n, "lc": lc, "std": std,
                "t_p": t_p, "t_n": t_n, "meas": meas, "error_pct": error_pct,
                "result": result}

    # ۲) جدول‌های ساده با SQL مستقیم (تاریخ‌های ثابت)
    conn = sqlite3.connect(path)
    try:
        conn.execute("DELETE FROM users")
        conn.executemany(
            "INSERT INTO users(username, salt, hash, role, code, permissions, dedup_parts,"
            " dup_quota_daily, created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            [("admin", "aa", "bb", "admin", "A1", "history,print,settings",
              "serial,date,time", 0, "2026-01-01 08:00:00"),
             ("operator", "cc", "dd", "operator", "O1", "history", "serial,date,time",
              3, "2026-01-01 08:05:00"),
             ("quality1", "ee", "ff", "quality", "Q1", "", "", 0, "2026-01-02 09:00:00")])
        events = [
            ("SN-1|01/05/26|08:00:00", "Board_1.txt", "PASS", "printed", "POSTEK C168 300s",
             "چاپ PASS", "2026-01-05 08:00:00", "admin", "SN-1"),
            ("SN-2|01/06/26|09:00:00", "Board_2.txt", "FAIL", "printed", "POSTEK C168 300s",
             "", "2026-01-06 09:00:00", "operator", "SN-2"),
            ("W-1", "Board_3.txt", "PASS", "witness", "POSTEK C168 300s", "شاهد",
             "2026-01-07 10:00:00", "admin", ""),
            ("SN-1|01/05/26|08:00:00", "Board_1.txt", "PASS", "duplicate", "POSTEK C168 300s",
             "تکراری", "2026-01-08 11:00:00", "operator", "SN-1"),
            ("SN-3", "Board_4.txt", "FAIL", "failed", "POSTEK C168 300s", "کاغذ تمام شد",
             "2026-02-01 12:00:00", "operator", "SN-3"),
            ("SN-4", "Board_5.txt", "PASS", "error", "POSTEK C168 300s", "خطای درایور",
             "2026-02-10 13:00:00", "admin", "SN-4"),
        ]
        conn.executemany(
            "INSERT INTO events(unique_id, filename, status, result, printer, detail,"
            " created_at, user, serial, printed) VALUES(?,?,?,?,?,?,?,?,?,?)",
            [row + ((1 if row[3] in ("printed", "witness") else 0),) for row in events])
        conn.executemany(
            "INSERT INTO printed_ids(unique_id, printed_at, printer, status, filename)"
            " VALUES(?,?,?,?,?)",
            [("g:serial:SN-1", "2026-01-05 08:00:00", "POSTEK C168 300s", "PASS", "Board_1.txt"),
             ("g:datetime:01/05/26 08:00:00", "2026-01-05 08:00:00", "POSTEK C168 300s",
              "PASS", "Board_1.txt"),
             ("g:filename:Board_2.txt", "2026-01-06 09:00:00", "POSTEK C168 300s",
              "FAIL", "Board_2.txt")])
        conn.commit()
    finally:
        conn.close()

    # ۳) گزارش خرابی از مسیر واقعیِ نوشتن (سربرگ + خط)
    history.record_fail_lines(
        {"filename": "Board_2.txt", "serial": "SN-2", "date": "01/06/26",
         "time": "09:00:00", "source_folder": "D:/reports"},
        [_line("1", "B3", "resistor", "R1", "10K", "1.20", "-0.40", "0.80", "10%",
               "25.0", "-5.0", "9.81K", "1.9", "FAIL"),
         _line("2", "B3", "capacitor", "C7", "100n", "0.10", "-0.05", "0.02", "5%",
               "24.0", "-4.0", "104n", "4.0", "PASS")])
    history.record_fail_lines(
        {"filename": "Board_4.txt", "serial": "SN-3", "date": "02/01/26",
         "time": "12:00:00", "source_folder": "D:/reports"},
        [_line("5", "B7", "diode", "D2", "0.7V", "0.71", "-0.02", "0.01", "2%",
               "26.0", "-6.0", "0.69V", "-1.4", "FAIL")])

    # ۴) لاگ ورود، شاهدها، صف و تنظیمات
    conn = sqlite3.connect(path)
    try:
        conn.executemany(
            "INSERT INTO account_events(username, action, actor, detail, created_at)"
            " VALUES(?,?,?,?,?)",
            [("admin", "login_ok", "", "", "2026-01-01 08:00:00"),
             ("operator", "login_fail", "", "wrong_password", "2026-01-02 09:30:00"),
             ("admin", "user_created", "admin", "operator", "2026-01-02 09:40:00"),
             ("quality1", "login_ok", "", "", "2026-02-03 10:00:00")])
        conn.executemany(
            "INSERT INTO witness_samples(id, code, title, template, font_px, offset_x_mm,"
            " offset_y_mm, part_barcode, created_at, updated_at, style, print_on_pass,"
            " print_on_fail, elements, render_mode, copies)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(1, "W-1", "نمونهٔ خط ۲", "کد {code}\nتاریخ {date}", "12", "0.5", "-0.5",
              "BC-1", "2026-01-01 08:00:00", "2026-01-01 08:00:00", "bold", 1, 1, "", "text", 1),
             (2, "W-2", "", "متن ساده", "", "0", "0", "", "2026-01-02 09:00:00",
              "2026-01-02 09:00:00", "", 1, 0, "", "qr", 2)])
        conn.executemany(
            "INSERT INTO watch_jobs(watch_root, path, signature, state, claim_token, detail,"
            " created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
            [("D:/watch", "D:/watch/a.txt", "sig-1", "pending", None, "",
              "2026-01-05 08:00:00", "2026-01-05 08:00:00"),
             ("D:/watch", "D:/watch/b.txt", "sig-2", "uncertain", None, "برق رفت",
              "2026-01-06 09:00:00", "2026-01-06 09:00:00")])
        conn.execute("DELETE FROM kv")
        conn.executemany("INSERT INTO kv(key, value) VALUES(?,?)",
                         [("printer", "POSTEK C168 300s"), ("paper_w_mm", "40"),
                          ("paper_h_mm", "30"), ("period_days", "7"),
                          ("last_login_user", "operator")])
        conn.commit()
    finally:
        conn.close()
    return history, users



def collect(path):
    """خروجی همهٔ توابع خواندنی که چیزی را در برنامه نشان می‌دهند."""
    history, users = build_dataset(path)
    witness = witness_store.WitnessStore(path)
    queue = watch_job_queue.WatchJobQueue(path)
    data = {
        "history": history.history(limit=50),
        "history_search": history.history(limit=50, search="Board_2"),
        "history_days": history.history(limit=50, days=365),
        "stats": history.stats(),
        "stats_since": history.stats(since="2026-02-01"),
        "stats_days": history.stats(days=365),
        "user_profile_admin": history.user_profile("admin"),
        "user_profile_operator": history.user_profile("operator"),
        "failed_items": history.failed_items(),
        "fail_lines": history.fail_lines_for_serial("SN-2"),
        "fail_lines_unique": history.unique_fail_lines_for_serial("SN-2"),
        "serial_history": history.history_for_serial("SN-1"),
        "is_duplicate_serial": history.is_duplicate("x", keys=("serial",)),
        "is_printed": history.is_printed("g:serial:SN-1"),
        "period_days": history.period_days(),
        "kv_printer": history.get_kv("printer"),
        "users_detailed": users.list_users_detailed(),
        "users_plain": users.list_users(),
        "user_admin": users.get_user("admin"),
        "permissions_operator": sorted(users.permissions_for("operator")),
        "dedup_admin": users.dedup_parts_for("admin"),
        "dedup_global": users.dedup_parts_global(),
        "last_login_admin": users.last_login("admin"),
        "count_admins": users.count_admins(),
        "events_log": users.list_events(limit=20),
        "events_log_admin": users.list_events(limit=20, username="admin"),
        "events_log_search": users.list_events(limit=20, search="login"),
        "count_events": users.count_events(),
        "count_events_admin": users.count_events(username="admin"),
        "action_counts": users.action_counts(),
        "witness_list": witness.list(),
        "witness_by_code": witness.by_code("W-1"),
        "witness_count": witness.count(),
        "queue_counts": queue.counts(),
        "queue_uncertain": queue.list_uncertain(),
    }
    return data


class TestReadApiUnchanged(unittest.TestCase):
    """هیچ عدد/ردیفِ نمایشی عوض نشده است."""

    def test_displayed_data_matches_reference(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "ict_printer.db")
            current = collect(path)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        payload = json.loads(json.dumps(current, ensure_ascii=False, default=str))
        if os.environ.get("ICT_REGEN_SNAPSHOT") == "1":
            os.makedirs(os.path.dirname(SNAPSHOT), exist_ok=True)
            with open(SNAPSHOT, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=1, sort_keys=True)
            self.skipTest("مرجع از نو ساخته شد (ICT_REGEN_SNAPSHOT=1)")

        self.assertTrue(os.path.isfile(SNAPSHOT),
                        "فایل مرجع نیست؛ با ICT_REGEN_SNAPSHOT=1 بسازید: " + SNAPSHOT)
        with open(SNAPSHOT, encoding="utf-8") as handle:
            expected = json.load(handle)

        self.assertEqual(sorted(payload), sorted(expected),
                         "فهرست خروجی‌های نمایشی عوض شد")
        # ۱.۶۶.۱۱۸ (اصلاحِ شکنندگیِ تست): «since» در «stats_days» نیمه‌شبِ
        # **امروز** است، پس تاریخش با هر روز عوض می‌شود و در فایل مرجع
        # نمی‌ماند. به‌جای تاریخِ ثابت، خودِ قاعده سنجیده می‌شود
        # («نیمه‌شبِ امروز»)، بعد از مقایسه حذف می‌شود تا مرجع تاریخ‌پروف بماند.
        # «recent_days» در پروندهٔ کاربر، هفت روزِ آخرِ **نسبت به امروز** است،
        # پس تاریخ‌هایش هر روز جلو می‌رود. جای مقایسهٔ تاریخِ مطلق، جایگاه‌ها
        # مقایسه می‌شوند و تاریخ‌های واقعی جداگانه سنجیده می‌شوند (۱.۶۶.۱۱۸).
        def _flatten_recent_days(document):
            for key, value in document.items():
                if "user_profile" not in key or not isinstance(value, dict):
                    continue
                days = value.get("recent_days")
                if not isinstance(days, list):
                    continue
                for index, item in enumerate(days):
                    if isinstance(item, dict) and "date" in item:
                        item["date"] = "D-%02d" % index

        today = datetime.now().date()
        for key in ("user_profile_admin", "user_profile_operator"):
            profile = payload.get(key)
            if not isinstance(profile, dict):
                continue
            days = profile.get("recent_days")
            if not isinstance(days, list) or not days:
                continue
            dates = [item.get("date") for item in days if isinstance(item, dict)]
            expected_dates = [(today - timedelta(days=step)).isoformat()
                              for step in range(len(dates) - 1, -1, -1)]
            self.assertEqual(dates, expected_dates,
                             "هفت روزِ آخرِ پرونده باید به امروز ختم شود")
        _flatten_recent_days(payload)
        _flatten_recent_days(expected)

        if isinstance(payload.get("stats_days"), dict):
            midnight = datetime.now().replace(hour=0, minute=0, second=0,
                                              microsecond=0)
            self.assertEqual(payload["stats_days"].get("since"),
                             midnight.isoformat(timespec="seconds"),
                             "«since» باید نیمه‌شبِ امروز باشد")
            payload["stats_days"].pop("since", None)
            if isinstance(expected.get("stats_days"), dict):
                expected["stats_days"].pop("since", None)
        for key in expected:
            self.assertEqual(payload[key], expected[key],
                             "خروجی «%s» عوض شد — نمایش نباید تغییر کند" % key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
