# -------------------------------------------------------------------
# Project: ICT Printer
# Module: صفحهٔ ورود (لاگین) — یک پنجرهٔ تمیز قبل از صفحهٔ اصلی
# Version: 1.48.0
# -------------------------------------------------------------------

import tkinter as tk
from tkinter import ttk

import auth
import users_policy
import db
import storage
import theme
import token_bridge
try:
    import fonts
    fonts.register_fonts()
    UI_FONT = fonts.UI_FONT
except Exception:
    UI_FONT = "Vazirmatn"

_P = theme.current()
_BANNER = _P["BANNER"]
_BG = _P["BG"]
_CARD = _P["CARD"]
_TEXT = _P["TEXT"]
_MUTED = _P["MUTED"]
_ERROR = _P["ERROR"]


def admin_username(users):
    """نام کاربریِ حساب ادمین (برای ورود با کد گوشی) — بی‌صدا، بدون نمایش در UI."""
    try:
        for name, role in users.list_users():
            if role == "admin":
                return name
    except Exception:
        pass
    return users_policy.ADMIN


def _token_dialog(parent, users, history, on_success):
    """پنجرهٔ «ورود با کد گوشی» — پنجرهٔ جدای کوچک تا چیدمان صفحهٔ ورود دست نخورد."""
    from tkinter import messagebox

    key_text = token_bridge.read_key()
    if not key_text:
        messagebox.showwarning(theme.ui("ورود با کد گوشی"),
                               theme.ui(token_bridge.key_hint()), parent=parent)
        return

    if token_bridge.is_locked(history):
        messagebox.showinfo(
            theme.ui("ورود با کد گوشی"),
            theme.ui(f"به‌خاطر تلاش‌های ناموفق، ورود با کد {token_bridge.lock_remaining(history)} "
                     "ثانیه قفل است. کمی بعد دوباره امتحان کنید."),
            parent=parent)
        return

    top = tk.Toplevel(parent)
    top.title(theme.rtl("ورود ادمین با کد گوشی"))
    theme.init_window(top, _P)
    theme.apply_app_icon(top)
    top.resizable(False, False)
    top.transient(parent)
    W, H = 380, 330
    top.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - W) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - H) // 2
    top.geometry(f"{W}x{H}+{max(0, x)}+{max(0, y)}")

    card = tk.Frame(top, bg=_CARD, highlightthickness=1, highlightbackground=_P["BORDER"])
    card.pack(fill="both", expand=True, padx=14, pady=14)
    inner = tk.Frame(card, bg=_CARD)
    inner.place(relx=0.5, rely=0.5, anchor="center")

    tk.Label(inner, text="کد ۴ رقمیِ برنامهٔ پرینتر", bg=_CARD, fg=_MUTED,
             font=("Vazirmatn", 9)).pack()
    var_challenge = tk.StringVar(value=token_bridge.new_challenge())
    lbl_challenge = tk.Label(inner, textvariable=var_challenge, bg=_CARD, fg=_P["ACCENT"],
                             font=("Vazirmatn", 26, "bold"))
    lbl_challenge.pack(pady=(0, 2))
    tk.Label(inner, text="این کد را در اپ گوشی بزنید و پاسخ را این‌جا وارد کنید",
             bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8)).pack()

    var_left = tk.StringVar(value="")
    lbl_left = tk.Label(inner, textvariable=var_left, bg=_CARD, fg=_MUTED,
                        font=("Vazirmatn", 8))
    lbl_left.pack(pady=(2, 6))

    var_code = tk.StringVar()
    ent_code = tk.Entry(inner, textvariable=var_code, font=("Vazirmatn", 16),
                        width=8, justify="center", **theme.entry_widget_kwargs(_P))
    ent_code.pack(ipady=4)

    lbl_error = tk.Label(inner, text="", bg=_CARD, fg=_ERROR, font=("Vazirmatn", 9))
    lbl_error.pack(pady=(6, 2))

    state = {"issued": 0.0, "closed": False}

    def new_code():
        var_challenge.set(token_bridge.new_challenge())
        state["issued"] = _now()
        var_code.set("")
        lbl_error.config(text="")
        ent_code.focus_set()

    def left_seconds():
        remaining = token_bridge.CHALLENGE_SECONDS - int(_now() - state["issued"])
        return max(0, remaining)

    def tick():
        if state["closed"]:
            return
        remaining = left_seconds()
        lock = token_bridge.lock_remaining(history)
        if lock:
            var_left.set(f"قفل: {lock} ثانیه")
        elif remaining:
            var_left.set(f"اعتبار کد: {remaining} ثانیه")
        else:
            var_left.set("کد منقضی شد — «کد تازه» را بزنید")
        top.after(500, tick)

    def submit(event=None):
        if token_bridge.is_locked(history):
            lbl_error.config(text=f"{token_bridge.lock_remaining(history)} ثانیه قفل است.")
            return
        if left_seconds() <= 0:
            lbl_error.config(text="کد منقضی شد — «کد تازه» را بزنید.")
            return
        if not token_bridge.verify_response(key_text, var_challenge.get(), var_code.get()):
            count, lock = token_bridge.register_failure(history)
            if lock:
                lbl_error.config(text=f"کد اشتباه است — {token_bridge.LOCK_SECONDS} ثانیه قفل شد.")
                try:
                    users.log_event(admin_username(users), "login_fail",
                                    detail="admin token: wrong code (locked)")
                except Exception:
                    pass
            else:
                lbl_error.config(text=f"کد اشتباه است (خطای {count} از {token_bridge.MAX_FAILS}).")
            var_code.set("")
            ent_code.focus_set()
            return
        token_bridge.reset_failures(history)
        state["closed"] = True
        on_success()

    bg, fg, hover = theme.flat_button("accent", _P)
    tk.Button(inner, text="تأیید و ورود", command=submit, bg=bg, fg=fg,
              font=("Vazirmatn", 11, "bold"), relief="flat", cursor="hand2",
              activebackground=hover, activeforeground=fg, width=18).pack(ipady=6, pady=(2, 2))
    tk.Button(inner, text="کد تازه", command=new_code, relief="flat", bd=0,
              bg=_CARD, fg=_P["ACCENT"], activebackground=_CARD, activeforeground=_TEXT,
              cursor="hand2", font=("Vazirmatn", 8, "underline")).pack()

    def close():
        state["closed"] = True
        top.destroy()

    ent_code.bind("<Return>", submit)
    top.bind("<Return>", submit)
    top.protocol("WM_DELETE_WINDOW", close)
    new_code()
    tick()
    ent_code.focus_set()


def _now():
    import time
    return time.time()


def run_login(db_path):
    """پنجرهٔ ورود را نشان می‌دهد.

    خروجی: {'username':..., 'role':..., 'code':..., 'permissions': [...]} یا None.
    «code» همان کدی است که ادمین به کاربر داده و با {user} روی لیبل چاپ می‌شود و
    «permissions» سطح دسترسیِ مؤثر همان کاربر است (از `permissions.py`).
    """
    result = {}

    theme.set_app_user_model_id()           # آیکون مستقل در نوار وظیفهٔ ویندوز
    theme.install_rtl_texts(tk, ttk)   # قاعدهٔ مرکزی RTL (قبل از ساخت ویجت‌ها)
    win = tk.Tk()
    win.title(theme.rtl("ICT Printer — ورود"))
    theme.init_window(win, _P)
    theme.apply_app_icon(win)               # ۱.۴۸.۰: آیکون برنامه روی پنجرهٔ ورود
    theme.configure_ttk(ttk.Style(win), _P)
    win.resizable(False, False)

    W, H = 440, 400
    win.update_idletasks()
    x = (win.winfo_screenwidth() - W) // 2
    y = (win.winfo_screenheight() - H) // 2
    win.geometry(f"{W}x{H}+{x}+{y}")

    # نوار بالایی برند
    banner = tk.Frame(win, bg=_BANNER, height=78)
    banner.pack(fill="x")
    banner.pack_propagate(False)
    tk.Label(banner, text="ICT Printer", bg=_BANNER, fg=_TEXT,
             font=("Vazirmatn", 20, "bold")).pack(pady=(14, 0))
    tk.Label(banner, text="چاپ خودکار نتیجهٔ تست ICT", bg=_BANNER, fg=_P["BANNER_SUB"],
             font=("Vazirmatn", 9)).pack()
    # نوار نئونی زیر بنر — امضای ظاهری ICT Analyzer (از تابع مشترک theme)
    theme.neon_strip(win, _P)

    card = tk.Frame(win, bg=_CARD, highlightthickness=1, highlightbackground=_P["BORDER"])
    card.pack(fill="both", expand=True, padx=24, pady=18)
    inner = tk.Frame(card, bg=_CARD)
    inner.place(relx=0.5, rely=0.5, anchor="center")

    tk.Label(inner, text="ورود به برنامه", bg=_CARD, fg=_TEXT,
             font=("Vazirmatn", 12, "bold")).pack(pady=(0, 12))

    tk.Label(inner, text="نام کاربری", bg=_CARD, fg=_MUTED,
             font=("Vazirmatn", 9)).pack(anchor="e")
    # «آخرین کاربر» یادش می‌ماند (۱.۳۴.۰) — فقط نام کاربری، هرگز رمز
    # ۱.۶۶.۱۲۱: نام کاربری ادمین هرگز روی صفحهٔ ورود پیش‌پر نمی‌شود
    last_user = users_policy.prefill_for_db(
        db_path, auth.remembered_username(db_path))
    var_user = tk.StringVar(value=last_user)
    ent_user = tk.Entry(inner, textvariable=var_user, font=("Vazirmatn", 11),
                        width=30, justify="right", **theme.entry_widget_kwargs(_P))
    ent_user.pack(ipady=5, pady=(2, 10))

    tk.Label(inner, text="رمز عبور", bg=_CARD, fg=_MUTED,
             font=("Vazirmatn", 9)).pack(anchor="e")
    var_pass = tk.StringVar()
    ent_pass = tk.Entry(inner, textvariable=var_pass, font=("Vazirmatn", 11),
                        width=30, show="●", justify="right",
                        **theme.entry_widget_kwargs(_P))
    ent_pass.pack(ipady=5, pady=(2, 4))

    var_show = tk.BooleanVar(value=False)

    def toggle_show():
        ent_pass.config(show="" if var_show.get() else "●")

    ttk.Checkbutton(inner, text="نمایش رمز", variable=var_show, command=toggle_show,
                    style="Dark.TCheckbutton").pack(anchor="e")

    lbl_error = tk.Label(inner, text="", bg=_CARD, fg=_ERROR, font=("Vazirmatn", 9))
    lbl_error.pack(pady=(6, 0))

    try:
        users = auth.UserStore(db_path)
    except Exception as exc:
        if not db.is_server_path(db_path):
            raise
        # ۱.۶۶.۵۵ (حالت سرور): بدون سرور نمی‌توان ورود را باز کرد — پیام فارسی
        from tkinter import messagebox as _mb
        _mb.showerror("ورود",
                      f"اتصال به دیتابیس سرور ممکن نشد:\n{exc}\n\n"
                      "اتصال شبکه و سرور را بررسی کنید و دوباره تلاش کنید.")
        raise SystemExit(3)
    auth.log_login_startup(db_path)

    # ۱.۶۶.۱۳۴: «ورود ادمین با کد گوشی» — پیش‌فرض خاموش؛ تا وقتی صاحب پروژه در
    # «تنظیمات» روشنش نکند، این بخش ساخته هم نمی‌شود (ظاهر و رفتار قبلی دست‌نخورده).
    token_history = None
    try:
        token_history = storage.PrintHistory(db_path)
        token_state = token_bridge.state(token_history)
    except Exception:
        token_state = {"mode": token_bridge.MODE_OFF, "enabled": False,
                       "token_only": False, "key_found": False,
                       "key_hint": token_bridge.key_hint()}
    token_on = bool(token_state.get("enabled"))
    token_only = bool(token_state.get("token_only"))

    def submit(event=None):
        username = var_user.get().strip()
        password = var_pass.get()
        role, reason = users.verify_debug(username, password)
        if token_only and role == "admin":
            # در حالتِ «فقط کد گوشی» رمزِ ادمین بسته است؛ بقیهٔ کاربران عادی هستند
            users.log_event(username, "login_fail", detail="admin password disabled (token only)")
            lbl_error.config(text="ورود ادمین فقط با کد گوشی است — دکمهٔ «ورود با کد گوشی» را بزنید.")
            ent_pass.delete(0, "end")
            return
        if role is None:
            users.log_event(username or "(خالی)", "login_fail", detail=reason or "")
            auth.log_login_failure(db_path, username, reason)
            lbl_error.config(text="نام کاربری یا رمز عبور اشتباه است — چیدمان کیبورد (فارسی/انگلیسی) و Caps Lock را چک کنید.")
            ent_pass.delete(0, "end")
            ent_pass.focus_set()
            return
        user_row = users.get_user(username) or {}
        canonical = user_row.get("username") or username
        users.log_event(canonical, "login_ok")
        auth.remember_username(db_path, canonical)     # برای پیش‌پر کردن ورود بعدی
        result.update({"username": canonical, "role": role,
                       "code": users.code_for(canonical),
                       "permissions": sorted(users.permissions_for(canonical))})
        win.destroy()

    bg, fg, hover = theme.flat_button("accent", _P)
    btn = tk.Button(inner, text="ورود", command=submit, bg=bg, fg=fg,
                    font=("Vazirmatn", 11, "bold"), relief="flat", cursor="hand2",
                    activebackground=hover, activeforeground=fg, width=28)
    btn.pack(ipady=8, pady=(6, 2))

    def show_recovery():
        from tkinter import messagebox
        messagebox.showinfo("فراموشی رمز عبور",
                            theme.ui("برای بازیابی رمز عبور با مدیر سیستم (ادمین) تماس بگیرید."),
                            parent=win)

    tk.Button(inner, text="فراموشی رمز؟", command=show_recovery, relief="flat", bd=0,
              bg=_CARD, fg=_MUTED, activebackground=_CARD, activeforeground=_P["ACCENT"],
              cursor="hand2", font=("Vazirmatn", 8, "underline")).pack()

    def token_success():
        admin = admin_username(users)
        user_row = users.get_user(admin) or {}
        canonical = user_row.get("username") or admin
        # نام کاربری ادمین عمداً «به‌خاطر سپرده» نمی‌شود (قاعدهٔ ۱.۶۶.۱۲۱)
        users.log_event(canonical, "login_ok", detail="admin token")
        result.update({"username": canonical, "role": "admin",
                       "code": user_row.get("code", ""),
                       "permissions": sorted(users.permissions_for(canonical))})
        win.destroy()

    if token_on:
        tk.Button(inner, text="ورود با کد گوشی", command=lambda: _token_dialog(
                      win, users, token_history, token_success), relief="flat", bd=0,
                  bg=_CARD, fg=_P["ACCENT"], activebackground=_CARD,
                  activeforeground=_P["ACCENT"], cursor="hand2",
                  font=("Vazirmatn", 9, "underline")).pack(pady=(4, 0))
        if token_only:
            tk.Label(inner, text="رمز ادمین بسته است — با کد گوشی وارد شوید",
                     bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8)).pack()

    if last_user:                    # کاربر قبلی از قبل پر است → مستقیم رمز
        ent_pass.focus_set()
        ent_pass.select_range(0, "end")
    else:
        ent_user.focus_set()
    ent_user.bind("<Return>", lambda e: ent_pass.focus_set())
    ent_pass.bind("<Return>", submit)
    win.bind("<Return>", submit)
    win.protocol("WM_DELETE_WINDOW", win.destroy)

    win.mainloop()
    return result or None
