# -------------------------------------------------------------------
# Project: ICT Printer
# Module: مدیریت کاربران (فقط ادمین) — افزودن، ویرایش نقش/کد، تغییر رمز، حذف
# Version: 1.48.0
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
import users_policy
import users_search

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
_BANNER = _P["BANNER"]
_BANNER_SUB = _P["BANNER_SUB"]
_BANNER_BTN = _P["BANNER_BTN"]
_BANNER_BTN_FG = _P["BANNER_BTN_FG"]
_BORDER = _P["BORDER"]
_FIELD = _P["FIELD"]

_ROLE_VALUES = perms.ROLES
# نقش‌ها در جدول/کمبوباکس فارسی نشان داده می‌شوند ولی در دیتابیس انگلیسی ذخیره می‌شوند
_ROLE_FA = perms.ROLE_LABELS
_ROLE_BY_FA = {fa: key for key, fa in _ROLE_FA.items()}

# ترتیب ستون‌ها: (کلید، عنوان فارسی، عرض)
_COLUMNS = (
    ("username", "نام کاربری", 140),
    ("role", "نقش", 85),
    ("code", "کد ({USER-CODE})", 120),
    ("created_at", "ساخته‌شده", 110),
    ("last_login", "آخرین ورود", 155),
    ("dedup", "تشخیص تکرار PASS", 175),
    ("permissions", "سطح دسترسی", 115),
)


def _permissions_short(user):
    """خلاصهٔ کوتاه سطح دسترسی برای ستون جدول (جای متن بلندِ بریده‌شده).

    ادمین همیشه همه را دارد → «همه»؛ بقیه «۳ از ۹».
    """
    if user.get("role") == "admin":
        return "همه"
    count = len(user.get("permissions") or ())
    return f"{count} از {len(perms.KEYS)}"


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


# ---------------------------------------------------------------- منطق عملیات
# ۱.۶۶.۱۲۱: این توابع همان چیزی هستند که دکمه‌های پنجره صدا می‌زنند؛ جدا شده‌اند
# تا **بدون tkinter** هم آزمودنی باشند (قانون ۲) و قواعد «والد و فرزند» و
# «قفل ادمین» یک‌جا و در مسیر واقعیِ اجرا اعمال شوند.
def add_user_account(users, current_username, username, password, role,
                     code="", permissions=None, dedup_parts=None, quota=None):
    """ساخت کاربر — خروجی: (موفق؟, پیام)."""
    name = auth.normalize_username(username)
    guard = users_policy.check_create(users, current_username, role, permissions, dedup_parts)
    if not guard["ok"]:
        return False, guard["message"]
    ok, message = users.create_user(name, password, role, code=code or "",
                                    permissions=permissions,
                                    dedup_parts=guard["dedup_parts"],
                                    dup_quota_daily=quota)
    if ok:
        users.log_event(name, "user_create", actor=current_username,
                        detail=f"نقش: {auth.role_label(role)} · "
                               f"کد: {auth.normalize_code(code) or '—'} · "
                               f"شناسهٔ تکرار: {dedup.summary(guard['dedup_parts'] or [])}")
    return ok, message


def update_user_account(users, current_username, username, role, code="",
                        permissions=None, dedup_parts=None, quota=None):
    """ویرایش کاربر — خروجی: (موفق؟, پیام)."""
    guard = users_policy.check_update(users, current_username, username, role=role,
                                      permissions=permissions, dedup_parts=dedup_parts)
    if not guard["ok"]:
        return False, guard["message"]
    ok, message = users.update_user(username, role=role, code=code,
                                    permissions=permissions,
                                    dedup_parts=guard["dedup_parts"],
                                    dup_quota_daily=quota,
                                    current_user=current_username)
    if ok:
        users.log_event(username, "user_update", actor=current_username,
                        detail=f"نقش: {auth.role_label(role)} · "
                               f"شناسهٔ تکرار: {dedup.summary(guard['dedup_parts'] or [])}")
    return ok, message


def change_user_password(users, current_username, username, password, confirm):
    """تغییر رمز از پنجرهٔ کاربران — خروجی: (موفق؟, پیام)."""
    problem = auth.validate_password(password, confirm)
    if problem:
        return False, problem
    guard = users_policy.check_password(users, current_username, username)
    if guard:
        return False, guard
    if not users.set_password(username, password):
        return False, "تغییر رمز انجام نشد."
    users.log_event(username, "password_change", actor=current_username)
    return True, f"رمز «{username}» عوض شد."


def remove_user_account(users, current_username, username):
    """حذف کاربر از پنجرهٔ کاربران — خروجی: (موفق؟, پیام)."""
    guard = users_policy.check_delete(users, current_username, username)
    if guard:
        return False, guard
    ok, message = users.delete_user(username, current_user=current_username)
    if ok:
        users.log_event(username, "user_delete", actor=current_username)
    return ok, message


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
    win.minsize(900, 620)
    _center_on(parent, win, 1040, 830)

    # ۱.۶۶.۱۲۱: «والد و فرزند» — هر کس فقط در حد دسترسی خودش مجوز می‌دهد و
    # حساب ادمین برای غیر ادمین نه دیده می‌شود و نه قابل تغییر است. منطق در
    # `users_policy` است (منبع واحد با رابط تازه) و این‌جا فقط اعمال می‌شود.
    actor_is_admin, actor_perms, _actor_can_dedup = users_policy.actor(users, current_username)
    role_values = list(_ROLE_VALUES) if actor_is_admin else \
        [role for role in _ROLE_VALUES if role != users_policy.ADMIN]

    # ---------------- سرصفحه (بنر هم‌رنگ خود برنامه) ----------------
    head = tk.Frame(win, bg=_BANNER, height=78)
    head.pack(fill="x")
    head.pack_propagate(False)
    head_right = tk.Frame(head, bg=_BANNER)
    head_right.pack(side="right", padx=18, pady=(12, 8))
    tk.Label(head_right, text=theme.ui("👥 مدیریت کاربران"), bg=_BANNER, fg=_TEXT,
             font=(_UI_FONT, 14, "bold")).pack(anchor="e")
    tk.Label(head_right,
             text=theme.ui("نام کاربری با {USER} و کد هر کاربر با {USER-CODE} روی لیبل چاپ می‌شود؛ "
                           "اگر کد خالی بماند، نام کاربری چاپ می‌شود."),
             bg=_BANNER, fg=_BANNER_SUB, font=(_UI_FONT, 9), justify="right",
             wraplength=760).pack(anchor="e", pady=(2, 0))
    var_count = tk.StringVar(value="")
    tk.Label(head, textvariable=var_count, bg=_BANNER_BTN, fg=_BANNER_BTN_FG,
             font=(_UI_FONT, 9, "bold"), padx=12, pady=4).pack(side="left", padx=18)
    # نوار نئونی زیر سربرگ — گرادیان سایان→آبی، همان حس ICT Analyzer.
    # از تابع مشترک theme.neon_strip می‌آید تا در همهٔ پنجره‌ها یک‌شکل باشد (قانون ۴).
    theme.neon_strip(win, _P)

    # ---------------- جدول کاربران (کارت ثابت با اسکرول خودش) ----------------
    table_card = tk.Frame(win, bg=_CARD, highlightthickness=1,
                          highlightbackground=_BORDER, bd=0)
    table_card.pack(fill="x", padx=16, pady=(12, 6))

    table_head = tk.Frame(table_card, bg=_CARD)
    table_head.pack(fill="x", padx=10, pady=(8, 2))
    tk.Label(table_head, text=theme.ui("کاربران"), bg=_CARD, fg=_ACCENT,
             font=(_UI_FONT, 10, "bold")).pack(side="right")
    tk.Label(table_head, text=theme.ui("برای ویرایش، یک ردیف را از جدول انتخاب کنید"),
             bg=_CARD, fg=_MUTED, font=(_UI_FONT, 8)).pack(side="left")

    table_frame = tk.Frame(table_card, bg=_CARD, bd=0)
    table_frame.pack(fill="x", padx=8, pady=(0, 8))

    tree = ttk.Treeview(table_frame, columns=[c[0] for c in _COLUMNS],
                        show="headings", height=5, selectmode="browse")
    for key, title, width in _COLUMNS:
        tree.heading(key, text=title)
        tree.column(key, width=width, anchor="center", stretch=(key == "code"))
    scroll = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="right", fill="x", expand=True)
    scroll.pack(side="left", fill="y")
    # ردیف‌های یک‌درمیان روشن‌تر — خواندن جدول راحت‌تر می‌شود
    tree.tag_configure("odd", background=_SURFACE)
    tree.tag_configure("even", background=_CARD)

    # ---------------- ناحیهٔ فرم (اسکرول‌شونده) ----------------
    # چرا؟ محتوا در پنجره‌های کوچک بیشتر از ارتفاع بود و پایین پنجره بریده می‌شد.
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

    def _card(master, title, hint_text=""):
        """کارت هم‌شکل با ظاهر برنامه: کادر نازک، عنوان فیروزه‌ای و توضیح محو."""
        card = tk.LabelFrame(master, text=theme.ui(f" {title} "), bg=_CARD, fg=_ACCENT,
                             font=(_UI_FONT, 10, "bold"), bd=0, relief="flat",
                             highlightthickness=1, highlightbackground=_BORDER,
                             labelanchor="ne", padx=10, pady=8)
        if hint_text:
            tk.Label(card, text=theme.ui(hint_text), bg=_CARD, fg=_MUTED,
                     font=(_UI_FONT, 8), justify="right",
                     wraplength=880).pack(anchor="e", pady=(0, 4))
        return card

    form = _card(body, "مشخصات کاربر")
    form.pack(fill="x", padx=16, pady=(4, 8))

    grid = tk.Frame(form, bg=_CARD)
    grid.pack(fill="x", padx=6, pady=(0, 2))

    var_username = tk.StringVar()
    var_code = tk.StringVar()
    var_role = tk.StringVar(value=_ROLE_FA["operator"])
    var_password = tk.StringVar()
    var_confirm = tk.StringVar()

    def _label(text, row, col):
        tk.Label(grid, text=text, bg=_CARD, fg=_MUTED,
                 font=(_UI_FONT, 9)).grid(row=row, column=col, sticky="e",
                                          padx=(0, 8), pady=5)

    def _entry(var, row, col, show=None, width=24):
        entry = tk.Entry(grid, textvariable=var, width=width, show=show or "",
                         font=(_UI_FONT, 10), **theme.entry_widget_kwargs(_P))
        entry.grid(row=row, column=col, sticky="e", padx=(0, 14), pady=5, ipady=3)
        return entry

    _label("نام کاربری", 0, 0)
    ent_username = _entry(var_username, 0, 1)
    _label("نقش", 0, 2)
    cmb_role = ttk.Combobox(grid, textvariable=var_role, state="readonly",
                            values=[_ROLE_FA[r] for r in role_values], width=20,
                            font=(_UI_FONT, 10))
    cmb_role.grid(row=0, column=3, sticky="e", padx=(0, 6), pady=5, ipady=3)

    _label("کد کاربر", 1, 0)
    _entry(var_code, 1, 1)
    tk.Label(grid, text=theme.ui("(همین کد با {USER-CODE} روی لیبل می‌آید)"), bg=_CARD,
             fg=_MUTED, font=(_UI_FONT, 8)).grid(
        row=1, column=2, columnspan=2, sticky="e", padx=(10, 6))

    _label("رمز عبور", 2, 0)
    _entry(var_password, 2, 1, show="●")
    _label("تکرار رمز", 2, 2)
    _entry(var_confirm, 2, 3, show="●")

    hint = tk.Label(grid, text=theme.ui("برای «افزودن کاربر» نام کاربری و رمز لازم است؛ "
                                        "برای «تغییر رمز» فقط رمز و تکرار آن. "
                                        "سطح دسترسی و شناسهٔ تکرار را از کادرهای پایین تیک بزنید."),
                    bg=_CARD, fg=_MUTED, font=(_UI_FONT, 8), justify="right",
                    wraplength=860)
    hint.grid(row=3, column=0, columnspan=4, sticky="e", pady=(6, 0))

    # ---------------- دو کادر کنار هم: سطح دسترسی | شناسهٔ تکرار ----------------
    boxes = tk.Frame(body, bg=_BG)
    boxes.pack(fill="x", padx=16, pady=(0, 6))
    boxes.grid_columnconfigure(0, weight=3, uniform="side")
    boxes.grid_columnconfigure(1, weight=2, uniform="side")

    perm_box = tk.LabelFrame(boxes, text=theme.ui(" سطح دسترسی "), bg=_CARD, fg=_ACCENT,
                             font=(_UI_FONT, 10, "bold"), bd=0, relief="flat",
                             highlightthickness=1, highlightbackground=_BORDER,
                             labelanchor="ne", padx=10, pady=8)
    perm_box.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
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
                               activeforeground=_ACCENT, selectcolor=_FIELD,
                               disabledforeground=_MUTED, cursor="hand2",
                               font=(_UI_FONT, 9), anchor="e", justify="right")
        check.grid(row=index // 3, column=index % 3, sticky="e", padx=6, pady=2)
        perm_widgets[key] = check
    tk.Label(perm_grid, text=theme.ui("ادمین همیشه همهٔ دسترسی‌ها را دارد · نقش‌های تازه "
                                      "(تعمیرات/نت/کیفیت) با هیچ دسترسی‌ای شروع می‌شوند."),
             bg=_CARD, fg=_MUTED, font=(_UI_FONT, 8)).grid(
        row=3, column=0, columnspan=3, sticky="e", padx=6, pady=(4, 0))

    # ---------------- تنظیم‌های شناسهٔ تکرار PASS این کاربر ----------------
    # تیک‌های کاربران در زمان چاپ با هم جمع می‌شوند تا تعویض حساب ضدتکرار را دور نزند.
    dedup_box = tk.LabelFrame(boxes, text=theme.ui(" بخش‌های شناسهٔ تکرار PASS این کاربر "),
                              bg=_CARD, fg=_ACCENT, font=(_UI_FONT, 10, "bold"), bd=0,
                              relief="flat", highlightthickness=1,
                              highlightbackground=_BORDER, labelanchor="ne",
                              padx=10, pady=8)
    dedup_box.grid(row=0, column=1, sticky="nsew")
    dedup_grid = tk.Frame(dedup_box, bg=_CARD)
    dedup_grid.pack(fill="x", padx=8, pady=(4, 4))

    var_parts = {}
    for index, (key, title) in enumerate(dedup.CATALOG):
        var = tk.BooleanVar(value=key in dedup.DEFAULT)
        var_parts[key] = var
        tk.Checkbutton(dedup_grid, text=theme.ui(title), variable=var,
                       bg=_CARD, fg=_TEXT, activebackground=_CARD,
                       activeforeground=_ACCENT, selectcolor=_FIELD,
                       cursor="hand2", font=(_UI_FONT, 9), anchor="e",
                       justify="right").grid(row=index, column=0, sticky="e",
                                             padx=8, pady=3)
    # ۱.۶۶.۴۲ (D2b — درخواست صاحب پروژه): سهمیهٔ روزانهٔ «تأیید چاپ تکراری»
    # برای همین کاربر؛ ۰ یعنی اصلاً این قابلیت را ندارد.
    quota_row = tk.Frame(dedup_grid, bg=_CARD)
    quota_row.grid(row=len(dedup.CATALOG), column=0, sticky="e",
                   padx=8, pady=(8, 0))
    tk.Label(quota_row, text=theme.ui("سهمیهٔ تأیید چاپ تکراری در روز (۰ = بدون مجاز):"),
             bg=_CARD, fg=_TEXT, font=(_UI_FONT, 9)).pack(
        side="right", padx=(0, 6))
    var_quota = tk.StringVar(value="0")
    tk.Entry(quota_row, textvariable=var_quota, width=6,
             font=(_UI_FONT, 10), **theme.entry_widget_kwargs(_P)).pack(
        side="right", ipady=2)
    tk.Label(dedup_grid, text=theme.ui("شرط‌های تیک‌خوردهٔ همهٔ کاربران با هم اعمال می‌شوند؛ "
                                       "تغییر حساب ضدتکرار را دور نمی‌زند. FAIL همیشه چاپ می‌شود؛ "
                                       "فقط وقتی همهٔ کاربران بدون تیک باشند، ضدتکرار خاموش است."),
             bg=_CARD, fg=_MUTED, font=(_UI_FONT, 8), justify="right",
             wraplength=300).grid(row=len(dedup.CATALOG) + 1, column=0,
                                  sticky="e", padx=8, pady=(4, 0))

    footer = tk.Frame(win, bg=_SURFACE, height=2)
    footer.pack(side="bottom", fill="x")
    buttons = tk.Frame(win, bg=_SURFACE)
    buttons.pack(side="bottom", fill="x", padx=14, pady=(10, 8))

    status = tk.Label(win, text="", bg=_SURFACE, fg=_MUTED, font=(_UI_FONT, 9),
                      anchor="e")
    status.pack(side="bottom", fill="x", padx=20, pady=(0, 4))

    def open_login_log():
        # ۱.۴۷.۰: «پروندهٔ کاربر» از همان دیتابیس خوانده می‌شود (login_log خودش می‌سازد)
        login_log.open_log_window(win, users, current_username)

    rows = {}

    def _say(text, ok=True):
        status.config(text=theme.ui(text) if text else "", fg=_OK if ok else _ERR)

    def _selected_username():
        selection = tree.selection()
        if not selection:
            return None
        return tree.item(selection[0], "values")[0]

    def _insert_rows(user_list):
        """ردیف‌ها را با ستون‌های تازه (تاریخ شمسی/آخرین ورود/شناسهٔ تکرار) می‌چیند."""
        tree.delete(*tree.get_children())
        for index, user in enumerate(user_list):
            tree.insert("", "end", values=(
                user["username"],
                auth.role_label(user["role"]),
                user["code"] or "—",
                jalali.format_date(user["created_at"]),
                jalali.format_datetime(user.get("last_login")) if user.get("last_login") else "—",
                dedup.summary(user.get("dedup_parts")),
                _permissions_short(user),
            ), tags=("odd" if index % 2 else "even",))

    def apply_filter(_event=None):
        """فیلتر آنلاین (v1.31.3): با هر کلید تایپ‌شده جدول همان لحظه فیلتر می‌شود."""
        all_rows = list(rows.values())
        shown = users_search.filter_users(all_rows, var_search.get())
        if len(shown) == len(all_rows):
            var_search_count.set(theme.ui(f"{len(all_rows)} کاربر"))
        else:
            var_search_count.set(theme.ui(f"{len(shown)} از {len(all_rows)} — فیلتر"))
        _insert_rows(shown)

        # شمارندهٔ سرصفحه (کل کاربران، نه فیلترشده) + ارتفاع هوشمند جدول
        admins = sum(1 for u in all_rows if u["role"] == "admin")
        var_count.set(theme.ui(f"{len(all_rows)} کاربر · {admins} ادمین"))
        try:
            tree.config(height=min(6, max(3, len(shown) + 1)))
        except tk.TclError:
            pass
        return "break"

    def clear_search():
        var_search.set("")
        apply_filter()

    # ---------------- نوار جستجوی آنلاین (v1.31.3 — از کار موازی شاخهٔ اصلی) ----------------
    search_bar = tk.Frame(table_card, bg=_CARD)
    search_bar.pack(side="bottom", fill="x", padx=10, pady=(0, 8))
    var_search = tk.StringVar()
    var_search_count = tk.StringVar()
    tk.Label(search_bar, text=theme.ui("🔍 جستجو در کاربران:"), bg=_CARD, fg=_MUTED,
             font=(_UI_FONT, 9)).pack(side="right", padx=(4, 4))
    ent_search = tk.Entry(search_bar, textvariable=var_search, width=30,
                          font=(_UI_FONT, 9), **theme.entry_widget_kwargs(_P))
    ent_search.pack(side="right", ipady=2)
    tk.Label(search_bar, textvariable=var_search_count, bg=_CARD, fg=_MUTED,
             font=(_UI_FONT, 8)).pack(side="right", padx=(8, 4))
    # آنلاین: با هر کلید رهاشده در کادر جستجو، جدول همان لحظه فیلتر می‌شود
    ent_search.bind("<KeyRelease>", apply_filter)
    ent_search.bind("<Escape>", lambda _e: clear_search())

    def _refresh(select=None):
        rows.clear()
        for user in users_policy.visible_rows(users.list_users_detailed(), actor_is_admin):
            rows[user["username"]] = user
        apply_filter()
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
        var_quota.set(str(int(user.get("dup_quota_daily") or 0)))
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
        ok, message = add_user_account(
            users, current_username, username, var_password.get(), _role_value(),
            code=var_code.get(), permissions=_selected_permissions(),
            dedup_parts=_selected_parts(), quota=var_quota.get())
        if not ok:
            _say(message, ok=False)
            return
        var_password.set("")
        var_confirm.set("")
        _changed(f"کاربر «{username}» ساخته شد. کد: {auth.normalize_code(var_code.get()) or '—'}",
                 select=username)

    def save_user():
        username = _selected_username()
        if not username:
            _say("اول یک کاربر را از جدول انتخاب کنید.", ok=False)
            return
        ok, message = update_user_account(
            users, current_username, username, _role_value(), code=var_code.get(),
            permissions=(None if _role_value() == "admin" else _selected_permissions()),
            dedup_parts=_selected_parts(), quota=var_quota.get())
        if not ok:
            _say(message, ok=False)
            return
        _changed(message, select=username)

    def reset_password():
        username = _selected_username()
        if not username:
            _say("اول یک کاربر را از جدول انتخاب کنید.", ok=False)
            return
        ok, message = change_user_password(users, current_username, username,
                                           var_password.get(), var_confirm.get())
        if not ok:
            _say(message, ok=False)
            return
        var_password.set("")
        var_confirm.set("")
        _changed(message, select=username)

    def delete_user():
        username = _selected_username()
        if not username:
            _say("اول یک کاربر را از جدول انتخاب کنید.", ok=False)
            return
        guard = users_policy.check_delete(users, current_username, username)
        if guard:
            _say(guard, ok=False)
            return
        if not messagebox.askyesno(
                "حذف کاربر",
                theme.ui(f"کاربر «{username}» حذف شود؟\n\n"
                         "تاریخچهٔ چاپ و تنظیمات برنامه دست‌نخورده می‌مانند؛ فقط دسترسی این کاربر حذف می‌شود."),
                parent=win):
            return
        ok, message = remove_user_account(users, current_username, username)
        if not ok:
            _say(message, ok=False)
            return
        for var in (var_username, var_code, var_password, var_confirm):
            var.set("")
        var_quota.set("0")
        var_role.set(_ROLE_FA["operator"])
        _apply_role_defaults()
        for key, var in var_parts.items():
            var.set(key in dedup.DEFAULT)
        _changed(message)

    def _button(text, command, kind="neutral"):
        bg, fg, hover = theme.flat_button(kind, _P)
        btn = tk.Button(buttons, text=text, command=command, bg=bg, fg=fg,
                        activebackground=hover, activeforeground=fg, relief="flat",
                        bd=0, cursor="hand2", font=(_UI_FONT, 9, "bold"), padx=16,
                        pady=7)
        btn.pack(side="right", padx=(0, 8))
        return btn

    _button("➕ افزودن کاربر", add_user, kind="save")
    _button("💾 ذخیرهٔ نقش، کد، دسترسی و تکرار", save_user, kind="accent")
    _button("🔑 تغییر رمز", reset_password)
    _button("🗑 حذف کاربر", delete_user, kind="danger")
    _button("📜 لاگ ورود", open_login_log)

    close_btn = tk.Button(buttons, text="بستن", command=win.destroy, relief="flat",
                          bd=0, cursor="hand2", font=(_UI_FONT, 9, "bold"),
                          bg=_CARD, fg=_TEXT, activebackground=_BORDER,
                          activeforeground=_TEXT, padx=18, pady=7)
    close_btn.pack(side="left")

    cmb_role.bind("<<ComboboxSelected>>", _apply_role_defaults)

    _refresh()
    var_role.set(_ROLE_FA["operator"])
    ent_username.focus_set()
    win.bind("<Escape>", lambda _e: win.destroy())
    win.grab_set()
    return win
