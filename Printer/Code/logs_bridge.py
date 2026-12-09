# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل لاگ ورود/رویدادهای حساب و آمار چاپ برای رابط HTML — بدون tkinter
# Version: 1.42.3
# -------------------------------------------------------------------
"""همان چیزی که پنجرهٔ `login_log.py` نشان می‌داد: رویدادهای حساب از
`auth.UserStore.list_events` با جستجو، فیلتر نوع رویداد و «فقط خودم»، به‌همراه
تاریخ شمسی و برچسب فارسی رویداد (`auth.action_label`). آمار چاپ از
`storage.PrintHistory.stats` می‌آید.
"""
import auth
import jalali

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
        return {"ok": True, "message": "", "stats": self.history.stats()}
