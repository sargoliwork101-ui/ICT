# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پل رابط تازه (WebView2) ↔ منطق برنامه — بدون tkinter، بدون سرور، بدون مرورگر
# Version: 1.48.0
# -------------------------------------------------------------------
"""قلب «رابط مدرن»: هر کاری که پنجرهٔ HTML می‌خواهد، همین‌جا انجام می‌شود.

چرا این‌طور؟
- **بدون سرور:** pywebview یک شیء پایتونی را به‌عنوان `js_api` در اختیار صفحه می‌گذارد؛
  جاوااسکریپت `pywebview.api.save_user({...})` را صدا می‌زند و Promise می‌گیرد.
  هیچ پورتی باز نمی‌شود، هیچ HTTP‌ای نیست و مرورگر هم در کار نیست.
- **بدون منطق تکراری:** همان `auth.UserStore`، همان `permissions`، همان `dedup`، همان
  `users_search` که پنجرهٔ Tk استفاده می‌کند؛ فقط «نمایش» عوض شده است.
- **قابل تست:** هیچ tkinter/webview‌ای import نمی‌شود، پس در لینوکس هم تست می‌شود.

قرارداد خروجی: هر متد یک `dict` برمی‌گرداند که همیشه `ok` و `message` دارد و در
موفقیت، وضعیت کامل پنجره (`users`, فهرست نقش/مجوز/تکرار) را هم دارد تا رابط
بدون درخواست دوم خودش را تازه کند.
"""
import auth
import dedup
import permissions as perms
import users_search
import users_view


class UsersBridge:
    """API پنجرهٔ «مدیریت کاربران» برای رابط HTML."""

    def __init__(self, store, current_user=None):
        self.store = store
        self.current_user = current_user or ""

    # ------------------------------------------------------------ کمکی‌ها
    def _payload(self, message="", ok=True):
        return users_view.payload(self.store, message, ok, current=self.current_user)

    def _log(self, username, action, detail=""):
        try:
            self.store.log_event(username, action, actor=self.current_user or "ui", detail=detail)
        except Exception:          # لاگ نباید عملیات اصلی را بشکند
            pass

    @staticmethod
    def _clean(data):
        return data if isinstance(data, dict) else {}

    # ------------------------------------------------------------ خواندن
    def snapshot(self):
        """همهٔ چیزی که پنجره برای رندر لازم دارد."""
        return self._payload()

    def list_users(self, query=""):
        """جستجوی آنلاین با همان منطق پنجرهٔ Tk (`users_search.filter_users`)."""
        data = self._payload()
        rows = data["users"]
        shown = users_search.filter_users(rows, query or "")
        data["visible"] = [row["username"] for row in shown]
        data["query"] = query or ""
        data["total"] = len(rows)
        return data

    def role_defaults(self, role):
        """مجوزهای پیش‌فرض یک نقش (برای وقتی کاربر در فرم نقش را عوض می‌کند)."""
        return {"ok": True, "role": role, "permissions": list(perms.defaults_for(role))}

    # ------------------------------------------------------------ نوشتن
    def create_user(self, data=None):
        data = self._clean(data)
        ok, message = self.store.create_user(
            data.get("username", ""), data.get("password", ""), data.get("role", "operator"),
            code=data.get("code", ""), permissions=data.get("permissions"),
            dedup_parts=data.get("dedup_parts"))
        if ok:
            self._log(data.get("username", ""), "user_create",
                      detail="نقش: %s · شناسهٔ تکرار: %s" % (
                          auth.role_label(data.get("role", "")),
                          dedup.summary(data.get("dedup_parts"))))
        return self._payload(message, ok)

    def update_user(self, data=None):
        data = self._clean(data)
        old_name = data.get("username", "")
        new_name = data.get("new_username")
        ok, message = self.store.update_user(
            old_name, role=data.get("role"), code=data.get("code"),
            permissions=data.get("permissions"), dedup_parts=data.get("dedup_parts"),
            current_user=self.current_user, new_username=new_name)
        if ok:
            shown_name = str(new_name).strip() if new_name and str(new_name).strip() else old_name
            rename_note = f" · تغییر نام از «{old_name}»" if shown_name != old_name else ""
            self._log(shown_name, "user_update",
                      detail="نقش: %s · شناسهٔ تکرار: %s%s" % (
                          auth.role_label(data.get("role", "")),
                          dedup.summary(data.get("dedup_parts")),
                          rename_note))
        return self._payload(message, ok)

    def change_password(self, data=None):
        data = self._clean(data)
        password = data.get("password", "")
        confirm = data.get("confirm", password)
        problem = auth.validate_password(password, confirm)
        ok = False if problem else bool(self.store.set_password(data.get("username", ""), password))
        if ok:
            self._log(data.get("username", ""), "password_change")
        return self._payload(problem or ("رمز عوض شد." if ok else "تغییر رمز انجام نشد."), ok)

    def delete_user(self, data=None):
        data = self._clean(data)
        username = data.get("username", "")
        ok, message = self.store.delete_user(username, current_user=self.current_user or None)
        if ok:
            self._log(username, "user_delete")
        return self._payload(message, ok)
