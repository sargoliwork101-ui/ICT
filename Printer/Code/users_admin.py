# -------------------------------------------------------------------
# Project: ICT Printer
# Module: مدیریت کاربران (فقط ادمین) — افزودن، ویرایش نقش/کد، تغییر رمز، حذف
# Version: 1.34.0
# -------------------------------------------------------------------
"""پنجرهٔ «👥 کاربران» برای ادمین.

هر کاربر یک «کد» دارد که ادمین تعیین می‌کند؛ این کد همان چیزی است که با
متغیر ``{user}`` روی لیبل چاپ می‌شود (اگر کد خالی باشد، نام کاربری چاپ می‌شود).

منطق اعتبارسنجی و قواعد امنیتی در ``auth.py`` است (بدون UI و تست‌پذیر)؛
این فایل فقط لایهٔ نمایش است (قانون ۴).
"""

import tkinter as tk
from tkinter import messagebox, ttk

import auth
import dedup
import jalali
import login_log
import permissions as perms
import theme

try:
    import fonts
    fonts.register_fonts()
    _UI_FONT = fonts.UI_FONT
except Exception:  # فونت باندل نبود → فونت پیش‌فرض
    _UI_FONT = "Vazirmatn"

_P = theme.current()
_BG = _P["BG"]
_CARD = _P["CARD"]
_SURFACE = _P["SURFACE"]
_TEXT = _P["TEXT"]
_MUTED = _P["MUTED"]
_ERR = _P["ERROR"]
_OK = _P["OK"]
_ACCENT = _P["ACCENT"]

_ROLE_VALUES = perms.ROLES
# نقش‌ها در جدول/کمبوباکس فارسی نشان داده می‌شوند ولی در دیتابیس انگلیسی ذخیره می‌شوند
_ROLE_FA = perms.ROLE_LABELS
_ROLE_BY_FA = {fa: key for key, fa in _ROLE_FA.items()}

# ترتیب ستون‌ها: (کلید، عنوان فارسی، عرض)
_COLUMNS = (
    ("username", "نام کاربری", 130),
    ("role", "نقش", 80),
    ("code", "کد ({user})", 140),
    ("created_at", "ساخته‌شده", 105),
    ("last_login", "آخرین ورود", 150),
    ("dedup", "تشخیص تکرار PASS", 150),
    ("permissions", "سطح دسترسی", 200),
)


def _center_on(parent, win, width, height):
    """پنجره را نسبت به پنجرهٔ اصلی وسط‌چین می‌کند (مثل بقیهٔ پنجره‌های برنامه)."""
    try:
        parent.update_idletasks()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        x = px + max(0, (pw - width) // 2)
        y = py + max(0, (ph - height) // 3)
    except tk.TclError:
        x = y = 0
    win.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")


def open_users_window(parent, users, current_username, on_changed=None):
    """پنجرهٔ مدیریت کاربران را باز می‌کند.

    users: نمونهٔ ``auth.UserStore``
    current_username: کاربری که الآن وارد شده (برای جلوگیری از حذف خودش)
    on_changed: تابع بی‌آرگومان که بعد از هر تغییر موفق صدا زده می‌شود
    """
    win = tk.Toplevel(parent)
    win.title(theme.rtl("👥 مدیریت کاربران — ICT Printer"))
    theme.init_window(win, _P)
    theme.configure_ttk(ttk.Style(win), _P)
    win.resizable(True, True)
    win.transient(parent)
    win.minsize(820, 560)
    _center_on(parent, win, 980, 780)

    head = tk.Frame(win, bg=_BG)
    head.pack(fill="x", padx=16, pady=(12, 6))
    tk.Label(head, text=theme.ui("مدیریت کاربران"), bg=_BG, fg=_TEXT,
             font=(_UI_FONT, 13, "bold")).pack(anchor="e")
    tk.Label(head,
             text=theme.ui("کد هر کاربر همان چیزی است که با {user} روی لیبل چاپ می‌شود؛ "
                           "اگر کد خالی بماند، نام کاربری چاپ می‌شود."),
             bg=_BG, fg=_MUTED, font=(_UI_FONT, 9), wraplength=720, justify="right").pack(anchor="e", pady=(2, 0))

    # ---------------- جدول کاربران ----------------
    table_frame = tk.Frame(win, bg=_CARD, bd=0)
    table_frame.pack(fill="both", expand=True, padx=16, pady=(6, 8))

    tree = ttk.Treeview(table_frame, columns=[c[0] for c in _COLUMNS],
                        show="headings", height=6, selectmode="browse")
    for key, title, width in _COLUMNS:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor="center", stretch=(key == "code"))
    scroll = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="right", fill="both", expand=True)
    scroll.pack(side="left", fill="y")

    # ---------------- ناحیهٔ فرم (اسکرول‌شونده) ----------------
    # چرا؟ در پنجرهٔ کوچک، محتوا بیشتر از ارتفاع بود و پایین پنجره بریده/بی‌نظم می‌شد.
    form_area = tk.Frame(win, bg=_BG)
    form_area.pack(fill="both", expand=True, padx=0, pady=(0, 4))
    canvas = tk.Canvas(form_area, bg=_BG, highlightthickness=0, bd=0)
    vbar = ttk.Scrollbar(form_area, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=vbar.set)
    vbar.pack(side="left", fill="y")
    canvas.pack(side="right", fill="both", expand=True)

    # محتوای فرم داخل بوم (قاب داخلی)
    body = tk.Frame(canvas, bg=_BG)
    canvas_window = canvas.create_window((0, 0), window=body, anchor="nw")

    def _sync_scroll(_event=None):
        """ارتفاع محتوا/عرض بوم را به scrollregion و قاب داخلی منتقل می‌کند."""
        try:
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(canvas_window, width=canvas.winfo_width())
        except tk.TclError:
            pass

    def _on_wheel(event):
        step = -1 if getattr(event, "delta", 0) > 0 else 1
        canvas.yview_scroll(step, "units")

    body.bind("<Configure>", _sync_scroll)
    canvas.bind("<Configure>", _sync_scroll)
    win.bind_all("<MouseWheel>", _on_wheel)
    win.bind("<Destroy>", lambda _e: win.unbind_all("<MouseWheel>"))

    form = tk.LabelFrame(body, text=theme.ui(" مشخصات کاربر "), bg=_CARD, fg=_ACCENT,
                         font=(_UI_FONT, 9, "bold"), bd=1, relief="solid",
                         labelanchor="ne")
    form.pack(fill="x", padx=16, pady=(6, 8))

    grid = tk.Frame(form, bg=_CARD)
    grid.pack(fill="x", padx=12, pady=(6, 8))

    var_username = tk.StringVar()
    var_code = tk.StringVar()
    var_role = tk.StringVar(value=_ROLE_FA["operator"])
    var_password = tk.StringVar()
    var_confirm = tk.StringVar()

    def _label(text, row, col):
        tk.Label(grid, text=text, bg=_CARD, fg=_MUTED,
                 font=(_UI_FONT, 9)).grid(row=row, column=col, sticky="e", padx=(0, 6), pady=3)

    def _entry(var, row, col, show=None, width=22):
        entry = tk.Entry(grid, textvariable=var, width=width, show=show or "",
                         font=(_UI_FONT, 10), **theme.entry_widget_kwargs(_P))
        entry.grid(row=row, column=col, sticky="e", pady=3)
        return entry

    _label("نام کاربری", 0, 0)
    ent_username = _entry(var_username, 0, 1)
    _label("نقش", 0, 2)
    cmb_role = ttk.Combobox(grid, textvariable=var_role, state="readonly",
                            values=[_ROLE_FA[r] for r in _ROLE_VALUES], width=19,
                            font=(_UI_FONT, 9))
    cmb_role.grid(row=0, column=3, sticky="e", padx=(10, 0), pady=3)

    _label("کد کاربر", 1, 0)
    ent_code = _entry(var_code, 1, 1)
    tk.Label(grid, text=theme.ui("(همین کد با {user} روی لیبل می‌آید)"), bg=_CARD, fg=_MUTED,
             font=(_UI_FONT, 8)).grid(row=1, column=2, columnspan=2, sticky="e", padx=(10, 0))

    _label("رمز عبور", 2, 0)
    ent_password = _entry(var_password, 2, 1, show="●")
    _label("تکرار رمز", 2, 2)
    ent_confirm = _entry(var_confirm, 2, 3, show="●")

    hint = tk.Label(grid, text=theme.ui("برای «افزودن کاربر» نام کاربری و رمز لازم است؛ "
                                        "برای «تغییر رمز» فقط رمز و تکرار آن. "
                                        "سطح دسترسی را از کادر پایین تیک بزنید."),
                    bg=_CARD, fg=_MUTED, font=(_UI_FONT, 8), justify="right")
    hint.grid(row=3, column=0, columnspan=4, sticky="e", pady=(4, 0))

    # ---------------- دو کادر کنار هم: سطح دسترسی | شناسهٔ تکرار ----------------
    boxes = tk.Frame(form, bg=_CARD)
    boxes.pack(fill="x", padx=12, pady=(0, 8))
    boxes.grid_columnconfigure(0, weight=3, uniform="side")
    boxes.grid_columnconfigure(1, weight=2, uniform="side")

    perm_box = tk.LabelFrame(boxes, text=theme.ui(" سطح دسترسی "), bg=_CARD, fg=_ACCENT,
                             font=(_UI_FONT, 9, "bold"), bd=1, relief="solid",
                             labelanchor="ne")
    perm_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    perm_grid = tk.Frame(perm_box, bg=_CARD)
    perm_grid.pack(fill="x", padx=8, pady=(4, 6))

    var_perms = {}
    perm_widgets = {}
    for index, (key, title) in enumerate(perms.CATALOG):
        # پیش‌فرض چک‌باکس‌ها = دسترسی‌های پیش‌فرض نقش انتخاب‌شده (نقش‌های تازه: هیچ)
        var = tk.BooleanVar(value=key in perms.DEFAULT_OPERATOR)
        var_perms[key] = var
        check = tk.Checkbutton(perm_grid, text=theme.ui(title), variable=var,
                               bg=_CARD, fg=_TEXT, activebackground=_CARD,
                               activeforeground=_ACCENT, selectcolor=_SURFACE,
                               font=(_UI_FONT, 9), anchor="e", justify="right")
        check.grid(row=index // 3, column=index % 3, sticky="e", padx=6, pady=2)
        perm_widgets[key] = check
    tk.Label(perm_grid, text=theme.ui("ادمین همیشه همهٔ دسترسی‌ها را دارد · نقش‌های تازه "
                                      "(تعمیرات/نت/کیفیت) با هیچ دسترسی‌ای شروع می‌شوند."),
             bg=_CARD, fg=_MUTED, font=(_UI_FONT, 8)).grid(
        row=3, column=0, columnspan=3, sticky="e", padx=6, pady=(4, 0))

    # ---------------- بخش‌های شناسهٔ تکرار PASS (اختصاصی همین کاربر) ----------------
    # تصمیم صاحب پروژه (۱.۳۳.۰): این تیک‌ها از تنظیمات عمومی برداشته و به هر کاربر منتقل شد.
    dedup_box = tk.LabelFrame(boxes, text=theme.ui(" بخش‌های شناسهٔ تکرار PASS برای این کاربر "),
                              bg=_CARD, fg=_ACCENT, font=(_UI_FONT, 9, "bold"), bd=1,
                              relief="solid", labelanchor="ne")
    dedup_box.grid(row=0, column=1, sticky="nsew")
    dedup_grid = tk.Frame(dedup_box, bg=_CARD)
    dedup_grid.pack(fill="x", padx=8, pady=(4, 4))

    var_parts = {}
    for index, (key, title) in enumerate(dedup.CATALOG):
        var = tk.BooleanVar(value=key in dedup.DEFAULT)
        var_parts[key] = var
        tk.Checkbutton(dedup_grid, text=theme.ui(title), variable=var,
                       bg=_CARD, fg=_TEXT, activebackground=_CARD,
                       activeforeground=_ACCENT, selectcolor=_SURFACE,
                       font=(_UI_FONT, 9), anchor="e", justify="right").grid(
            row=index, column=0, sticky="e", padx=8, pady=2)
    tk.Label(dedup_grid, text=theme.ui("هر PASS با این شناسه فقط یک‌بار چاپ می‌شود؛ FAIL همیشه چاپ "
                                       "می‌شود. اگر هیچ‌کدام تیک نخورد، ضدتکرار برای این کاربر "
                                       "خاموش است."),
             bg=_CARD, fg=_MUTED, font=(_UI_FONT, 8), justify="right",
             wraplength=300).grid(row=len(dedup.CATALOG), column=0, sticky="e",
                                  padx=8, pady=(4, 0))

    buttons = tk.Frame(win, bg=_BG)
    buttons.pack(side="bottom", fill="x", padx=16, pady=(4, 12))

    status = tk.Label(win, text="", bg=_BG, fg=_MUTED, font=(_UI_FONT, 9), anchor="e")
    status.pack(side="bottom", fill="x", padx=18, pady=(0, 2))

    def open_login_log():
        login_log.open_log_window(win, users, current_username)

    rows = {}

    def _say(text, ok=True):
        status.config(text=theme.ui(text) if text else "", fg=_OK if ok else _ERR)

    def _selected_username():
        selection = tree.selection()
        if not selection:
            return None
        return tree.item(selection[0], "values")[0]

    def _refresh(select=None):
        rows.clear()
        tree.delete(*tree.get_children())
        for user in users.list_users_detailed():
            rows[user["username"]] = user
            tree.insert("", "end", values=(
                user["username"],
                auth.role_label(user["role"]),
                user["code"] or "—",
                jalali.format_date(user["created_at"]),
                jalali.format_datetime(user.get("last_login")) if user.get("last_login") else "—",
                dedup.summary(user.get("dedup_parts")),
                perms.summary(user.get("permissions"), limit=2),
            ))
        if select and select in rows:
            for item in tree.get_children():
                if tree.item(item, "values")[0] == select:
                    tree.selection_set(item)
                    tree.see(item)
                    break

    def _on_select(_event=None):
        username = _selected_username()
        if not username:
            return
        user = rows.get(username)
        if not user:
            return
        var_username.set(user["username"])
        var_code.set(user["code"])
        var_role.set(_ROLE_FA.get(user["role"], _ROLE_FA["operator"]))
        var_password.set("")
        var_confirm.set("")
        selected_parts = set(user.get("dedup_parts") or ())
        for key, var in var_parts.items():
            var.set(key in selected_parts)
        is_admin_row = user["role"] == "admin"
        chosen = set(perms.KEYS) if is_admin_row else set(user.get("permissions") or ())
        for key, var in var_perms.items():
            var.set(key in chosen)
            perm_widgets[key].config(state="disabled" if is_admin_row else "normal")
        # پیام وضعیت دست نمی‌خورد؛ نتیجهٔ آخرین عملیات باید خوانده شود

    tree.bind("<<TreeviewSelect>>", _on_select)

    def _selected_permissions():
        """مجوزهای تیک‌خورده (برای ادمین None = همه، چون قابل محدودشدن نیست)."""
        return [key for key, var in var_perms.items() if var.get()]

    def _selected_parts():
        """بخش‌های تیک‌خوردهٔ شناسهٔ تکرار PASS (خالی = ضدتکرار خاموش)."""
        return [key for key, var in var_parts.items() if var.get()]

    def _role_value():
        """نقش انتخاب‌شده در کمبوباکس → کلید انگلیسی دیتابیس."""
        return _ROLE_BY_FA.get(var_role.get(), "operator")

    def _apply_role_defaults(*_event):
        """با عوض‌شدن نقش، چک‌باکس‌ها به پیش‌فرض همان نقش برمی‌گردند.

        admin → همه (و قفل) · operator → سه مجوز تاریخی · تعمیرات/نت/کیفیت → هیچ
        """
        role = _role_value()
        chosen = set(perms.defaults_for(role))
        is_admin_row = role == "admin"
        for key, var in var_perms.items():
            var.set(key in chosen)
            perm_widgets[key].config(state="disabled" if is_admin_row else "normal")

    def _changed(message, select=None):
        # اول جدول تازه می‌شود (انتخاب ردیف پیام خودش را می‌گذارد)، بعد پیام نهایی
        _refresh(select=select)
        _say(message, ok=True)
        if on_changed:
            on_changed()

    # ---------------- عملیات ----------------
    def add_user():
        username = auth.normalize_username(var_username.get())
        password = var_password.get()
        ok, message = users.create_user(username, password, _role_value(),
                                        code=var_code.get(),
                                        permissions=_selected_permissions(),
                                        dedup_parts=_selected_parts())
        if not ok:
            _say(message, ok=False)
            return
        var_password.set("")
        var_confirm.set("")
        users.log_event(username, "user_create", actor=current_username,
                        detail=f"نقش: {auth.role_label(_role_value())} · "
                               f"کد: {auth.normalize_code(var_code.get()) or '—'} · "
                               f"شناسهٔ تکرار: {dedup.summary(_selected_parts())}")
        _changed(f"کاربر «{username}» ساخته شد. کد: {auth.normalize_code(var_code.get()) or '—'}",
                 select=username)

    def save_user():
        username = _selected_username()
        if not username:
            _say("اول یک کاربر را از جدول انتخاب کنید.", ok=False)
            return
        ok, message = users.update_user(username, role=_role_value(), code=var_code.get(),
                                        permissions=(None if _role_value() == "admin"
                                                      else _selected_permissions()),
                                        dedup_parts=_selected_parts())
        if not ok:
            _say(message, ok=False)
            return
        users.log_event(username, "user_update", actor=current_username,
                        detail=f"نقش: {auth.role_label(_role_value())} · "
                               f"شناسهٔ تکرار: {dedup.summary(_selected_parts())}")
        _changed(message, select=username)

    def reset_password():
        username = _selected_username()
        if not username:
            _say("اول یک کاربر را از جدول انتخاب کنید.", ok=False)
            return
        problem = auth.validate_password(var_password.get(), var_confirm.get())
        if problem:
            _say(problem, ok=False)
            return
        if not users.set_password(username, var_password.get()):
            _say("تغییر رمز انجام نشد.", ok=False)
            return
        var_password.set("")
        var_confirm.set("")
        users.log_event(username, "password_change", actor=current_username)
        _changed(f"رمز «{username}» عوض شد.", select=username)

    def delete_user():
        username = _selected_username()
        if not username:
            _say("اول یک کاربر را از جدول انتخاب کنید.", ok=False)
            return
        if not messagebox.askyesno(
                "حذف کاربر",
                theme.ui(f"کاربر «{username}» حذف شود؟\n\n"
                         "تاریخچهٔ چاپ و تنظیمات برنامه دست‌نخورده می‌مانند؛ فقط دسترسی این کاربر حذف می‌شود."),
                parent=win):
            return
        ok, message = users.delete_user(username, current_user=current_username)
        if not ok:
            _say(message, ok=False)
            return
        users.log_event(username, "user_delete", actor=current_username)
        for var in (var_username, var_code, var_password, var_confirm):
            var.set("")
        var_role.set(_ROLE_FA["operator"])
        _apply_role_defaults()
        for key, var in var_parts.items():
            var.set(key in dedup.DEFAULT)
        _changed(message)

    def _button(text, command, kind="neutral"):
        bg, fg, hover = theme.flat_button(kind, _P)
        btn = tk.Button(buttons, text=text, command=command, bg=bg, fg=fg,
                        activebackground=hover, activeforeground=fg, relief="flat",
                        bd=0, cursor="hand2", font=(_UI_FONT, 9, "bold"), padx=14, pady=5)
        btn.pack(side="right", padx=(0, 8))
        return btn

    _button("➕ افزودن کاربر", add_user, kind="save")
    _button("💾 ذخیرهٔ نقش، کد، دسترسی و تکرار", save_user, kind="accent")
    _button("🔑 تغییر رمز", reset_password)
    _button("🗑 حذف کاربر", delete_user, kind="danger")
    _button("📜 لاگ ورود", open_login_log)

    close_btn = tk.Button(buttons, text="بستن", command=win.destroy, relief="flat",
                          bd=0, cursor="hand2", font=(_UI_FONT, 9),
                          bg=_SURFACE, fg=_TEXT, activebackground=_CARD, activeforeground=_TEXT,
                          padx=14, pady=5)
    close_btn.pack(side="left")

    cmb_role.bind("<<ComboboxSelected>>", _apply_role_defaults)

    _refresh()
    var_role.set(_ROLE_FA["operator"])
    ent_username.focus_set()
    win.bind("<Escape>", lambda _e: win.destroy())
    win.grab_set()
    return win
