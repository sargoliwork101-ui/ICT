# -------------------------------------------------------------------
# Project: ICT Printer
# Module: صفحهٔ ورود (لاگین) — یک پنجرهٔ تمیز قبل از صفحهٔ اصلی
# Version: 1.48.0
# -------------------------------------------------------------------

import tkinter as tk
from tkinter import ttk

import auth
import theme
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


def run_login(db_path):
    """پنجرهٔ ورود را نشان می‌دهد.

    خروجی: {'username':..., 'role':..., 'code':..., 'permissions': [...]} یا None.
    «code» همان کدی است که ادمین به کاربر داده و با {user} روی لیبل چاپ می‌شود و
    «permissions» سطح دسترسیِ مؤثر همان کاربر است (از `permissions.py`).
    """
    result = {}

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
    last_user = auth.remembered_username(db_path)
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

    users = auth.UserStore(db_path)
    auth.log_login_startup(db_path)

    def submit(event=None):
        username = var_user.get().strip()
        password = var_pass.get()
        role, reason = users.verify_debug(username, password)
        if role is None:
            users.log_event(username or "(خالی)", "login_fail", detail=reason or "")
            auth.log_login_failure(db_path, username, reason)
            lbl_error.config(text="نام کاربری یا رمز عبور اشتباه است — چیدمان کیبورد (فارسی/انگلیسی) و Caps Lock را چک کنید.")
            ent_pass.delete(0, "end")
            ent_pass.focus_set()
            return
        users.log_event(username, "login_ok")
        auth.remember_username(db_path, username)      # برای پیش‌پر کردن ورود بعدی
        result.update({"username": username, "role": role,
                       "code": users.code_for(username),
                       "permissions": sorted(users.permissions_for(username))})
        win.destroy()

    bg, fg, hover = theme.flat_button("accent", _P)
    btn = tk.Button(inner, text="ورود", command=submit, bg=bg, fg=fg,
                    font=("Vazirmatn", 11, "bold"), relief="flat", cursor="hand2",
                    activebackground=hover, activeforeground=fg, width=28)
    btn.pack(ipady=8, pady=(6, 2))

    def show_recovery():
        import shutil
        from tkinter import messagebox
        msg = theme.ui("اگر رمز ادمین را فراموش کرده‌اید:\n\n"
                       "یک «پشتیبان خودکار» از دیتابیس گرفته می‌شود و سپس حساب‌ها به حالت اولیه"
                       " بازنشانی می‌شوند (admin/admin و operator/operator).\n"
                       "تاریخچهٔ چاپ و تنظیمات پروژه حذف نمی‌شوند — فقط رمزها.\n\n"
                       f"مسیر دیتابیس این برنامه:\n{db_path}\n\n"
                       "بازنشانی انجام شود؟")
        if not messagebox.askyesno("بازیابی دسترسی", msg, parent=win):
            return
        try:
            backup = f"{db_path}.bak-reset-{__import__('datetime').datetime.now():%Y%m%d-%H%M%S}"
            shutil.copy2(db_path, backup)
            users.reset_default_users()
            auth.log_login_startup(db_path)
            messagebox.showinfo("بازیابی دسترسی",
                                theme.ui(f"انجام شد ✅\n\nپشتیبان: {backup}\n\n"
                                         "حالا با admin / admin وارد شوید."),
                                parent=win)
        except Exception as exc:
            messagebox.showerror("بازیابی دسترسی",
                                 theme.ui(f"بازنشانی انجام نشد:\n{exc}"), parent=win)

    tk.Button(inner, text="فراموشی رمز؟", command=show_recovery, relief="flat", bd=0,
              bg=_CARD, fg=_MUTED, activebackground=_CARD, activeforeground=_P["ACCENT"],
              cursor="hand2", font=("Vazirmatn", 8, "underline")).pack()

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
