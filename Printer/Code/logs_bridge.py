# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل لاگ ورود/رویدادهای حساب و آمار چاپ برای رابط HTML — بدون tkinter
# Version: 1.48.0
# -------------------------------------------------------------------
"""همان چیزی که پنجرهٔ `login_log.py` نشان می‌داد: رویدادهای حساب از
`auth.UserStore.list_events` با جستجو، فیلتر نوع رویداد و «فقط خودم»، به‌همراه
تاریخ شمسی و برچسب فارسی رویداد (`auth.action_label`). آمار چاپ از
`storage.PrintHistory.stats` می‌آید.
"""
import auth
import jalali
import result_labels
import storage

DEFAULT_LIMIT = 500
MAX_LIMIT = 5000
ALL_ACTIONS_LABEL = "همهٔ رویدادها"


class LogsBridge:
    """نمای آمادهٔ نمایش از رویدادهای حساب."""

    def __init__(self, store, history, current_user=""):
        self.store = store
        self.history = history
        self.current_user = current_user or ""

    # ------------------------------------------------------------ کمکی
    @staticmethod
    def _limit(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return DEFAULT_LIMIT
        return max(1, min(number, MAX_LIMIT))

    @staticmethod
    def filters():
        """فهرست فیلتر نوع رویداد: «همه» + یک گزینه به ازای هر رویداد شناخته‌شده."""
        return [{"label": ALL_ACTIONS_LABEL, "value": ""}] + [
            {"label": auth.action_label(action), "value": action} for action in auth.ACTIONS]

    # ------------------------------------------------------------ رویدادها
    def login_events(self, search="", action="", only_me=False, limit=DEFAULT_LIMIT):
        query = str(search or "").strip()
        chosen = str(action or "")
        if chosen not in auth.ACTIONS:
            chosen = ""          # فیلتر ناشناخته نادیده گرفته می‌شود (نه خطا)
        rows = self.store.list_events(
            limit=self._limit(limit),
            username=self.current_user if (only_me and self.current_user) else None,
            search=query,
            actions=[chosen] if chosen else None)
        out = []
        for row in rows:
            item = dict(row)
            item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
            item["action_label"] = auth.action_label(row.get("action"))
            out.append(item)
        return {
            "ok": True,
            "message": "",
            "rows": out,
            "count": len(out),
            "query": query,
            "action": chosen,
            "only_me": bool(only_me),
            "filters": self.filters(),
        }

    # ------------------------------------------------------------ آمار
    def stats(self):
        days = self.history.period_days()
        return {"ok": True, "message": "",
                "stats": self.history.stats(days=days),
                "stats_period": {"days": days, "label": storage.period_label(days)}}

    # ------------------------------------------------------------ پروندهٔ کاربر
    def user_profile(self, username, days=None):
        """۱.۴۷.۰: «می‌خوام بتونم کاربر رو کامل ترک کنم» — یک کلیک روی لاگ.

        همه‌چیز از سرور خوانده می‌شود: چاپ‌های همین کاربر (PASS/FAIL/شاهد/ناموفق/
        تکراری)، شناسه‌های یکتا، پرینترها، اولین/آخرین فعالیت، نمودار روزهای اخیر،
        و همهٔ رویدادهای حساب او (ورود موفق/ناموفق/خروج/تغییر رمز/تغییر کاربر).
        """
        name = str(username or "").strip()
        if not name:
            return {"ok": False, "message": "اول یک کاربر را از لاگ انتخاب کنید."}
        days = self.history.period_days() if days is None else storage.normalize_period(days)
        since = storage.period_since(days)
        user = None
        try:
            user = self.store.get_user(name)
        except Exception:
            user = None
        prints = self.history.user_profile(name, since=since)
        account_rows = self.store.list_events(limit=5000, username=name)
        actions = {}
        for row in account_rows:
            key = str(row.get("action") or "")
            actions[key] = actions.get(key, 0) + 1
        last_login = ""
        for row in account_rows:
            if row.get("action") == "login_ok":
                last_login = row.get("created_at") or ""
                break
        recent_account = []
        for row in account_rows[:12]:
            item = dict(row)
            item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
            item["action_label"] = auth.action_label(row.get("action"))
            recent_account.append(item)
        recent_prints = []
        for row in prints.get("recent", []):
            item = dict(row)
            item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
            info = result_labels.item(row.get("result"))
            item["result_label"] = info["label"] or (row.get("result") or "")
            item["result_tone"] = info["tone"]
            recent_prints.append(item)
        identity = {
            "username": name,
            "role": (user or {}).get("role", ""),
            "role_label": auth.role_label((user or {}).get("role", "")),
            "code": (user or {}).get("code", ""),
            "permissions": list((user or {}).get("permissions", []) or []),
            "created_at_text": jalali.format_datetime((user or {}).get("created_at")),
            "last_login_text": jalali.format_datetime(last_login) if last_login else "—",
            "exists": user is not None,
        }
        return {
            "ok": True,
            "message": "",
            "user": identity,
            "prints": prints,
            "account": {"actions": actions,
                        "logins": actions.get("login_ok", 0),
                        "failed_logins": actions.get("login_fail", 0),
                        "logouts": actions.get("logout", 0),
                        "password_changes": actions.get("password_change", 0),
                        "total": len(account_rows),
                        "recent": recent_account},
            "prints_recent": recent_prints,
            "period": {"days": days, "label": storage.period_label(days)},
        }

    def clear(self):
        """۱.۵۱.۰: پاک‌کردن کامل لاگ رویدادهای حساب (فقط ادمین)."""
        try:
            removed = self.store.clear_events()
        except Exception as exc:
            return {"ok": False, "message": f"پاک‌کردن لاگ ناموفق بود: {exc}"}
        return {"ok": True, "removed": removed, "message": f"لاگ رویدادها پاک شد ({removed} ردیف)."}
