# -------------------------------------------------------------------
# Project: ICT Printer
# Module: صفحهٔ ورود (لاگین) — یک پنجرهٔ تمیز قبل از صفحهٔ اصلی
# Version: 1.2.0
# -------------------------------------------------------------------

import tkinter as tk
from tkinter import ttk

import auth

_BRAND = "#0f766e"       # سبزِ اصلی
_BRAND_DARK = "#115e59"
_BG = "#eef2f1"
_CARD = "#ffffff"
_TEXT = "#1f2937"
_MUTED = "#6b7280"
_ERROR = "#b91c1c"


def run_login(db_path):
    """پنجرهٔ ورود را نشان می‌دهد. خروجی: {'username':..., 'role':...} یا None (بستن پنجره)."""
    result = {}

    try:
        ttk.Style().theme_use("clam")
    except Exception:
        pass

    win = tk.Tk()
    win.title("ICT Printer — ورود")
    win.configure(bg=_BG)
    win.resizable(False, False)

    W, H = 440, 400
    win.update_idletasks()
    x = (win.winfo_screenwidth() - W) // 2
    y = (win.winfo_screenheight() - H) // 2
    win.geometry(f"{W}x{H}+{x}+{y}")

    # نوار بالایی برند
    banner = tk.Frame(win, bg=_BRAND, height=78)
    banner.pack(fill="x")
    banner.pack_propagate(False)
    tk.Label(banner, text="ICT Printer", bg=_BRAND, fg="white",
             font=("Tahoma", 20, "bold")).pack(pady=(14, 0))
    tk.Label(banner, text="چاپ خودکار نتیجهٔ تست ICT", bg=_BRAND, fg="#ccfbf1",
             font=("Tahoma", 9)).pack()

    card = tk.Frame(win, bg=_CARD)
    card.pack(fill="both", expand=True, padx=28, pady=18)
    inner = tk.Frame(card, bg=_CARD)
    inner.place(relx=0.5, rely=0.5, anchor="center")

    tk.Label(inner, text="ورود به برنامه", bg=_CARD, fg=_TEXT,
             font=("Tahoma", 12, "bold")).pack(pady=(0, 12))

    tk.Label(inner, text="نام کاربری", bg=_CARD, fg=_MUTED,
             font=("Tahoma", 9)).pack(anchor="e")
    var_user = tk.StringVar()
    ent_user = tk.Entry(inner, textvariable=var_user, font=("Tahoma", 11),
                        width=30, relief="flat", highlightthickness=1,
                        highlightbackground="#d1d5db", highlightcolor=_BRAND)
    ent_user.pack(ipady=4, pady=(2, 10))

    tk.Label(inner, text="رمز عبور", bg=_CARD, fg=_MUTED,
             font=("Tahoma", 9)).pack(anchor="e")
    var_pass = tk.StringVar()
    ent_pass = tk.Entry(inner, textvariable=var_pass, font=("Tahoma", 11),
                        width=30, show="●", relief="flat", highlightthickness=1,
                        highlightbackground="#d1d5db", highlightcolor=_BRAND)
    ent_pass.pack(ipady=4, pady=(2, 4))

    var_show = tk.BooleanVar(value=False)

    def toggle_show():
        ent_pass.config(show="" if var_show.get() else "●")

    tk.Checkbutton(inner, text="نمایش رمز", variable=var_show, command=toggle_show,
                   bg=_CARD, fg=_MUTED, activebackground=_CARD,
                   font=("Tahoma", 8)).pack(anchor="e")

    lbl_error = tk.Label(inner, text="", bg=_CARD, fg=_ERROR, font=("Tahoma", 9))
    lbl_error.pack(pady=(6, 0))

    users = auth.UserStore(db_path)

    def submit(event=None):
        username = var_user.get().strip()
        password = var_pass.get()
        role = users.verify(username, password)
        if role is None:
            lbl_error.config(text="نام کاربری یا رمز عبور اشتباه است.")
            ent_pass.delete(0, "end")
            ent_pass.focus_set()
            return
        result.update({"username": username, "role": role})
        win.destroy()

    btn = tk.Button(inner, text="ورود", command=submit, bg=_BRAND, fg="white",
                    font=("Tahoma", 11, "bold"), relief="flat", cursor="hand2",
                    activebackground=_BRAND_DARK, activeforeground="white", width=28)
    btn.pack(ipady=6, pady=(4, 8))

    tk.Label(inner,
             text="پیش‌فرض اولین اجرا: admin / admin\nپس از اولین ورود، رمز را عوض کنید.",
             bg=_CARD, fg=_MUTED, font=("Tahoma", 8), justify="center").pack()

    ent_user.focus_set()
    ent_user.bind("<Return>", lambda e: ent_pass.focus_set())
    ent_pass.bind("<Return>", submit)
    win.bind("<Return>", submit)
    win.protocol("WM_DELETE_WINDOW", win.destroy)

    win.mainloop()
    return result or None
