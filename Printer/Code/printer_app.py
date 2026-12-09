# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط گرافیکی (tkinter) — ورود، پایش پوشه، انتخاب پرینتر، متن PASS/FAIL
# Version: 1.31.12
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
import backup
import templates_text
import theme
import users_admin
import operators_panel
import permissions as perms
from watcher import EventFolderWatcher
from storage import PrintHistory

# رنگ‌ها از ماژول theme می‌آیند (منبع واحد — قانون ۴). کاربر تم را در «⚙ تنظیمات» عوض می‌کند.
# بازهٔ احتیاطی حرکت (mm) تا وقتی ابعاد متن اندازه‌گیری نشده؛ بعد از اولین
# محاسبه با printing.offset_room_for_text جایگزین می‌شود.
OFFSET_ROOM_FALLBACK = 100.0

_P = theme.current()
_BG = _P["BG"]
_SURFACE = _P["SURFACE"]
_CARD = _P["CARD"]
_FIELD = _P["FIELD"]
_BORDER = _P["BORDER"]
_TEXT = _P["TEXT"]
_MUTED = _P["MUTED"]
_OK = _P["OK"]
_ERR = _P["ERROR"]
_BANNER = _P["BANNER"]
_LOCK_NOTE = "  🔒 فقط ادمین"


ROLE_FA = {"admin": "ادمین", "operator": "اپراتور"}


class PrinterApp:
    def __init__(self, root, username, role, code=None, permissions=None):
        self.root = root
        self.username = username
        self.role = role
        self.is_admin = role == "admin"

        # قاعدهٔ مرکزی RTL: از این پس هر متن فارسی در هر ویجت، خودکار راست‌به‌چپ می‌شود
        # (بدون این، نقطه/دو نقطهٔ پایان جمله به سمت راست می‌پرید)
        theme.install_rtl_texts(tk, ttk)

        root.title(theme.rtl(f"{config.APP_NAME} v{config.APP_VERSION}"))
        root.geometry("1180x700")
        root.minsize(980, 640)
        theme.init_window(root, _P)

        self.history = PrintHistory(config.DB_PATH)
        self.users = auth.UserStore(config.DB_PATH)
        # کدِ چاپیِ همین کاربر (برای {user} روی لیبل) — اگر کد نداشته باشد نام کاربری
        self.user_code = (code or "").strip() or self.users.code_for(username) or username
        # سطح دسترسی مؤثر: admin = همه، operator = تیک‌خورده‌های ادمین
        self.permissions = perms.effective(role, permissions)
        self._backup_dir = (os.path.dirname(config.DB_PATH) or ".")   # پیش‌فرض گفت‌وگوی پشتیبان
        self.watcher = None
        self.watching = False
        self._print_lock = threading.Lock()
        self._tmpl_pass = config.DEFAULT_PASS_TEMPLATE
        self._tmpl_fail = config.DEFAULT_FAIL_TEMPLATE
        self._printer_name = ""
        self._folder = ""
        self._offsets = {"pass": (0.0, 0.0), "fail": (0.0, 0.0)}   # پروفایل جدا برای هر کادر
        self._dedup_parts = ["serial", "date", "time"]   # بخش‌های فعال شناسهٔ ضدتکرار ([] = خاموش)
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
        # همهٔ استایل‌های ttk از ماژول theme (تیره، بدون تکهٔ سفید) — قانون ۴
        style = ttk.Style(self.root)
        theme.configure_ttk(style, _P)

    # ------------------------------------------------ UI ----------------
    def _build_ui(self):
        """چیدمان اصلی (RTL) — همهٔ رنگ‌ها از پالت تم؛ هیچ ویجتی بدون bg نمی‌ماند."""
        self._build_banner()

        body = tk.Frame(self.root, bg=_BG)
        body.pack(fill="both", expand=True, padx=14, pady=10)

        # ردیف ۱: پرینتر + پوشه
        row1 = tk.Frame(body, bg=_BG)
        row1.pack(fill="x")

        frm_printer = self._section(row1, " پرینتر ویندوز " + ("" if self.can("printer") else _LOCK_NOTE),
                                    side="right")
        self.var_printer = tk.StringVar()
        self.cmb_printer = ttk.Combobox(frm_printer, textvariable=self.var_printer,
                                        state="readonly", font=("Vazirmatn", 9))
        self.cmb_printer.pack(side="right", fill="x", expand=True, padx=(0, 6))
        self.cmb_printer.bind("<<ComboboxSelected>>", lambda e: self._sync_state_from_widgets())
        self.btn_refresh = self._flat_button(frm_printer, "تازه‌سازی", self.refresh_printers)
        self.btn_refresh.pack(side="right", padx=(4, 0))
        self.btn_test = self._flat_button(frm_printer, "چاپ آزمایشی", self.test_print)
        self.btn_test.pack(side="right", padx=(4, 0))
        self.btn_driver = self._flat_button(frm_printer, "تنظیمات درایور…", self.show_driver_settings)
        self.btn_driver.pack(side="right", padx=(4, 0))
        self.btn_preview = self._flat_button(frm_printer, "🎯 پیش‌نمایش", self.open_position_preview,
                                             kind="accent")
        self.btn_preview.pack(side="right", padx=(4, 0))

        frm_folder = self._section(row1, " پوشهٔ گزارش‌های تست " + ("" if self.can("folder") else _LOCK_NOTE),
                                   side="right", padx=(0, 8))
        self.var_folder = tk.StringVar()
        self.ent_folder = tk.Entry(frm_folder, textvariable=self.var_folder,
                                   font=("Vazirmatn", 10),
                                   **theme.entry_widget_kwargs(_P))
        self.ent_folder.pack(side="right", fill="x", expand=True, ipady=3, padx=(0, 6))
        self.btn_folder = self._flat_button(frm_folder, "انتخاب پوشه…", self.choose_folder)
        self.btn_folder.pack(side="right")
        # «OPEN»: همان پوشهٔ انتخاب‌شده را در Explorer باز می‌کند (بدون گشتن دستی مسیر)
        self.btn_open_folder = self._flat_button(frm_folder, "📂 باز کردن", self.open_report_folder,
                                                 kind="accent")
        self.btn_open_folder.pack(side="right", padx=(0, 4))
        # «مشاهدهٔ لاگ»: print_debug.log را مستقیم باز می‌کند (عیب‌یابی چاپ)
        self.btn_view_log = self._flat_button(frm_folder, "📄 مشاهدهٔ لاگ", self.open_print_log)
        self.btn_view_log.pack(side="right", padx=(0, 4))

        # ردیف ۲: متن‌های PASS/FAIL
        frm_texts = tk.Frame(body, bg=_BG)
        frm_texts.pack(fill="both", expand=True, pady=(10, 0))
        self.txt_pass = self._text_panel(frm_texts, "متن چاپ PASS — داخل کادر" +
                                         ("" if self.can("templates") else _LOCK_NOTE),
                                         kind="pass", right=False)
        self.txt_fail = self._text_panel(frm_texts, "متن چاپ FAIL — بدون کادر" +
                                         ("" if self.can("templates") else _LOCK_NOTE),
                                         kind="fail", right=True)

        tk.Label(body,
                 text="متغیرها:  {serial}  {date}  {time}  {status}  {filename}  {id}  "
                      "{user} (= کد کاربر)  {username}   —   حین چاپ جایگزین می‌شوند",
                 fg=_MUTED, bg=_BG, font=("Vazirmatn", 8)).pack(anchor="e", pady=(4, 0))

        # پنل «اپراتورها»: فهرست خواندنیِ کاربران و کدها با جستجو (برای ادمین و اپراتور)
        self.panel_operators = None
        if self.can("view_codes"):
            self.panel_operators = operators_panel.build(
                body, self.users, palette=_P, can_manage=self.can("manage_users"),
                on_manage=self.open_users)

        self._build_statusbar()

    def _build_banner(self):
        """بنر دوطبقه: نوار عنوان با اسم برنامه + زیرنویس خوانا (بدون متن سفیدِ کم‌کنتراست).

        **v1.28.5:** ارتفاع از ۶۴ به ۸۴px و زیرنویس از ۸ به ۱۲pt بزرگ شد. قبلاً
        زیرنویس «چاپ خودکار نتیجهٔ تست ICT» زیر کادر/لبه می‌افتاد و دیده نمی‌شد.
        """
        banner = tk.Frame(self.root, bg=_BANNER, height=84)
        banner.pack(fill="x")
        banner.pack_propagate(False)
        # نوار لهجهٔ پایین بنر (خط نازک تزئینی)
        accent_line = tk.Frame(self.root, bg=_P["ACCENT"], height=3)
        accent_line.pack(fill="x")
        left = tk.Frame(banner, bg=_BANNER)
        left.pack(side="right", padx=18, pady=6)
        tk.Label(left, text="ICT Printer", bg=_BANNER, fg=_TEXT,
                 font=("Vazirmatn", 18, "bold")).pack(anchor="e")
        tk.Label(left, text="چاپ خودکار نتیجهٔ تست ICT", bg=_BANNER, fg=_P["BANNER_SUB"],
                 font=("Vazirmatn", 12)).pack(anchor="e", pady=(2, 0))

        right = tk.Frame(banner, bg=_BANNER)
        right.pack(side="left", padx=18, pady=10)
        self.var_user_chip = tk.StringVar(value=self._user_chip_text())
        tk.Label(right, textvariable=self.var_user_chip, bg=_BANNER, fg=_P["BANNER_SUB"],
                 font=("Vazirmatn", 9, "bold")).pack(side="left", padx=(0, 12))
        self.btn_users = self._banner_button(right, "👥 کاربران", self.open_users)
        self.btn_users.pack(side="left", padx=4)
        self.btn_settings = self._banner_button(right, "⚙ تنظیمات", self.open_settings)
        self.btn_settings.pack(side="left", padx=4)
        self._banner_button(right, "تغییر رمز", self.change_password).pack(side="left", padx=4)
        self._banner_button(right, "خروج", self.on_close, kind="danger").pack(side="left", padx=4)

    def can(self, permission):
        """آیا کاربر جاری این مجوز را دارد؟ (منبع واحد: permissions.py)"""
        return permission in self.permissions

    def _user_chip_text(self):
        """متن بنر: نام کاربری + کدِ چاپی + نقش (در حالت بدون ورود، حالت کامل)."""
        if not config.LOGIN_REQUIRED:
            return theme.ui("حالت کامل — بدون ورود")
        who = self.username
        if self.user_code and self.user_code != self.username:
            who = f"{self.username} ({self.user_code})"
        # قاعدهٔ واحد RTL (§۴۲): نام لاتین داخل جملهٔ فارسی از theme.ui رد می‌شود
        return theme.ui(f"{who}  ·  {ROLE_FA.get(self.role, self.role)}")

    def _refresh_user_code(self):
        """بعد از تغییر کاربران/کدها، کدِ نشست فعلی و چیپ بنر تازه می‌شود."""
        try:
            self.user_code = self.users.code_for(self.username) or self.username
        except Exception:
            self.user_code = self.username
        try:
            self.var_user_chip.set(self._user_chip_text())
        except (tk.TclError, AttributeError):
            pass
        try:
            self.panel_operators.refresh()      # فهرست پایین پنجره هم تازه شود
        except (AttributeError, tk.TclError):
            pass

    def open_users(self):
        """پنجرهٔ مدیریت کاربران — فقط ادمین."""
        if not self.can("manage_users"):
            return self._admin_only("مدیریت کاربران")
        return users_admin.open_users_window(
            self.root, self.users, self.username, on_changed=self._refresh_user_code)

    def _build_statusbar(self):
        statusbar = tk.Frame(self.root, bg=_SURFACE, height=32)
        statusbar.pack(side="bottom", fill="x")
        statusbar.pack_propagate(False)
        self.lbl_dot = tk.Label(statusbar, text="●", bg=_SURFACE, fg=_MUTED,
                                font=("Vazirmatn", 10))
        self.lbl_dot.pack(side="right", padx=(6, 10))
        self.var_status = tk.StringVar(value="در حال راه‌اندازی پایش خودکار…")
        self.lbl_status = tk.Label(statusbar, textvariable=self.var_status, bg=_SURFACE,
                                   fg=_TEXT, font=("Vazirmatn", 9))
        self.lbl_status.pack(side="right")
        self.var_stats = tk.StringVar(value="")
        tk.Label(statusbar, textvariable=self.var_stats, bg=_SURFACE, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(side="left", padx=10)
        self.btn_export_csv = self._flat_button(statusbar, "خروجی CSV تاریخچه", self.export_csv,
                                                kind="muted", font=("Vazirmatn", 8))
        self.btn_export_csv.pack(side="left", padx=2)
        self.btn_history = self._flat_button(statusbar, "تاریخچهٔ چاپ…", self.show_history,
                                             kind="muted", font=("Vazirmatn", 8))
        self.btn_history.pack(side="left", padx=2)

    # ------------------------------------------------ سازنده‌های کوچک ویجت ---
    def _section(self, parent, title, side="right", padx=None):
        """کارت LabelFrame تیره با عنوان لهجه‌ای (یک‌دست در کل برنامه)."""
        frame = tk.LabelFrame(parent, text=" " + title + " ", bg=_CARD, fg=_P["ACCENT"],
                             labelanchor="ne", padx=8, pady=8,
                             highlightthickness=1, highlightbackground=_BORDER)
        frame.pack(side=side, fill="x", expand=True, padx=padx if padx is not None else (6, 0))
        return frame

    def _flat_button(self, parent, text, command, kind="neutral", font=("Vazirmatn", 9),
                     **extras):
        """دکمهٔ تخت با رنگ‌های تم (bg/fg/hover از theme.flat_button)."""
        bg, fg, hover = theme.flat_button(kind, _P)
        button = tk.Button(parent, text=text, command=command, relief="flat",
                           bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
                           font=font, cursor="hand2", bd=0, padx=8, pady=2, **extras)
        return button

    def _banner_button(self, parent, text, command, kind="ghost"):
        """دکمهٔ داخل بنر — پس‌زمینهٔ بنر با هاور روشن‌تر."""
        bg, fg, hover = theme.flat_button(kind, _P)
        return tk.Button(parent, text=text, command=command, relief="flat", bd=0,
                         bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
                         font=("Vazirmatn", 8, "bold"), cursor="hand2",
                         padx=10, pady=3)

    def _text_panel(self, parent, title, kind, right):
        frame = tk.LabelFrame(parent, text=" " + title + " ", bg=_CARD, fg=_P["ACCENT"],
                              labelanchor="ne", padx=6, pady=6,
                              highlightthickness=1, highlightbackground=_BORDER)
        frame.pack(side="right" if right else "left", fill="both", expand=True,
                   padx=(0, 7) if right else (7, 0))
        # توجه: tk.Text گزینهٔ justify ندارد (فقط tk.Entry دارد). راست‌چینی متن
        # از گزینهٔ سراسری «*Text*justify» در theme.init_window می‌آید.
        txt = tk.Text(frame, height=6, width=38, font=("Vazirmatn", 11),
                      padx=6, pady=6, wrap="word",
                      **theme.entry_widget_kwargs(_P))
        theme.rtl_text(txt, "right")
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
                       justify="center", **theme.entry_widget_kwargs(_P))
        ent.pack(side="right", ipady=2, padx=(6, 0))
        setattr(self, f"ent_font_{kind}", ent)
        btn = self._flat_button(foot, "🖨 چاپ تست",
                                lambda: self.test_template_print(kind),
                                font=("Vazirmatn", 8, "bold"))
        btn.pack(side="left")
        setattr(self, f"btn_test_{kind}", btn)
        return txt

    # ------------------------------------------------ قفل نقش -----------
    def _apply_role(self):
        """قفل ویجت‌ها بر اساس «سطح دسترسی» هر کاربر (نه فقط نقش)."""
        if not self.can("folder"):
            self.ent_folder.config(state="disabled")
            self.btn_folder.config(state="disabled")
            self.btn_open_folder.config(state="disabled")
        if not self.can("printer"):
            self.cmb_printer.config(state="disabled")
            self.btn_refresh.config(state="disabled")
        if not self.can("settings"):
            self.btn_driver.config(state="disabled")
            self.btn_settings.config(state="disabled")
        if not self.can("print"):
            self.btn_test.config(state="disabled")
            self.btn_preview.config(state="disabled")
            self.btn_test_pass.config(state="disabled")
            self.btn_test_fail.config(state="disabled")
        if not self.can("templates"):
            self.txt_pass.config(state="disabled")
            self.txt_fail.config(state="disabled")
            self.ent_font_pass.config(state="disabled")
            self.ent_font_fail.config(state="disabled")
        if not self.can("export_csv"):
            self.btn_export_csv.config(state="disabled")
        if not self.can("history"):
            self.btn_history.config(state="disabled")
        if not self.can("manage_users"):
            self.btn_users.config(state="disabled")

    def _paper_kwargs(self):
        """ابعاد لیبل برای print_label — اولویت با تنظیمات ذخیره‌شده، بعد خودِ درایور.

        **v1.28.5:** دیگر عدد ثابت ۴۰×۳۰ در کد نیست. اگر کاربر ذخیره نکرده باشد،
        ابعاد از درایور پرینتر خوانده می‌شود (خواستهٔ صاحب پروژه: «هر چی مربوط به
        پرینتر هست رو باید از خودش بخونی»). اگر هیچ‌کدام نبود، خالی برمی‌گردد تا
        `CreatePrinterDC` با پیش‌فرض درایور کار کند.
        """
        try:
            w = float(str(self.history.get_kv("paper_w_mm", "")).replace("٫", ".").replace(",", "."))
            h = float(str(self.history.get_kv("paper_h_mm", "")).replace("٫", ".").replace(",", "."))
            if 5 <= w <= 300 and 5 <= h <= 300:
                return {"paper_width_mm": w, "paper_height_mm": h}
        except (ValueError, TypeError):
            pass
        # تنظیمات ذخیره نشده ← از خود درایور بخوان
        try:
            detected = printing.detect_paper_mm(self.var_printer.get().strip())
        except Exception:
            detected = None
        if detected:
            try:
                return {"paper_width_mm": detected[0], "paper_height_mm": detected[1]}
            except (ValueError, TypeError, IndexError):
                pass
        return {}

    def _admin_only(self, what):
        """پیام «بدون مجوز» — نام تابع برای سازگاری با کدهای قبلی حفظ شده است."""
        messagebox.showinfo("بدون دسترسی",
                            theme.ui(f"دسترسی «{what}» برای حساب شما فعال نیست.\n"
                                     "از ادمین بخواهید در پنجرهٔ «👥 کاربران» آن را فعال کند."))

    # ------------------------------------------------ کش وضعیت ----------
    def _sync_state_from_widgets(self):
        try:
            self._tmpl_pass = self.txt_pass.get("1.0", "end-1c")
            self._tmpl_fail = self.txt_fail.get("1.0", "end-1c")
            self._printer_name = self.var_printer.get().strip()
            self._folder = self.var_folder.get().strip()
            self._font_pass = self.var_font_pass.get().strip()
            self._font_fail = self.var_font_fail.get().strip()
        except (tk.TclError, ValueError):
            # مقدار نامعتبر ← همان آخرین مقدار معتبر می‌ماند
            pass

    # ------------------------------------------------ تنظیمات -----------
    def _load_offsets(self):
        """آفست چاپ برای PASS و FAIL جدا می‌خواند؛ اگر کلید جدید نبود، از کلید قدیمی (مشترک) مهاجرت می‌کند."""
        legacy_x = self.history.get_kv("offset_x_mm", "0")
        legacy_y = self.history.get_kv("offset_y_mm", "0")
        offsets = {}
        for kind in ("pass", "fail"):
            try:
                x = printing.parse_offset(self.history.get_kv(f"offset_{kind}_x_mm", legacy_x))
            except ValueError:
                x = 0.0
            try:
                y = printing.parse_offset(self.history.get_kv(f"offset_{kind}_y_mm", legacy_y))
            except ValueError:
                y = 0.0
            offsets[kind] = (x, y)
        return offsets

    def _load_settings(self):
        self.var_folder.set(self.history.get_kv("folder", ""))
        saved_printer = self.history.get_kv("printer", "")
        self.refresh_printers(select=saved_printer)
        self.txt_pass.insert("1.0", self.history.get_kv("pass_template", config.DEFAULT_PASS_TEMPLATE))
        self.txt_fail.insert("1.0", self.history.get_kv("fail_template", config.DEFAULT_FAIL_TEMPLATE))
        self._offsets = self._load_offsets()
        raw_dedup = self.history.get_kv("dedup_parts", "")
        if raw_dedup:
            self._dedup_parts = [p for p in raw_dedup.split(",") if p]
        else:   # مهاجرت از dedup_mode قدیمی
            legacy = self.history.get_kv("dedup_mode", "")
            self._dedup_parts = {"datetime": ["date", "time"], "filename": ["filename"],
                                 "serial_datetime": ["serial", "date", "time"],
                                 "auto": ["serial", "date", "time"],
                                 "none": []}.get(legacy, ["serial", "date", "time"])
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
        self.start_watch(mark_existing=True)   # پایش خودکار از همان لحظهٔ اجرا

    def _save_settings(self):
        self._sync_state_from_widgets()
        # جایگاه چاپ (آفست) **شخصی و مربوط به همین دستگاه** است، نه تنظیم سیستم؛
        # پس همیشه ذخیره می‌شود. قبلاً داخل شرط مجوز بود و آفست اپراتوری که فقط
        # مجوز چاپ داشت با بستن برنامه گم می‌شد («فقط باید تنظیمات ذخیره بشه»).
        for kind in ("pass", "fail"):
            ox, oy = self._offsets.get(kind, (0.0, 0.0))
            self.history.set_kv(f"offset_{kind}_x_mm", f"{ox:g}")
            self.history.set_kv(f"offset_{kind}_y_mm", f"{oy:g}")
        if any(self.can(key) for key in ("folder", "printer", "templates", "settings")):
            self.history.set_kv("folder", self.var_folder.get())
            self.history.set_kv("printer", self.var_printer.get())
            self.history.set_kv("pass_template", self.txt_pass.get("1.0", "end-1c"))
            self.history.set_kv("fail_template", self.txt_fail.get("1.0", "end-1c"))
            self.history.set_kv("pass_font_px", self.var_font_pass.get().strip())
            self.history.set_kv("fail_font_px", self.var_font_fail.get().strip())
        self._restart_watch()

    def on_close(self):
        self._closing = True
        try:
            self._save_settings()
        finally:
            self.stop_watch()
            self.root.destroy()

    # ------------------------------------------------ تغییر رمز ----------
    def change_password(self):
        win = tk.Toplevel(self.root)
        win.title(theme.rtl("تغییر رمز"))
        win.configure(bg=_CARD)
        win.resizable(False, False)
        win.transient(self.root)
        theme.darken_window_frame(win)

        users = self.users.list_users()
        tk.Label(win, text="تغییر رمز عبور", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 11, "bold")).pack(pady=(14, 10), padx=24)

        if self.can("manage_users"):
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

        if not self.can("manage_users"):
            tk.Label(win, text="رمز فعلی", bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9)).pack(anchor="e", padx=24)
            tk.Entry(win, textvariable=var_old, show="●", width=32, justify="right",
                     **theme.entry_widget_kwargs(_P)).pack(ipady=3, pady=(2, 8), padx=24)

        for label, var in (("رمز جدید", var_new), ("تکرار رمز جدید", var_new2)):
            tk.Label(win, text=label, bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9)).pack(anchor="e", padx=24)
            tk.Entry(win, textvariable=var, show="●", width=32, justify="right",
                     **theme.entry_widget_kwargs(_P)).pack(ipady=3, pady=(2, 8), padx=24)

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
            if not self.can("manage_users"):
                # بدون مجوز مدیریت کاربران: رمز فعلی خودش باید درست باشد
                if self.users.verify(user, var_old.get()) is None:
                    lbl_err.config(text="رمز فعلی اشتباه است.")
                    return
            self.users.set_password(user, new)
            messagebox.showinfo("تغییر رمز",
                            theme.rtl(f"رمز «{user}» با موفقیت عوض شد."), parent=win)
            win.destroy()

        self._flat_button(win, "ذخیرهٔ رمز", save, kind="accent",
                          font=("Vazirmatn", 10, "bold")).pack(ipady=4, ipadx=16, pady=(2, 16))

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
        if not self.can("print"):
            return self._admin_only("چاپ آزمایشی")
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showwarning("چاپ آزمایشی", theme.ui("پرینتری انتخاب نشده است."))
            return
        off_x, off_y = self._offsets["pass"]
        try:
            printing.print_label(printer, self._test_text, box=True,
                                 offset_x_mm=off_x, offset_y_mm=off_y,
                                 font_height_px=self._font_px,
                                 **self._paper_kwargs())
            self._set_status(f"چاپ آزمایشی ارسال شد — جایگاه X={off_x}mm Y={off_y}mm — فونت {self._font_px}px", ok=True)
        except Exception as exc:
            messagebox.showerror("چاپ آزمایشی",
                                 theme.ui(f"چاپ با خطا مواجه شد:\n{exc}\n\n"
                                          f"جزئیات کامل در فایل لاگ:\n{printing.debug_log_path()}"))

    # ------------------------------------------------ چاپ تستِ کادر ----------
    def test_template_print(self, kind):
        """کادر PASS/FAIL را با مقادیر نمونه چاپ می‌کند تا ادمین متن و فونت را ببیند."""
        if not self.can("print"):
            return self._admin_only(f"چاپ تست {kind.upper()}")
        printer = self.var_printer.get().strip()
        if not printer:
            messagebox.showwarning("چاپ تست", theme.ui("پرینتری انتخاب نشده است."))
            return
        txt = self.txt_pass if kind == "pass" else self.txt_fail
        template = txt.get("1.0", "end-1c")
        if not template.strip():
            messagebox.showwarning("چاپ تست", theme.ui("متن کادر خالی است."))
            return
        off_x, off_y = self._offsets[kind]
        panel_font = (self.var_font_pass if kind == "pass" else self.var_font_fail).get()
        eff_font = printing.resolve_font_px(panel_font, self._font_px)
        now = datetime.now()
        status = "PASS" if kind == "pass" else "FAIL"
        sample_ctx = {"serial": "123456", "date": now.strftime("%d/%m/%y"),
                      "time": now.strftime("%H:%M:%S"), "status": status,
                      "filename": "sample_report.txt", "id": "123456",
                      "user": self.user_code, "username": self.username,
                      "user_code": self.user_code}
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
                                 theme.ui(f"چاپ با خطا مواجه شد:\n{exc}\n\n"
                                          f"جزئیات در فایل لاگ:\n{printing.debug_log_path()}"))

    # ------------------------------------------------ ⚙ منوی تنظیمات --------
    def open_settings(self):
        """منوی تنظیمات (چرخ‌دنده) — موارد ریز برنامه؛ فقط ادمین."""
        if not self.can("settings"):
            return self._admin_only("تنظیمات")
        win = tk.Toplevel(self.root)
        win.title(theme.rtl("⚙ تنظیمات — ICT Printer"))
        win.configure(bg=_CARD)
        win.resizable(False, False)
        win.transient(self.root)
        theme.darken_window_frame(win)

        tk.Label(win, text="تنظیمات برنامه", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 12, "bold")).pack(anchor="e", padx=20, pady=(14, 2))
        tk.Label(win, text=f"نسخه: {config.APP_VERSION}", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(anchor="e", padx=20, pady=(0, 6))

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=14, pady=(0, 4))
        tab_print = tk.Frame(nb, bg=_CARD)
        tab_text = tk.Frame(nb, bg=_CARD)
        tab_dedup = tk.Frame(nb, bg=_CARD)
        tab_theme = tk.Frame(nb, bg=_CARD)
        tab_backup = tk.Frame(nb, bg=_CARD)
        nb.add(tab_theme, text=" 🎨 ظاهر برنامه ")
        nb.add(tab_print, text=" 🖨 چاپ و ابعاد ")
        nb.add(tab_text, text=" 🖋 متن چاپ آزمایشی ")
        nb.add(tab_dedup, text=" 🔁 تشخیص تکرار PASS ")
        nb.add(tab_backup, text=" 💾 پشتیبان و بازگردانی ")

        # --- ظاهر برنامه: انتخاب تم تاریک با پیش‌نمایش رنگ‌ها ---
        tk.Label(tab_theme, text="تم رنگی برنامه — پس از «ذخیره»، برنامه با همین تم دوباره باز می‌شود:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(10, 6))
        var_theme = tk.StringVar(value=theme.current_name())
        for name in theme.theme_names():
            row = tk.Frame(tab_theme, bg=_CARD)
            row.pack(anchor="e", fill="x", padx=24, pady=2)
            palette = theme.THEMES[name]
            # نمونهٔ رنگ‌های همان تم (قابل دیدن قبل از انتخاب)
            swatch = tk.Frame(row, bg=palette["CARD"], highlightthickness=1,
                              highlightbackground=palette["BORDER"])
            swatch.pack(side="right", padx=(0, 8))
            for color in (palette["BG"], palette["CARD"], palette["FIELD"],
                          palette["ACCENT"], palette["ACCENT_DEEP"], palette["ERROR"]):
                tk.Frame(swatch, bg=color, width=14, height=14).pack(side="right", padx=1, pady=1)
            ttk.Radiobutton(row, text=theme.theme_label(name), value=name,
                            variable=var_theme,
                            style="Dark.TRadiobutton").pack(side="right")
            tk.Label(row, text=name, bg=_CARD, fg=_MUTED,
                     font=("Consolas", 8)).pack(side="right", padx=(0, 6))
        tk.Label(tab_theme, text="«مشکی خالص» تیره‌ترین حالت است؛ اگر روی مانیتور خط تولید تیره به‌نظر می‌رسد، "
                                 "از فیروزه‌ای یا آبی آسمانی استفاده کنید.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(10, 2))

        def _mm(text):
            raw = str(text or "").strip().replace("٬", "").replace(",", ".")
            try:
                v = float(raw)
            except ValueError:
                raise ValueError("ابعاد لیبل باید عدد باشند (مثلاً ۴۰ و ۳۰)")
            if not (5 <= v <= 300):
                raise ValueError("ابعاد لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
            return v

        # --- ابعاد لیبل: نمایش + اعمال مستقیم روی درایور ---
        tk.Label(tab_print, text="ابعاد لیبل (میلی‌متر) — با «ذخیره» علاوه بر برنامه، همین‌جا مستقیماً روی درایور پرینتر انتخابی هم اعمال می‌شود:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(4, 4))
        # مقدار پیش‌فرض: تنظیمات ذخیره‌شده ← درایور خود پرینتر (نه عدد ثابت ۴۰×۳۰)
        saved_w = self.history.get_kv("paper_w_mm", "")
        saved_h = self.history.get_kv("paper_h_mm", "")
        if not (saved_w and saved_h):
            try:
                _detected = printing.detect_paper_mm(self.var_printer.get().strip())
            except Exception:
                _detected = None
            if _detected:
                saved_w, saved_h = f"{_detected[0]:g}", f"{_detected[1]:g}"
        var_pw = tk.StringVar(value=saved_w)
        var_ph = tk.StringVar(value=saved_h)
        paper_row = tk.Frame(tab_print, bg=_CARD)
        paper_row.pack(anchor="e", padx=20)
        tk.Label(paper_row, text="عرض:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="left")
        tk.Entry(paper_row, textvariable=var_pw, width=5, font=("Vazirmatn", 11),
                 justify="center", **theme.entry_widget_kwargs(_P)).pack(side="left", ipady=3, padx=(8, 0))
        tk.Label(paper_row, text="ارتفاع:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="left")
        tk.Entry(paper_row, textvariable=var_ph, width=5, font=("Vazirmatn", 11),
                 justify="center", **theme.entry_widget_kwargs(_P)).pack(side="left", ipady=3, padx=(8, 0))
        # --- ابعاد «صفحهٔ سفید» (محدودهٔ مجاز جابه‌جایی) — v1.31.8 ---
        # درخواست: «نباید بشه تا بی‌نهایت رفت؛ دو تا عدد دیگه برای ابعاد این صفحهٔ
        # سفید … حداقل باید ۱۰ میلی‌متر بزرگ‌تر از ابعاد لیبل باشه از هر طرف.»
        _saved_cw = self.history.get_kv("preview_canvas_w_mm", "")
        _saved_ch = self.history.get_kv("preview_canvas_h_mm", "")
        var_cw = tk.StringVar(value=_saved_cw)
        var_ch = tk.StringVar(value=_saved_ch)
        canvas_lbl = tk.Label(
            tab_print,
            text="ابعاد صفحهٔ سفید پیش‌نمایش (میلی‌متر) — محدوده‌ای که کادر می‌تواند در آن جابه‌جا شود. "
                 "حداقل ۱۰ میلی‌متر بزرگ‌تر از لیبل از هر طرف (خالی = خودکار):",
            bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right", wraplength=430)
        canvas_lbl.pack(anchor="e", padx=20, pady=(8, 4))
        canvas_row = tk.Frame(tab_print, bg=_CARD)
        canvas_row.pack(anchor="e", padx=20)
        tk.Label(canvas_row, text="عرض صفحه:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="left")
        tk.Entry(canvas_row, textvariable=var_cw, width=5, font=("Vazirmatn", 11),
                 justify="center", **theme.entry_widget_kwargs(_P)).pack(side="left", ipady=3, padx=(8, 0))
        tk.Label(canvas_row, text="ارتفاع صفحه:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="left")
        tk.Entry(canvas_row, textvariable=var_ch, width=5, font=("Vazirmatn", 11),
                 justify="center", **theme.entry_widget_kwargs(_P)).pack(side="left", ipady=3, padx=(8, 0))
        canvas_hint = tk.Label(tab_print, text="", bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8),
                               justify="right", wraplength=430)
        canvas_hint.pack(anchor="e", padx=20, pady=(2, 4))

        def _refresh_canvas_hint(*_args):
            """حداقل مجاز را زنده نشان می‌دهد تا کاربر بداند چرا عددش بالا می‌رود."""
            try:
                lw = _mm(var_pw.get())
                lh = _mm(var_ph.get())
                cw, ch = printing.preview_canvas_mm(lw, lh, var_cw.get(), var_ch.get())
                canvas_hint.config(
                    text=f"حداقل مجاز: {lw + 20:g}×{lh + 20:g}mm — مقدار فعلی: {cw:g}×{ch:g}mm "
                         f"(فضای حرکت {(cw - lw) / 2:g}mm از هر طرف)", fg=_P["MUTED"])
            except (ValueError, TypeError):
                canvas_hint.config(text="(ابتدا ابعاد لیبل را درست وارد کنید)", fg=_P["DANGER_BTN"])

        for _v in (var_pw, var_ph, var_cw, var_ch):
            _v.trace_add("write", _refresh_canvas_hint)
        _refresh_canvas_hint()

        driver_hint = tk.Label(tab_print, text="", bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8),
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

        # --- تشخیص تکرار PASS (تیک‌زدنی) ---
        tk.Label(tab_dedup, text="بخش‌های شناسهٔ تکرار PASS (هر PASS با این شناسه فقط یک‌بار چاپ می‌شود؛ FAIL همیشه چاپ می‌شود):",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(12, 2))
        tk.Label(tab_dedup, text="شناسه = ترکیبِ مقدارِ بخش‌های تیک‌خورده (با « | » جدا می‌شود)؛ فیلدهای خالی نادیده گرفته می‌شوند.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(0, 6))
        var_d_serial = tk.BooleanVar(value="serial" in self._dedup_parts)
        var_d_date = tk.BooleanVar(value="date" in self._dedup_parts)
        var_d_time = tk.BooleanVar(value="time" in self._dedup_parts)
        var_d_filename = tk.BooleanVar(value="filename" in self._dedup_parts)
        for value_text, var in (("سریال (Serial Number)", var_d_serial),
                                ("تاریخ (Date)", var_d_date),
                                ("ساعت (Time)", var_d_time),
                                ("نام فایل", var_d_filename)):
            ttk.Checkbutton(tab_dedup, text=value_text, variable=var,
                            style="Dark.TCheckbutton").pack(anchor="e", padx=26, pady=2)
        tk.Label(tab_dedup, text="نمونه: «123456 | 01/05/26 | 07:28:43»",
                 bg=_CARD, fg=_MUTED, font=("Consolas", 8)).pack(anchor="e", padx=26, pady=(6, 0))
        tk.Label(tab_dedup, text="اگر هیچ‌کدام تیک نخورده باشند، ضدتکرار خاموش است — هر PASS هم مثل FAIL هر بار چاپ می‌شود.",
                 bg=_CARD, fg=_ERR, font=("Vazirmatn", 8, "bold"), justify="right",
                 wraplength=400).pack(anchor="e", padx=20, pady=(12, 2))

        # --- پشتیبان و بازگردانی (فقط ادمین؛ هر سه بخش داده در یک فایل است) ---
        tk.Label(tab_backup,
                 text="تنظیمات، کاربران (با نقش و سطح دسترسی) و کل تاریخچهٔ چاپ همه در یک دیتابیس‌اند؛ "
                      "پشتیبان یعنی یک کپی کامل از همین فایل.",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(12, 2))
        tk.Label(tab_backup, text=f"محل ذخیرهٔ فعلی: {config.DB_PATH}", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(0, 4))
        lbl_backup = tk.Label(tab_backup, text="", bg=_CARD, fg=_MUTED,
                              font=("Vazirmatn", 8), justify="right", anchor="e",
                              wraplength=430)
        lbl_backup.pack(anchor="e", padx=20, pady=(0, 6))

        def do_backup():
            path = filedialog.asksaveasfilename(
                parent=win, title="ذخیرهٔ نسخهٔ پشتیبان", defaultextension=".db",
                initialfile=backup.default_name(), initialdir=self._backup_dir,
                filetypes=[("دیتابیس ICT Printer", "*.db"), ("همهٔ فایل‌ها", "*.*")])
            if not path:
                return
            result = backup.create(self.history.db_path, path)
            if not result.get("ok"):
                lbl_backup.config(text=result["message"], fg=_ERR)
                messagebox.showerror("پشتیبان‌گیری", theme.ui(result["message"]), parent=win)
                return
            summary = backup.describe(result)
            lbl_backup.config(text=theme.ui(f"آخرین پشتیبان: {result['path']} — {summary}"),
                              fg=_OK)
            self._set_status(f"پشتیبان ساخته شد: {result['path']}", ok=True)
            messagebox.showinfo(
                "پشتیبان‌گیری",
                theme.rtl(f"نسخهٔ پشتیبان ساخته شد:\n{result['path']}\n\n{summary}"),
                parent=win)

        def do_restore():
            path = filedialog.askopenfilename(
                parent=win, title="انتخاب فایل پشتیبان", initialdir=self._backup_dir,
                filetypes=[("دیتابیس ICT Printer", "*.db"), ("همهٔ فایل‌ها", "*.*")])
            if not path:
                return
            info = backup.inspect(path)
            if not info.get("ok"):
                lbl_backup.config(text=info["message"], fg=_ERR)
                messagebox.showerror("بازگردانی", theme.ui(info["message"]), parent=win)
                return
            question = theme.ui(
                "همهٔ تنظیمات، کاربران و تاریخچهٔ فعلی با محتوای این فایل عوض می‌شود.\n"
                "پیش از بازگردانی، یک نسخهٔ ایمن از وضعیت فعلی خودکار ساخته می‌شود.\n\n"
                f"محتوای فایل انتخابی: {backup.describe(info)}\n\nادامه می‌دهید؟")
            if not messagebox.askyesno("بازگردانی", question, parent=win):
                return
            self.stop_watch()
            result = backup.restore(self.history.db_path, path)
            if not result.get("ok"):
                lbl_backup.config(text=result["message"], fg=_ERR)
                messagebox.showerror("بازگردانی", theme.ui(result["message"]), parent=win)
                self.start_watch(mark_existing=True)
                return
            win.destroy()
            text = ("بازگردانی با موفقیت انجام شد.\n"
                    "برنامه بسته می‌شود تا نسخهٔ بازگردانده‌شده بارگذاری شود؛ لطفاً دوباره اجرا کنید.")
            if result.get("safety_path"):
                text += f"\n\nنسخهٔ ایمن وضعیت قبلی:\n{result['safety_path']}"
            messagebox.showinfo("بازگردانی", theme.rtl(text))
            # بستن بدون ذخیرهٔ تنظیمات فعلی (وگرنه روی نسخهٔ بازگردانده‌شده نوشته می‌شود)
            self._closing = True
            self.stop_watch()
            self.root.destroy()

        row_backup = tk.Frame(tab_backup, bg=_CARD)
        row_backup.pack(anchor="e", padx=20, pady=(2, 8))
        btn_backup = self._flat_button(row_backup, "💾 ساخت نسخهٔ پشتیبان…", do_backup,
                                       kind="accent")
        btn_backup.pack(side="right", padx=4)
        btn_restore = self._flat_button(row_backup, "♻ بازگردانی از فایل…", do_restore)
        btn_restore.pack(side="right", padx=4)
        self.btn_backup, self.btn_restore = btn_backup, btn_restore   # برای تست/دسترسی
        is_admin = self.is_admin
        if not is_admin:
            for widget in (btn_backup, btn_restore):
                widget.config(state="disabled")
            lbl_backup.config(text="پشتیبان‌گیری و بازگردانی فقط با حساب ادمین ممکن است.", fg=_ERR)

        # --- اندازهٔ فونت چاپ ---
        tk.Label(tab_print, text="اندازهٔ فونت چاپ عمومی (پیکسل، ۶ تا ۱۲۰) — اگر برای یک کادر فونت جدا تنظیم کنید، آن کادر از همین‌جا پیروی نمی‌کند:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=420).pack(anchor="e", padx=20, pady=(4, 4))
        font_row = tk.Frame(tab_print, bg=_CARD)
        font_row.pack(anchor="e", padx=20)
        var_font = tk.StringVar(value=str(self._font_px))

        def bump(delta):
            try:
                cur = printing.parse_font_px(var_font.get())
            except ValueError:
                cur = 34
            var_font.set(str(max(6, min(120, cur + delta))))

        self._flat_button(font_row, "+", lambda: bump(2),
                          font=("Vazirmatn", 10, "bold"), width=3).pack(side="left")
        ent_font = tk.Entry(font_row, textvariable=var_font, width=5, font=("Vazirmatn", 11),
                            justify="center", **theme.entry_widget_kwargs(_P))
        ent_font.pack(side="left", ipady=3, padx=6)
        self._flat_button(font_row, "−", lambda: bump(-2),
                          font=("Vazirmatn", 10, "bold"), width=3).pack(side="left")

        # --- متن چاپ آزمایشی ---
        tk.Label(tab_text, text="متن چاپ آزمایشی (متغیرها {date} و {time} جایگزین نمی‌شوند):",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold")).pack(anchor="e", padx=20, pady=(14, 4))
        txt_test = tk.Text(tab_text, height=3, width=52, font=("Vazirmatn", 10),
                           **theme.entry_widget_kwargs(_P))
        theme.rtl_text(txt_test, "right")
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
                messagebox.showwarning("تنظیمات", theme.ui("متن چاپ آزمایشی نمی‌تواند خالی باشد."), parent=win)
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
            self._dedup_parts = [name for name, var in (("serial", var_d_serial), ("date", var_d_date),
                                                        ("time", var_d_time), ("filename", var_d_filename))
                                 if var.get()]
            theme_changed = var_theme.get() != theme.current_name()
            if theme_changed:
                try:
                    theme.set_theme(var_theme.get())
                    # اعمال آنی: رنگ همهٔ ویجت‌های پنجرهٔ اصلی همان لحظه عوض می‌شود
                    theme.restyle_widget_tree(self.root, theme.current())
                except (ValueError, OSError) as exc:
                    messagebox.showwarning("تنظیمات", theme.ui(f"ذخیرهٔ تم ناموفق بود: {exc}"), parent=win)
                    return
            self.history.set_kv("print_font_px", str(font_px))
            self.history.set_kv("test_print_text", text)
            self.history.set_kv("dedup_parts", ",".join(self._dedup_parts))
            # ابعاد صفحهٔ سفید: خالی = خودکار (لیبل + ۱۰mm از هر طرف)
            cw_raw, ch_raw = var_cw.get().strip(), var_ch.get().strip()
            if cw_raw or ch_raw:
                try:
                    cw, ch = printing.preview_canvas_mm(w, h, cw_raw, ch_raw)
                except ValueError as exc:
                    messagebox.showwarning("تنظیمات", str(exc), parent=win)
                    return
                self.history.set_kv("preview_canvas_w_mm", f"{cw:g}")
                self.history.set_kv("preview_canvas_h_mm", f"{ch:g}")
            else:
                self.history.set_kv("preview_canvas_w_mm", "")
                self.history.set_kv("preview_canvas_h_mm", "")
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
            theme_msg = (" — 🎨 تم عوض شد و همان لحظه اعمال شد"
                         if theme_changed else "")
            self._set_status(f"تنظیمات ذخیره شد — ابعاد لیبل {w:g}×{h:g}mm{driver_msg}{theme_msg}",
                             ok=True)
            win.destroy()

        self._flat_button(bar, "ذخیره", save, kind="accent",
                          font=("Vazirmatn", 9, "bold")).pack(side="left")
        self._flat_button(bar, "بستن", win.destroy).pack(side="right")
        self._center_on_root(win)

    # ------------------------------------------------ پیش‌نمایش جایگاه ------
    def open_position_preview(self):
        """«صفحهٔ سفید» را نشان می‌دهد و محتوا را با درگ اند دراپ جابه‌جا می‌کند (ادمین)."""
        if not self.can("print"):
            return self._admin_only("پیش‌نمایش جایگاه")
        off_x, off_y = self._offsets["pass"]

        try:
            paper_w = float(str(self.history.get_kv("paper_w_mm", "")).replace("٫", ".").replace(",", "."))
            paper_h = float(str(self.history.get_kv("paper_h_mm", "")).replace("٫", ".").replace(",", "."))
            if not (5 <= paper_w <= 300 and 5 <= paper_h <= 300):
                paper_w = paper_h = 0.0
        except (ValueError, TypeError):
            paper_w = paper_h = 0.0
        if not paper_w or not paper_h:
            # از خود درایور بخوان (v1.28.5)
            try:
                detected = printing.detect_paper_mm(self.var_printer.get().strip())
            except Exception:
                detected = None
            paper_w, paper_h = (detected if detected else (0.0, 0.0))
        if not (5 <= paper_w <= 300 and 5 <= paper_h <= 300):
            paper_w, paper_h = 40.0, 30.0   # آخرین چاره برای پیش‌نمایش (فقط نمایشی)

        # ---- ابعاد «صفحهٔ سفید» = محدودهٔ مجاز جابه‌جایی (v1.31.8) ----
        # درخواست: «نباید بشه تا بی‌نهایت رفت؛ دو تا عدد دیگه برای ابعاد این صفحهٔ
        # سفید … حداقل باید ۱۰ میلی‌متر بزرگ‌تر از ابعاد لیبل باشه از هر طرف.»
        canvas_w_mm, canvas_h_mm = printing.preview_canvas_mm(
            paper_w, paper_h,
            self.history.get_kv("preview_canvas_w_mm", ""),
            self.history.get_kv("preview_canvas_h_mm", ""))


        win = tk.Toplevel(self.root)
        win.title(theme.rtl("🎯 پیش‌نمایش جایگاه چاپ"))
        win.configure(bg=_CARD)
        win.transient(self.root)
        theme.darken_window_frame(win)
        win.resizable(False, False)

        # ⚠ v1.31.10: هدر/نوار پایین هم‌عرض body می‌شوند، نه fill="x".
        # با fill="x" عرض آن‌ها به عرض پنجره می‌خورد و بومِ مربعی وسط‌چین نمی‌شد
        # (۳۶px اختلاف). حالا ستون مرکزی یک عرض مشخص دارد و همه چیز تراز است.
        header = tk.Frame(win, bg=_CARD)
        header.pack(padx=18, pady=(12, 4))
        tk.Label(header, text="صفحهٔ سفید = ناحیهٔ چاپی چاپگر. محتوا را با ماوس بکشید؛ جایگاه هر کادر جدا ذخیره می‌شود (PASS / FAIL).",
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

        # مقیاس بر اساس «صفحهٔ سفید» حساب می‌شود تا کل محدودهٔ حرکت در بوم جا شود
        scale = min(430.0 / canvas_w_mm, 300.0 / canvas_h_mm)
        page_w_px = max(60, int(page_w_mm * scale))
        page_h_px = max(60, int(page_h_mm * scale))
        # بوم = کل «صفحهٔ سفید» (باید قبل از مبدأ حساب شود)
        canvas_w = max(page_w_px + 2, int(canvas_w_mm * scale))
        canvas_h = max(page_h_px + 2, int(canvas_h_mm * scale))
        # لیبل وسط صفحهٔ سفید می‌نشیند
        origin_x = max(0, (canvas_w - page_w_px) // 2)
        origin_y = max(0, (canvas_h - page_h_px) // 2)
        disp_per_dev = page_w_px / dev_w   # پیکسل نمایش به ازای هر پیکسل دستگاه

        # بدنهٔ پیش‌نمایش: فقط بوم
        # ⚠ v1.31.10: این‌جا دو باگ روی هم افتاده بود.
        #   ۱) v1.31.9 اندازهٔ body را **صریح** نمی‌داد و فقط pack_propagate(False)
        #      می‌زد. pack_propagate(False) اندازه را روی «اندازهٔ درخواستی» قفل
        #      می‌کند و آن لحظه body فرزندی نداشت ⇒ ۱×۱ پیکسل. بوم ۳۶۰×۳۰۰ داخل
        #      یک ظرف ۱×۱ می‌افتاد و عملاً ناپدید می‌شد.
        #   ۲) pack(fill="both", expand=True) هم غلط بود؛ با آن، اندازهٔ body تابع
        #      اندازهٔ پنجره می‌شد و پنجره هم تابع محتوا ⇒ «بزرگ و کوچیک شدن».
        # درست: اندازهٔ body را **صریح از ابعاد بوم** بدهیم، fill/expand را برداریم،
        # و بعد از pack_propagate(False) قفلش کنیم. حالا هندسه فقط تابع canvas_mm است.
        body = tk.Frame(win, bg=_CARD, width=canvas_w, height=canvas_h)
        body.pack(padx=14, pady=4)
        body.pack_propagate(False)

        # ---- ظاهر پیش‌نمایش (v1.31.6) ----
        # «این کادر مشکی رو کلا سفید کن و اندازشو ثابت؛ بعد اون خط‌چین میشه اندازه لیبل.»
        # ۱) کل بوم سفید است (شبیه کاغذ؛ ناحیهٔ تیرهٔ اذیت‌کننده حذف شد).
        # ۲) اندازهٔ بوم **یک بار** از ابعاد صفحه حساب می‌شود و دیگر عوض نمی‌شود؛
        #    جابه‌جایی/تغییر PASS↔FAIL هیچ اثری روی اندازه ندارد.
        # ۳) خط‌چین، مرز **لیبل** (کل ناحیهٔ چاپ) را نشان می‌دهد، نه دور کادر متن.
        #    حاشیه ۲۴px دور لیبل می‌ماند تا متنِ کمی بیرون‌رفته هم دیده شود.
        canvas = tk.Canvas(body, width=canvas_w, height=canvas_h,
                           bg=theme.WHITE, highlightthickness=0, borderwidth=0)
        # body دقیقاً به اندازهٔ بوم است؛ پس بوم درست وسط آن می‌نشیند و نه کشیده
        # می‌شود نه بریده. (borderwidth=0 و highlightthickness=0 ⇒ reqsize = دقیقاً
        # canvas_w×canvas_h، بدون ۲px اضافه که cause اختلاف اندازه می‌شد.)
        canvas.pack(expand=False)
        # پس‌زمینهٔ کاغذی: کل ناحیهٔ چاپ سفید (نه فقط داخل مستطیل)
        canvas.create_rectangle(0, 0, canvas_w, canvas_h,
                                fill=theme.WHITE, outline="", tags="page")
        # خط‌چین = اندازهٔ لیبل (مرز ناحیهٔ چاپی از درایور)
        _lx1, _ly1, _lx2, _ly2 = printing.label_border_rect(
            origin_x, origin_y, page_w_px, page_h_px)
        # رنگ خط‌چین: خاکستری تیره — روی کاغذ سفید واضح دیده شود (خط‌چین سبزِ
        # کمرنگ روی سفید گم می‌شد). ضخامت ۲px تا در نگاه اول مرز لیبل باشد.
        canvas.create_rectangle(_lx1, _ly1, _lx2, _ly2,
                                outline=_P["BORDER"], dash=(6, 4), width=2, tags="page")
        if using_driver_area:
            try:
                _dpi = dpi_eff
                _ox_mm = caps["physical_offset_px"][0] / _dpi * 25.4
                _oy_mm = caps["physical_offset_px"][1] / _dpi * 25.4
                _pw_mm = caps["physical_px"][0] / _dpi * 25.4
                _ph_mm = caps["physical_px"][1] / _dpi * 25.4
                if abs(_ox_mm) > 0.2 or abs(_oy_mm) > 0.2 or abs(_pw_mm - page_w_mm) > 0.5 or abs(_ph_mm - page_h_mm) > 0.5:
                    # لبهٔ فیزیکی لیبل اگر با ناحیهٔ چاپی فرق دارد (خط‌چین نازک خاکستری)
                    canvas.create_rectangle(origin_x - _ox_mm * scale, origin_y - _oy_mm * scale,
                                            origin_x + (_pw_mm - _ox_mm) * scale,
                                            origin_y + (_ph_mm - _oy_mm) * scale,
                                            outline=_P["BORDER"], dash=(2, 3), width=1, tags="page")
                    canvas.create_text(origin_x + 2, _ly2 + 10,
                                       text="خط‌چین خاکستری = لبهٔ فیزیکی لیبل (از درایور)",
                                       anchor="w", fill=_P["MUTED"], font=("Vazirmatn", 8), tags="page")
            except Exception:
                pass
        # اندازه **ثابت** می‌ماند: canvas_w/h هیچ‌جا در redraw عوض نمی‌شود.

        state = {"x": off_x, "y": off_y, "items": [], "last": None}

        # ---- قفل هندسهٔ پنجره (v1.31.10) ----
        # درخواست: «پنجره هی بزرگ و کوچیک میشه». با اندازهٔ صریحِ body و بوم،
        # هندسه دیگر تابع محتوا نیست؛ ولی یک‌بار هم اندازهٔ واقعی را ثبت و قفل
        # می‌کنیم تا حتی اگر Tk به هر دلیلی اندازه‌ای دیگر بخواهد، برگردد.
        def pin_window():
            """اندازهٔ واقعی پنجره را یک‌بار ثبت می‌کند (بعد از حل چیدمان)."""
            win.update_idletasks()
            w, h = win.winfo_width(), win.winfo_height()
            # اگر Tk هنوز چیدمان را حل نکرده، ۱×۱ گزارش می‌کند؛ آن را ثبت نکنیم
            if w > 50 and h > 50:
                state["win_size"] = (w, h)

        def keep_window_size():
            """اگر Tk اندازهٔ پنجره را عوض کرد، فوراً به مقدار قفل‌شده برگردان."""
            size = state.get("win_size")
            if not size:
                return
            cur = (win.winfo_width(), win.winfo_height())
            if cur != size and cur[0] > 1 and cur[1] > 1:
                win.geometry(f"{size[0]}x{size[1]}")

        def switch_kind(kind):
            refresh_room(kind)          # متن PASS و FAIL اندازهٔ متفاوتی دارد
            state["x"], state["y"] = limit_offset(*self._offsets[kind])
            redraw()

        def sample_text(kind):
            tmpl = (self.txt_pass if kind == "pass" else self.txt_fail).get("1.0", "end-1c")
            now = datetime.now()
            status = "PASS" if kind == "pass" else "FAIL"
            ctx = {"serial": "123456", "date": now.strftime("%d/%m/%y"),
                   "time": now.strftime("%H:%M:%S"), "status": status,
                   "filename": "sample_report.txt", "id": "123456",
                   "user": self.user_code, "username": self.username,
                   "user_code": self.user_code}
            return templates_text.render_template(tmpl or "", ctx)

        # ---- بازهٔ مجاز حرکت: از روی **خود متن**، نه ابعاد لیبل (v1.31.12) ----
        # گزارش صاحب پروژه: «تو نفهمیدی که باید خود متن رو توی همه کادر سفید
        # جابجا کنی و داری ابعاد لیبل رو ازش کم می‌کنی.»
        # دقیقاً همین بود: فرمول قدیمی (canvas-label)/2 آفست را محدود می‌کرد و
        # متن هرگز به لبهٔ صفحهٔ سفید نمی‌رسید (۵.۵mm همیشه حاشیهٔ مرده می‌ماند).
        # حالا بازه را از اندازهٔ جعبهٔ متن و موقعیت طبیعی‌اش حساب می‌کنیم.
        # مقادیر: (min_x, max_x, min_y, max_y) — تا اولین اندازه‌گیری احتیاطی
        room = {"box": (-OFFSET_ROOM_FALLBACK, OFFSET_ROOM_FALLBACK,
                        -OFFSET_ROOM_FALLBACK, OFFSET_ROOM_FALLBACK)}

        def compute_room(kind):
            """بازهٔ مجاز آفست را برای متنِ همین کادر حساب می‌کند."""
            text = sample_text(kind)
            panel_font = (self.var_font_pass if kind == "pass" else self.var_font_fail).get()
            eff = printing.resolve_font_px(panel_font, self._font_px)
            dev_per_mm = dev_w / page_w_mm
            meas = printing.measure_layout(text, kind == "pass", dev_w, dev_h,
                                           font_height=eff, clamp=False)
            lines = meas.get("lines") or []
            if lines:
                x0 = min(l[0] for l in lines)
                y0 = min(l[1] for l in lines)
                box_w = max(l[0] + l[3] for l in lines) - x0
            else:
                x0 = y0 = 0.0
                box_w = 0.0
            box_h = float(meas.get("text_block_height") or meas.get("font_height") or 0)
            min_x, max_x, min_y, max_y = printing.offset_room_for_text(
                paper_w, paper_h, canvas_w_mm, canvas_h_mm,
                text_w_mm=box_w / dev_per_mm, text_h_mm=box_h / dev_per_mm,
                text_x_mm=x0 / dev_per_mm, text_y_mm=y0 / dev_per_mm)
            return (min_x, max_x, min_y, max_y)

        def refresh_room(kind):
            """بازه را برای کادر جاری تازه می‌کند (PASS و FAIL متن متفاوتی دارند)."""
            room["box"] = compute_room(kind)

        def limit_offset(x_mm, y_mm):
            """آفست را طوری محدود می‌کند که **متن** در صفحهٔ سفید بماند."""
            return printing.clamp_offset_to_room(x_mm, y_mm, room["box"])

        off_x, off_y = limit_offset(off_x, off_y)

        refresh_room("pass")
        def redraw():
            canvas.delete("content")
            # هندسه را هر بار تثبیت می‌کنیم؛ اگر Tk در اثر محتوا اندازه را عوض کند،
            # اینجا به مقدار درست برمی‌گردد (منشأ «پنجره بزرگ و کوچیک می‌شود»).
            canvas.configure(width=canvas_w, height=canvas_h,
                             scrollregion=(0, 0, canvas_w, canvas_h))
            keep_window_size()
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

            # ---- نمایش باید جای **واقعی** را نشان دهد، نه جای محدودشده ----
            # گزارش: «-7 رفتم عقب ولی هنوز توی کادر سفید هستم و معلوم نیست بیرون
            # زده یا نه.» قبلاً پیش‌نمایش با clamp رسم می‌شد و متن روی مرز میخکوب
            # می‌ماند. حالا چیدمان **خام** رسم می‌شود (همان چیزی که خواسته‌اید) و
            # اگر از کادر/صفحه بیرون بزند، با رنگ هشدار دیده می‌شود. منطق چاپ
            # دست‌نخورده است؛ این فقط نمایش است.
            # clamp=False → حرکت **آزاد** در کل صفحهٔ سفید (v1.31.9)
            # «الان متن باید بتونه توی تصویر همه جای سفیده حرکت کنه.» قبلاً clamp
            # داخلی متن را داخل لیبل حبس می‌کرد و از ~۵mm به بالا متوقف می‌شد.
            # محدودیت واقعی همان است که در limit_offset اعمال می‌شود (صفحهٔ سفید).
            raw_meas = printing.measure_layout(text, kind == "pass", dev_w, dev_h,
                                               font_height=eff,
                                               offset_x_px=off_x_px, offset_y_px=off_y_px,
                                               measure_fn=lambda t: max(1, int(text_w_disp(t) / k)),
                                               clamp=False)
            meas = raw_meas
            state["meas"] = meas

            # آیا متن از کادر/صفحه بیرون زده؟ (همان معیاری که چاپ را محدود می‌کند)
            printed = printing.measure_layout(text, kind == "pass", dev_w, dev_h,
                                              font_height=eff,
                                              offset_x_px=off_x_px, offset_y_px=off_y_px,
                                              measure_fn=lambda t: max(1, int(text_w_disp(t) / k)),
                                              clamp=True)
            off_page = (raw_meas["lines"] != printed["lines"]) or \
                       bool(raw_meas["off_left"] or raw_meas["off_right"] or
                            raw_meas["off_top"] or raw_meas["off_bottom"])


            def DX(v):
                return origin_x + v * k

            def DY(v):
                return origin_y + v * k

            # کادر داخلی دور متن دیگر کشیده نمی‌شود (v1.31.6): خط‌چین فقط **یک** بار
            # و به‌اندازهٔ لیبل است، نه دور متن — همان خواستهٔ «اون خط چین میشه اندازه لیبل».
            fnt = ("Vazirmatn", tk_size, "bold")
            for x, y, t, w_dev in meas["lines"]:
                # «داخل ناحیهٔ چاپ» یعنی داخل **لیبل**؛ بیرون از آن ولی داخل صفحهٔ
                # سفید هم قابل حرکت است (قرمز = روی کاغذ بریده می‌شود).
                line_ok = (x >= 0) and (x + w_dev <= dev_w) and (y >= 0) and (y < dev_h)
                tx, ty = DX(x), DY(y)
                # ⚠ v1.31.9: متنِ بیرون از بوم **رسم نمی‌شود** (قبلاً به لبه clamp
                # می‌شد). شکلِ بیرون از محدودهٔ بوم، bbox را بزرگ می‌کرد و Tk اندازهٔ
                # پنجره را تغییر می‌داد — همان «بزرگ و کوچیک شدن».
                if tx + w_dev * k < 0 or ty + tk_size < 0 or tx > canvas_w or ty > canvas_h:
                    continue
                canvas.create_text(tx, ty, text=t, anchor="nw",
                                   fill=_P["BLACK"] if line_ok else _P["DANGER_BTN"],
                                   font=fnt, tags="content")
            # فقط X و Y (v1.31.8): هشدارهای متنی بلند حذف شدند — «این نوشته‌های
            # پایین رو به غیر از X و Y بردار، نیازی نیست باشن.»
            readout.config(text=f"X = {state['x']:+.2f} mm    Y = {state['y']:+.2f} mm",
                           fg=_P["DANGER_BTN"] if off_page else _P["OK"])
            btn_print.config(text=f"🖨 چاپ همین ({kind.upper()})")

        drag = {"start_xy": None, "start_off": None}

        def on_press(event):
            drag["start_xy"] = (event.x, event.y)
            drag["start_off"] = (state["x"], state["y"])
            canvas.configure(cursor="fleur")

        def on_motion(event):
            if drag["start_xy"] is None:
                return
            dx_mm = (event.x - drag["start_xy"][0]) / scale
            dy_mm = (event.y - drag["start_xy"][1]) / scale
            # محدودیت واقعی (v1.31.8): فضای صفحهٔ سفید، نه ±۱۰۰ بی‌نهایت
            new_x, new_y = limit_offset(drag["start_off"][0] + dx_mm,
                                        drag["start_off"][1] - dy_mm)
            new_x = round(new_x * 2) / 2   # اسنپ نیم‌میلی‌متری
            new_y = round(new_y * 2) / 2
            new_x, new_y = limit_offset(new_x, new_y)
            if (new_x, new_y) != (state["x"], state["y"]):
                state["x"], state["y"] = new_x, new_y
                redraw()

        def committed_offsets():
            return self._offsets.get(var_kind.get(), (0.0, 0.0))

        def is_dirty():
            cx, cy = committed_offsets()
            return (round(state["x"], 1), round(state["y"], 1)) != (round(cx, 1), round(cy, 1))

        def commit():
            kind = var_kind.get()
            self._offsets[kind] = (state["x"], state["y"])
            self.history.set_kv(f"offset_{kind}_x_mm", f"{state['x']:g}")
            self.history.set_kv(f"offset_{kind}_y_mm", f"{state['y']:g}")
            self._sync_state_from_widgets()
            self._set_status(f"جایگاه {kind.upper()} در برنامه ثبت شد: X={state['x']:g}mm Y={state['y']:g}mm", ok=True)

        def on_release(_event):
            drag["start_xy"] = None
            drag["start_off"] = None
            canvas.configure(cursor="fleur")
            redraw()

        # دراگ اند دراپ واقعی: فشار/حرکت/رها روی خودِ بوم — نه روی آیتم‌ها؛
        # چون با هر redraw آیتم‌ها پاک و دوباره ساخته می‌شوند و tag_bind بین حرکت‌ها قطع می‌شود.
        canvas.configure(cursor="fleur")
        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_motion)
        canvas.bind("<ButtonRelease-1>", on_release)

        for label, value in (("کادر PASS", "pass"), ("کادر FAIL", "fail")):
            ttk.Radiobutton(kind_row, text=label, variable=var_kind, value=value,
                            command=lambda v=value: switch_kind(v),
                            style="Dark.TRadiobutton").pack(side="left", padx=6)

        readout = tk.Label(win, text="", bg=_CARD, fg=_TEXT, font=("Consolas", 11, "bold"))
        readout.pack(anchor="e", padx=18)


        bar = tk.Frame(win, bg=_CARD)
        bar.pack(padx=18, pady=(8, 14))

        def zero():
            state["x"] = state["y"] = 0.0
            redraw()

        self._flat_button(bar, "💾 ثبت جایگاه", lambda: (commit(), win.destroy()),
                          kind="save", font=("Vazirmatn", 9, "bold")).pack(side="left")
        btn_print = self._flat_button(bar, "🖨 چاپ همین (PASS)",
                                      lambda: (commit(), self.test_template_print(var_kind.get())),
                                      kind="accent", font=("Vazirmatn", 9, "bold"))
        btn_print.pack(side="left", padx=6)
        self._flat_button(bar, "صفر کردن", zero).pack(side="left", padx=6)
        def close():
            if is_dirty():
                answer = messagebox.askyesnocancel(
                    "ثبت جایگاه",
                    theme.ui(f"جایگاه هنوز ثبت نشده است (X={state['x']:g}mm Y={state['y']:g}mm).\n"
                           "«بله» = ثبت در برنامه و بستن — «خیر» = بستن بدون ثبت — «انصراف» = ماندن."),
                    parent=win)
                if answer is None:
                    return
                if answer:
                    commit()
            win.destroy()

        self._flat_button(bar, "بستن", close).pack(side="right")

        # ---- جابه‌جایی با کلید جهت‌دار (v1.31.4) ----
        # درخواست: «با هر یک بار یه مقدار جابجا بشه؛ اگر کنترل رو بگیرم و بزنم
        # این جابجایی نصف بشه.» منطق محاسبه در printing.nudge_offset است (قانون ۴)
        # تا بدون tkinter هم تست شود.
        NUDGE_MM = 0.5          # گام معمول
        NUDGE_FINE_MM = 0.25    # با Ctrl = نصف

        def nudge(direction, fine=False):
            nx, ny = printing.nudge_offset((state["x"], state["y"]), direction,
                                           NUDGE_FINE_MM if fine else NUDGE_MM)
            nx, ny = limit_offset(nx, ny)      # سقف = فضای صفحهٔ سفید
            if (nx, ny) != (state["x"], state["y"]):
                state["x"], state["y"] = nx, ny
                redraw()
            return "break"      # جلوگیری از اسکرول/انتخاب پیش‌فرض

        for key, direction in (("<Left>", "left"), ("<Right>", "right"),
                               ("<Up>", "up"), ("<Down>", "down")):
            win.bind(key, lambda _e, d=direction: nudge(d, fine=False))
            win.bind("<Control-" + key.strip("<>") + ">",
                     lambda _e, d=direction: nudge(d, fine=True))
        # کلیدها روی خود پنجره و بوم هر دو کار کنند
        canvas.bind("<Left>", lambda _e: nudge("left"))
        canvas.bind("<Right>", lambda _e: nudge("right"))
        canvas.bind("<Up>", lambda _e: nudge("up"))
        canvas.bind("<Down>", lambda _e: nudge("down"))
        canvas.focus_set()

        # بستن با ✕ هم از همان مسیر برود؛ وگرنه درگ‌های ثبت‌نشده بی‌صدا گم می‌شوند.
        win.protocol("WM_DELETE_WINDOW", close)

        redraw()
        self._center_on_root(win)
        pin_window()      # بعد از حل کامل چیدمان، اندازه را ثبت و قفل کن

    # ------------------------------------------------ تنظیمات درایور -------
    def show_driver_settings(self):
        if not self.can("settings"):
            return self._admin_only("تنظیمات درایور")
        name = self.var_printer.get().strip()
        if not name:
            messagebox.showwarning("تنظیمات درایور", theme.ui("ابتدا پرینتری انتخاب کنید."))
            return
        win = tk.Toplevel(self.root)
        win.title(theme.rtl(f"تنظیمات درایور — {name}"))
        win.configure(bg=_CARD)
        win.resizable(False, False)
        win.transient(self.root)
        theme.darken_window_frame(win)

        tk.Label(win, text=f"«{name}» — خلاصهٔ تنظیمات پیش‌فرض درایور:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 10, "bold"),
                 justify="right").pack(anchor="e", padx=18, pady=(14, 6))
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
                         font=("Vazirmatn", 9)).grid(row=i, column=1, sticky="e", pady=2, padx=(10, 0))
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
        # فهرست فرم‌های درایور لاتین است ← چپ‌چین (استثنای آگاهانهٔ RTL)
        txt = tk.Text(win, height=5, width=64, font=("Consolas", 9),
                      **theme.entry_widget_kwargs(_P))
        theme.rtl_text(txt, "left")   # فهرست فرم‌ها لاتین است ← چپ‌چین
        txt.pack(fill="x", padx=18)
        txt.insert("1.0", "\n".join(forms) if forms else "(هیچ فرمی گزارش نشد)")
        txt.config(state="disabled")

        tk.Label(win, text="ابعاد لیبل (Paper size): از «⚙ تنظیمات» بالا-راست تنظیم کنید؛ همان‌جا علاوه بر برنامه، مستقیماً روی همین درایور هم اعمال می‌شود.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=18, pady=(12, 10))

        bar = tk.Frame(win, bg=_CARD)
        bar.pack(fill="x", padx=18, pady=(4, 14))
        self._flat_button(bar, "باز کردن Printing Preferences…",
                          lambda: self._driver_action(printing.open_printer_preferences, name),
                          kind="accent", font=("Vazirmatn", 9, "bold")).pack(side="left")
        self._flat_button(bar, "خصویات پرینتر…",
                          lambda: self._driver_action(printing.open_printer_properties, name)
                          ).pack(side="left", padx=6)
        self._flat_button(bar, "چاپ صفحهٔ تست ویندوز",
                          lambda: self._driver_action(printing.print_windows_test_page, name)
                          ).pack(side="left", padx=6)
        self._flat_button(bar, "بستن", win.destroy).pack(side="right")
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

    # ------------------------------------------------ پوشه و پایش -------
    def choose_folder(self):
        if not self.can("folder"):
            return self._admin_only("پوشهٔ گزارش‌ها")
        path = filedialog.askdirectory(title="انتخاب پوشهٔ گزارش‌های تست")
        if path:
            self.var_folder.set(path)
            self._save_settings()

    def open_report_folder(self):
        """«📂 باز کردن» — پوشهٔ گزارش‌های تست را همین‌جا در Explorer باز می‌کند."""
        if not self.can("folder"):
            return self._admin_only("باز کردن پوشهٔ گزارش‌ها")
        try:
            opened = printing.open_folder(self.var_folder.get())
        except RuntimeError as exc:
            self._set_status(f"باز کردن پوشه ناموفق بود — {exc}", ok=False)
            return
        self._set_status(f"پوشه در پنجرهٔ ویندوز باز شد: {opened}", ok=True)

    def open_print_log(self):
        """«📄 مشاهدهٔ لاگ» — print_debug.log را باز می‌کند (اگر نبود، پوشه‌اش را).

        مجوز: `folder` — این دکمه در همان ردیف «پوشهٔ گزارش‌های تست» است و کارش
        باز کردن یک مسیر محلی است (هم‌راستا با «📂 باز کردن»).
        """
        if not self.can("folder"):
            return self._admin_only("مشاهدهٔ لاگ چاپ")
        path = printing.debug_log_path()
        try:
            opened = printing.open_log_file(path)
        except RuntimeError as exc:
            self._set_status(f"باز کردن لاگ ناموفق بود — {exc}", ok=False)
            return
        if opened:
            self._set_status(f"فایل لاگ باز شد: {opened}", ok=True)
        else:
            self._set_status(f"فایل لاگ هنوز ساخته نشده — پوشه‌اش باز شد: {os.path.dirname(path)}",
                             ok=None)

    def start_watch(self, mark_existing=True):
        """پایش خودکار و همیشه‌فعال — بدون دکمه؛ با بودنِ پوشه و پرینتر خودش کار می‌کند."""
        self.stop_watch()
        folder = self.var_folder.get().strip()
        printer = self.var_printer.get().strip()
        if not folder or not os.path.isdir(folder) or not printer:
            self.watching = False
            self._set_status("پوشه/پرینتر تنظیم نشده — پایش خودکار منتظر تنظیمات است", ok=None)
            return
        self.watcher = EventFolderWatcher(folder, on_ready=self._on_new_file,
                                          poll_interval=config.WATCH_INTERVAL_SEC,
                                          stable_polls=config.STABLE_POLLS_BEFORE_READY)
        if mark_existing:
            # فایل‌های از قبل موجود چاپ نشوند؛ فقط فایل‌های تازه بعد از راه‌اندازی
            self.watcher.mark_existing()
        self.watcher.start()
        self.watching = True
        self._set_status(f"در حال پایش خودکار پوشه: {folder}", ok=True)

    def stop_watch(self):
        if self.watcher:
            self.watcher.stop()
            self.watcher = None
        self.watching = False

    def _restart_watch(self):
        if getattr(self, "_closing", False):
            return
        self.start_watch(mark_existing=True)

    def _on_new_file(self, path):
        printer = self._printer_name
        pass_tmpl = self._tmpl_pass
        fail_tmpl = self._tmpl_fail
        pox, poy = self._offsets["pass"]
        fox, foy = self._offsets["fail"]
        with self._print_lock:
            result, parsed = app_core.process_report(
                path, self.history, printer, pass_tmpl, fail_tmpl,
                pox, poy, self._font_px,
                self._font_pass, self._font_fail, **self._paper_kwargs(),
                fail_offset_x_mm=fox, fail_offset_y_mm=foy, user=self.user_code,
                username=self.username, dedup_parts=self._dedup_parts)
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

    # ------------------------------------------------ آمار و تاریخچه -----
    def _refresh_stats(self):
        s = self.history.stats()
        self.var_stats.set(f"چاپ‌شده تاکنون: {s['printed']}   •   ناموفق: {s['failed']}   •   تکراری ردشده: {s['duplicates']}")

    def _set_status(self, text, ok=None):
        # قاعدهٔ واحد RTL: همهٔ متن‌های نوار وضعیت از theme.ui رد می‌شوند
        self.var_status.set(theme.ui(text))
        color = _OK if ok is True else (_ERR if ok is False else _MUTED)
        self.lbl_dot.config(fg=color)

    def show_history(self):
        if not self.can("history"):
            return self._admin_only("تاریخچهٔ چاپ")
        win = tk.Toplevel(self.root)
        win.title(theme.rtl("تاریخچهٔ چاپ — نگهداری تا ابد"))
        win.configure(bg=_BG)
        win.geometry("980x480")
        cols = ("created_at", "result", "status", "unique_id", "filename", "printer")
        headers = {"created_at": "زمان", "result": "نتیجه", "status": "وضعیت",
                   "unique_id": "شناسه", "filename": "فایل", "printer": "پرینتر"}
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for c in cols:
            tree.heading(c, text=headers[c], anchor="e")
            tree.column(c, width=150 if c in ("filename", "unique_id") else 110, anchor="e")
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
        tk.Entry(bar, textvariable=search_var, justify="right",
                 **theme.entry_widget_kwargs(_P)).pack(
            side="right", fill="x", expand=True, padx=6, ipady=3)
        self._flat_button(bar, "نمایش", reload_tree).pack(side="right", ipady=2, ipadx=10)
        reload_tree()

    def export_csv(self):
        if not self.can("export_csv"):
            return self._admin_only("خروجی CSV تاریخچه")
        path = filedialog.asksaveasfilename(
            title="خروجی CSV تاریخچه", defaultextension=".csv",
            initialfile=f"print_history_{datetime.now():%Y%m%d_%H%M%S}.csv")
        if path:
            self.history.export_csv(path)
            messagebox.showinfo("خروجی",
                                theme.rtl(theme.wrap_ltr_runs(f"تاریخچه در فایل زیر ذخیره شد:\n{path}")))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--version":
        print(f"{config.APP_NAME} v{config.APP_VERSION}")
        return
    try:
        fonts.register_fonts()
        atexit.register(fonts.unregister_fonts)
    except Exception:
        pass  # فونت باندل نبود/ثبت نشد ← برنامه با فونت پیش‌فرض اجرا می‌شود
    if config.LOGIN_REQUIRED:
        creds = login.run_login(config.DB_PATH)
        if not creds:
            return  # کاربر پنجرهٔ ورود را بست
        username, role = creds["username"], creds["role"]
        code = creds.get("code", "")
        permissions = creds.get("permissions")
    else:
        # حالت کامل بدون ورود (LOGIN_REQUIRED = False در config.py)
        username, role, code, permissions = "admin", "admin", "", None
    root = tk.Tk()
    PrinterApp(root, username=username, role=role, code=code, permissions=permissions)
    root.mainloop()


if __name__ == "__main__":
    main()
