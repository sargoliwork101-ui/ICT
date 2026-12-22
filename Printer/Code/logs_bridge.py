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
import users_policy
import jalali
import result_labels
import storage

DEFAULT_LIMIT = 500
PROFILE_RECENT_LIMIT = 2000
ALL_ACTIONS_LABEL = "همهٔ رویدادها"
_FA_AR_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _norm_search(text):
    return str(text or "").translate(_FA_AR_DIGITS).strip().lower()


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
        return max(1, number)

    @staticmethod
    def filters():
        """فهرست فیلتر نوع رویداد: «همه» + یک گزینه به ازای هر رویداد شناخته‌شده."""
        return [{"label": ALL_ACTIONS_LABEL, "value": ""}] + [
            {"label": auth.action_label(action), "value": action} for action in auth.ACTIONS]

    # ------------------------------------------------------------ رویدادها
    def login_events(self, search="", action="", only_me=False, limit=DEFAULT_LIMIT, offset=0):
        query = str(search or "").strip()
        needle = _norm_search(query)
        chosen = str(action or "")
        if chosen not in auth.ACTIONS:
            chosen = ""          # فیلتر ناشناخته نادیده گرفته می‌شود (نه خطا)
        page_size = self._limit(limit)
        try:
            start = max(0, int(offset or 0))
        except (TypeError, ValueError):
            start = 0
        user_filter = self.current_user if (only_me and self.current_user) else None
        action_filter = [chosen] if chosen else None
        if needle:
            # جستجو و فیلتر روی کل داده‌ها انجام می‌شود (بدون سقف ۵۰۰۰) و خروجی صفحه‌بندی می‌شود.
            rows = self.store.list_events(
                limit=None, username=user_filter, search="", actions=action_filter)
            matched = []
            for row in rows:
                item = dict(row)
                item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
                item["action_label"] = auth.action_label(row.get("action"))
                hay = _norm_search(" ".join([
                    str(item.get("created_at") or ""),
                    str(item.get("created_at_text") or ""),
                    str(item.get("username") or ""),
                    str(item.get("action") or ""),
                    str(item.get("action_label") or ""),
                    str(item.get("actor") or ""),
                    str(item.get("detail") or ""),
                ]))
                if needle in hay:
                    matched.append(item)
            total = len(matched)
            out = matched[start:start + page_size]
        else:
            total = self.store.count_events(username=user_filter, actions=action_filter)
            rows = self.store.list_events(
                limit=page_size, offset=start, username=user_filter,
                search="", actions=action_filter)
            out = []
            for row in rows:
                item = dict(row)
                item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
                item["action_label"] = auth.action_label(row.get("action"))
                out.append(item)
        # ۱.۶۶.۱۲۱: نام کاربری حساب ادمین برای غیر ادمین در لاگ ورود هم پوشانده می‌شود
        out = self._hide_admin_names(out)
        return {
            "ok": True,
            "message": "",
            "rows": out,
            "count": len(out),
            "total": total,
            "has_more": (start + len(out)) < total,
            "query": query,
            "action": chosen,
            "only_me": bool(only_me),
            "filters": self.filters(),
        }

    def _hide_admin_names(self, rows):
        """ردیف‌هایی که نام حساب ادمین در آن‌ها است، برای غیر ادمین پوشانده می‌شوند."""
        try:
            is_admin, _perms, _dedup_ok = users_policy.actor(self.store, self.current_user)
            if is_admin:
                return rows
            return users_policy.mask_admin_mentions(rows, users_policy.hidden_usernames(self.store))
        except Exception:                  # لاگ نباید صفحه را بشکند
            return rows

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
        canonical_name = (user or {}).get("username") or name
        prints = self.history.user_profile(
            canonical_name, since=since, recent_limit=PROFILE_RECENT_LIMIT)
        # شمارش و آخرین ورود روی کل رویدادهای دیتابیس (بدون سقف ۵۰۰۰)؛ نمایش مرحله‌به‌مرح.
        actions = self.store.action_counts(username=canonical_name)
        account_total = self.store.count_events(username=canonical_name)
        last_login = self.store.last_login(canonical_name)
        account_rows = self.store.list_events(limit=PROFILE_RECENT_LIMIT, username=canonical_name)
        recent_account = []
        for row in account_rows:
            item = dict(row)
            item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
            item["action_label"] = auth.action_label(row.get("action"))
            recent_account.append(item)
        recent_prints = []
        for row in prints.get("recent", []):
            item = dict(row)
            item["created_at_text"] = jalali.format_datetime(row.get("created_at"))
            info = result_labels.history_item(row.get("result"), row.get("status"))
            item["result_label"] = info["label"] or (row.get("result") or "")
            item["result_tone"] = info["tone"]
            recent_prints.append(item)
        identity = {
            "username": canonical_name,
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
                        "total": account_total,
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
