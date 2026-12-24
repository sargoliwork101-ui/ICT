# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پنل «اپراتورها» — فهرست کاربران و کدها با جستجو (پایین پنجرهٔ اصلی)
# Version: 1.48.0
# -------------------------------------------------------------------
"""پنل همیشگیِ پایین پنجرهٔ اصلی: مشخصات و کدِ همهٔ کاربران + جستجو.

قواعد:
- **فقط خواندنی**: هیچ دکمهٔ ویرایش/حذف این‌جا نیست؛ تغییرات در پنجرهٔ «👥 کاربران»
  (فایل `users_admin.py`) انجام می‌شود و این پنل بعد از هر تغییر خودش را تازه می‌کند.
- **برای همه**: ادمین و اپراتور هر دو فهرست و کدها را می‌بینند (خواستهٔ صاحب پروژه)؛
  دکمهٔ «مدیریت» فقط برای ادمین ساخته می‌شود.
- **جستجو در همهٔ ستون‌ها**: نام کاربری، کد، نقش و تاریخ ساخت — بی‌توجه به
  بزرگی/کوچکی حروف و با پشتیبانی از رقم‌های فارسی/عربی (۱۰۲۴ = 1024).
- منطق دیتابیس در `auth.py` است؛ این فایل فقط لایهٔ نمایش است (قانون ۴).
"""
import tkinter as tk
from tkinter import ttk

import auth
import jalali
import theme

# ترتیب ستون‌ها: (کلید، عنوان، عرض)
_COLUMNS = (
    ("username", "نام کاربری", 140),
    ("code", "کد ({USER-CODE})", 120),
    ("role", "نقش", 95),
    ("last_login", "آخرین ورود", 165),
    ("created_at", "تاریخ ساخت", 105),
)

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
TEMPTY = "—"


def _norm(text):
    """متن برای مقایسه: رقم فارسی→لاتین، حروف کوچک، فاصله‌های اضافی حذف."""
    return " ".join(str(text or "").translate(_FA_DIGITS).lower().split())


def _date_text(value):
    """ISO → تاریخ شمسی (قواعد نمایش در `jalali` است؛ داده دست‌نخورده می‌ماند)."""
    return jalali.format_date(value) if value else TEMPTY


def _login_text(value):
    """آخرین ورود به شمسی با ساعت."""
    return jalali.format_datetime(value) if value else "—"


class OperatorsPanel:
    """فهرست خواندنی کاربران با جستجو — یک ویجت قابل استفاده در هر پنجره."""

    def __init__(self, parent, users, palette=None, font_family="Vazirmatn",
                 can_manage=False, on_manage=None, height=5, viewer_is_admin=True):
        self.users = users
        # ۱.۶۶.۱۲۱: حساب ادمین برای غیر ادمین حتی در این فهرست هم دیده نمی‌شود
        self.viewer_is_admin = bool(viewer_is_admin)
        self.p = palette or theme.current()
        self.font = font_family
        self.can_manage = bool(can_manage)
        self.on_manage = on_manage
        self.rows = []            # همهٔ ردیف‌های خوانده‌شده از دیتابیس
        self.visible = []         # ردیف‌های پس از جستجو

        self.var_search = tk.StringVar()
        self.var_count = tk.StringVar(value="")

        self.frame = tk.LabelFrame(
            parent, text=" " + theme.rtl("👤 اپراتورها") + " ",
            bg=self.p["CARD"], fg=self.p["ACCENT"], labelanchor="ne",
            padx=8, pady=6, highlightthickness=1,
            highlightbackground=self.p["BORDER"])
        self.frame.pack(fill="x", pady=(10, 0))

        self._build_bar()
        self._build_table(height)
        self.refresh()

    # ------------------------------------------------------------ ساخت UI
    def _build_bar(self):
        bar = tk.Frame(self.frame, bg=self.p["CARD"])
        bar.pack(fill="x", pady=(0, 6))

        # سمت چپ: تعداد نمایش‌داده‌شده + وضعیت جستجو
        tk.Label(bar, textvariable=self.var_count, bg=self.p["CARD"], fg=self.p["MUTED"],
                 font=(self.font, 8)).pack(side="left", padx=(6, 4))

        # سمت راست (RTL): جستجو + پاک‌کردن + تازه‌سازی (+ مدیریت برای ادمین)
        tk.Label(bar, text=theme.ui("جستجو:"), bg=self.p["CARD"], fg=self.p["MUTED"],
                 font=(self.font, 9)).pack(side="right", padx=(4, 4))
        self.entry = tk.Entry(bar, textvariable=self.var_search, width=24,
                              font=(self.font, 9),
                              **theme.entry_widget_kwargs(self.p))
        self.entry.pack(side="right", ipady=2)
        self.entry.bind("<KeyRelease>", lambda _e: self.apply_filter())
        self.entry.bind("<Return>", lambda _e: self.apply_filter())
        self.entry.bind("<Escape>", lambda _e: self.clear_search())

        self.btn_clear = self._button(bar, "✖", self.clear_search, kind="muted")
        self.btn_refresh = self._button(bar, "🔄", self.refresh, kind="muted")
        if self.can_manage and self.on_manage:
            self.btn_manage = self._button(bar, "👥 مدیریت", self.on_manage, kind="accent")

    def _button(self, parent, text, command, kind="neutral"):
        background, foreground, hover = theme.flat_button(kind, self.p)
        button = tk.Button(parent, text=text, command=command, relief="flat", bd=0,
                           bg=background, fg=foreground, activebackground=hover,
                           activeforeground=foreground, font=(self.font, 8),
                           cursor="hand2", padx=8, pady=1)
        button.pack(side="right", padx=(4, 0))
        return button

    def _build_table(self, height):
        holder = tk.Frame(self.frame, bg=self.p["CARD"])
        holder.pack(fill="x")

        self.tree = ttk.Treeview(holder, columns=[c[0] for c in _COLUMNS],
                                 show="headings", height=height, selectmode="browse")
        for key, title, width in _COLUMNS:
            self.tree.heading(key, text=theme.ui(title))
            self.tree.column(key, width=width, anchor="center",
                             stretch=(key in ("username", "code")))
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="right", fill="x", expand=True)
        scroll.pack(side="left", fill="y")

    # ------------------------------------------------------------- داده‌ها
    def refresh(self):
        """فهرست را از دیتابیس دوباره می‌خواند و فیلتر فعلی را اعمال می‌کند."""
        try:
            import users_policy
            self.rows = users_policy.visible_rows(self.users.list_users_detailed(),
                                                  self.viewer_is_admin)
            self.error = ""
        except Exception as exc:            # دیتابیس قفل/خراب — پنل نباید پنجره را بشکند
            self.rows = []
            self.error = str(exc)
        self.apply_filter()

    def _row_values(self, user):
        return (user.get("username", ""),
                user.get("code") or TEMPTY,
                auth.role_label(user.get("role", "")),
                _login_text(user.get("last_login")),
                _date_text(user.get("created_at")))

    def _row_haystack(self, user):
        """همهٔ ستون‌ها به‌همراه کلید انگلیسی نقش، برای جستجوی آزاد."""
        return " | ".join(_norm(part) for part in (
            user.get("username", ""),
            user.get("code", ""),
            user.get("role", ""),
            auth.role_label(user.get("role", "")),
            user.get("created_at", ""),
            _date_text(user.get("created_at")),
            user.get("last_login", ""),
            _login_text(user.get("last_login")),
        ))

    def matching_rows(self, query=None):
        """ردیف‌هایی که با عبارت جستجو جور درمی‌آیند (همهٔ ستون‌ها)."""
        needle = _norm(self.var_search.get() if query is None else query)
        if not needle:
            return list(self.rows)
        return [user for user in self.rows if needle in self._row_haystack(user)]

    def apply_filter(self):
        """جدول را با نتیجهٔ جستجو پر می‌کند."""
        self.visible = self.matching_rows()
        try:
            self.tree.delete(*self.tree.get_children())
            for user in self.visible:
                self.tree.insert("", "end", values=self._row_values(user))
        except tk.TclError:
            pass
        self._update_count()

    def _update_count(self):
        total, shown = len(self.rows), len(self.visible)
        if self.error:
            self.var_count.set(theme.ui(f"دسترسی به فهرست کاربران ممکن نشد: {self.error}"))
        elif shown == total:
            self.var_count.set(theme.ui(f"{total} کاربر"))
        else:
            self.var_count.set(theme.ui(f"{shown} از {total} کاربر (جستجو)"))

    def clear_search(self):
        self.var_search.set("")
        self.apply_filter()

    # --------------------------------------------------------- کمکیِ تست
    def visible_values(self):
        """مقادیر ردیف‌های نمایش‌داده‌شده (برای تست/عیب‌یابی)."""
        return [self._row_values(user) for user in self.visible]


def build(parent, users, palette=None, font_family="Vazirmatn",
          can_manage=False, on_manage=None, height=5, viewer_is_admin=True):
    """پنل را می‌سازد و برمی‌گرداند (استفاده در `printer_app._build_ui`)."""
    return OperatorsPanel(parent, users, palette=palette, font_family=font_family,
                          can_manage=can_manage, on_manage=on_manage, height=height,
                          viewer_is_admin=viewer_is_admin)
