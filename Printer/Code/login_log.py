# -------------------------------------------------------------------
# Project: ICT Printer
# Module: پنجرهٔ «📜 لاگ ورود» — رویدادهای حساب (فقط ادمین)
# Version: 1.45.0
# -------------------------------------------------------------------
"""نمایش لاگ ورود/خروج و تغییرات حساب‌ها.

چه چیزی ثبت می‌شود؟ در `auth.ACTION_LABELS`: ورود موفق، ورود ناموفق، خروج،
تغییر رمز، ساخت/ویرایش/حذف کاربر. همه وقت‌ها **شمسی** نمایش داده می‌شوند
(`jalali`) و می‌شود در نام کاربری، عامل، نوع رویداد، توضیح و تاریخ جستجو کرد.

منطق خواندن در `auth.UserStore.list_events` است؛ این فایل فقط لایهٔ نمایش است.
"""
import tkinter as tk
from tkinter import ttk

import auth
import jalali
import theme

try:
    import fonts
    fonts.register_fonts()
    _UI_FONT = fonts.UI_FONT
except Exception:   # فونت باندل نبود → فونت پیش‌فرض
    _UI_FONT = "Vazirmatn"

_P = theme.current()
_BG = _P["BG"]
_CARD = _P["CARD"]
_TEXT = _P["TEXT"]
_MUTED = _P["MUTED"]
_ACCENT = _P["ACCENT"]

# ترتیب ستون‌ها: (کلید، عنوان، عرض)
_COLUMNS = (
    ("created_at", "تاریخ و ساعت (شمسی)", 190),
    ("username", "کاربر", 130),
    ("action", "رویداد", 120),
    ("actor", "توسط", 120),
    ("detail", "توضیح", 240),
)

# فیلتر نوع رویداد: (برچسب، مقدار یا None برای همه)
_FILTERS = (("همهٔ رویدادها", None),
            ("ورود موفق", "login_ok"),
            ("ورود ناموفق", "login_fail"),
            ("خروج", "logout"),
            ("تغییر رمز", "password_change"),
            ("ساخت کاربر", "user_create"),
            ("ویرایش کاربر", "user_update"),
            ("حذف کاربر", "user_delete"))


def _center_on(parent, win, width, height):
    try:
        parent.update_idletasks()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        x = px + max(0, (pw - width) // 2)
        y = py + max(0, (ph - height) // 3)
    except tk.TclError:
        x = y = 0
    win.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")


def open_log_window(parent, users, current_username=""):
    """پنجرهٔ لاگ ورود را باز می‌کند (فراخواننده مسئول کنترل دسترسی است)."""
    win = tk.Toplevel(parent)
    win.title(theme.rtl("📜 لاگ ورود — ICT Printer"))
    theme.init_window(win, _P)
    theme.configure_ttk(ttk.Style(win), _P)
    win.transient(parent)
    _center_on(parent, win, 900, 560)

    head = tk.Frame(win, bg=_BG)
    head.pack(fill="x", padx=16, pady=(12, 4))
    tk.Label(head, text=theme.ui("لاگ ورود و رویدادهای حساب"), bg=_BG, fg=_TEXT,
             font=(_UI_FONT, 13, "bold")).pack(anchor="e")
    tk.Label(head, text=theme.ui("ورود موفق، ورود ناموفق، خروج، تغییر رمز و تغییر کاربران — "
                                 "همه با تاریخ و ساعت شمسی."),
             bg=_BG, fg=_MUTED, font=(_UI_FONT, 9), justify="right",
             wraplength=840).pack(anchor="e", pady=(2, 0))
    # نوار نئونی زیر سرصفحه — امضای ظاهری ICT Analyzer (از تابع مشترک theme)
    theme.neon_strip(win, _P)

    bar = tk.Frame(win, bg=_BG)
    bar.pack(fill="x", padx=16, pady=(6, 6))
    var_search = tk.StringVar()
    var_filter = tk.StringVar(value=_FILTERS[0][0])
    var_only_user = tk.BooleanVar(value=False)

    tk.Entry(bar, textvariable=var_search, justify="right",
             **theme.entry_widget_kwargs(_P)).pack(side="right", fill="x", expand=True,
                                                   ipady=3, padx=(0, 6))
    tk.Label(bar, text=theme.ui("جستجو:"), bg=_BG, fg=_MUTED,
             font=(_UI_FONT, 9)).pack(side="right", padx=(0, 4))
    cmb = ttk.Combobox(bar, textvariable=var_filter, state="readonly", width=16,
                       values=[label for label, _ in _FILTERS], font=(_UI_FONT, 9))
    cmb.pack(side="left", padx=4)
    ttk.Checkbutton(bar, text=theme.ui("فقط خودم"), variable=var_only_user,
                    style="Dark.TCheckbutton").pack(side="left", padx=4)

    table_frame = tk.Frame(win, bg=_CARD, highlightthickness=1,
                           highlightbackground=_P["BORDER"], bd=0)
    table_frame.pack(fill="both", expand=True, padx=16, pady=(0, 6))
    tree = ttk.Treeview(table_frame, columns=[c[0] for c in _COLUMNS],
                        show="headings", height=14, selectmode="browse")
    for key, title, width in _COLUMNS:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor="center",
                    stretch=(key in ("detail", "created_at")))
    scroll = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="right", fill="both", expand=True)
    scroll.pack(side="left", fill="y")

    lbl_count = tk.Label(win, text="", bg=_BG, fg=_MUTED, font=(_UI_FONT, 9), anchor="e")
    lbl_count.pack(fill="x", padx=18, pady=(0, 8))

    def action_value():
        chosen = var_filter.get()
        for label, value in _FILTERS:
            if label == chosen:
                return value
        return None

    def reload(*_event):
        tree.delete(*tree.get_children())
        rows = users.list_events(
            limit=500,
            username=(current_username if var_only_user.get() else None),
            search=var_search.get().strip(),
            actions=[action_value()] if action_value() else None)
        for row in rows:
            tree.insert("", "end", values=(
                jalali.format_datetime(row["created_at"]),
                row["username"],
                auth.action_label(row["action"]),
                row["actor"] or "—",
                row["detail"] or "—",
            ))
        lbl_count.config(text=theme.ui(f"{jalali.fa_digits(len(rows))} رویداد "
                                       "(۵۰۰ مورد آخر)"))

    for widget in (cmb,):
        widget.bind("<<ComboboxSelected>>", reload)
    var_only_user.trace_add("write", lambda *_: reload())
    var_search.trace_add("write", lambda *_: reload())

    bottom = tk.Frame(win, bg=_BG)
    bottom.pack(fill="x", padx=16, pady=(0, 12))
    copy_btn = tk.Button(bottom, text=theme.ui("کپی ردیف انتخاب‌شده"), command=lambda: None,
                         relief="flat", bd=0, padx=10, pady=3,
                         bg=_ACCENT, fg=_BG, font=(_UI_FONT, 9, "bold"))
    copy_btn.pack(side="left")

    def copy_selected():
        selection = tree.selection()
        if not selection:
            return
        values = tree.item(selection[0], "values")
        win.clipboard_clear()
        win.clipboard_append(" | ".join(str(v) for v in values))

    copy_btn.config(command=copy_selected)
    tk.Button(bottom, text=theme.ui("بستن"), command=win.destroy, relief="flat", bd=0,
              padx=12, pady=3, bg=_CARD, fg=_TEXT,
              font=(_UI_FONT, 9)).pack(side="right")
    tk.Button(bottom, text=theme.ui("🔄 تازه‌سازی"), command=reload, relief="flat", bd=0,
              padx=12, pady=3, bg=_CARD, fg=_TEXT,
              font=(_UI_FONT, 9)).pack(side="right", padx=6)

    reload()
    return win
