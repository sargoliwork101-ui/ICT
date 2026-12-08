# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط گرافیکی (tkinter) — ورود، پایش پوشه، انتخاب پرینتر، متن PASS/FAIL
# Version: 1.22.0
# -------------------------------------------------------------------

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atexit
import config
import auth
import login
import printing
import fonts
import app_core
import templates_text
from watcher import FolderWatcher
from storage import PrintHistory

_BG = "#eef2f1"
_CARD = "#ffffff"
_BRAND = "#0f766e"
_BRAND_DARK = "#115e59"
_DANGER = "#991b1b"
_TEXT = "#1f2937"
_MUTED = "#6b7280"
_OK = "#0f766e"
_ERR = "#b91c1c"
_LOCK_NOTE = "  🔒 فقط ادمین"

ROLE_FA = {"admin": "ادمین", "operator": "اپراتور"}


class PrinterApp:
    def __init__(self, root, username, role):
        self.root = root
        self.username = username
        self.role = role
        self.is_admin = role == "admin"

        root.title(f"{config.APP_NAME} v{config.APP_VERSION}")
        root.geometry("900x660")
        root.minsize(760, 600)
        root.configure(bg=_BG)

        self.history = PrintHistory(config.DB_PATH)
        self.users = auth.UserStore(config.DB_PATH)
        self.watcher = None
        self.watching = False
        self._print_lock = threading.Lock()
        self._tmpl_pass = config.DEFAULT_PASS_TEMPLATE
        self._tmpl_fail = config.DEFAULT_FAIL_TEMPLATE
        self._printer_name = ""
        self._folder = ""
        self._off_x_mm = 0.0
        self._off_y_mm = 0.0
        self._font_px = 34
        self._test_text = "ICT Printer\nچاپ آزمایشی موفق بود"
        self._font_pass = ""
        self._font_fail = ""

        self._init_styles()
        self._build_ui()
        self._load_settings()
        self._apply_role()
        self._refresh_stats()

    # ------------------------------------------------ استایل‌ها ---------
    def _init_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TLabelframe", background=_CARD, bordercolor="#e2e8f0",
                        borderwidth=1, relief="solid")
        style.configure("TLabelframe.Label", background=_CARD, foreground=_BRAND,
                        font=("Vazirmatn", 9, "bold"))
        style.configure("TButton", font=("Vazirmatn", 9), padding=5)
        style.configure("TCombobox", padding=4)
        style.configure("Treeview", rowheight=26, font=("Vazirmatn", 9),
                        background=_CARD, fieldbackground=_CARD)
        style.configure("Treeview.Heading", font=("Vazirmatn", 9, "bold"))

    # ------------------------------------------------ UI ----------------
    def _build_ui(self):
        # بنر سربرگ
        banner = tk.Frame(self.root, bg=_BRAND, height=64)
        banner.pack(fill="x")
        banner.pack_propagate(False)
        left = tk.Frame(banner, bg=_BRAND)
        left.pack(side="left", padx=18, pady=8)
        tk.Label(left, text="ICT Printer", bg=_BRAND, fg="white",
                 font=("Vazirmatn", 17, "bold")).pack(anchor="w")
        tk.Label(left, text="چاپ خودکار نتیجهٔ تست ICT", bg=_BRAND, fg="#ccfbf1",
                 font=("Vazirmatn", 8)).pack(anchor="w")
        right = tk.Frame(banner, bg=_BRAND)
        right.pack(side="right", padx=18, pady=10)
        if config.LOGIN_REQUIRED:
            chip = f"{self.username}  ·  {ROLE_FA.get(self.role, self.role)}"
        else:
            chip = "حالت کامل — بدون ورود"
        tk.Label(right, text=chip,
                 bg=_BRAND, fg="#ccfbf1", font=("Vazirmatn", 9, "bold")).pack(side="right", padx=(10, 0))
        tk.Button(right, text="خروج", command=self.on_close, bg=_BRAND_DARK, fg="white",
                  font=("Vazirmatn", 8, "bold"), relief="flat", cursor="hand2",
                  activebackground="#134e4a", activeforeground="white").pack(side="right", padx=4, ipady=2, ipadx=8)
        self.btn_settings = tk.Button(right, text="⚙ تنظیمات", command=self.open_settings, bg=_BRAND_DARK, fg="white",
                  font=("Vazirmatn", 8, "bold"), relief="flat", cursor="hand2",
                  activebackground="#134e4a", activeforeground="white")
        self.btn_settings.pack(side="right", padx=4, ipady=2, ipadx=8)
        tk.Button(right, text="تغییر رمز", command=self.change_password, bg=_BRAND_DARK, fg="white",
                  font=("Vazirmatn", 8, "bold"), relief="flat", cursor="hand2",
                  activebackground="#134e4a", activeforeground="white").pack(side="right", padx=4, ipady=2, ipadx=8)

        body = tk.Frame(self.root, bg=_BG)
        body.pack(fill="both", expand=True, padx=14, pady=10)

        # ردیف ۱: پوشه + پرینتر
        row1 = tk.Frame(body, bg=_BG)
        row1.pack(fill="x")

        frm_folder = tk.LabelFrame(row1, text=" پوشهٔ گزارش‌های تست " + ("" if self.is_admin else _LOCK_NOTE),
                                   bg=_CARD, padx=8, pady=8)
        frm_folder.pack(side="right", fill="x", expand=True, padx=(0, 7))
        self.var_folder = tk.StringVar()
        self.ent_folder = tk.Entry(frm_folder, textvariable=self.var_folder,
                                   font=("Vazirmatn", 10), relief="flat",
                                   highlightthickness=1, highlightbackground="#d1d5db")
        self.ent_folder.pack(side="right", fill="x", expand=True, ipady=3, padx=(0, 6))
        self.btn_folder = tk.Button(frm_folder, text="انتخاب پوشه…", command=self.choose_folder,
                                    relief="flat", bg="#e5e7eb", fg=_TEXT,
                                    font=("Vazirmatn", 9), cursor="hand2")
        self.btn_folder.pack(side="right")

        frm_printer = tk.LabelFrame(row1, text=" پرینتر ویندوز " + ("" if self.is_admin else _LOCK_NOTE),
                                    bg=_CARD, padx=8, pady=8)
        frm_printer.pack(side="right", fill="x", expand=True)
        self.var_printer = tk.StringVar()
        self.cmb_printer = ttk.Combobox(frm_printer, textvariable=self.var_printer,
                                        state="readonly", font=("Vazirmatn", 9))
        self.cmb_printer.pack(side="right", fill="x", expand=True, padx=(0, 6))
        self.cmb_printer.bind("<<ComboboxSelected>>", lambda e: self._sync_state_from_widgets())
        self.btn_refresh = tk.Button(frm_printer, text="تازه‌سازی", command=self.refresh_printers,
                                     relief="flat", bg="#e5e7eb", fg=_TEXT,
                                     font=("Vazirmatn", 9), cursor="hand2")
        self.btn_refresh.pack(side="right", padx=(0, 4))
        self.btn_test = tk.Button(frm_printer, text="چاپ آزمایشی", command=self.test_print,
                                  relief="flat", bg="#e5e7eb", fg=_TEXT,
                                  font=("Vazirmatn", 9), cursor="hand2")
        self.btn_test.pack(side="right", padx=(0, 4))
        self.btn_driver = tk.Button(frm_printer, text="تنظیمات درایور…", command=self.show_driver_settings,
                                    relief="flat", bg="#e5e7eb", fg=_TEXT,
                                    font=("Vazirmatn", 9), cursor="hand2")
        self.btn_driver.pack(side="right", padx=(0, 4))
        frm_offset = tk.LabelFrame(row1, text=" جایگاه لیبل روی ریبون (میلی‌متر) — مثبت X=راست، مثبت Y=بالا "
                                              + ("" if self.is_admin else _LOCK_NOTE),
                                    bg=_CARD, padx=8, pady=8)
        frm_offset.pack(side="right", padx=(0, 7))
        self.var_off_x = tk.StringVar(value="0")
        self.var_off_y = tk.StringVar(value="0")
        tk.Label(frm_offset, text="افقی X:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="right")
        self.ent_off_x = tk.Entry(frm_offset, textvariable=self.var_off_x, width=6,
                                  font=("Vazirmatn", 10), relief="flat", justify="center",
                                  highlightthickness=1, highlightbackground="#d1d5db")
        self.ent_off_x.pack(side="right", ipady=3, padx=(0, 8))
        tk.Label(frm_offset, text="عمودی Y:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="right")
        self.ent_off_y = tk.Entry(frm_offset, textvariable=self.var_off_y, width=6,
                                  font=("Vazirmatn", 10), relief="flat", justify="center",
                                  highlightthickness=1, highlightbackground="#d1d5db")
        self.ent_off_y.pack(side="right", ipady=3, padx=(0, 8))
        self.btn_preview = tk.Button(frm_offset, text="🎯 پیش‌نمایش", command=self.open_position_preview,
                                     relief="flat", bg="#e5e7eb", fg=_TEXT,
                                     font=("Vazirmatn", 9, "bold"), cursor="hand2")
        self.btn_preview.pack(side="right", padx=(0, 8))
        self.btn_off_zero = tk.Button(frm_offset, text="صفر", command=self._zero_offsets,
                                      relief="flat", bg="#e5e7eb", fg=_TEXT,
                                      font=("Vazirmatn", 9), cursor="hand2")
        self.btn_off_zero.pack(side="right")

        # ردیف ۲: متن‌های PASS/FAIL
        frm_texts = tk.Frame(body, bg=_BG)
        frm_texts.pack(fill="both", expand=True, pady=(10, 0))
        self.txt_pass = self._text_panel(frm_texts, "متن چاپ PASS — داخل کادر" + ("" if self.is_admin else _LOCK_NOTE),
                                         kind="pass", right=False)
        self.txt_fail = self._text_panel(frm_texts, "متن چاپ FAIL — بدون کادر" + ("" if self.is_admin else _LOCK_NOTE),
                                         kind="fail", right=True)

        tk.Label(body,
                 text="متغیرها:  {serial}   {date}   {time}   {status}   {filename}   —   حین چاپ جایگزین می‌شوند",
                 fg=_MUTED, bg=_BG, font=("Vazirmatn", 8)).pack(anchor="e", pady=(4, 0))

        # ردیف ۳: پایش
        frm_watch = tk.Frame(body, bg=_BG)
        frm_watch.pack(fill="x", pady=(10, 0))
        self.btn_watch = tk.Button(frm_watch, text="▶  شروع پایش پوشه", command=self.toggle_watch,
                                   bg=_BRAND, fg="white", relief="flat", cursor="hand2",
                                   activebackground=_BRAND_DARK, activeforeground="white",
                                   font=("Vazirmatn", 12, "bold"), padx=18, pady=8)
        self.btn_watch.pack(side="right")
        tk.Button(frm_watch, text="پردازش فایل‌های موجود", command=self.process_existing,
                  relief="flat", bg="#ffffff", fg=_TEXT, highlightbackground="#d1d5db",
                  font=("Vazirmatn", 9), cursor="hand2", padx=10, pady=6).pack(side="right", padx=8)

        # نوار وضعیت پایین
        statusbar = tk.Frame(self.root, bg="#e2e8f0", height=30)
        statusbar.pack(side="bottom", fill="x")
        statusbar.pack_propagate(False)
        self.lbl_dot = tk.Label(statusbar, text="●", bg="#e2e8f0", fg=_MUTED, font=("Vazirmatn", 10))
        self.lbl_dot.pack(side="right", padx=(6, 12))
        self.var_status = tk.StringVar(value="آماده به‌کار — پایش متوقف است")
        self.lbl_status = tk.Label(statusbar, textvariable=self.var_status, bg="#e2e8f0",
                                   fg=_TEXT, font=("Vazirmatn", 9))
        self.lbl_status.pack(side="right")
        self.var_stats = tk.StringVar(value="")
        tk.Label(statusbar, textvariable=self.var_stats, bg="#e2e8f0", fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(side="left", padx=10)
        self.btn_export_csv = tk.Button(statusbar, text="خروجی CSV تاریخچه", command=self.export_csv,
                                        relief="flat", bg="#e2e8f0", fg=_TEXT, font=("Vazirmatn", 8),
                                        cursor="hand2", activebackground="#d1d5db")
        self.btn_export_csv.pack(side="left", padx=2)
        tk.Button(statusbar, text="تاریخچهٔ چاپ…", command=self.show_history,
                  relief="flat", bg="#e2e8f0", fg=_TEXT, font=("Vazirmatn", 8),
                  cursor="hand2", activebackground="#d1d5db").pack(side="left", padx=2)

    def _text_panel(self, parent, title, kind, right):
        frame = tk.LabelFrame(parent, text=" " + title + " ", bg=_CARD, padx=6, pady=6)
        frame.pack(side="right" if right else "left", fill="both", expand=True,
                   padx=(0, 7) if right else (7, 0))
        txt = tk.Text(frame, height=6, width=38, font=("Vazirmatn", 11), relief="flat",
                      bg="#fbfdfb", highlightthickness=1, highlightbackground="#d1d5db",
                      padx=6, pady=6)
        txt.pack(fill="both", expand=True)
        txt.bind("<KeyRelease>", lambda e: self._sync_state_from_widgets())
        # پاورقی کادر: فونت اختصاصی + دکمهٔ چاپ تست (ادمین)
        foot = tk.Frame(frame, bg=_CARD)
        foot.pack(fill="x", pady=(6, 0))
        var_font = tk.StringVar(value="")
        setattr(self, f"var_font_{kind}", var_font)
        tk.Label(foot, text="فونت کادر (خالی=عمومی):", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(side="right")
        ent = tk.Entry(foot, textvariable=var_font, width=4, font=("Vazirmatn", 9),
                       relief="flat", justify="center",
                       highlightthickness=1, highlightbackground="#d1d5db")
        ent.pack(side="right", ipady=2, padx=(0, 6))
        setattr(self, f"ent_font_{kind}", ent)
        btn = tk.Button(foot, text="🖨 چاپ تست", command=lambda: self.test_template_print(kind),
                        relief="flat", bg="#e5e7eb", fg=_TEXT, font=("Vazirmatn", 8, "bold"),
                        cursor="hand2")
        btn.pack(side="left")
        setattr(self, f"btn_test_{kind}", btn)
        return txt

    # ------------------------------------------------ قفل نقش -----------
    def _apply_role(self):
        """اپراتور فقط می‌تواند پایش/پردازش/مشاهده کند؛ تغییر تنظیمات فقط ادمین."""
        if self.is_admin:
            return
        self.ent_folder.config(state="disabled")
        self.btn_folder.config(state="disabled")
        self.cmb_printer.config(state="disabled")
        self.btn_refresh.config(state="disabled")
        self.btn_test.config(state="disabled")
        self.btn_driver.config(state="disabled")
        self.txt_pass.config(state="disabled")
        self.txt_fail.config(state="disabled")
        self.btn_export_csv.config(state="disabled")
        self.btn_settings.config(state="disabled")
        self.ent_font_pass.config(state="disabled")
        self.ent_font_fail.config(state="disabled")
        self.btn_test_pass.config(state="disabled")
        self.btn_test_fail.config(state="disabled")
        self.ent_off_x.config(state="disabled")
        self.ent_off_y.config(state="disabled")
        self.btn_off_zero.config(state="disabled")
        self.btn_preview.config(state="disabled")


    def _paper_kwargs(self):
        """ابعاد لیبل از تنظیمات (میلی‌متر) به‌شکل kwargs برای print_label — در خطا خالی."""
        try:
            w = float(str(self.history.get_kv("paper_w_mm", "40")).replace("٫", ".").replace(",", "."))
            h = float(str(self.history.get_kv("paper_h_mm", "30")).replace("٫", ".").replace(",", "."))
            if 5 <= w <= 300 and 5 <= h <= 300:
                return {"paper_width_mm": w, "paper_height_mm": h}
        except (ValueError, TypeError):
            pass
        return {}

    def _admin_only(self, what):
        messagebox.showinfo("فقط ادمین", f"تغییر «{what}» فقط برای ادمین مجاز است.\nبا حساب ادمین وارد شوید.")

    # ------------------------------------------------ کش وضعیت ----------
    def _sync_state_from_widgets(self):
        try:
            self._tmpl_pass = self.txt_pass.get("1.0", "end-1c")
            self._tmpl_fail = self.txt_fail.get("1.0", "end-1c")
            self._printer_name = self.var_printer.get().strip()
            self._folder = self.var_folder.get().strip()
            self._off_x_mm = printing.parse_offset(self.var_off_x.get())
            self._off_y_mm = printing.parse_offset(self.var_off_y.get())
            self._font_pass = self.var_font_pass.get().strip()
            self._font_fail = self.var_font_fail.get().strip()
        except (tk.TclError, ValueError):
            # مقدار نامعتبر → همان آخرین مقدار معتبر می‌ماند
            pass

    # ------------------------------------------------ تنظیمات -----------
    def _load_settings(self):
        self.var_folder.set(self.history.get_kv("folder", ""))
        saved_printer = self.history.get_kv("printer", "")
        self.refresh_printers(select=saved_printer)
        self.txt_pass.insert("1.0", self.history.get_kv("pass_template", config.DEFAULT_PASS_TEMPLATE))
        self.txt_fail.insert("1.0", self.history.get_kv("fail_template", config.DEFAULT_FAIL_TEMPLATE))
        self.var_off_x.set(self.history.get_kv("offset_x_mm", "0"))
        self.var_off_y.set(self.history.get_kv("offset_y_mm", "0"))
        try:
            self._font_px = printing.parse_font_px(self.history.get_kv("print_font_px", "34"))
        except ValueError:
            self._font_px = 34
        self._test_text = self.history.get_kv("test_print_text", "ICT Printer\nچاپ آزمایشی موفق بود") or "ICT Printer\nچاپ آزمایشی موفق بود"
        self._font_pass = self.history.get_kv("pass_font_px", "")
        self._font_fail = self.history.get_kv("fail_font_px", "")
        self.var_font_pass.set(self._font_pass)
        self.var_font_fail.set(self._font_fail)

        self._sync_state_from_widgets()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _save_settings(self):
        self._sync_state_from_widgets()
        if self.is_admin:
            self.history.set_kv("folder", self.var_folder.get())
            self.history.set_kv("printer", self.var_printer.get())
            self.history.set_kv("pass_template", self.txt_pass.get("1.0", "end-1c"))
            self.history.set_kv("fail_template", self.txt_fail.get("1.0", "end-1c"))
            self.history.set_kv("pass_font_px", self.var_font_pass.get().strip())
            self.history.set_kv("fail_font_px", self.var_font_fail.get().strip())
            try:
                self.history.set_kv("offset_x_mm", str(printing.parse_offset(self.var_off_x.get())))
                self.history.set_kv("offset_y_mm", str(printing.parse_offset(self.var_off_y.get())))
            except ValueError:
                # مقدار نامعتبر ذخیره نمی‌شود؛ مقدار قبلی حفظ می‌شود
                pass

    def on_close(self):
        self.stop_watch()
        try:
            self._save_settings()
        finally:
            self.root.destroy()

    # ------------------------------------------------ تغییر رمز ----------
    def change_password(self):
        win = tk.Toplevel(self.root)
        win.title("تغییر رمز")
        win.configure(bg=_CARD)
        win.resizable(False, False)
        win.transient(self.root)

        users = self.users.list_users()
        tk.Label(win, text="تغییر رمز عبور", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 11, "bold")).pack(pady=(14, 10), padx=24)

        if self.is_admin:
            tk.Label(win, text="حساب", bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9)).pack(anchor="e", padx=24)
            var_user = tk.StringVar(value=self.username)
            ttk.Combobox(win, textvariable=var_user, state="readonly",
                         values=[u for u, _ in users], width=28).pack(pady=(2, 8), padx=24)
        else:
            var_user = tk.StringVar(value=self.username)
            tk.Label(win, text=f"حساب: {self.username}", bg=_CARD, fg=_MUTED,
                     font=("Vazirmatn", 9)).pack(pady=(0, 8))

        var_old = tk.StringVar()
        var_new = tk.StringVar()
        var_new2 = tk.StringVar()

        if not self.is_admin:
            tk.Label(win, text="رمز فعلی", bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9)).pack(anchor="e", padx=24)
            tk.Entry(win, textvariable=var_old, show="●", width=32, relief="flat",
                     highlightthickness=1, highlightbackground="#d1d5db").pack(ipady=3, pady=(2, 8), padx=24)

        for label, var in (("رمز جدید", var_new), ("تکرار رمز جدید", var_new2)):
            tk.Label(win, text=label, bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9)).pack(anchor="e", padx=24)
            tk.Entry(win, textvariable=var, show="●", width=32, relief="flat",
                     highlightthickness=1, highlightbackground="#d1d5db").pack(ipady=3, pady=(2, 8), padx=24)

        lbl_err = tk.Label(win, text="", bg=_CARD, fg=_ERR, font=("Vazirmatn", 8))
        lbl_err.pack()

        def save():
            user = var_user.get()
            new, new2 = var_new.get(), var_new2.get()
            if len(new) < 4:
                lbl_err.config(text="رمز جدید باید حداقل ۴ کاراکتر باشد.")
                return
            if new != new2:
                lbl_err.config(text="تکرار رمز جدید یکسان نیست.")
                return
            if not self.is_admin:
                # اپراتور: رمز فعلی باید درست باشد
                if self.users.verify(user, var_old.get()) is None:
                    lbl_err.config(text="رمز فعلی اشتباه است.")
                    return
            self.users.set_password(user, new)
            messagebox.showinfo("تغییر رمز", f"رمز «{user}» با موفقیت عوض شد.", parent=win)
            win.destroy()

        tk.Button(win, text="ذخیرهٔ رمز", command=save, bg=_BRAND, fg="white",
                  relief="flat", cursor="hand2", font=("Vazirmatn", 10, "bold"),
                  activebackground=_BRAND_DARK, activeforeground="white").pack(ipady=5, ipadx=20, pady=(2, 16))

    # ------------------------------------------------ پرینتر ------------
    def refresh_printers(self, select=None):
        names = printing.list_windows_printers()
        default = printing.get_default_printer()
        if default and default not in names:
            names.append(default)
        self.cmb_printer["values"] = names
        chosen = select or self.var_printer.get() or default or (names[0] if names else "")
        if chosen in names:
            self.var_printer.set(chosen)
        elif names:
            self.var_printer.set(names[0])
        self._sync_state_from_widgets()

    def test_print(self):
        if not self.is_admin:
            return self._admin_only("چاپ آزمایشی")
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showwarning("چاپ آزمایشی", "پرینتری انتخاب نشده است.")
            return
        try:
            off_x = printing.parse_offset(self.var_off_x.get())
            off_y = printing.parse_offset(self.var_off_y.get())
        except ValueError as exc:
            messagebox.showwarning("جایگاه لیبل", str(exc))
            return
        try:
            printing.print_label(printer, self._test_text, box=True,
                                 offset_x_mm=off_x, offset_y_mm=off_y,
                                 font_height_px=self._font_px,
                                 **self._paper_kwargs())
            self._set_status(f"چاپ آزمایشی ارسال شد — جایگاه X={off_x}mm Y={off_y}mm — فونت {self._font_px}px", ok=True)
        except Exception as exc:
            messagebox.showerror("چاپ آزمایشی",
                                 f"چاپ با خطا مواجه شد:\n{exc}\n\n"
                                 f"جزئیات کامل در فایل لاگ:\n{printing.debug_log_path()}")

    # ------------------------------------------------ چاپ تستِ کادر ----------
    def test_template_print(self, kind):
        """کادر PASS/FAIL را با مقادیر نمونه چاپ می‌کند تا ادمین متن و فونت را ببیند."""
        if not self.is_admin:
            return self._admin_only(f"چاپ تست {kind.upper()}")
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showwarning("چاپ تست", "پرینتری انتخاب نشده است.")
            return
        txt = self.txt_pass if kind == "pass" else self.txt_fail
        template = txt.get("1.0", "end-1c")
        if not template.strip():
            messagebox.showwarning("چاپ تست", "متن کادر خالی است.")
            return
        try:
            off_x = printing.parse_offset(self.var_off_x.get())
            off_y = printing.parse_offset(self.var_off_y.get())
        except ValueError as exc:
            messagebox.showwarning("چاپ تست", str(exc))
            return
        panel_font = (self.var_font_pass if kind == "pass" else self.var_font_fail).get()
        eff_font = printing.resolve_font_px(panel_font, self._font_px)
        now = datetime.now()
        status = "PASS" if kind == "pass" else "FAIL"
        sample_ctx = {"serial": "123456", "date": now.strftime("%d/%m/%y"),
                      "time": now.strftime("%H:%M:%S"), "status": status,
                      "filename": "sample_report.txt"}
        text = templates_text.render_template(template, sample_ctx)
        try:
            printing.print_label(printer, text, box=(kind == "pass"),
                                 offset_x_mm=off_x, offset_y_mm=off_y,
                                 font_height_px=eff_font,
                                 job_name=f"ICT Printer {status} TEST",
                                 **self._paper_kwargs())
            self._set_status(f"چاپ تست {status} ارسال شد — فونت {eff_font}px — جایگاه X={off_x}mm Y={off_y}mm", ok=True)
        except Exception as exc:
            messagebox.showerror("چاپ تست",
                                 f"چاپ با خطا مواجه شد:\n{exc}\n\n"
                                 f"جزئیات در فایل لاگ:\n{printing.debug_log_path()}")

    # ------------------------------------------------ ⚙ منوی تنظیمات --------
    def open_settings(self):
        """منوی تنظیمات (چرخ‌دنده) — موارد ریز برنامه؛ فقط ادمین."""
        if not self.is_admin:
            return self._admin_only("تنظیمات")
        win = tk.Toplevel(self.root)
        win.title("⚙ تنظیمات — ICT Printer")
        win.configure(bg=_CARD)
        win.resizable(False, False)
        win.transient(self.root)

        tk.Label(win, text="تنظیمات برنامه", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 12, "bold")).pack(anchor="e", padx=20, pady=(14, 2))
        tk.Label(win, text=f"نسخه: {config.APP_VERSION}", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(anchor="e", padx=20, pady=(0, 10))

        # --- ابعاد لیبل: نمایش + اعمال مستقیم روی درایور ---
        tk.Label(win, text="ابعاد لیبل (میلی‌متر) — با «ذخیره» علاوه بر برنامه، همین‌جا مستقیماً روی درایور پرینتر انتخابی هم اعمال می‌شود:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(4, 4))
        var_pw = tk.StringVar(value=self.history.get_kv("paper_w_mm", "40"))
        var_ph = tk.StringVar(value=self.history.get_kv("paper_h_mm", "30"))
        paper_row = tk.Frame(win, bg=_CARD)
        paper_row.pack(anchor="e", padx=20)
        tk.Label(paper_row, text="عرض:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="right")
        tk.Entry(paper_row, textvariable=var_pw, width=5, font=("Vazirmatn", 11),
                 relief="flat", justify="center",
                 highlightthickness=1, highlightbackground="#d1d5db").pack(side="right", ipady=3, padx=(0, 8))
        tk.Label(paper_row, text="ارتفاع:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="right")
        tk.Entry(paper_row, textvariable=var_ph, width=5, font=("Vazirmatn", 11),
                 relief="flat", justify="center",
                 highlightthickness=1, highlightbackground="#d1d5db").pack(side="right", ipady=3, padx=(0, 8))
        driver_hint = tk.Label(win, text="", bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8),
                               justify="right", wraplength=430)
        driver_hint.pack(anchor="e", padx=20, pady=(2, 4))
        try:
            cur_printer = self.var_printer.get().strip()
            rows = dict(printing.get_devmode_summary(cur_printer)) if cur_printer else []
            drv_txt = f"وضعیت فعلی درایور: فرم {rows.get('فرم پیش‌فرض', '?')} " \
                      f"| عرض {rows.get('عرض کاغذ', '?')} " \
                      f"| ارتفاع {rows.get('ارتفاع کاغذ', '?')}"
        except Exception:
            drv_txt = "وضعیت فعلی درایور: (خوانده نشد)"
        try:
            phys_txt = printing.format_physical_caps(
                printing.get_physical_caps(cur_printer) if cur_printer else None)
        except Exception:
            phys_txt = printing.format_physical_caps(None)
        driver_hint.config(text=drv_txt + "\n" + phys_txt +
                           "\n(از این پس خودِ job با DEVMODE همین ابعاد ارسال می‌شود — روش Word)")

        def _mm(text):
            raw = str(text or "").strip().replace("٬", "").replace(",", ".")
            try:
                v = float(raw)
            except ValueError:
                raise ValueError("ابعاد لیبل باید عدد باشند (مثلاً ۴۰ و ۳۰)")
            if not (5 <= v <= 300):
                raise ValueError("ابعاد لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
            return v

        # --- اندازهٔ فونت چاپ ---
        tk.Label(win, text="اندازهٔ فونت چاپ عمومی (پیکسل، ۶ تا ۱۲۰) — اگر برای یک کادر فونت جدا تنظیم کنید، آن کادر از همین‌جا پیروی نمی‌کند:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=420).pack(anchor="e", padx=20, pady=(4, 4))
        font_row = tk.Frame(win, bg=_CARD)
        font_row.pack(anchor="e", padx=20)
        var_font = tk.StringVar(value=str(self._font_px))

        def bump(delta):
            try:
                cur = printing.parse_font_px(var_font.get())
            except ValueError:
                cur = 34
            var_font.set(str(max(6, min(120, cur + delta))))

        tk.Button(font_row, text="+", command=lambda: bump(2), relief="flat", bg="#e5e7eb",
                  fg=_TEXT, font=("Vazirmatn", 10, "bold"), width=3, cursor="hand2").pack(side="right")
        ent_font = tk.Entry(font_row, textvariable=var_font, width=5, font=("Vazirmatn", 11),
                            relief="flat", justify="center",
                            highlightthickness=1, highlightbackground="#d1d5db")
        ent_font.pack(side="right", ipady=3, padx=6)
        tk.Button(font_row, text="−", command=lambda: bump(-2), relief="flat", bg="#e5e7eb",
                  fg=_TEXT, font=("Vazirmatn", 10, "bold"), width=3, cursor="hand2").pack(side="right")

        # --- متن چاپ آزمایشی ---
        tk.Label(win, text="متن چاپ آزمایشی (متغیرها {date} و {time} جایگزین نمی‌شوند):",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold")).pack(anchor="e", padx=20, pady=(14, 4))
        txt_test = tk.Text(win, height=3, width=52, font=("Vazirmatn", 10), relief="flat",
                           bg="#fbfdfb", highlightthickness=1, highlightbackground="#d1d5db")
        txt_test.pack(fill="x", padx=20)
        txt_test.insert("1.0", self._test_text)

        bar = tk.Frame(win, bg=_CARD)
        bar.pack(fill="x", padx=20, pady=(12, 16))

        def save():
            try:
                font_px = printing.parse_font_px(var_font.get())
            except ValueError as exc:
                messagebox.showwarning("تنظیمات", str(exc), parent=win)
                return
            text = txt_test.get("1.0", "end-1c")
            if not text.strip():
                messagebox.showwarning("تنظیمات", "متن چاپ آزمایشی نمی‌تواند خالی باشد.", parent=win)
                return
            try:
                w = _mm(var_pw.get())
                h = _mm(var_ph.get())
                printing.build_user_devmode({}, w, h)  # اعتبارسنجی مضاعف
            except (ValueError, TypeError) as exc:
                messagebox.showwarning("تنظیمات", str(exc), parent=win)
                return
            self._font_px = font_px
            self._test_text = text
            self.history.set_kv("print_font_px", str(font_px))
            self.history.set_kv("test_print_text", text)
            self.history.set_kv("paper_w_mm", f"{w:g}")
            self.history.set_kv("paper_h_mm", f"{h:g}")
            printer_name = self.var_printer.get().strip()
            if printer_name:
                try:
                    level = printing.set_custom_paper_size(printer_name, w, h)
                    driver_msg = f" + درایور «{printer_name}» اعمال شد (سطح {level})"
                except RuntimeError as exc:
                    driver_msg = f" — ولی درایور اعمال نشد: {exc}"
            else:
                driver_msg = " (پرینتری انتخاب نشده؛ فقط در برنامه ذخیره شد)"
            self._set_status(f"تنظیمات ذخیره شد — ابعاد لیبل {w:g}×{h:g}mm{driver_msg}", ok=True)
            win.destroy()

        tk.Button(bar, text="ذخیره", command=save, relief="flat", bg=_BRAND, fg="white",
                  font=("Vazirmatn", 9, "bold"), cursor="hand2",
                  activebackground=_BRAND_DARK, activeforeground="white").pack(side="right")
        tk.Button(bar, text="بستن", command=win.destroy, relief="flat", bg="#e5e7eb", fg=_TEXT,
                  font=("Vazirmatn", 9), cursor="hand2").pack(side="left")
        self._center_on_root(win)

    # ------------------------------------------------ پیش‌نمایش جایگاه ------
    def open_position_preview(self):
        """«صفحهٔ سفید» را نشان می‌دهد و محتوا را با درگ اند دراپ جابه‌جا می‌کند (ادمین)."""
        if not self.is_admin:
            return self._admin_only("پیش‌نمایش جایگاه")
        try:
            off_x = printing.parse_offset(self.var_off_x.get())
            off_y = printing.parse_offset(self.var_off_y.get())
        except ValueError as exc:
            messagebox.showwarning("پیش‌نمایش", str(exc))
            return

        try:
            paper_w = float(str(self.history.get_kv("paper_w_mm", "40")).replace("٫", ".").replace(",", "."))
            paper_h = float(str(self.history.get_kv("paper_h_mm", "30")).replace("٫", ".").replace(",", "."))
            if not (5 <= paper_w <= 300 and 5 <= paper_h <= 300):
                paper_w, paper_h = 40.0, 30.0
        except ValueError:
            paper_w, paper_h = 40.0, 30.0

        win = tk.Toplevel(self.root)
        win.title("🎯 پیش‌نمایش جایگاه چاپ")
        win.configure(bg=_CARD)
        win.transient(self.root)
        win.resizable(False, False)

        header = tk.Frame(win, bg=_CARD)
        header.pack(fill="x", padx=18, pady=(12, 4))
        tk.Label(header, text="صفحهٔ سفید = ناحیهٔ چاپی چاپگر. محتوا را با ماوس بکشید؛ جایگاه همان‌جا تنظیم می‌شود.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right").pack(anchor="e")
        kind_row = tk.Frame(header, bg=_CARD)
        kind_row.pack(anchor="e", pady=(4, 0))
        var_kind = tk.StringVar(value="pass")
        from tkinter import font as _tkfont

        # --- ابعاد پیش‌نمایش = ناحیهٔ چاپی واقعی چاپگر (اگر درایور بدهد؛ وگرنه تنظیمات) ---
        printer_name = self.var_printer.get().strip()
        try:
            caps = printing.get_physical_caps(printer_name) if printer_name else None
        except Exception:
            caps = None
        dpi_eff = 203
        using_driver_area = False
        if caps:
            try:
                dpi_eff = (caps.get("dpi") or (203, 203))[0] or 203
                dev_w = max(1, int(caps["printable_px"][0]))
                dev_h = max(1, int(caps["printable_px"][1]))
                page_w_mm = max(2.0, caps["printable_px"][0] / dpi_eff * 25.4)
                page_h_mm = max(2.0, caps["printable_px"][1] / dpi_eff * 25.4)
                using_driver_area = True
            except Exception:
                caps = None
        if not using_driver_area:
            dev_w = max(1, int(round(paper_w * 8)))
            dev_h = max(1, int(round(paper_h * 8)))
            page_w_mm, page_h_mm = paper_w, paper_h

        scale = min(430.0 / page_w_mm, 300.0 / page_h_mm)
        page_w_px, page_h_px = max(60, int(page_w_mm * scale)), max(60, int(page_h_mm * scale))
        origin_x, origin_y = 30, 44
        disp_per_dev = page_w_px / dev_w   # پیکسل نمایش به ازای هر پیکسل دستگاه
        mm_per_dev = page_w_mm / dev_w     # میلی‌متر به ازای هر پیکسل دستگاه

        # بدنهٔ دوستونه: بوم سمت راست، پنل «آنچه درایور می‌فهمد» سمت چپ
        body = tk.Frame(win, bg=_CARD)
        body.pack(fill="both", expand=True, padx=14, pady=4)

        canvas = tk.Canvas(body, width=page_w_px + 60, height=page_h_px + 96,
                           bg="#e8ecef", highlightthickness=0)
        canvas.pack(side="right", padx=(6, 0))
        canvas.create_rectangle(origin_x, origin_y, origin_x + page_w_px, origin_y + page_h_px,
                                fill="#ffffff", outline="#94a3b8", width=2, tags="page")
        caption = (f"ناحیهٔ چاپی: {page_w_mm:.1f}×{page_h_mm:.1f} mm — از درایور"
                   if using_driver_area else
                   f"صفحه: {page_w_mm:.1f}×{page_h_mm:.1f} mm — از تنظیمات (درایور ابعاد را نداد)")
        canvas.create_text(origin_x + page_w_px // 2, origin_y - 16, text=caption,
                           fill="#64748b", font=("Vazirmatn", 8, "bold"))
        if using_driver_area:
            try:
                _dpi = dpi_eff
                _ox_mm = caps["physical_offset_px"][0] / _dpi * 25.4
                _oy_mm = caps["physical_offset_px"][1] / _dpi * 25.4
                _pw_mm = caps["physical_px"][0] / _dpi * 25.4
                _ph_mm = caps["physical_px"][1] / _dpi * 25.4
                if abs(_ox_mm) > 0.2 or abs(_oy_mm) > 0.2 or abs(_pw_mm - page_w_mm) > 0.5 or abs(_ph_mm - page_h_mm) > 0.5:
                    # لبهٔ فیزیکی لیبل نسبت به مبدأ (ناحیهٔ چاپی)
                    canvas.create_rectangle(origin_x - _ox_mm * scale, origin_y - _oy_mm * scale,
                                            origin_x + (_pw_mm - _ox_mm) * scale,
                                            origin_y + (_ph_mm - _oy_mm) * scale,
                                            outline="#f59e0b", dash=(6, 4), width=1, tags="page")
                    canvas.create_text(origin_x + 2, origin_y + page_h_px + 14,
                                       text="کادر زرد خط‌چین = لبهٔ فیزیکی لیبل (از درایور)",
                                       anchor="w", fill="#b45309", font=("Vazirmatn", 8), tags="page")
            except Exception:
                pass

        # -------- پنل «آنچه درایور می‌فهمد» (DEVMODE + PHYSICAL) --------
        side = tk.Frame(body, bg=_CARD, width=252)
        side.pack(side="left", fill="y", padx=(0, 4))
        tk.Label(side, text="🖨️ آنچه درایور می‌فهمد", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9, "bold")).pack(anchor="e")
        info = tk.Text(side, width=36, height=17, font=("Vazirmatn", 8), relief="flat",
                       bg="#fbfcfd", fg=_TEXT, highlightthickness=1,
                       highlightbackground="#d1d5db", wrap="word", state="disabled")
        info.pack(fill="both", expand=True, pady=(2, 4))

        def refresh_driver_panel():
            lines = []
            try:
                rows = printing.get_devmode_summary(printer_name) if printer_name else []
                if rows:
                    lines.append("— DEVMODE پیش‌فرض کاربر —")
                    lines.extend(f"{k}: {v}" for k, v in rows)
                else:
                    lines.append("DEVMODE: خوانده نشد (ویندوز/مجوز)")
            except Exception as exc:
                lines.append(f"DEVMODE: خطا — {exc}")
            lines.append("")
            try:
                ph = printing.get_physical_caps(printer_name) if printer_name else None
                if ph:
                    pwpx, phpx = ph["printable_px"]
                    wmm, hmm = ph["printable_mm"]
                    physw, physh = ph["physical_px"]
                    ox, oy = ph["physical_offset_px"]
                    dpix, dpiy = ph["dpi"]
                    _d = dpix or 203
                    lines.append("— ابعاد فیزیکی —")
                    lines.append(f"صفحهٔ فیزیکی: {physw}×{physh}px "
                                 f"({physw / _d * 25.4:.1f}×{physh / _d * 25.4:.1f}mm)")
                    lines.append(f"ناحیهٔ چاپی: {pwpx}×{phpx}px ({wmm}×{hmm}mm)")
                    lines.append(f"آفست فیزیکی: ({ox},{oy})px")
                    lines.append(f"تفکیک: {dpix}×{dpiy} dpi")
                else:
                    lines.append("ابعاد فیزیکی: در دسترس نیست")
            except Exception as exc:
                lines.append(f"ابعاد فیزیکی: خطا — {exc}")
            lines.append("")
            lines.append("— چاپ با DEVMODE صریح —")
            lines.append("هر job این ابعاد را با خودش می‌برد:")
            lines.append(f"{page_w_mm:.1f}×{page_h_mm:.1f} mm")
            lines.append("(از «⚙ تنظیمات»؛ مستقل از پیش‌فرض درایور)")
            info.config(state="normal")
            info.delete("1.0", "end")
            info.insert("1.0", "\n".join(lines))
            info.config(state="disabled")

        refresh_driver_panel()
        tk.Button(side, text="🔄 به‌روزرسانی", command=refresh_driver_panel,
                  relief="flat", bg="#e5e7eb", fg=_TEXT, font=("Vazirmatn", 8),
                  cursor="hand2").pack(anchor="e")
        tk.Label(side, text="برای تغییر: «⚙ تنظیمات» یا Printing Preferences",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 7),
                 wraplength=240, justify="right").pack(anchor="e", pady=(2, 0))

        state = {"x": off_x, "y": off_y, "items": [], "last": None}

        def sample_text(kind):
            tmpl = (self.txt_pass if kind == "pass" else self.txt_fail).get("1.0", "end-1c")
            now = datetime.now()
            status = "PASS" if kind == "pass" else "FAIL"
            ctx = {"serial": "123456", "date": now.strftime("%d/%m/%y"),
                   "time": now.strftime("%H:%M:%S"), "status": status,
                   "filename": "sample_report.txt"}
            return templates_text.render_template(tmpl or "", ctx)

        status_colors = {"ok": "#15803d", "tight": "#b45309", "overflow": "#b91c1c"}
        status_text = {"ok": "✅ مناسب", "tight": "⚠ تنگ — فونت را کمی کوچک‌تر کنید",
                       "overflow": "⛔ از لبه‌ها بیرون می‌زند"}

        def redraw():
            canvas.delete("content")
            kind = var_kind.get()
            text = sample_text(kind)
            panel_font = (self.var_font_pass if kind == "pass" else self.var_font_fail).get()
            eff = printing.resolve_font_px(panel_font, self._font_px)
            dev_per_mm = dev_w / page_w_mm
            off_x_px = int(round(state["x"] * dev_per_mm))
            off_y_px = -int(round(state["y"] * dev_per_mm))   # +Y = بالا
            k = disp_per_dev
            # اندازهٔ فونت روی محور نمایش: device_px × k؛ و چون tk اندازه را به «نقطه» می‌گیرد ÷(96/72)
            tk_size = max(8, int(round(eff * k * 72.0 / 96.0)))
            try:
                dfont = _tkfont.Font(family="Vazirmatn", size=tk_size, weight="bold")
            except Exception:
                dfont = None

            def text_w_disp(t):
                if dfont is not None:
                    return dfont.measure(t)
                return printing.estimate_text_width(t, eff) * k

            meas = printing.measure_layout(text, kind == "pass", dev_w, dev_h,
                                           font_height=eff,
                                           offset_x_px=off_x_px, offset_y_px=off_y_px,
                                           measure_fn=lambda t: max(1, int(text_w_disp(t) / k)))
            state["meas"] = meas

            def DX(v):
                return origin_x + v * k

            def DY(v):
                return origin_y + v * k

            if meas["box"]:
                x1, y1, x2, y2 = meas["box"]
                canvas.create_rectangle(DX(x1), DY(y1), DX(x2), DY(y2),
                                        outline="#0f766e", dash=(4, 3), width=2, tags="content")
            fnt = ("Vazirmatn", tk_size, "bold")
            for x, y, t, w_dev in meas["lines"]:
                line_ok = (x >= 0) and (x + w_dev <= dev_w)
                canvas.create_text(DX(x), DY(y), text=t, anchor="nw",
                                   fill="#1f2937" if line_ok else "#b91c1c",
                                   font=fnt, tags="content")
            readout.config(text=f"X = {state['x']:+.1f} mm    Y = {state['y']:+.1f} mm")
            btn_print.config(text=f"🖨 چاپ همین ({kind.upper()})")
            wr = int(round(meas["width_ratio"] * 100))
            hr = int(round(meas["height_ratio"] * 100))
            widest_mm = meas["max_line_width"] * mm_per_dev
            stats.config(text=f"📏 فونت مؤثر {meas['font_height']}px — پهن‌ترین خط {widest_mm:.1f}mm — "
                              f"پر شدگی عرض {wr}٪ | ارتفاع {hr}٪ — {len(meas['lines'])} خط — {status_text[meas['status']]}",
                         fg=status_colors[meas["status"]])

        drag = {"start_xy": None, "start_off": None}

        def on_press(event):
            drag["start_xy"] = (event.x, event.y)
            drag["start_off"] = (state["x"], state["y"])

        def on_motion(event):
            if drag["start_xy"] is None:
                return
            dx_mm = (event.x - drag["start_xy"][0]) / scale
            dy_mm = (event.y - drag["start_xy"][1]) / scale
            new_x = max(-100.0, min(100.0, drag["start_off"][0] + dx_mm))
            new_y = max(-100.0, min(100.0, drag["start_off"][1] - dy_mm))
            new_x = round(new_x * 2) / 2   # اسنپ نیم‌میلی‌متری
            new_y = round(new_y * 2) / 2
            if (new_x, new_y) != (state["x"], state["y"]):
                state["x"], state["y"] = new_x, new_y
                redraw()

        def committed_offsets():
            try:
                return (printing.parse_offset(self.var_off_x.get()),
                        printing.parse_offset(self.var_off_y.get()))
            except ValueError:
                return (0.0, 0.0)

        def is_dirty():
            cx, cy = committed_offsets()
            return (round(state["x"], 1), round(state["y"], 1)) != (round(cx, 1), round(cy, 1))

        def commit():
            self.var_off_x.set(f"{state['x']:g}")
            self.var_off_y.set(f"{state['y']:g}")
            self.history.set_kv("offset_x_mm", f"{state['x']:g}")
            self.history.set_kv("offset_y_mm", f"{state['y']:g}")
            self._sync_state_from_widgets()
            self._set_status(f"جایگاه لیبل در برنامه ثبت شد: X={state['x']:g}mm Y={state['y']:g}mm", ok=True)

        def on_release(_event):
            drag["start_xy"] = None
            drag["start_off"] = None
            redraw()

        canvas.tag_bind("content", "<ButtonPress-1>", on_press)
        canvas.tag_bind("content", "<B1-Motion>", on_motion)
        canvas.tag_bind("content", "<ButtonRelease-1>", on_release)
        # درگ از روی کادر هم کار کند
        canvas.tag_bind("page", "<ButtonPress-1>", lambda e: None)

        for label, value in (("کادر PASS", "pass"), ("کادر FAIL", "fail")):
            tk.Radiobutton(kind_row, text=label, variable=var_kind, value=value,
                           command=redraw, bg=_CARD, font=("Vazirmatn", 9),
                           activebackground=_CARD).pack(side="right", padx=6)

        readout = tk.Label(win, text="", bg=_CARD, fg=_TEXT, font=("Consolas", 11, "bold"))
        readout.pack(anchor="e", padx=18)
        stats = tk.Label(win, text="", bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9),
                         justify="right", wraplength=500)
        stats.pack(anchor="e", padx=18, pady=(2, 0))


        bar = tk.Frame(win, bg=_CARD)
        bar.pack(fill="x", padx=18, pady=(8, 14))

        def zero():
            state["x"] = state["y"] = 0.0
            redraw()

        tk.Button(bar, text="💾 ثبت جایگاه", command=lambda: (commit(), win.destroy()),
                  relief="flat", bg="#15803d", fg="white", font=("Vazirmatn", 9, "bold"),
                  cursor="hand2", activebackground="#166534", activeforeground="white").pack(side="right")
        btn_print = tk.Button(bar, text="🖨 چاپ همین (PASS)",
                              command=lambda: (commit(), self.test_template_print(var_kind.get())),
                              relief="flat", bg=_BRAND, fg="white", font=("Vazirmatn", 9, "bold"),
                              cursor="hand2")
        btn_print.pack(side="right", padx=6)
        tk.Button(bar, text="صفر کردن", command=zero, relief="flat", bg="#e5e7eb", fg=_TEXT,
                  font=("Vazirmatn", 9), cursor="hand2").pack(side="right", padx=6)
        def close():
            if is_dirty():
                answer = messagebox.askyesnocancel(
                    "ثبت جایگاه",
                    f"جایگاه هنوز ثبت نشده است (X={state['x']:g}mm Y={state['y']:g}mm).\n"
                    "«بله» = ثبت در برنامه و بستن — «خیر» = بستن بدون ثبت — «انصراف» = ماندن.",
                    parent=win)
                if answer is None:
                    return
                if answer:
                    commit()
            win.destroy()

        tk.Button(bar, text="بستن", command=close, relief="flat", bg="#e5e7eb", fg=_TEXT,
                  font=("Vazirmatn", 9), cursor="hand2").pack(side="left")

        redraw()
        self._center_on_root(win)

    # ------------------------------------------------ تنظیمات درایور -------
    def show_driver_settings(self):
        if not self.is_admin:
            return self._admin_only("تنظیمات درایور")
        name = self.var_printer.get().strip()
        if not name:
            messagebox.showwarning("تنظیمات درایور", "ابتدا پرینتری انتخاب کنید.")
            return
        win = tk.Toplevel(self.root)
        win.title(f"تنظیمات درایور — {name}")
        win.configure(bg=_CARD)
        win.resizable(False, False)
        win.transient(self.root)

        tk.Label(win, text=f"«{name}» — خلاصهٔ تنظیمات پیش‌فرض درایور:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 10, "bold")).pack(anchor="e", padx=18, pady=(14, 6))
        try:
            rows = printing.get_devmode_summary(name)
        except RuntimeError as exc:
            rows = []
            tk.Label(win, text=str(exc), bg=_CARD, fg=_ERR,
                     font=("Vazirmatn", 9)).pack(anchor="e", padx=18)
        if rows:
            grid = tk.Frame(win, bg=_CARD)
            grid.pack(fill="x", padx=18)
            for i, (fa, value) in enumerate(rows):
                tk.Label(grid, text=fa + ":", bg=_CARD, fg=_MUTED,
                         font=("Vazirmatn", 9)).grid(row=i, column=1, sticky="e", pady=2, padx=(0, 10))
                tk.Label(grid, text=value, bg=_CARD, fg=_TEXT, justify="left",
                         font=("Vazirmatn", 9), wraplength=420).grid(row=i, column=0, sticky="w", pady=2)
        else:
            tk.Label(win, text="(درایور این مقدارها را به برنامه نمی‌دهد — از دکمهٔ پایین استفاده کنید)",
                     bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8)).pack(anchor="e", padx=18)

        tk.Label(win, text="اندازه‌ها/فرم‌های موجود در درایور:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9, "bold")).pack(anchor="e", padx=18, pady=(12, 4))
        try:
            forms = printing.list_forms(name)
        except RuntimeError as exc:
            forms = []
            tk.Label(win, text=str(exc), bg=_CARD, fg=_ERR,
                     font=("Vazirmatn", 9)).pack(anchor="e", padx=18)
        txt = tk.Text(win, height=5, width=64, font=("Consolas", 9), relief="flat",
                      bg="#fbfdfb", highlightthickness=1, highlightbackground="#d1d5db")
        txt.pack(fill="x", padx=18)
        txt.insert("1.0", "\n".join(forms) if forms else "(هیچ فرمی گزارش نشد)")
        txt.config(state="disabled")

        tk.Label(win, text="ابعاد لیبل (Paper size): از «⚙ تنظیمات» بالا-راست تنظیم کنید؛ همان‌جا علاوه بر برنامه، مستقیماً روی همین درایور هم اعمال می‌شود.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=18, pady=(12, 10))

        bar = tk.Frame(win, bg=_CARD)
        bar.pack(fill="x", padx=18, pady=(4, 14))
        tk.Button(bar, text="باز کردن Printing Preferences…", command=lambda: self._driver_action(printing.open_printer_preferences, name),
                  relief="flat", bg=_BRAND, fg="white", font=("Vazirmatn", 9, "bold"),
                  cursor="hand2").pack(side="right")
        tk.Button(bar, text="خصویات پرینتر…", command=lambda: self._driver_action(printing.open_printer_properties, name),
                  relief="flat", bg="#e5e7eb", fg=_TEXT, font=("Vazirmatn", 9),
                  cursor="hand2").pack(side="right", padx=6)
        tk.Button(bar, text="چاپ صفحهٔ تست ویندوز", command=lambda: self._driver_action(printing.print_windows_test_page, name),
                  relief="flat", bg="#e5e7eb", fg=_TEXT, font=("Vazirmatn", 9),
                  cursor="hand2").pack(side="right", padx=6)
        tk.Button(bar, text="بستن", command=win.destroy, relief="flat", bg="#e5e7eb", fg=_TEXT,
                  font=("Vazirmatn", 9), cursor="hand2").pack(side="left")
        self._center_on_root(win)

    def _driver_action(self, action, name):
        try:
            action(name)
        except RuntimeError as exc:
            messagebox.showerror("تنظیمات درایور", str(exc))


    def _center_on_root(self, win):
        """پنجرهٔ فرزند را وسط پنجرهٔ اصلی (نسبت به خودِ برنامه) قرار می‌دهد."""
        win.update_idletasks()
        rx, ry = self.root.winfo_x(), self.root.winfo_y()
        rw, rh = self.root.winfo_width(), self.root.winfo_height()
        ww, wh = win.winfo_reqwidth(), win.winfo_reqheight()
        x = rx + max(0, (rw - ww) // 2)
        y = ry + max(0, (rh - wh) // 2)
        win.geometry(f"+{x}+{y}")

    # ------------------------------------------------ جایگاه لیبل ---------
    def _zero_offsets(self):
        if not self.is_admin:
            return self._admin_only("جایگاه لیبل")
        self.var_off_x.set("0")
        self.var_off_y.set("0")
        self._sync_state_from_widgets()
        self._set_status("جایگاه لیبل صفر شد", ok=True)

    # ------------------------------------------------ پوشه و پایش -------
    def choose_folder(self):
        if not self.is_admin:
            return self._admin_only("پوشهٔ گزارش‌ها")
        path = filedialog.askdirectory(title="انتخاب پوشهٔ گزارش‌های تست")
        if path:
            self.var_folder.set(path)
            self._save_settings()

    def toggle_watch(self):
        if self.watching:
            self.stop_watch()
        else:
            self.start_watch()

    def start_watch(self):
        folder = self.var_folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("پایش پوشه", "ابتدا پوشهٔ معتبر گزارش‌ها را انتخاب کنید.")
            return
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showwarning("پایش پوشه", "ابتدا پرینتر را انتخاب کنید.")
            return
        self._save_settings()
        self.watcher = FolderWatcher(folder, interval=config.WATCH_INTERVAL_SEC,
                                     stable_polls=config.STABLE_POLLS_BEFORE_READY,
                                     on_ready=self._on_new_file)
        self.watcher.mark_existing()   # فایل‌های قدیمی چاپ نشوند؛ فقط فایل‌های جدید بعد از شروع
        self.watcher.start()
        self.watching = True
        self.btn_watch.config(text="■  توقف پایش", bg=_DANGER, activebackground="#7f1d1d")
        self._set_status(f"در حال پایش پوشه: {folder}", ok=True)

    def stop_watch(self):
        if self.watcher:
            self.watcher.stop()
        self.watching = False
        self.btn_watch.config(text="▶  شروع پایش پوشه", bg=_BRAND, activebackground=_BRAND_DARK)
        self._set_status("پایش متوقف است", ok=None)

    def _on_new_file(self, path):
        printer = self._printer_name
        pass_tmpl = self._tmpl_pass
        fail_tmpl = self._tmpl_fail
        with self._print_lock:
            result, parsed = app_core.process_report(
                path, self.history, printer, pass_tmpl, fail_tmpl,
                self._off_x_mm, self._off_y_mm, self._font_px,
                self._font_pass, self._font_fail, **self._paper_kwargs())
        self.root.after(0, self._after_process, result, parsed)

    def _after_process(self, result, parsed):
        filename = (parsed or {}).get("filename", "")
        if result == "printed":
            self._set_status(f"چاپ شد: {filename}", ok=True)
        elif result == "duplicate":
            self._set_status(f"تکراری — چاپ نشد: {filename}", ok=None)
        elif result == "failed":
            self._set_status(f"چاپ ناموفق: {filename} — دوباره تلاش کنید", ok=False)
        elif result == "skipped_empty":
            self._set_status(f"متن چاپ این وضعیت خالی است — چیزی چاپ نشد: {filename}", ok=None)
        else:
            self._set_status(f"فایل خوانا نبود: {filename}", ok=False)
        self._refresh_stats()

    def process_existing(self):
        folder = self.var_folder.get().strip()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("پردازش فایل‌های موجود", "پوشهٔ معتبر نیست.")
            return
        self._save_settings()
        printer = self.var_printer.get().strip()
        pass_tmpl = self._tmpl_pass
        fail_tmpl = self._tmpl_fail
        if not printer:
            messagebox.showwarning("پردازش فایل‌های موجود", "پرینتری انتخاب نشده است.")
            return
        ok = messagebox.askyesno(
            "پردازش فایل‌های موجود",
            "فایل‌های PASS که قبلاً چاپ نشده‌اند چاپ می‌شوند؛ فایل‌های FAIL همیشه (هر بار) چاپ می‌شوند.\n"
            "متن چاپ خالی برای یک وضعیت یعنی آن فایل‌ها اصلاً چاپ نمی‌شوند.\nادامه می‌دهید؟")
        if not ok:
            return

        def work():
            counts = {"printed": 0, "duplicate": 0, "failed": 0, "error": 0, "skipped_empty": 0}
            for entry in sorted(os.listdir(folder)):
                if not entry.lower().endswith(".txt"):
                    continue
                result, _ = app_core.process_report(
                    os.path.join(folder, entry), self.history, printer,
                    pass_tmpl, fail_tmpl, self._off_x_mm, self._off_y_mm, self._font_px,
                    self._font_pass, self._font_fail, **self._paper_kwargs())
                counts[result] = counts.get(result, 0) + 1
            self.root.after(0, lambda: (
                self._set_status(
                    f"پردازش پایان یافت — چاپ‌شده: {counts['printed']} | تکراری: {counts['duplicate']} | "
                    f"ناموفق: {counts['failed']} | خطا: {counts['error']} | متن خالی: {counts['skipped_empty']}",
                    ok=counts["failed"] == 0),
                self._refresh_stats()))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------ آمار و تاریخچه -----
    def _refresh_stats(self):
        s = self.history.stats()
        self.var_stats.set(f"چاپ‌شده تاکنون: {s['printed']}   |   ناموفق: {s['failed']}   |   تکراری ردشده: {s['duplicates']}")

    def _set_status(self, text, ok=None):
        self.var_status.set(text)
        color = _OK if ok is True else (_ERR if ok is False else _MUTED)
        self.lbl_dot.config(fg=color)

    def show_history(self):
        win = tk.Toplevel(self.root)
        win.title("تاریخچهٔ چاپ — نگهداری تا ابد")
        win.configure(bg=_BG)
        win.geometry("980x480")
        cols = ("created_at", "result", "status", "unique_id", "filename", "printer")
        headers = {"created_at": "زمان", "result": "نتیجه", "status": "وضعیت",
                   "unique_id": "شناسه", "filename": "فایل", "printer": "پرینتر"}
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for c in cols:
            tree.heading(c, text=headers[c])
            tree.column(c, width=150 if c in ("filename", "unique_id") else 110, anchor="center")
        tree.pack(fill="both", expand=True, padx=10, pady=(10, 4))

        search_var = tk.StringVar()

        def reload_tree():
            tree.delete(*tree.get_children())
            for r in self.history.history(search=search_var.get().strip()):
                tree.insert("", "end", values=(r["created_at"], r["result"], r["status"],
                                               r["unique_id"], r["filename"], r["printer"]))

        bar = tk.Frame(win, bg=_BG)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        tk.Label(bar, text="جستجو:", bg=_BG, fg=_MUTED, font=("Vazirmatn", 9)).pack(side="right")
        tk.Entry(bar, textvariable=search_var, relief="flat",
                 highlightthickness=1, highlightbackground="#d1d5db").pack(
            side="right", fill="x", expand=True, padx=6, ipady=3)
        tk.Button(bar, text="نمایش", command=reload_tree, relief="flat",
                  bg="#e5e7eb", fg=_TEXT, font=("Vazirmatn", 9), cursor="hand2").pack(side="right", ipady=2, ipadx=10)
        reload_tree()

    def export_csv(self):
        if not self.is_admin:
            return self._admin_only("خروجی CSV تاریخچه")
        path = filedialog.asksaveasfilename(
            title="خروجی CSV تاریخچه", defaultextension=".csv",
            initialfile=f"print_history_{datetime.now():%Y%m%d_%H%M%S}.csv")
        if path:
            self.history.export_csv(path)
            messagebox.showinfo("خروجی", f"تاریخچه در فایل زیر ذخیره شد:\n{path}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--version":
        print(f"{config.APP_NAME} v{config.APP_VERSION}")
        return
    try:
        fonts.register_fonts()
        atexit.register(fonts.unregister_fonts)
    except Exception:
        pass  # فونت باندل نبود/ثبت نشد → برنامه با فونت پیش‌فرض اجرا می‌شود
    if config.LOGIN_REQUIRED:
        creds = login.run_login(config.DB_PATH)
        if not creds:
            return  # کاربر پنجرهٔ ورود را بست
        username, role = creds["username"], creds["role"]
    else:
        # حالت کامل بدون ورود (موقتی — فعلاً به خواست صاحب پروژه)
        username, role = "admin", "admin"
    root = tk.Tk()
    PrinterApp(root, username=username, role=role)
    root.mainloop()


if __name__ == "__main__":
    main()
