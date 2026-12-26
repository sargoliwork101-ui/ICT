# -------------------------------------------------------------------
# Project: ICT Printer
# Module: رابط گرافیکی (tkinter) — ورود، پایش پوشه، انتخاب پرینتر، متن PASS/FAIL
# Version: 1.48.0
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
import db
import login
import printing
import fonts
import app_core
import backup
import dup_auth
import jalali
import templates_text
import guide_content
import result_labels
import storage
import watch_bridge
import watch_job_queue
import watch_queue_worker
import text_style
import datetime_text
import theme
import users_admin
import operators_panel
import token_bridge
import witness_bridge
import witness_store
import permissions as perms
from watcher import EventFolderWatcher
from storage import PrintHistory

# رنگ‌ها از ماژول theme می‌آیند (منبع واحد — قانون ۴). کاربر تم را در «⚙ تنظیمات» عوض می‌کند.
# مورد۲/§۲۰۰: بازهٔ احتیاطی حذف شد — جایگاه بدون محدودساز خودکار ثبت/چاپ می‌شود.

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
_WARN = _P["WARN"]            # ۱.۴۶.۰: رنگ هشدار «تغییرات ذخیره نشده»
_BANNER = _P["BANNER"]
_LOCK_NOTE = "  🔒 فقط ادمین"


ROLE_FA = {"admin": "ادمین", "operator": "اپراتور"}


import logging

logger = logging.getLogger(__name__)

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
        theme.apply_app_icon(root)          # ۱.۴۸.۰: آیکون مرتب برنامه (همان .ico)

        try:
            self.history = PrintHistory(config.DB_PATH)
        except Exception as exc:
            if not db.is_server_path(config.DB_PATH):
                raise
            # ۱.۶۶.۵۵ (حالت سرور): سرور در دسترس نیست — توقف تمیز با پیام فارسی
            from tkinter import messagebox as _mb
            _mb.showerror(
                config.APP_NAME,
                f"اتصال به دیتابیس سرور ممکن نشد:\n{exc}\n\n"
                "اتصال شبکه و سرور را بررسی کنید و دوباره برنامه را باز کنید.")
            raise SystemExit(3)
        try:
            backup.ensure_daily_backup(config.DB_PATH)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        self.users = auth.UserStore(config.DB_PATH)
        # کدِ چاپیِ همین کاربر (برای {user} روی لیبل) — اگر کد نداشته باشد نام کاربری
        self.user_code = (code or "").strip() or self.users.code_for(username) or username
        # سطح دسترسی مؤثر: admin = همه، operator = تیک‌خورده‌های ادمین
        self.permissions = perms.effective(role, permissions)
        self._backup_dir = (os.path.dirname(config.DB_PATH) or ".")   # پیش‌فرض گفت‌وگوی پشتیبان
        self._previous_login = self.users.last_login(username)         # نمایش در نوار وضعیت
        self.watcher = None
        self.watching = False
        # ۱.۶۶.۵۰ (مورد۱): روش جدید «صف پایدار» — پردازش/چاپ از پایش جداست؛
        # روش فعلی (پردازش مستقیم) برای بازگشت اضطراری حفظ شده است.
        self._queue = None
        self._queue_worker = None
        self._queue_db = None
        self._watch_method = None
        # پنجرهٔ «تأیید چاپ تکراری» (D2b): یک پنجره هم‌زمان + صفِ رویدادهای بعدی
        self._dup_dialog = None
        self._dup_pending = []
        self._dup_ui = None
        self._fail_report_frame = None
        self._center_note = None
        # «خروج» = رفتن به صفحهٔ ورود (نه بستن برنامه)؛ ضربدر پنجره برنامه را می‌بندد (۱.۳۴.۰)
        self.logged_out = False
        self._print_lock = threading.Lock()
        self._tmpl_pass = config.DEFAULT_PASS_TEMPLATE
        self._tmpl_fail = config.DEFAULT_FAIL_TEMPLATE
        self._printer_name = ""
        self._folder = ""
        self._offsets = {"pass": (0.0, 0.0), "fail": (0.0, 0.0)}   # پروفایل جدا برای هر کادر
        # شروط ضدتکرار فقط از تیک‌های حسابِ واردشده خوانده می‌شوند.
        self._dedup_parts = self.users.dedup_parts_for(self.username)
        self._font_px = 34
        self._test_text = "ICT Printer\nچاپ آزمایشی موفق بود"
        self._font_pass = ""
        self._font_fail = ""
        # ۱.۴۵.۰: سبک متن هر کادر — همان قالب رشته‌ایِ ذخیره‌شده در kv
        self._style_pass = ""
        self._style_fail = ""
        # ۱.۴۸.۰ (درخواست صاحب پروژه): «تاریخ و ساعتِ متن‌ها دو حالت داشته باشد:
        # فونت وزیرمتن + شمسی، یا مثل الان» — پیش‌فرض همان رفتار قبلی است.
        self.var_datetime_mode = tk.StringVar(value=datetime_text.DEFAULT)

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
        body.pack(fill="both", expand=True, padx=18, pady=14)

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
        # ۱.۴۵.۰ (درخواست صاحب پروژه): «تنظیمات درایور هم بزار توی همون تب تنظیمات» —
        # دکمهٔ نوار بالا برداشته شد و به تب «درایور پرینتر» داخل پنجرهٔ تنظیمات رفت.

        frm_folder = self._section(row1, " پوشهٔ گزارش‌های تست " + ("" if self.can("folder") else _LOCK_NOTE),
                                   side="right", padx=(0, 8))
        self.var_folder = tk.StringVar()
        # ۱.۴۶.۰ (درخواست صاحب پروژه): «تیک زیرپوشه‌ها» — هر جایی فایل آمد بررسی کن
        self.var_recursive = tk.BooleanVar(value=False)
        self.ent_folder = tk.Entry(frm_folder, textvariable=self.var_folder,
                                   font=("Vazirmatn", 10),
                                   **theme.entry_widget_kwargs(_P))
        self.ent_folder.pack(side="right", fill="x", expand=True, ipady=3, padx=(0, 6))
        self.btn_folder = self._flat_button(frm_folder, "انتخاب پوشه…",
                                            self._open_folder_window)
        self.btn_folder.pack(side="right")
        # «OPEN»: همان پوشهٔ انتخاب‌شده را در Explorer باز می‌کند (بدون گشتن دستی مسیر)
        self.btn_open_folder = self._flat_button(frm_folder, "📂 باز کردن", self.open_report_folder,
                                                 kind="accent")
        self.btn_open_folder.pack(side="right", padx=(0, 4))
        # «مشاهدهٔ لاگ»: print_debug.log را مستقیم باز می‌کند (عیب‌یابی چاپ)
        self.btn_view_log = self._flat_button(frm_folder, "📄 مشاهدهٔ لاگ", self.open_print_log)
        self.btn_view_log.pack(side="right", padx=(0, 4))
        # ۱.۴۸.۰ (درخواست صاحب پروژه): تیک «زیرپوشه‌ها» از خودِ صفحه برداشته شد و
        # داخل پنجرهٔ «پوشهٔ گزارش‌ها» رفت تا این صفحه شلوغ نباشد (چک‌باکس در
        # `_open_folder_window` ساخته می‌شود).
        self.chk_recursive = None

        # ردیف ۲: متن‌های PASS/FAIL
        frm_texts = tk.Frame(body, bg=_BG)
        frm_texts.pack(fill="both", expand=True, pady=(10, 0))
        self.txt_pass = self._text_panel(frm_texts, "متن چاپ PASS" +
                                         ("" if self.can("templates") else _LOCK_NOTE),
                                         kind="pass", right=False)
        self.txt_fail = self._text_panel(frm_texts, "متن چاپ FAIL" +
                                         ("" if self.can("templates") else _LOCK_NOTE),
                                         kind="fail", right=True)

        tk.Label(body,
                 text="متغیرها:  {serial}  {date}  {time}  {status}  {filename}  {id}  "
                      "{USER} (= نام کاربری)  {USER-CODE} (= کد کاربر)   —   حین چاپ جایگزین می‌شوند",
                 fg=_MUTED, bg=_BG, font=("Vazirmatn", 9)).pack(anchor="e", pady=(6, 0))

        # ۱.۴۸.۰: حالت {date}/{time} روی لیبل — «مثل حالا» یا «شمسی و فارسی»
        row_dt = tk.Frame(body, bg=_BG)
        row_dt.pack(fill="x", pady=(4, 0))
        tk.Label(row_dt, text=theme.rtl("تاریخ و ساعت روی لیبل:"), bg=_BG, fg=_MUTED,
                 font=("Vazirmatn", 9)).pack(side="right")
        for mode in datetime_text.MODES:
            tk.Radiobutton(row_dt, text=theme.rtl(datetime_text.LABELS[mode]),
                           value=mode, variable=self.var_datetime_mode,
                           command=self._on_datetime_mode,
                           bg=_BG, fg=_TEXT, selectcolor=_CARD, activebackground=_BG,
                           activeforeground=_TEXT, highlightthickness=0, bd=0,
                           font=("Vazirmatn", 9),
                           cursor="hand2").pack(side="right", padx=6)
        self.lbl_datetime_hint = tk.Label(row_dt, text="", bg=_BG, fg=_MUTED,
                                          font=("Vazirmatn", 8))
        self.lbl_datetime_hint.pack(side="right", padx=8)

        # پنل «اپراتورها»: فهرست خواندنیِ کاربران و کدها با جستجو (برای ادمین و اپراتور)
        self.panel_operators = None
        if self.can("view_codes"):
            self.panel_operators = operators_panel.build(
                body, self.users, palette=_P, can_manage=self.can("manage_users"),
                on_manage=self.open_users, viewer_is_admin=self.is_admin)

        self._build_statusbar()

    def _build_banner(self):
        """بنر دوطبقه: نوار عنوان با اسم برنامه + زیرنویس خوانا (بدون متن سفیدِ کم‌کنتراست).

        **v1.28.5:** ارتفاع از ۶۴ به ۸۴px و زیرنویس از ۸ به ۱۲pt بزرگ شد. قبلاً
        زیرنویس «چاپ خودکار نتیجهٔ تست ICT» زیر کادر/لبه می‌افتاد و دیده نمی‌شد.
        **v1.40.0:** نشان برند و نوار گرادیانی مشترک (theme.neon_strip) اضافه شد.
        """
        banner = tk.Frame(self.root, bg=_BANNER, height=84)
        banner.pack(fill="x")
        banner.pack_propagate(False)
        # نوار نئونی زیر بنر — امضای ظاهری ICT Analyzer (گرادیان سایان→آبی)
        theme.neon_strip(self.root, _P)
        left = tk.Frame(banner, bg=_BANNER)
        left.pack(side="right", padx=18, pady=6)
        # نشان برند: قاب کوچکِ لهجه‌ای کنار عنوان (جایگزین لوگوی گرافیکی در Tk)
        tk.Label(left, text="🖨", bg=_BANNER, fg=_P["ACCENT"],
                 font=("Vazirmatn", 18), padx=8, pady=4,
                 highlightthickness=1, highlightbackground=_P["ACCENT"]).pack(
            side="right", padx=(0, 12))
        titles = tk.Frame(left, bg=_BANNER)
        titles.pack(side="right")
        tk.Label(titles, text="ICT Printer", bg=_BANNER, fg=_TEXT,
                 font=("Vazirmatn", 18, "bold")).pack(anchor="e")
        tk.Label(titles, text="چاپ خودکار نتیجهٔ تست ICT", bg=_BANNER, fg=_P["BANNER_SUB"],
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
        # ۱.۴۲.۰: صفحهٔ «نمونه‌های شاهد» — با مجوز `witness` (ادمین تیک می‌زند)
        self.btn_witness = self._banner_button(right, "📋 نمونه‌های شاهد", self.open_witness_samples)
        self.btn_witness.pack(side="left", padx=4)
        # ۱.۴۵.۰ (مورد ۴): «راهنمای کامل برنامه همین‌جا باز شود»
        self.btn_guide = self._banner_button(right, "📖 راهنما", self.open_guide)
        self.btn_guide.pack(side="left", padx=4)
        self._banner_button(right, "تغییر رمز", self.change_password).pack(side="left", padx=4)
        self._banner_button(right, "خروج", self.logout, kind="danger").pack(side="left", padx=4)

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
            self._dedup_parts = self.users.dedup_parts_for(self.username)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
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
        tk.Frame(self.root, bg=_BORDER, height=1).pack(side="bottom", fill="x")
        statusbar = tk.Frame(self.root, bg=_SURFACE, height=36)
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
                             labelanchor="ne", padx=10, pady=10,
                             font=("Vazirmatn", 9, "bold"),
                             highlightthickness=1, highlightbackground=_BORDER)
        frame.pack(side=side, fill="x", expand=True, padx=padx if padx is not None else (6, 0))
        return frame

    def _flat_button(self, parent, text, command, kind="neutral", font=("Vazirmatn", 9),
                     **extras):
        """دکمهٔ تخت با رنگ‌های تم (bg/fg/hover از theme.flat_button)."""
        bg, fg, hover = theme.flat_button(kind, _P)
        button = tk.Button(parent, text=text, command=command, relief="flat",
                           bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
                           font=font, cursor="hand2", bd=0, padx=12, pady=4, **extras)
        return button

    def _banner_button(self, parent, text, command, kind="ghost"):
        """دکمهٔ داخل بنر — پس‌زمینهٔ بنر با هاور روشن‌تر."""
        bg, fg, hover = theme.flat_button(kind, _P)
        return tk.Button(parent, text=text, command=command, relief="flat", bd=0,
                         bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
                         font=("Vazirmatn", 9, "bold"), cursor="hand2",
                         padx=12, pady=4)

    def _text_panel(self, parent, title, kind, right):
        # عنوان کادر هم‌رنگِ وضعیت: PASS سبز، FAIL قرمز (رنگ‌های معنایی Analyzer)
        title_fg = _OK if kind == "pass" else _ERR
        frame = tk.LabelFrame(parent, text=" " + title + " ", bg=_CARD, fg=title_fg,
                              labelanchor="ne", padx=8, pady=8,
                              font=("Vazirmatn", 9, "bold"),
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
        var_style = tk.StringVar(value=getattr(self, f"_style_{kind}", ""))
        setattr(self, f"var_style_{kind}", var_style)
        tk.Label(foot, text="فونت کادر (خالی=عمومی):", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(side="right")
        # ۱.۴۵.۰ (درخواست صاحب پروژه): «کنار اندازهٔ فونت، بولد/ایتالیک/زیرخط/خط‌روی
        # متن را با آیکون اضافه کن» — همین چهار دکمه، همان سبکِ چاپ و پیش‌نمایش.
        style_bar = tk.Frame(foot, bg=_CARD)
        style_bar.pack(side="right", padx=(4, 6))
        setattr(self, f"bar_style_{kind}", style_bar)
        self._style_buttons(style_bar, var_style,
                            on_change=lambda k=kind: self._refresh_panel_summary(k))
        ent = tk.Entry(foot, textvariable=var_font, width=4, font=("Vazirmatn", 9),
                       justify="center", **theme.entry_widget_kwargs(_P))
        ent.pack(side="right", ipady=2, padx=(6, 0))
        setattr(self, f"ent_font_{kind}", ent)
        btn = self._flat_button(foot, "🖨 چاپ تست",
                                lambda: self.test_template_print(kind),
                                font=("Vazirmatn", 8, "bold"))
        btn.pack(side="left")
        setattr(self, f"btn_test_{kind}", btn)
        # ۱.۴۳.۰ (درخواست صاحب پروژه): «یک آیکون کنار هر کادر باشه … این پنجره
        # پیش‌نمایش باز بشه» — پیش‌نمایش و جایگاهِ همین کادر، بدون تب جدا.
        btn_pos = self._flat_button(foot, "پیش‌نمایش و جایگاه",
                                    lambda k=kind: self.open_position_preview(k),
                                    font=("Vazirmatn", 8, "bold"), width=17)
        btn_pos.pack(side="left", padx=(0, 4))
        setattr(self, f"btn_pos_{kind}", btn_pos)
        # ۱.۴۴.۰ (درخواست صاحب پروژه): «مقدار آفست و سایز فونت هر کادر هم زیرش بنویس»
        lbl_sum = tk.Label(frame, text="", bg=_CARD, fg=_MUTED, anchor="e",
                           font=("Vazirmatn", 8))
        lbl_sum.pack(fill="x", pady=(4, 0))
        setattr(self, f"lbl_sum_{kind}", lbl_sum)
        try:
            var_font.trace_add("write", lambda *_a, k=kind: self._refresh_panel_summary(k))
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        return txt

    # ۱.۴۵.۰: چهار دکمهٔ سبک متن (B/I/U/S) — همان چیزی که روی لیبل چاپ می‌شود
    STYLE_BUTTONS = (("bold", "B", "ضخیم"), ("italic", "I", "مورب"),
                     ("underline", "U", "زیرخط"), ("strike", "S", "خط‌خورده"))

    def _style_buttons(self, parent, var_style, on_change=None, readonly=False):
        """دکمه‌های کوچکِ ضخیم/مورب/زیرخط/خط‌خورده برای همان کادر یا کد شاهد.

        روشن/خاموش کردن هر دکمه همان لحظه در `var_style` می‌نشیند (رشتهٔ «bold,italic»)
        و رنگ دکمه نشان می‌دهد روشن است یا نه — بدون هیچ کادر تیک جدا.
        """
        buttons = {}

        def paint():
            flags = text_style.normalize(var_style.get())
            for flag, btn in buttons.items():
                on = bool(flags.get(flag))
                try:
                    btn.config(bg=_OK if on else _CARD,
                               fg=_P["BG"] if on else _MUTED,
                               activebackground=_OK if on else _BORDER,
                               activeforeground=_P["BG"] if on else _TEXT)
                except tk.TclError:
                    pass

        def toggle(flag):
            if readonly:            # ۱.۴۸.۰: فقط نمایش — تغییر در پنجرهٔ پیش‌نمایش
                self._set_status("سبک و فونت این برگه را از «پیش‌نمایش و جایگاه» عوض کنید.")
                return
            flags = text_style.normalize(var_style.get())
            flags[flag] = not flags[flag]
            var_style.set(text_style.to_string(flags))
            paint()
            if on_change is not None:
                try:
                    on_change()
                except Exception:
                    logger.debug("exception swallowed (A14)", exc_info=True)
                    pass

        for flag, letter, hint in self.STYLE_BUTTONS:
            btn = tk.Button(parent, text=letter, command=lambda f=flag: toggle(f),
                            relief="flat", bd=0, width=2, padx=1, pady=0,
                            bg=_CARD, fg=_MUTED, activebackground=_BORDER,
                            activeforeground=_TEXT,
                            font=("Vazirmatn", 8, "bold"),
                            cursor="arrow" if readonly else "hand2")
            btn.pack(side="right", padx=1)
            try:
                btn.bind("<Enter>", lambda e, h=hint: self._set_status(h))
            except tk.TclError:
                pass
            buttons[flag] = btn
        paint()
        return buttons

    def _refresh_panel_summary(self, kind=None):
        """خطِ زیر هر کادر: «فونت: …px · سبک: …» — ۱.۴۸.۰.

        جایگاه فقط یک‌بار (در خطِ «جایگاه: X=… Y=…» کنار خودِ کادر) نوشته می‌شود؛
        قبلاً همین آفست دو جا تکرار می‌شد (درخواست صاحب پروژه: «یکیش کن»).
        """
        for name in (("pass", "fail") if kind is None else (kind,)):
            label = getattr(self, f"lbl_sum_{name}", None)
            if label is None:
                continue
            var = getattr(self, f"var_font_{name}", None)
            font = (var.get() if var is not None else "").strip()
            try:
                effective = printing.resolve_font_px(font, self._font_px)
            except Exception:
                effective = self._font_px
            style_var = getattr(self, f"var_style_{name}", None)
            style = (style_var.get() if style_var is not None
                     else getattr(self, f"_style_{name}", ""))
            note = f"فونت: {effective}px" + (" (خودکار)" if not font else "")
            note += f" · سبک: {text_style.label(style)}"
            try:
                label.config(text=theme.rtl(note))
            except tk.TclError:
                pass

    # ------------------------------------------------ قفل نقش -----------
    def _apply_role(self):
        """قفل ویجت‌ها بر اساس «سطح دسترسی» هر کاربر (نه فقط نقش)."""
        if not self.can("folder"):
            self.ent_folder.config(state="disabled")
            self.btn_folder.config(state="disabled")
            self.btn_open_folder.config(state="disabled")
            self.btn_view_log.config(state="disabled")
        if not self.can("printer"):
            self.cmb_printer.config(state="disabled")
            self.btn_refresh.config(state="disabled")
        if not self.can("settings"):
            self.btn_settings.config(state="disabled")
        # مجوز کاربر «و» کلید کلی تنظیمات — هر دو باید روشن باشند (۱.۴۲.۰)
        self.btn_witness.config(
            state="normal" if self.can("witness") and witness_bridge.is_enabled(self.history)
            else "disabled")
        if not self.can("print"):
            self.btn_test.config(state="disabled")
            self.btn_test_pass.config(state="disabled")
            self.btn_test_fail.config(state="disabled")
        if not self.can("preview"):
            # ۱.۶۶.۵۴: 🎯 کنار هر کادر (PASS/FAIL) مجوز «پیش‌نمایش جایگاه» خودش را دارد
            self.btn_pos_pass.config(state="disabled")
            self.btn_pos_fail.config(state="disabled")
        # ۱.۶۶.۵۴: راهنما هم مجوز خودش را دارد (کاربر عادی نمی‌بیند)
        self.btn_guide.config(
            state="normal" if self.can("guide") else "disabled")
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

    def _on_datetime_mode(self, mode=None):
        """ثبت حالت تاریخ/ساعت و پیام فارسی (۱.۴۸.۰)."""
        chosen = datetime_text.normalize(mode if mode is not None
                                         else self.var_datetime_mode.get())
        self.var_datetime_mode.set(chosen)
        self.history.set_kv("datetime_mode", chosen)
        if getattr(self, "lbl_datetime_hint", None) is not None:
            self.lbl_datetime_hint.config(text=theme.rtl(datetime_text.HINTS[chosen]))
        self._set_status(f"تاریخ و ساعت: {datetime_text.label(chosen)}", ok=True)

    def _load_settings(self):
        self.var_folder.set(self.history.get_kv("folder", ""))
        self.var_recursive.set(watch_bridge.watch_recursive(self.history))
        saved_printer = self.history.get_kv("printer", "")
        self.refresh_printers(select=saved_printer)
        self.txt_pass.insert("1.0", self.history.get_kv("pass_template", config.DEFAULT_PASS_TEMPLATE))
        self.txt_fail.insert("1.0", self.history.get_kv("fail_template", config.DEFAULT_FAIL_TEMPLATE))
        self._offsets = self._load_offsets()
        self._refresh_panel_summary()
        try:
            self._font_px = printing.parse_font_px(self.history.get_kv("print_font_px", "34"))
        except ValueError:
            self._font_px = 34
        self._test_text = self.history.get_kv("test_print_text", "ICT Printer\nچاپ آزمایشی موفق بود") or "ICT Printer\nچاپ آزمایشی موفق بود"
        self._font_pass = self.history.get_kv("pass_font_px", "")
        self._font_fail = self.history.get_kv("fail_font_px", "")
        self.var_font_pass.set(self._font_pass)
        self.var_font_fail.set(self._font_fail)
        # ۱.۴۵.۰: سبک متن هر کادر
        # ۱.۴۸.۰: حالت تاریخ/ساعت (پیش‌فرض «مثل حالا» — همان رفتار تا ۱.۴۷.۰)
        mode = datetime_text.normalize(self.history.get_kv("datetime_mode", ""))
        self.var_datetime_mode.set(mode)
        if getattr(self, "lbl_datetime_hint", None) is not None:
            self.lbl_datetime_hint.config(text=theme.rtl(datetime_text.HINTS[mode]))
        self._style_pass = text_style.to_string(self.history.get_kv("pass_style", ""))
        self._style_fail = text_style.to_string(self.history.get_kv("fail_style", ""))
        for kind in ("pass", "fail"):
            var = getattr(self, f"var_style_{kind}", None)
            if var is not None:
                var.set(getattr(self, f"_style_{kind}"))

        self._sync_state_from_widgets()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.start_watch(mark_existing=True)   # پایش خودکار از همان لحظهٔ اجرا
        if self._previous_login:
            self._set_status(f"خوش آمدید {self.username} — آخرین ورود شما: "
                             f"{jalali.format_datetime(self._previous_login)}", ok=True)
        else:
            self._set_status(f"خوش آمدید {self.username} — این اولین ورود شماست.", ok=True)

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
            watch_bridge.set_watch_recursive(self.history, self.var_recursive.get())
            self.history.set_kv("printer", self.var_printer.get())
            self.history.set_kv("pass_template", self.txt_pass.get("1.0", "end-1c"))
            self.history.set_kv("fail_template", self.txt_fail.get("1.0", "end-1c"))
            # ۱.۴۲.۱: فونت با ارقام فارسی هم ذخیره می‌شود؛ مقدار معتبر به شکل لاتین
            # نرمال می‌شود تا هم‌شکل رابط WebView2 باشد (مقدار نامعتبر دست‌نخورده می‌ماند
            # و در چاپ به فونت عمومی برمی‌گردد — همان رفتار قبلی).
            for kind, var in (("pass", self.var_font_pass), ("fail", self.var_font_fail)):
                raw_font = var.get().strip()
                if raw_font:
                    try:
                        raw_font = str(printing.parse_font_px(raw_font))
                    except (ValueError, TypeError):
                        pass
                self.history.set_kv(f"{kind}_font_px", raw_font)
            # ۱.۴۸.۰: حالت تاریخ و ساعت روی لیبل
            self.history.set_kv("datetime_mode",
                                datetime_text.normalize(self.var_datetime_mode.get()))
            # ۱.۴۵.۰: سبک متن هر کادر (ضخیم/مورب/زیرخط/خط‌خورده)
            for kind in ("pass", "fail"):
                var_style_box = getattr(self, f"var_style_{kind}", None)
                if var_style_box is not None:
                    self.history.set_kv(f"{kind}_style",
                                        text_style.to_string(var_style_box.get()))
                    setattr(self, f"_style_{kind}", text_style.to_string(var_style_box.get()))
        self._restart_watch()

    def _shutdown(self, to_login):
        """پایان نشست: ذخیرهٔ تنظیمات، توقف پایش و بستن پنجره.

        ``to_login=True`` یعنی کاربر «خروج» زده است؛ بعد از بسته شدن پنجره، حلقهٔ main
        صفحهٔ ورود را دوباره باز می‌کند. ضربدر پنجره (on_close) برنامه را کامل می‌بندد.
        """
        self._closing = True
        try:
            self.users.log_event(self.username, "logout")   # لاگ ورود/خروج (۱.۳۲.۰)
        except Exception:
            logger.debug("exception swallowed (A14)", exc_info=True)
            pass
        try:
            self._save_settings()
        finally:
            self.stop_watch()
            self.root.destroy()
        self.logged_out = bool(to_login)

    def logout(self):
        """دکمهٔ «خروج»: نشست بسته و به صفحهٔ ورود برمی‌گردیم (برنامه بسته نمی‌شود)."""
        self._shutdown(to_login=True)

    def on_close(self):
        """ضربدر پنجره: برنامه کامل بسته می‌شود (تست‌ها و حالت بدون ورود هم همین)."""
        self._shutdown(to_login=False)

    # ------------------------------------------------ تغییرات ذخیره‌نشده --
    def _ask_unsaved(self, title, message):
        """۱.۴۶.۰ (درخواست صاحب پروژه): «اگر تنظیمات ذخیره نشده بود، هشدار بده».

        سه راه پیش پای کاربر است — «ذخیره و ادامه»، «بدون ذخیره ادامه»،
        «همین‌جا بمانم» — و پیش‌فرضِ بستن پنجره «ماندن» است (تغییر گم نمی‌شود).
        یک پنجرهٔ فارسی و هم‌ظاهر خود برنامه، مثل بقیهٔ تأییدهای برنامه.
        """
        win = tk.Toplevel(self.root)
        win.title(theme.rtl(title))
        win.configure(bg=_CARD)
        win.resizable(False, False)
        win.transient(self.root)
        theme.darken_window_frame(win)
        answer = {"value": "stay"}

        tk.Label(win, text="⚠ تغییرات ذخیره نشده", bg=_CARD, fg=_WARN,
                 font=("Vazirmatn", 11, "bold")).pack(pady=(16, 6), padx=24)
        tk.Label(win, text=theme.rtl(message), bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 10), justify="right", wraplength=420,
                 ).pack(padx=24, pady=(0, 12))
        tk.Label(win, text="اگر همین‌طور خارج شوید، این تغییرها از دست می‌روند.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9),
                 justify="right", wraplength=420).pack(padx=24)

        def pick(value):
            answer["value"] = value
            win.destroy()

        row = tk.Frame(win, bg=_CARD)
        row.pack(pady=(14, 16), padx=24)
        self._flat_button(row, "💾 ذخیره و ادامه", lambda: pick("save"),
                          kind="save", font=("Vazirmatn", 9, "bold")).pack(side="left", padx=4)
        self._flat_button(row, "بدون ذخیره ادامه", lambda: pick("discard"),
                          font=("Vazirmatn", 9)).pack(side="left", padx=4)
        self._flat_button(row, "همین‌جا بمانم", lambda: pick("stay"),
                          kind="accent", font=("Vazirmatn", 9, "bold")).pack(side="left", padx=4)
        win.protocol("WM_DELETE_WINDOW", lambda: pick("stay"))
        win.bind("<Escape>", lambda _e: pick("stay"))
        try:
            win.grab_set()
        except tk.TclError:
            pass
        self._center_on_root(win)
        try:
            win.wait_window()
        except tk.TclError:
            pass
        return answer["value"]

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
            try:
                self.users.log_event(user, "password_change", actor=self.username,
                                     detail=("خودش" if user == self.username
                                             else f"توسط {self.username}"))
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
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
                                 shift_mm=printing.print_shift(self.history.get_kv),
                                 **self._paper_kwargs())
            self._set_status(f"چاپ آزمایشی ارسال شد — جایگاه X={off_x}mm Y={off_y}mm — فونت {self._font_px}px", ok=True)
        except Exception as exc:
            messagebox.showerror("چاپ آزمایشی",
                                 theme.ui(f"چاپ با خطا مواجه شد:\n{exc}\n\n"
                                          f"جزئیات کامل در فایل لاگ:\n{printing.debug_log_path()}"))

    # ------------------------------------------------ چاپ تستِ کادر ----------
    def test_template_print(self, kind, offset=None, font_px=None, style=None):
        """کادر PASS/FAIL را با مقادیر نمونه چاپ می‌کند تا ادمین متن و فونت را ببیند.

        ``offset``: جایگاه (x, y) میلی‌متر. از ۱.۴۲.۰ پنجرهٔ پیش‌نمایش، جایگاه **روی
        صفحه** را می‌فرستد تا «چاپ همین» بدون هیچ ذخیره‌ای همان چیزی را چاپ کند که
        کاربر می‌بیند.
        """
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
        if offset is not None:
            try:
                off_x, off_y = float(offset[0]), float(offset[1])
            except (TypeError, ValueError, IndexError):
                off_x, off_y = self._offsets[kind]
        # ۱.۴۳.۱: «چاپ همین» از پیش‌نمایش، فونتِ روی صفحه را هم می‌فرستد
        panel_font = (font_px if font_px is not None
                      else (self.var_font_pass if kind == "pass" else self.var_font_fail).get())
        eff_font = printing.resolve_font_px(panel_font, self._font_px)
        now = datetime.now()
        status = "PASS" if kind == "pass" else "FAIL"
        # ۱.۴۸.۰: تاریخ/ساعت نمونه هم از همان حالت انتخاب‌شده پیروی می‌کند
        moment = datetime_text.convert(
            {"date": now.strftime("%m/%d/%y"), "time": now.strftime("%H:%M:%S")},
            self.var_datetime_mode.get())
        sample_ctx = {"serial": "123456", "date": moment["date"],
                      "time": moment["time"], "status": status,
                      "filename": "sample_report.txt", "id": "123456",
                      "user": self.user_code, "username": self.username,
                      "user_code": self.user_code}
        text = templates_text.render_template(template, sample_ctx)
        # ۱.۴۵.۰: سبکِ روی صفحه (اگر از پیش‌نمایش آمده باشد) وگرنه سبکِ ذخیره‌شدهٔ کادر
        style_now = style if style is not None else getattr(self, f"_style_{kind}", "")
        try:
            printing.print_label(printer, text, box=(kind == "pass"),
                                 offset_x_mm=off_x, offset_y_mm=off_y,
                                 font_height_px=eff_font, style=style_now,
                                 shift_mm=printing.print_shift(self.history.get_kv),
                                 job_name=f"ICT Printer {status} TEST",
                                 **self._paper_kwargs())
            self._set_status(f"چاپ تست {status} ارسال شد — فونت {eff_font}px — "
                             f"سبک {text_style.label(style_now)} — "
                             f"جایگاه X={off_x}mm Y={off_y}mm", ok=True)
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
        tab_theme = tk.Frame(nb, bg=_CARD)
        tab_backup = tk.Frame(nb, bg=_CARD)
        nb.add(tab_theme, text=" 🎨 ظاهر برنامه ")
        nb.add(tab_print, text=" 🖨 چاپ و ابعاد ")
        nb.add(tab_text, text=" 🖋 متن چاپ آزمایشی ")
        tab_driver = tk.Frame(nb, bg=_CARD)
        tab_db = tk.Frame(nb, bg=_CARD)
        nb.add(tab_backup, text=" 💾 پشتیبان و بازگردانی ")
        # ۱.۶۶.۵۴: تب درایور فقط با مجوز «تنظیمات درایور پرینتر»
        if self.can("driver_settings"):
            nb.add(tab_driver, text=" 🖨 درایور پرینتر ")
        # ۱.۶۶.۵۵: تب «دیتابیس» (محلی/سرور) — فقط ادمین، مثل پشتیبان
        nb.add(tab_db, text=" 🗄 دیتابیس ")

        # --- ظاهر برنامه: انتخاب تم تاریک با پیش‌نمایش رنگ‌ها ---
        tk.Label(tab_theme, text="تم رنگی برنامه:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 ).pack(anchor="e", padx=20, pady=(10, 6))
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
        # v1.31.13: توضیح دو خطی حذف شد — خود نام تم‌ها گویاست.


        def _mm(text):
            raw = str(text or "").strip().replace("٬", "").replace(",", ".")
            try:
                v = float(raw)
            except ValueError:
                raise ValueError("ابعاد لیبل باید عدد باشند (مثلاً ۴۰ و ۳۰)")
            if not (5 <= v <= 300):
                raise ValueError("ابعاد لیبل باید بین ۵ تا ۳۰۰ میلی‌متر باشد")
            return v

        # --- ابعاد لیبل و صفحهٔ سفید (v1.31.14) ---
        # درخواست: «کادرهای اعداد رو الاین کن که قشنگ دیده بشه».
        # قبل از این، هر ردیف یک Frame جداگانه داشت و فقط anchor="e" بود؛
        # نتیجه: ستون‌های عرض/ارتفاع هر ردیف جای متفاوتی می‌افتادند.
        # حالا یک grid مشترک با ستون‌های هم‌عرض: برچسب‌ها راست‌چین،
        # کادرها هم‌تراز و عرض ثابت.
        dims = tk.Frame(tab_print, bg=_CARD)
        dims.pack(anchor="e", padx=20, pady=(4, 2))
        # ⚠ ترتیب ستون‌ها برای RTL **برعکس** است: در grid ستون ۰ چپ‌ترین است،
        # ولی در یک رابط راست‌به‌چپ عنوان باید راست‌ترین باشد. پس:
        #   ۰ = عنوان (راست‌ترین) … ۴ = کادر دوم (چپ‌ترین)
        # اگر این ترتیب رعایت نشود، جدول درست به‌نظر می‌رسد ولی از لبهٔ راست
        # تب جدا می‌افتد و با بقیهٔ عنوان‌ها هم‌تراز نمی‌شود.
        ENTRY_W = 5                    # عرض ثابت هر کادر عدد
        ENTRY_MIN = 58                 # حداقل عرض ستون کادر (px)
        LBL_FONT = ("Vazirmatn", 9)
        ENT_FONT = ("Vazirmatn", 11)
        for _col in (0, 2, 4):         # ستون‌های کادر
            dims.grid_columnconfigure(_col, minsize=ENTRY_MIN)

        def _dim_row(row, title, var_w, var_h, labels=("عرض", "ارتفاع")):
            """یک ردیف RTL: عنوان + «برچسب‌چپ [کادر]» + "برچسب‌راست [کادر]"."""
            tk.Label(dims, text=title, bg=_CARD, fg=_TEXT,
                     font=("Vazirmatn", 9, "bold"), anchor="e",
                     ).grid(row=row, column=0, sticky="e", padx=(0, 16), pady=2)
            # ستون ۱: برچسب راست‌تر + کادرش (سمت راست‌تر در RTL)
            tk.Label(dims, text=labels[1], bg=_CARD, fg=_TEXT, font=LBL_FONT,
                     anchor="e").grid(row=row, column=1, sticky="e", padx=(0, 4), pady=2)
            tk.Entry(dims, textvariable=var_h, width=ENTRY_W, font=ENT_FONT,
                     justify="center", **theme.entry_widget_kwargs(_P)
                     ).grid(row=row, column=2, ipady=3, pady=2)
            # ستون ۳: برچسب چپ‌تر + کادرش (سمت چپ‌تر، دقیقاً هم‌تراز ستون قبلی)
            tk.Label(dims, text=labels[0], bg=_CARD, fg=_TEXT, font=LBL_FONT,
                     anchor="e").grid(row=row, column=3, sticky="e", padx=(16, 4), pady=2)
            tk.Entry(dims, textvariable=var_w, width=ENTRY_W, font=ENT_FONT,
                     justify="center", **theme.entry_widget_kwargs(_P)
                     ).grid(row=row, column=4, ipady=3, pady=2)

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
        _saved_cw = self.history.get_kv("preview_canvas_w_mm", "")
        _saved_ch = self.history.get_kv("preview_canvas_h_mm", "")
        var_cw = tk.StringVar(value=_saved_cw)
        var_ch = tk.StringVar(value=_saved_ch)
        # جابه‌جایی کلی چاپ (۱.۶۶.۵۳): خالی/صفر = رفتار قبلی — برگشت با صفر کردن
        var_sx = tk.StringVar(value=self.history.get_kv("print_shift_x_mm", ""))
        var_sy = tk.StringVar(value=self.history.get_kv("print_shift_y_mm", ""))

        _dim_row(0, "ابعاد لیبل:", var_pw, var_ph)
        _dim_row(1, "صفحهٔ سفید:", var_cw, var_ch)

        # راهنمای کوتاه زیر جدول — یک خط، هم‌عرض جدول
        canvas_hint = tk.Label(dims, text="", bg=_CARD, fg=_MUTED,
                               font=("Vazirmatn", 8), justify="right", anchor="e")
        canvas_hint.grid(row=2, column=0, columnspan=5, sticky="e", pady=(6, 0))

        # ردیف جابه‌جایی کلی — همان ستون‌های جدول قبلی (قانون ۳: همان زبان طراحی)
        _dim_row(3, "جابه‌جایی کلی:", var_sy, var_sx, labels=("Y", "X"))
        shift_hint = tk.Label(dims, text="صفر = بدون جابه‌جایی — در پیش‌نمایش و چاپ اعمال می‌شود",
                              bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8),
                              justify="right", anchor="e")
        shift_hint.grid(row=4, column=0, columnspan=5, sticky="e", pady=(6, 0))

        def _refresh_canvas_hint(*_args):
            """حداقل مجاز را زنده نشان می‌دهد تا کاربر بداند چرا عددش بالا می‌رود."""
            try:
                lw = _mm(var_pw.get())
                lh = _mm(var_ph.get())
                cw, ch = printing.preview_canvas_mm(lw, lh, var_cw.get(), var_ch.get())
                # ⚠ فاصلهٔ لازم بین عدد و «mm» تا Tk کلمه را نشکند («۱۰ mmmm»)
                canvas_hint.config(
                    text=f"حداقل {lw + 20:g} × {lh + 20:g} — فعلی {cw:g} × {ch:g}"
                         f" (حرکت {(cw - lw) / 2:g} میلی‌متر هر طرف)",
                    fg=_P["MUTED"])
            except (ValueError, TypeError):
                canvas_hint.config(text="ابتدا ابعاد لیبل را وارد کنید", fg=_P["DANGER_BTN"])

        for _v in (var_pw, var_ph, var_cw, var_ch):
            _v.trace_add("write", _refresh_canvas_hint)
        _refresh_canvas_hint()

        # --- تشخیص تکرار PASS — از ۱.۳۳.۰ داخل پنجرهٔ «👥 کاربران» است (نه تنظیمات) ---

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
            if result.get("theme_warning"):
                text += "\n\n" + result["theme_warning"]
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
        # v1.31.13: جملهٔ بلند کوتاه شد؛ همین معنا را در یک خط می‌رساند.
        tk.Label(tab_print, text="اندازهٔ فونت چاپ (پیکسل، ۶ تا ۱۲۰):",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 ).pack(anchor="e", padx=20, pady=(4, 4))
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

        # --- صفحهٔ «نمونه‌های شاهد» (۱.۴۲.۰): دسترسی از داخل خود برنامه قابل تنظیم است ---
        var_witness = tk.BooleanVar(value=witness_bridge.is_enabled(self.history))
        witness_row = tk.Frame(tab_print, bg=_CARD)
        witness_row.pack(anchor="e", padx=20, pady=(12, 0))
        ttk.Checkbutton(witness_row, text="صفحهٔ «نمونه‌های شاهد» فعال باشد",
                        variable=var_witness,
                        style="Dark.TCheckbutton").pack(side="right")

        # ۱.۶۶.۱۳۴: ورود ادمین با کد ۴ رقمیِ گوشی — پیش‌فرض «خاموش» (رفتار قبلی)
        token_labels = [token_bridge.MODE_LABELS[mode] for mode in token_bridge.MODES]
        token_current = token_bridge.MODE_LABELS.get(
            token_bridge.mode(self.history), token_bridge.MODE_LABELS[token_bridge.MODE_OFF])
        var_token_mode = tk.StringVar(value=token_current)
        # ۱.۶۶.۱۳۸: این ردیف فقط برای حساب ادمین ساخته می‌شود
        if self.role == "admin":
            token_row = tk.Frame(tab_print, bg=_CARD)
            token_row.pack(anchor="e", padx=20, pady=(10, 0))
            ttk.Combobox(token_row, textvariable=var_token_mode, values=token_labels,
                         state="readonly", width=36).pack(side="right", padx=(0, 8))
            tk.Label(token_row, text="ورود ادمین:", bg=_CARD, fg=_TEXT,
                     font=("Vazirmatn", 9)).pack(side="right", padx=(0, 6))
            tk.Label(tab_print, text=token_bridge.key_hint(), bg=_CARD, fg=_MUTED,
                     font=("Vazirmatn", 8), justify="right", wraplength=460,
                     ).pack(anchor="e", padx=24, pady=(2, 0))
        tk.Label(tab_print,
                 text="اگر خاموش شود، دکمه/تب این صفحه پنهان می‌شود و چاپ برگه‌های شاهد هم "
                      "انجام نمی‌شود؛ کدهای ثبت‌شده پاک نمی‌شوند.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(2, 0))

        # --- ۱.۴۷.۰: بازهٔ شمارش کارت آمار («روزبه‌روز از صفر»؛ دیفالت ۱ روز) ---
        tk.Label(tab_print, text="بازهٔ شمارش کارت آمار (PASS / FAIL / شاهد):",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"), justify="right",
                 ).pack(anchor="e", padx=20, pady=(14, 4))
        period_map = {label: value for value, label in storage.PERIOD_CHOICES}
        var_period = tk.StringVar(value=storage.period_label(self.history.period_days()))
        period_row = tk.Frame(tab_print, bg=_CARD)
        period_row.pack(anchor="e", padx=20)
        cmb_period = ttk.Combobox(period_row, textvariable=var_period, state="readonly",
                                  values=list(period_map), width=30,
                                  font=("Vazirmatn", 9))
        cmb_period.pack(side="right")
        tk.Label(tab_print,
                 text="پیش‌فرض «۱ روز» است؛ یعنی هر روز از نیمه‌شب شمارنده‌ها صفر می‌شوند.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(2, 0))

        # --- درایور پرینتر (۱.۴۵.۰): همان پنجرهٔ DEVMODE، این‌جا داخل تنظیمات ---
        tk.Label(tab_driver, text="درایور پرینتر انتخاب‌شده:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold")).pack(anchor="e", padx=20, pady=(14, 2))
        lbl_driver = tk.Label(tab_driver, text=self.var_printer.get() or "—",
                              bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9))
        lbl_driver.pack(anchor="e", padx=20)

        row_driver = tk.Frame(tab_driver, bg=_CARD)
        row_driver.pack(anchor="e", padx=20, pady=(10, 0))
        self._flat_button(row_driver, "خلاصهٔ تنظیمات درایور…", self.show_driver_settings,
                          kind="accent").pack(side="right", padx=(0, 6))
        name_now = lambda: self.var_printer.get().strip()
        self._flat_button(row_driver, "Printing Preferences…",
                          lambda: self._driver_action(printing.open_printer_preferences, name_now())
                          ).pack(side="right", padx=(0, 6))
        self._flat_button(row_driver, "خصویات پرینتر…",
                          lambda: self._driver_action(printing.open_printer_properties, name_now())
                          ).pack(side="right", padx=(0, 6))
        self._flat_button(row_driver, "چاپ صفحهٔ تست ویندوز",
                          lambda: self._driver_action(printing.print_windows_test_page, name_now())
                          ).pack(side="right", padx=(0, 6))
        tk.Label(tab_driver,
                 text="ابعاد لیبل (عرض/ارتفاع) و فونت از تب «چاپ و ابعاد» ذخیره و همان‌جا به "
                      "درایور اعمال می‌شود؛ این‌جا فقط تنظیمات خودِ درایور ویندوز باز می‌شود.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(10, 0))

        # --- دیتابیس (۱.۶۶.۵۵): محلی (پیش‌فرض) یا سرور (MySQL) — فقط ادمین ---
        db_state = db.state()
        tk.Label(tab_db, text="محل دیتابیس فعلی:",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"),
                 justify="right").pack(anchor="e", padx=20, pady=(14, 2))
        var_db_mode = tk.StringVar(
            value=("سرور (MySQL روی شبکه)" if db_state.get("mode") == "server"
                   else "محلی (فایل روی همین کامپیوتر)"))
        tk.Label(tab_db, textvariable=var_db_mode, bg=_CARD, fg=_OK,
                 font=("Vazirmatn", 10, "bold")).pack(anchor="e", padx=20)
        tk.Label(tab_db,
                 text="برای انتخاب سرور، فیلدها را پر کنید، «تست اتصال» بزنید و "
                      "سپس «انتقال به سرور»؛ داده‌های محلی ساخته می‌شوند و جدول‌ها "
                      "روی سرور از نو ساخته و پر می‌شوند. پیش‌فرض همیشه «محلی» است.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=430).pack(anchor="e", padx=20, pady=(4, 0))
        db_vars = {}
        for label_text, db_key, db_show in (
                ("آدرس سرور (IP یا نام):", "host", ""),
                ("پورت:", "port", ""),
                ("نام کاربری:", "user", ""),
                ("رمز عبور:", "password", "•"),
                ("نام دیتابیس:", "name", "")):
            row_dbf = tk.Frame(tab_db, bg=_CARD)
            row_dbf.pack(anchor="e", padx=20, pady=(6, 0), fill="x")
            tk.Label(row_dbf, text=label_text, bg=_CARD, fg=_TEXT,
                     font=("Vazirmatn", 9), width=17, justify="right",
                     ).pack(side="right")
            var_f = tk.StringVar(value=str(db_state.get(db_key, "")))
            ent_f = tk.Entry(row_dbf, textvariable=var_f, width=30,
                             show=db_show, font=("Vazirmatn", 10),
                             justify="right",
                             **theme.entry_widget_kwargs(_P))
            ent_f.pack(side="right", padx=6, ipady=2, fill="x", expand=True)
            db_vars[db_key] = var_f
        lbl_db_status = tk.Label(tab_db, text="", bg=_CARD, fg=_MUTED,
                                 font=("Vazirmatn", 8), justify="right",
                                 wraplength=430)
        lbl_db_status.pack(anchor="e", padx=20, pady=(10, 0))

        def _db_cfg():
            try:
                port = int(str(db_vars["port"].get()).strip() or 3306)
            except ValueError:
                port = 3306
            return {"mode": "server",
                    "host": db_vars["host"].get().strip(),
                    "port": port,
                    "user": db_vars["user"].get().strip(),
                    "password": db_vars["password"].get(),
                    "name": db_vars["name"].get().strip()}

        def _db_show(result):
            text = str((result or {}).get("message") or "")
            note = str((result or {}).get("note") or "")
            if note:
                text = (text + " — " + note) if text else note
            lbl_db_status.config(
                text=text,
                fg=_OK if (result or {}).get("ok") else _ERR)

        def _db_test():
            _db_show(db.test_connection(_db_cfg()))

        def _db_to_server():
            # ۱.۶۶.۵۷: بک‌آپ → پیدا کردن محتوای مقصد → تأیید → بازنویسی
            backup = True
            if db.state().get("mode") == "server":
                backup = messagebox.askyesno(
                    "دیتابیس",
                    theme.ui("در حال جابجایی از سرور فعلی هستید. قبل از "
                             "جابجایی، نسخهٔ امن (بک‌آپ) از سرور فعلی گرفته "
                             "شود؟"),
                    parent=win)
            probe = db.probe(_db_cfg())
            if not probe.get("ok"):
                lbl_db_status.config(
                    text=str(probe.get("message") or
                             "خواندن سرور جدید ناموفق بود."),
                    fg=_ERR)
                return
            if probe.get("empty"):
                msg = "سرور جدید خالی است — داده‌ها ساخته شود؟"
            else:
                msg = (f"سرور جدید {probe.get('tables', 0)} جدول و "
                       f"{probe.get('rows', 0)} ردیف دارد — بازنویسی شود؟")
            if not messagebox.askyesno("دیتابیس", theme.ui(msg), parent=win):
                lbl_db_status.config(text="انصراف — جابجایی انجام نشد.",
                                     fg=_MUTED)
                return
            _db_show(db.migrate("server", cfg=_db_cfg(), backup=backup))

        def _db_to_local():
            if not messagebox.askyesno(
                    "دیتابیس",
                    theme.ui("برنامه به دیتابیس محلی برگردد؟\n(نسخهٔ امن از "
                             "دیتابیس فعلی ذخیره می‌شود)"),
                    parent=win):
                return
            _db_show(db.migrate("local"))

        row_db_btns = tk.Frame(tab_db, bg=_CARD)
        row_db_btns.pack(anchor="e", padx=20, pady=(8, 0))
        btn_db_test = self._flat_button(row_db_btns, "تست اتصال", _db_test,
                                        kind="accent")
        btn_db_test.pack(side="right", padx=4)
        btn_db_to_server = self._flat_button(row_db_btns, "انتقال به سرور…",
                                             _db_to_server)
        btn_db_to_server.pack(side="right", padx=4)
        btn_db_to_local = self._flat_button(row_db_btns, "بازگشت به محلی…",
                                            _db_to_local)
        btn_db_to_local.pack(side="right", padx=4)
        db_admin = self.is_admin
        if not db_admin:
            for widget in (btn_db_test, btn_db_to_server, btn_db_to_local):
                widget.config(state="disabled")
            lbl_db_status.config(
                text="مدیریت دیتابیس فقط با حساب ادمین ممکن است.",
                fg=_ERR)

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
            # بخش‌های شناسهٔ تکرار PASS از ۱.۳۳.۰ در پنجرهٔ «کاربران» ذخیره می‌شود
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
            try:
                sx = printing.parse_offset(var_sx.get())
                sy = printing.parse_offset(var_sy.get())
            except ValueError as exc:
                messagebox.showwarning("تنظیمات", str(exc), parent=win)
                return
            self.history.set_kv("print_shift_x_mm", f"{sx:g}")
            self.history.set_kv("print_shift_y_mm", f"{sy:g}")
            self.history.set_kv("paper_w_mm", f"{w:g}")
            self.history.set_kv("paper_h_mm", f"{h:g}")
            witness_bridge.set_enabled(self.history, var_witness.get())
            # ۱.۶۶.۱۳۴: روش ورود ادمین با کد گوشی (نقشهٔ برچسب ← مقدار)
            # ۱.۶۶.۱۳۸: فقط ادمین اجازهٔ تغییر دارد (ردیف برای بقیه ساخته نمی‌شود)
            if self.role == "admin":
                for mode in token_bridge.MODES:
                    if token_bridge.MODE_LABELS[mode] == var_token_mode.get():
                        token_bridge.set_mode(self.history, mode)
                        break
            # ۱.۴۷.۰: بازهٔ شمارش کارت آمار
            period_days = period_map.get(var_period.get())
            if period_days is not None:
                self.history.set_period_days(period_days)
            self._apply_role()      # دکمهٔ «نمونه‌های شاهد» فوراً پنهان/غیرفعال شود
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
            self._refresh_stats()      # ۱.۴۷.۰: بازهٔ تازه همان لحظه روی شمارنده‌ها
            win.destroy()

        # ۱.۴۶.۰: «اگر ذخیره نشده بود، موقع بیرون رفتن بگو» — امضای فرم
        def signature():
            return [var_font.get().strip(), txt_test.get("1.0", "end-1c"),
                    var_pw.get().strip(), var_ph.get().strip(),
                    var_cw.get().strip(), var_ch.get().strip(),
                    var_theme.get(), bool(var_witness.get()), var_token_mode.get()]

        saved_sig = {"value": signature()}

        def is_dirty():
            return signature() != saved_sig["value"]

        def close_window():
            if is_dirty():
                answer = self._ask_unsaved(
                    "تنظیمات ذخیره نشده",
                    "تغییرهایی که در «تنظیمات» انجام داده‌اید ذخیره نشده است.")
                if answer == "stay":
                    return
                if answer == "save":
                    save()                # اگر موفق باشد، خودش پنجره را می‌بندد
                    try:
                        if win.winfo_exists() and is_dirty():
                            return        # ذخیره ناموفق (مثلاً فونت نامعتبر) ← بمان
                    except tk.TclError:
                        return
                    try:
                        win.destroy()
                    except tk.TclError:
                        pass
                    return
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", close_window)
        self._flat_button(bar, "ذخیره", save, kind="accent",
                          font=("Vazirmatn", 9, "bold")).pack(side="left")
        self._flat_button(bar, "بستن", close_window).pack(side="right")
        self._center_on_root(win)

    # ------------------------------------------------ پیش‌نمایش جایگاه ------
    def open_position_preview(self, kind="pass", sample=None, template=None, on_saved=None,
                              style=None):
        """«صفحهٔ سفید» را نشان می‌دهد و محتوا را با درگ اند دراپ جابه‌جا می‌کند.

        ۱.۴۳.۰ (درخواست صاحب پروژه): «صفحهٔ پیش‌نمایش رو کلا جدا کن و از منوی سمت
        راست بردار و یک آیکون کنار هر کادر باشه … برای هر کادر جداگونه پیش‌نمایش و
        لوکیشن داد که آفست‌هاش ذخیره بشه برای همون کادر.» پس این پنجره برای
        PASS، FAIL یا برگهٔ یک «کد شاهد» (با متن/فونت/جایگاه خودش) باز می‌شود.
        """
        if not self.can("preview"):
            return self._admin_only("پیش‌نمایش جایگاه")
        is_witness = sample is not None
        witness = dict(sample or {})
        # ۱.۴۵.۰: سبکِ متن — از برگهٔ کد شاهد یا از خودِ کادر (PASS/FAIL)
        if style is not None:
            style_now = text_style.to_string(style)
        elif is_witness:
            style_now = text_style.to_string(witness.get("style"))
        else:
            var = getattr(self, f"var_style_{kind if kind in ('pass', 'fail') else 'pass'}", None)
            style_now = text_style.to_string(var.get() if var is not None else "")
        if is_witness and template is not None:
            witness["template"] = template
        if is_witness:
            real_kind = "witness"
            try:
                off_x = printing.parse_offset(witness.get("offset_x_mm"))
                off_y = printing.parse_offset(witness.get("offset_y_mm"))
            except Exception:
                off_x = off_y = 0.0
        else:
            real_kind = kind if kind in ("pass", "fail") else "pass"
            witness = {}
            off_x, off_y = self._offsets[real_kind]
        target_label = (f"کد شاهد {witness.get('code', '')}".strip() if is_witness
                        else f"کادر {real_kind.upper()}")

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
        win.title(theme.rtl(f"پیش‌نمایش و جایگاه — {target_label}"))
        win.configure(bg=_CARD)
        win.transient(self.root)
        theme.darken_window_frame(win)
        win.resizable(False, False)

        # ⚠ v1.31.10: هدر/نوار پایین هم‌عرض body می‌شوند، نه fill="x".
        # با fill="x" عرض آن‌ها به عرض پنجره می‌خورد و بومِ مربعی وسط‌چین نمی‌شد
        # (۳۶px اختلاف). حالا ستون مرکزی یک عرض مشخص دارد و همه چیز تراز است.
        header = tk.Frame(win, bg=_CARD)
        header.pack(padx=18, pady=(12, 4))
        tk.Label(header, text=f"{target_label} — صفحهٔ سفید = ناحیهٔ چاپی چاپگر؛ "
                              "محتوا را با ماوس بکشید. جایگاه فقط برای همین کادر ذخیره می‌شود.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                 wraplength=520).pack(anchor="e")
        kind_row = tk.Frame(header, bg=_CARD)
        kind_row.pack(anchor="e", pady=(4, 0))
        var_kind = tk.StringVar(value="pass" if is_witness else real_kind)
        # ۱.۴۳.۱ (درخواست صاحب پروژه): «سایز فونت هر کادر هم باید کنارش باشه که بشه
        # تغییرش داد» — همین‌جا، کنار میدان پیش‌نمایش همان کادر.
        initial_font = (witness.get("font_px") or "") if is_witness else (
            (self.var_font_pass if real_kind == "pass" else self.var_font_fail).get())
        var_font_box = tk.StringVar(value=initial_font)
        font_row = tk.Frame(header, bg=_CARD)
        font_row.pack(anchor="e", pady=(6, 0))
        tk.Label(font_row, text="فونت (px):", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="right")
        ent_font_box = tk.Entry(font_row, textvariable=var_font_box, width=6,
                                justify="center", font=("Vazirmatn", 9),
                                **theme.entry_widget_kwargs(_P))
        ent_font_box.pack(side="right", ipady=2, padx=(6, 0))
        tk.Label(font_row, text="خالی = خودکار", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(side="right", padx=(6, 0))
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
                logger.debug("exception swallowed (A14)", exc_info=True)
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
            # مورد۲/§۲۰۰: جایگاه ذخیره‌شده عیناً نمایش داده می‌شود (بدون جابه‌جایی خودکار)
            state["x"], state["y"] = self._offsets[kind]
            redraw()

        def sample_text(kind):
            if is_witness:      # متنِ برگهٔ همین کد (چاپ = آنچه می‌بینی)
                context = witness_bridge.sheet_context(
                    witness.get("code", ""), witness.get("title", ""),
                    user_code=self.user_code, username=self.username)
                return witness_bridge.render_sheet(witness, context)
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
        def panel_font(kind):
            """فونتِ همان کادر — از فیلدِ روی همین پنجره (خالی = خودکار)."""
            return var_font_box.get().strip()

        def is_boxed(kind):
            return True if is_witness else (kind == "pass")

        # مورد۲/§۲۰۰: بدون محدودساز خودکارِ جایی — کادر خط‌چین فقط راهنماست؛
        # جای واقعی همانی است که کاربر می‌کشد/ثبت می‌کند و چاپ همان را می‌فرستد.
        # هشدار بیرون‌زدگی با مقایسهٔ چیدمان خام/امن (redraw پایین‌تر) داده می‌شود.
        def redraw():
            canvas.delete("content")
            # هندسه را هر بار تثبیت می‌کنیم؛ اگر Tk در اثر محتوا اندازه را عوض کند،
            # اینجا به مقدار درست برمی‌گردد (منشأ «پنجره بزرگ و کوچیک می‌شود»).
            canvas.configure(width=canvas_w, height=canvas_h,
                             scrollregion=(0, 0, canvas_w, canvas_h))
            keep_window_size()
            kind = var_kind.get()
            text = sample_text(kind)
            eff = printing.resolve_font_px(panel_font(kind), self._font_px)
            dev_per_mm = dev_w / page_w_mm
            # جابه‌جایی کلی چاپ (۱.۶۶.۵۳): مقدار مؤثر = ذخیره‌شده + جابه‌جایی؛
            # رسم و هشدار بیرون‌زدگی هر دو روی همین مقدار سنجیده می‌شوند (قانون ۱۳).
            shift_x, shift_y = printing.print_shift(self.history.get_kv)
            off_x_px = int(round((state["x"] + shift_x) * dev_per_mm))
            off_y_px = -int(round((state["y"] + shift_y) * dev_per_mm))   # +Y = بالا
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
            # بدون محدودیت جایی (مورد۲)؛ تشخیص بیرون‌زدگی با مقایسهٔ خام/امن انجام می‌شود.
            raw_meas = printing.measure_layout(text, is_boxed(kind), dev_w, dev_h,
                                               font_height=eff,
                                               offset_x_px=off_x_px, offset_y_px=off_y_px,
                                               measure_fn=lambda t: max(1, int(text_w_disp(t) / k)),
                                               clamp=False)
            meas = raw_meas
            state["meas"] = meas

            # آیا متن از کادر/صفحه بیرون زده؟ فقط هشدار است — چاپ چیزی را محدود نمی‌کند (مورد۲)
            printed = printing.measure_layout(text, is_boxed(kind), dev_w, dev_h,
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
            # ۱.۴۵.۰: همان سبکِ چاپ (ضخیم/مورب/زیرخط/خط‌خورده) در پیش‌نمایش
            fnt = text_style.tk_font_tuple("Vazirmatn", tk_size, style_now)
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
            readout.config(text=f"X = {state['x'] + shift_x:+.2f} mm    Y = {state['y'] + shift_y:+.2f} mm",
                           fg=_P["DANGER_BTN"] if off_page else _P["OK"])
            btn_print.config(text=f"🖨 چاپ همین ({witness.get('code', '') if is_witness else kind.upper()})")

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
            # مورد۲/§۲۰۰: بدون محدودساز جایی — جای واقعی همانی است که کشیده می‌شود.
            # فقط سقف سلامت ±۱۰۰mm (مثل printing.nudge_offset) تا مقدار افسانه‌ای ذخیره نشود.
            new_x = round((drag["start_off"][0] + dx_mm) * 2) / 2   # اسنپ نیم‌میلی‌متری
            new_y = round((drag["start_off"][1] - dy_mm) * 2) / 2
            new_x = max(-100.0, min(100.0, new_x))
            new_y = max(-100.0, min(100.0, new_y))
            if (new_x, new_y) != (state["x"], state["y"]):
                state["x"], state["y"] = new_x, new_y
                redraw()

        def commit():
            raw_font = var_font_box.get().strip()
            try:
                font_value = str(printing.parse_font_px(raw_font)) if raw_font else ""
            except (ValueError, TypeError) as exc:
                self._set_status(f"فونت: {exc}", ok=False)
                return
            if is_witness:
                store = witness_store.WitnessStore(self.history.db_path)
                result = store.update_offsets(
                    witness.get("id"), witness.get("code", ""), state["x"], state["y"])
                self._set_status(result.get("message", ""), ok=bool(result.get("ok")))
                if not result.get("ok"):
                    return
                witness["offset_x_mm"] = f"{state['x']:g}"
                witness["offset_y_mm"] = f"{state['y']:g}"
                font_result = store.update_font(witness.get("id"), witness.get("code", ""),
                                                font_value)
                witness["font_px"] = font_value
                style_result = store.update_style(witness.get("id"), witness.get("code", ""),
                                                  style_now)
                witness["style"] = style_now
                self._set_status(f"{result.get('message', '')} · {font_result.get('message', '')}"
                                 f" · {style_result.get('message', '')}",
                                 ok=bool(font_result.get("ok")))
                if on_saved:
                    try:
                        on_saved(state["x"], state["y"], font_value, style_now)
                    except Exception:
                        logger.debug("exception swallowed (A14)", exc_info=True)
                        pass
                return
            kind = var_kind.get()
            self._offsets[kind] = (state["x"], state["y"])
            self.history.set_kv(f"offset_{kind}_x_mm", f"{state['x']:g}")
            self.history.set_kv(f"offset_{kind}_y_mm", f"{state['y']:g}")
            self.history.set_kv(f"{kind}_font_px", font_value)      # ۱.۴۳.۱
            self.history.set_kv(f"{kind}_style", style_now)         # ۱.۴۵.۰
            setattr(self, f"_style_{kind}", style_now)
            style_var = getattr(self, f"var_style_{kind}", None)
            if style_var is not None:
                style_var.set(style_now)
            self._refresh_panel_summary(kind)
            (self.var_font_pass if kind == "pass" else self.var_font_fail).set(font_value)
            self._sync_state_from_widgets()
            font_note = f" · فونت {font_value or 'خودکار'}px"
            style_note = f" · سبک {text_style.label(style_now)}"      # ۱.۴۵.۰
            self._set_status(f"جایگاه {kind.upper()} در برنامه ثبت شد: "
                             f"X={state['x']:g}mm Y={state['y']:g}mm{font_note}{style_note}",
                             ok=True)

        def on_release(_event):
            drag["start_xy"] = None
            drag["start_off"] = None
            canvas.configure(cursor="fleur")
            redraw()

        # دراگ اند دراپ واقعی: فشار/حرکت/رها روی خودِ بوم — نه روی آیتم‌ها؛
        # چون با هر redraw آیتم‌ها پاک و دوباره ساخته می‌شوند و tag_bind بین حرکت‌ها قطع می‌شود.
        def font_changed(_event=None):
            """فونت عوض شد ← چیدمان همان لحظه به‌روز شود.

            مورد۲/§۲۰۰: جایگاه دست‌نخورده می‌ماند (بدون جابه‌جایی خودکار)؛
            اگر فونت تازه متن را بیرون ببرد، هشدار بیرون‌زدگی در redraw دیده می‌شود.
            """
            redraw()

        ent_font_box.bind("<KeyRelease>", font_changed)
        ent_font_box.bind("<Return>", font_changed)

        canvas.configure(cursor="fleur")
        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_motion)
        canvas.bind("<ButtonRelease-1>", on_release)

        if is_witness:
            tk.Label(kind_row, text=f"برگهٔ چاپ همین کد: {witness.get('code', '')} — "
                                    "متن و فونت زیر هم مالِ همین کد است.",
                     bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9, "bold"),
                     justify="right").pack(side="left", padx=6)
        else:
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
        # ۱.۴۲.۰ (درخواست صاحب پروژه): «چاپ هم باید چاپ کنه در همین صفحه بمونه و
        # هیچیو ذخیره نکنه» — چاپ با جایگاهِ روی صفحه، بدون commit و بدون بستن پنجره.
        def print_current():
            """«چاپ همین»: همان چیزی که روی صفحه است چاپ می‌شود و هیچ چیز ذخیره نمی‌شود."""
            if not self.can("print"):
                return self._admin_only("چاپ از پیش‌نمایش")
            if not is_witness:
                return self.test_template_print(var_kind.get(), (state["x"], state["y"]),
                                                font_px=var_font_box.get().strip(),
                                                style=style_now)
            sheet = dict(witness)
            sheet["offset_x_mm"] = f"{state['x']:g}"
            sheet["offset_y_mm"] = f"{state['y']:g}"
            sheet["style"] = style_now
            printer_name = self.var_printer.get().strip()
            try:
                data = witness_bridge.print_sheet(
                    printer_name, sheet,
                    witness_bridge.sheet_context(
                        sheet.get("code", ""), sheet.get("title", ""),
                        user_code=self.user_code, username=self.username),
                    paper=self._paper_kwargs(), default_font_px=self._font_px,
                    shift_mm=printing.print_shift(self.history.get_kv))
            except Exception as exc:
                self._set_status(f"چاپ برگهٔ شاهد با خطا مواجه شد: {exc}", ok=False)
                return
            self._set_status(
                f"برگهٔ شاهد «{sheet.get('code', '')}» با جایگاه X={state['x']:g} Y={state['y']:g} "
                f"ارسال شد — چیزی ذخیره نشد (فونت {data['font_px']}px)", ok=True)

        btn_print = self._flat_button(bar, "🖨 چاپ همین",
                                      print_current,
                                      kind="accent", font=("Vazirmatn", 9, "bold"))
        if not self.can("print"):
            btn_print.config(state="disabled")
        btn_print.pack(side="left", padx=6)
        self._flat_button(bar, "صفر کردن", zero).pack(side="left", padx=6)
        def close():
            # ۱.۴۲.۰: «بستن بدون ذخیرهٔ موقعیت باید ببندد» — هیچ پرسشی در کار نیست.
            # ذخیره فقط با دکمهٔ صریح «💾 ثبت جایگاه» انجام می‌شود.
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
            # مورد۲/§۲۰۰: بدون محدودساز جایی — nudge_offset خودش سقف سلامت ±۱۰۰mm را دارد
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

    # ------------------------------------------------ نمونه‌های شاهد -------
    def open_witness_samples(self):
        """«📋 نمونه‌های شاهد» — هر کد، برگهٔ چاپ مخصوص خودش (۱.۴۲.۰).

        همان منطق رابط WebView2: `witness_store` برای داده و
        `witness_bridge.print_sheet` برای چاپ، تا دو رابط رفتار یکسان داشته باشند.
        """
        if not self.can("witness"):
            return self._admin_only("نمونه‌های شاهد")
        if not witness_bridge.is_enabled(self.history):
            messagebox.showinfo(
                "نمونه‌های شاهد",
                theme.ui("این صفحه در «⚙ تنظیمات ← چاپ و ابعاد» خاموش شده است؛ "
                         "برای استفاده دوباره روشنش کنید."))
            return
        store = witness_store.WitnessStore(self.history.db_path)

        win = tk.Toplevel(self.root)
        win.title(theme.rtl("📋 نمونه‌های شاهد — برگهٔ چاپ مخصوص هر کد"))
        win.configure(bg=_CARD)
        win.transient(self.root)
        theme.darken_window_frame(win)
        win.geometry("980x740")

        tk.Label(win,
                 text="هر کد شاهد برگهٔ چاپ مخصوص خودش را دارد: متن، فونت و جایگاه X/Y جدا. "
                      "تعداد کدها محدود نیست.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9), justify="right",
                 wraplength=860).pack(anchor="e", padx=18, pady=(12, 6))

        body = tk.Frame(win, bg=_CARD)
        body.pack(fill="both", expand=True, padx=18)

        list_frame = tk.Frame(body, bg=_CARD)
        list_frame.pack(fill="both", expand=True)
        # ۱.۴۴.۰: ستون «بارکد قطعه» (بارکد روی برد) کنار کد شاهد
        # ۱.۴۷.۰ (درخواست صاحب پروژه): ستون «جایگاه» در فهرست نوشته نمی‌شود
        tree = ttk.Treeview(list_frame,
                            columns=("code", "barcode", "title", "font", "updated"),
                            show="headings", height=6)
        for key, title, width in (("code", "کد شاهد", 110), ("barcode", "بارکد قطعه", 170),
                                  ("title", "عنوان", 240), ("font", "فونت", 80),
                                  ("updated", "آخرین ویرایش", 160)):
            tree.heading(key, text=theme.rtl(title))
            tree.column(key, width=width, anchor="e")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        tree.pack(side="right", fill="both", expand=True)

        lbl_count = tk.Label(body, text="", bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8))
        lbl_count.pack(anchor="e", pady=(4, 0))

        form = tk.Frame(body, bg=_CARD)
        form.pack(fill="x", pady=(8, 0))
        var_code, var_title = tk.StringVar(), tk.StringVar()
        var_barcode = tk.StringVar()          # ۱.۴۴.۰: «بارکد قطعه» — جدا از کد شاهد
        var_print_pass = tk.IntVar(value=1)
        var_print_fail = tk.IntVar(value=1)
        var_font = tk.StringVar()
        # ۱.۴۵.۰: سبک متن همین برگه (ضخیم/مورب/زیرخط/خط‌خورده)
        var_style = tk.StringVar(value="")
        var_x = tk.StringVar(value="0")
        var_y = tk.StringVar(value="0")

        def _field(parent, label, var, width):
            tk.Label(parent, text=label, bg=_CARD, fg=_TEXT,
                     font=("Vazirmatn", 9)).pack(side="right", padx=(10, 4))
            entry = tk.Entry(parent, textvariable=var, width=width, justify="center",
                             font=("Vazirmatn", 10), **theme.entry_widget_kwargs(_P))
            entry.pack(side="right", ipady=3)
            return entry

        row = tk.Frame(form, bg=_CARD)
        row.pack(fill="x")
        entry_code = _field(row, "کد شاهد:", var_code, 14)
        _field(row, "عنوان:", var_title, 18)
        # ۱.۴۵.۰ (درخواست صاحب پروژه): کادر X/Y حذف شد — جایگاه فقط در پنجرهٔ
        # «پیش‌نمایش و جایگاه» عوض می‌شود و این‌جا یک متن خواندنی نشان داده می‌شود.

        # ۱.۴۴.۰: «بارکد قطعه» — با بارکدخوان یا چسباندن؛ Enter = پیدا کردن همان کد
        row_b = tk.Frame(form, bg=_CARD)
        row_b.pack(fill="x", pady=(6, 0))
        entry_barcode = _field(row_b, "بارکد قطعه (بارکد روی برد):", var_barcode, 24)
        tk.Label(row_b,
                 text="با بارکدخوان بخوانید یا بچسبانید؛ Enter = پیدا کردن همان کد شاهد",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8)).pack(side="right", padx=(8, 10))
        # ۱.۴۵.۰: کد دستوری برش بارکد در متن هر برگه
        tk.Label(form, text="{barcode,2,10} = از کاراکتر ۲ تا ۱۰ بارکد قطعه (شمارش از ۱، دو سر بسته)",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8),
                 justify="right").pack(anchor="e", pady=(2, 0))
        status_row = tk.Frame(form, bg=_CARD)
        status_row.pack(fill="x", pady=(6, 0))
        tk.Label(status_row, text="چاپ خودکار این نمونه:", bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 9)).pack(side="right", padx=(0, 8))
        ttk.Checkbutton(status_row, text="در نتیجهٔ PASS", variable=var_print_pass,
                        style="Dark.TCheckbutton").pack(side="right", padx=6)
        ttk.Checkbutton(status_row, text="در نتیجهٔ FAIL", variable=var_print_fail,
                        style="Dark.TCheckbutton").pack(side="right", padx=6)

        sheet_head = tk.Frame(form, bg=_CARD)
        sheet_head.pack(fill="x", pady=(8, 4))
        tk.Label(sheet_head, text="متن برگهٔ همین کد (متغیرهای {code} و {title} هم جایگزین می‌شوند):",
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 9)).pack(side="right")
        # ۱.۴۸.۰ (درخواست صاحب پروژه): «فونت و سبک در این صفحه فقط نمایش باشد،
        # تغییراتش در صفحهٔ پیش‌نمایش کافی است» + یک‌جا نوشتن جایگاه (نه دو جا).
        meta_bar = tk.Frame(form, bg=_CARD)
        meta_bar.pack(fill="x", pady=(0, 4))
        tk.Label(meta_bar, text="فونت (px):", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(side="right", padx=(8, 3))
        ent_font_ro = tk.Entry(meta_bar, textvariable=var_font, width=5, justify="center",
                               state="readonly", readonlybackground=_P["FIELD"],
                               bg=_P["FIELD"], fg=_TEXT, font=("Vazirmatn", 9),
                               relief="flat", bd=0)
        ent_font_ro.pack(side="right", ipady=3)
        tk.Label(meta_bar, text="سبک:", bg=_CARD, fg=_MUTED,
                 font=("Vazirmatn", 8)).pack(side="right", padx=(10, 3))
        style_bar = tk.Frame(meta_bar, bg=_CARD)
        style_bar.pack(side="right", padx=(0, 4))
        self._style_buttons(style_bar, var_style,
                            on_change=lambda: refresh_sheet_summary(),
                            readonly=True)
        lbl_sheet_off = tk.Label(meta_bar, text="", bg=_CARD, fg=_TEXT,
                                 font=("Vazirmatn", 9))
        lbl_sheet_off.pack(side="left", padx=(10, 8))
        hint_row = tk.Frame(form, bg=_CARD)
        hint_row.pack(fill="x", pady=(0, 6))
        tk.Label(hint_row, text="فونت، سبک و جایگاه فقط از پنجرهٔ «پیش‌نمایش و جایگاه» عوض می‌شوند.",
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 8)).pack(side="right")
        btn_preview_code = self._flat_button(hint_row, "👁 پیش‌نمایش و جایگاه",
                                             lambda: preview_code(), kind="accent",
                                             font=("Vazirmatn", 8, "bold"))
        btn_preview_code.pack(side="left")
        txt = tk.Text(form, height=7, font=("Vazirmatn", 10), wrap="word",
                      **theme.entry_widget_kwargs(_P))
        theme.rtl_text(txt, "left")          # متن برگه لاتین/کد است ← چپ‌چین
        txt.pack(fill="x")
        # ۱.۴۴.۰: «آفست و سایز فونت این کادر هم زیرش نوشته شود»
        lbl_sheet_sum = tk.Label(form, text="", bg=_CARD, fg=_MUTED, anchor="e",
                                 font=("Vazirmatn", 8))
        lbl_sheet_sum.pack(fill="x", pady=(4, 0))

        def refresh_sheet_summary(*_args):
            lbl_sheet_off.config(text=theme.rtl(
                f"جایگاه: X={var_x.get()}mm  Y={var_y.get()}mm"))
            font = var_font.get().strip()
            try:
                eff = printing.resolve_font_px(font, self._font_px)
            except Exception:
                eff = self._font_px
            lbl_sheet_sum.config(text=theme.rtl(
                f"فونت: {eff}px" + (" (خودکار)" if not font else "")
                + f" · سبک: {text_style.label(var_style.get())}"))

        for _var in (var_x, var_y, var_font, var_style):
            try:
                _var.trace_add("write", refresh_sheet_summary)
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
        refresh_sheet_summary()

        bar = tk.Frame(form, bg=_CARD)
        bar.pack(fill="x", pady=(10, 12))
        lbl_status = tk.Label(bar, text="", bg=_CARD, fg=_MUTED,
                              font=("Vazirmatn", 8), anchor="e")
        lbl_status.pack(side="right", fill="x", expand=True)

        state = {"id": None}

        def set_status(text, ok=None):
            lbl_status.config(text=theme.ui(text or ""),
                              fg=_OK if ok is True else (_ERR if ok is False else _MUTED))

        def load(sample_id):
            row_data = store.get(sample_id)
            if not row_data:
                return
            state["id"] = row_data["id"]
            var_code.set(row_data["code"])
            var_title.set(row_data["title"] or "")
            var_barcode.set(row_data.get("part_barcode") or "")
            var_print_pass.set(int(row_data.get("print_on_pass", 1)))
            var_print_fail.set(int(row_data.get("print_on_fail", 1)))
            var_font.set(row_data["font_px"] or "")
            var_style.set(text_style.to_string(row_data.get("style")))
            var_x.set(row_data["offset_x_mm"] or "0")
            var_y.set(row_data["offset_y_mm"] or "0")
            txt.delete("1.0", "end")
            txt.insert("1.0", row_data["template"])
            mark_saved()          # ۱.۴۶.۰: آنچه از دیتابیس آمد، «ذخیره‌شده» است

        def refresh(select=None):
            for item in list(tree.get_children()):
                tree.delete(item)
            rows = store.list("")
            for item in rows:
                tree.insert("", "end", iid=str(item["id"]), values=(
                    item["code"], item.get("part_barcode") or "—", item["title"] or "—",
                    f"{item['font_px']}px" if item["font_px"] else "خودکار",
                    jalali.format_datetime(item["updated_at"])))
            lbl_count.config(text=theme.rtl(f"{len(rows)} کد شاهد ثبت شده است"))
            if select:
                try:
                    tree.selection_set(str(select))
                except tk.TclError:
                    pass

        def on_select(_event=None):
            """۱.۴۲.۲: با انتخاب هر ردیف، همان کد برای ویرایش باز می‌شود و نشانهٔ روشن می‌دهد."""
            picked = list(tree.selection() or ())
            if not picked:
                return
            try:
                load(int(picked[0]))
            except (TypeError, ValueError):
                return
            try:                       # مکان‌نما مستقیم روی «کد شاهد» تا ویرایش فوری ممکن باشد
                entry_code.focus_set()
                entry_code.icursor("end")
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
            set_status(f"کد «{var_code.get()}» برای ویرایش باز شد — "
                       "تغییرها را با «💾 ذخیره» ثبت کنید.", ok=True)

        def new_code():
            state["id"] = None
            var_code.set("")
            var_title.set("")
            var_barcode.set("")
            var_print_pass.set(1)
            var_print_fail.set(1)
            var_font.set("")
            var_style.set("")
            var_x.set("0")
            var_y.set("0")
            txt.delete("1.0", "end")
            txt.insert("1.0", witness_store.default_template())
            set_status("کد شاهد تازه — کد و متن برگه را پر کنید.")
            mark_saved()

        def lookup_barcode(event=None):
            """۱.۴۴.۰: بارکد لیبل نمونهٔ شاهد را می‌خوانیم/می‌چسبانیم ← همان کد باز می‌شود."""
            barcode = var_barcode.get().strip()
            if not barcode:
                set_status("بارکد خالی است — بارکد لیبل را بخوانید یا بچسبانید.", ok=False)
                return "break"
            found = store.by_barcode(barcode)
            if not found:
                set_status(f"هیچ نمونهٔ شاهی با بارکد «{barcode}» پیدا نشد — "
                           "این بارکد با «💾 ذخیره» برای کدِ فرم ثبت می‌شود.", ok=None)
                return "break"
            load(found["id"])
            refresh(select=found["id"])
            set_status(f"کد «{found['code']}» با بارکد «{found.get('part_barcode')}» پیدا شد.",
                       ok=True)
            return "break"

        entry_barcode.bind("<Return>", lookup_barcode)

        def save():
            result = store.save({"id": state["id"], "code": var_code.get(),
                                 "title": var_title.get(), "font_px": var_font.get(),
                                 "style": var_style.get(),
                                 "offset_x_mm": var_x.get(), "offset_y_mm": var_y.get(),
                                 "part_barcode": var_barcode.get(),
                                 "print_on_pass": var_print_pass.get(),
                                 "print_on_fail": var_print_fail.get(),
                                 "template": txt.get("1.0", "end-1c")})
            set_status(result.get("message", ""), ok=result.get("ok"))
            if not result.get("ok"):
                return
            sample = result.get("sample") or {}
            state["id"] = sample.get("id", state["id"])
            refresh(select=state["id"])
            mark_saved()          # ۱.۴۶.۰: بعد از ذخیرهٔ موفق، هشدارِ «ذخیره نشده» ندهد

        def delete():
            if not state["id"]:
                return set_status("اول یک کد را از فهرست انتخاب کنید.", ok=False)
            row_data = store.get(state["id"])
            if not row_data:
                return
            if not messagebox.askyesno(
                    "حذف کد شاهد",
                    theme.ui(f"کد «{row_data['code']}» حذف شود؟"), parent=win):
                return
            result = store.delete(state["id"])
            set_status(result.get("message", ""), ok=result.get("ok"))
            if result.get("ok"):
                new_code()
                refresh()

        def print_sheet():
            if not state["id"]:
                return set_status("اول کد را ذخیره و از فهرست انتخاب کنید.", ok=False)
            row_data = store.get(state["id"])
            if not row_data:
                return set_status("این کد شاهد پیدا نشد — فهرست را تازه کنید.", ok=False)
            printer_name = self.var_printer.get().strip()
            try:
                data = witness_bridge.print_sheet(
                    printer_name, row_data,
                    witness_bridge.sheet_context(row_data["code"], row_data["title"],
                                                 user_code=self.user_code,
                                                 username=self.username),
                    paper=self._paper_kwargs(), default_font_px=self._font_px,
                    shift_mm=printing.print_shift(self.history.get_kv))
            except Exception as exc:
                set_status(f"چاپ برگهٔ شاهد با خطا مواجه شد: {exc}", ok=False)
                messagebox.showerror("چاپ برگهٔ شاهد",
                                     theme.ui(f"چاپ با خطا مواجه شد:\n{exc}"), parent=win)
                return
            detail = f"برگهٔ شاهد «{row_data['code']}»"
            if row_data.get("title"):
                detail += f" — {row_data['title']}"
            detail += f" · توسط {self.username or '—'}"
            try:      # ثبت تاریخچه نباید چاپ موفق را «ناموفق» نشان دهد
                self.history.record_event(
                    unique_id=row_data["code"], filename="", status=witness_bridge.STATUS,
                    result=witness_bridge.RESULT, printer=printer_name, detail=detail,
                    user=self.username)
            except Exception:
                logger.debug("exception swallowed (A14)", exc_info=True)
                pass
            message = (f"برگهٔ شاهد «{row_data['code']}» به پرینتر «{printer_name}» "
                       f"ارسال شد — فونت {data['font_px']}px")
            set_status(message, ok=True)
            self._set_status(message, ok=True)

        def current_sheet():
            """نمونهٔ همین کد با متنِ روی صفحه (چاپ = آنچه می‌بینی)."""
            row_data = store.get(state["id"]) if state["id"] else None
            row_data = dict(row_data or {"code": var_code.get().strip(),
                                         "title": var_title.get()})
            row_data["template"] = txt.get("1.0", "end-1c")
            row_data["font_px"] = var_font.get()
            row_data["style"] = text_style.to_string(var_style.get())
            row_data["part_barcode"] = var_barcode.get()
            row_data["offset_x_mm"] = var_x.get()
            row_data["offset_y_mm"] = var_y.get()
            row_data["id"] = state["id"]
            return row_data

        def apply_offsets(x, y, font="", style=None):
            """جایگاه/فونت/سبکِ ثبت‌شده در پنجرهٔ پیش‌نمایش فوراً در فرم دیده شود."""
            var_x.set(f"{x:g}")
            var_y.set(f"{y:g}")
            if font is not None:
                var_font.set(font)
            if style is not None:
                var_style.set(text_style.to_string(style))
            set_status(f"جایگاه همین کد ثبت شد: X={x:g}mm Y={y:g}mm", ok=True)
            refresh(select=state["id"])
            mark_saved()          # جایگاه در پنجرهٔ پیش‌نمایش ذخیره شده است

        def preview_code():
            if not state["id"]:
                return set_status("اول کد را ذخیره و از فهرست انتخاب کنید.", ok=False)
            self.open_position_preview("witness", sample=current_sheet(),
                                       on_saved=apply_offsets)

        def copy_code():
            """۱.۴۳.۰: یک نمونه را تنظیم کنید و بقیه را از رویش بسازید (مبدأ دست نمی‌خورد)."""
            if not state["id"]:
                return set_status("اول کد را ذخیره و از فهرست انتخاب کنید.", ok=False)
            result = store.copy(state["id"])
            set_status(result.get("message", ""), ok=result.get("ok"))
            if not result.get("ok"):
                return
            clone = result.get("sample") or {}
            state["id"] = clone.get("id")
            var_code.set(clone.get("code", ""))
            var_title.set(clone.get("title", ""))
            var_barcode.set(clone.get("part_barcode", ""))
            var_print_pass.set(int(clone.get("print_on_pass", 1)))
            var_print_fail.set(int(clone.get("print_on_fail", 1)))
            var_font.set(clone.get("font_px", ""))
            var_style.set(text_style.to_string(clone.get("style")))
            var_x.set(clone.get("offset_x_mm", "0"))
            var_y.set(clone.get("offset_y_mm", "0"))
            txt.delete("1.0", "end")
            txt.insert("1.0", clone.get("template", ""))
            refresh(select=state["id"])
            mark_saved()          # کپی همین حالا ذخیره شده است

        # ۱.۴۶.۰ (درخواست صاحب پروژه): «نمونه‌های شاهد» بدون ذخیره رها نشود
        def form_signature():
            return [var_code.get().strip(), var_title.get().strip(),
                    var_barcode.get().strip(), var_font.get().strip(),
                    text_style.to_string(var_style.get()),
                    txt.get("1.0", "end-1c"), var_x.get(), var_y.get(),
                    var_print_pass.get(), var_print_fail.get()]

        guard = {"saved": form_signature()}

        def mark_saved():
            guard["saved"] = form_signature()

        def is_dirty():
            return form_signature() != guard["saved"]

        def close_window():
            if is_dirty():
                answer = self._ask_unsaved(
                    "نمونهٔ شاهد ذخیره نشده",
                    "تغییرهایی که در این برگهٔ شاهد انجام داده‌اید ذخیره نشده است.")
                if answer == "stay":
                    return
                if answer == "save":
                    save()
                    if is_dirty():        # کد خالی/خطای ذخیره ← بمان
                        return
            win.destroy()

        tree.bind("<<TreeviewSelect>>", on_select)
        self._flat_button(bar, "💾 ذخیره", save, kind="save",
                          font=("Vazirmatn", 9, "bold")).pack(side="left", padx=4)
        btn_print = self._flat_button(bar, "🖨 چاپ برگه", print_sheet, kind="accent",
                                      font=("Vazirmatn", 9, "bold"))
        btn_print.pack(side="left", padx=4)
        self._flat_button(bar, "📑 کپی", copy_code).pack(side="left", padx=4)
        self._flat_button(bar, "➕ کد تازه", new_code).pack(side="left", padx=4)
        self._flat_button(bar, "🗑 حذف", delete).pack(side="left", padx=4)
        self._flat_button(bar, "بستن", close_window).pack(side="right", padx=4)
        if not self.can("print"):
            btn_print.config(state="disabled")

        win.protocol("WM_DELETE_WINDOW", close_window)
        new_code()
        refresh()
        mark_saved()            # فرمِ خالیِ تازه = «ذخیره‌شده» (هشدار الکی ندهد)
        self._center_on_root(win)
        return win

    # ------------------------------------------------ تنظیمات درایور -------
    def show_driver_settings(self):
        if not self.can("driver_settings"):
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
    # ---------------------------------------------------- پنجرهٔ پوشهٔ گزارش‌ها
    def _open_folder_window(self):
        """پنجرهٔ «پوشهٔ گزارش‌های تست» — مسیر + انتخاب + تیک زیرپوشه‌ها (۱.۴۸.۰).

        صاحب پروژه: «این تیک را بگذار توی همان پنجره که می‌خواهیم آدرس مسیر را
        انتخاب کنیم تا صفحه شلوغ نشه.» پس تیک از خودِ صفحه برداشته شد و این‌جاست.
        """
        if not self.can("folder"):
            self._set_status("انتخاب پوشه فقط با مجوز «پوشه» ممکن است", ok=False)
            return
        win = tk.Toplevel(self)
        win.title(theme.rtl("پوشهٔ گزارش‌های تست"))
        win.configure(bg=_BG)
        win.transient(self)
        win.resizable(False, False)
        theme.neon_strip(win)
        body = tk.Frame(win, bg=_BG, padx=16, pady=12)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=theme.rtl("پوشه‌ای که اپ ICT Analyzer گزارش‌ها را در آن می‌نویسد:"),
                 bg=_BG, fg=_MUTED, font=("Vazirmatn", 9)).pack(anchor="e")

        var_path = tk.StringVar(value=self.var_folder.get())
        row = tk.Frame(body, bg=_BG)
        row.pack(fill="x", pady=(6, 0))
        ent = tk.Entry(row, textvariable=var_path, font=("Vazirmatn", 10),
                       **theme.entry_widget_kwargs(_P))
        ent.pack(side="right", fill="x", expand=True, ipady=4, padx=(0, 6))

        def pick():
            chosen = filedialog.askdirectory(parent=win, title="پوشهٔ گزارش‌های تست")
            if chosen:
                var_path.set(os.path.normpath(chosen))

        self._flat_button(row, "انتخاب…", pick, kind="accent").pack(side="right")

        # همان تیک‌باکس تیرهٔ بقیهٔ برنامه (ttk) — تا تیک سفیدِ بومی ویندوز نماند
        self.var_recursive.set(watch_bridge.watch_recursive(self.history))
        self.chk_recursive = ttk.Checkbutton(
            body, text="زیرپوشه‌های این مسیر هم بررسی شوند",
            variable=self.var_recursive, style="Dark.TCheckbutton")
        self.chk_recursive.pack(anchor="e", pady=(10, 0))
        tk.Label(body,
                 text=theme.rtl("روشن: هر گزارش تازه در هر زیرپوشهٔ این مسیر هم پیدا و چاپ می‌شود"),
                 bg=_BG, fg=_MUTED, font=("Vazirmatn", 8),
                 justify="right").pack(anchor="e", pady=(2, 0))

        actions = tk.Frame(body, bg=_BG)
        actions.pack(fill="x", pady=(12, 0))

        def save():
            path = var_path.get().strip()
            close_after = True
            if path and os.path.normpath(path) != os.path.normpath(self.var_folder.get() or ""):
                close_after = self._apply_folder(path)
            watch_bridge.set_watch_recursive(self.history, self.var_recursive.get())
            if close_after:
                try:
                    win.destroy()
                except tk.TclError:
                    pass

        self._flat_button(actions, "ذخیره و بستن", save, kind="accent").pack(side="left")
        self._flat_button(actions, "انصراف", win.destroy).pack(side="left", padx=(6, 0))
        tk.Button(actions, text="✕", command=win.destroy, relief="flat", bd=0,
                  bg=_CARD, fg=_TEXT, font=("Vazirmatn", 10, "bold"),
                  padx=10, pady=4).pack(side="right")
        try:
            win.grab_set()
        except tk.TclError:
            pass
        return win

    def choose_folder(self):
        if not self.can("folder"):
            return self._admin_only("پوشهٔ گزارش‌ها")
        path = filedialog.askdirectory(title="انتخاب پوشهٔ گزارش‌های تست")
        if path:
            self.var_folder.set(path)
            self._save_settings()

    def _apply_folder(self, path):
        """ذخیرهٔ مسیر تازه در kv + راه‌اندازی دوبارهٔ پایش (۱.۴۸.۰).

        خروجی True یعنی مسیر پذیرفته شد. مسیر ناموجود = پیام فارسی و False
        (کاربر در همان پنجرهٔ پوشه می‌ماند تا مسیر را درست کند).
        """
        clean = str(path or "").strip()
        if not clean:
            self._set_status("اول یک پوشه انتخاب کنید", ok=False)
            return False
        if not os.path.isdir(clean):
            self._set_status(f"پوشه پیدا نشد: {clean}", ok=False)
            return False
        self.var_folder.set(clean)
        self._save_settings()
        self._set_status(f"پوشهٔ گزارش‌ها ثبت شد: {clean}"
                         + (" (زیرپوشه‌ها هم بررسی می‌شوند)"
                            if self.var_recursive.get() else ""), ok=True)
        return True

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
        recursive = bool(self.var_recursive.get())
        self.watcher = EventFolderWatcher(folder, on_ready=self._on_new_file,
                                          poll_interval=config.WATCH_INTERVAL_SEC,
                                          stable_polls=config.STABLE_POLLS_BEFORE_READY,
                                          recursive=recursive)
        if mark_existing:
            # فایل‌های از قبل موجود چاپ نشوند؛ فقط فایل‌های تازه بعد از راه‌اندازی
            self.watcher.mark_existing()
        self.watcher.start()
        self.watching = True
        where = " و زیرپوشه‌های آن" if recursive else ""
        # ۱.۶۶.۵۰ (مورد۱): روش فعال + وضعیت صف همان لحظه در نوار وضعیت دیده می‌شود
        queue_note = self._start_queue()
        self._set_status(f"در حال پایش خودکار پوشه: {folder}{where}{queue_note}", ok=True)

    # ------------------------------------------- روش جدید: صف پایدار (۱.۶۶.۵۰)
    def _start_queue(self):
        """بر اساس روشِ انتخابی در تنظیمات: صف + کارگرِ جدا می‌سازد یا رها می‌کند.

        روش «جدید» (پیش‌فرض): رویداد پوشه فقط **سریع ثبت** می‌شود و پردازش/چاپ در
        کارگرِ جدا انجام — پایشگر هرگز چند ثانیه پشتِ چاپ معطل نمی‌ماند.
        روش «فعلی»: همان پردازش مستقیمِ قبلی (بازگشت اضطراری، رفتارش عوض نشده).
        رشتهٔ برگشتی برای نوار وضعیت است؛ خطا هرگز پایش را نمی‌کُشد.
        """
        self._queue = None
        self._queue_worker = None
        self._watch_method = watch_bridge.watch_method(self.history)
        if self._watch_method != watch_bridge.METHOD_QUEUE:
            return ""       # روش فعلی: پردازش در لحظهٔ رویداد (بدون تغییر رفتار)
        if self._queue_db is None:
            base = os.path.dirname(os.path.abspath(self.history.db_path)) or "."
            self._queue_db = os.path.join(base, "watch_queue.db")
        try:
            self._queue = watch_job_queue.WatchJobQueue(self._queue_db)
            self._queue_worker = watch_queue_worker.WatchQueueWorker(
                self._queue_db, process=self._worker_process,
                policy=watch_bridge.watch_recovery(self.history))
            result = self._queue_worker.start()
        except Exception as exc:
            # صف ساخته/شروع نشد ← همان پردازش مستقیم تا گزارشی گم نشود
            logger.debug("queue start failed — inline fallback", exc_info=True)
            self._queue = None
            self._queue_worker = None
            return f" — صف پایدار شروع نشد ({exc})؛ پردازش مستقیم انجام می‌شود"
        note = ""
        if not result.get("ok"):
            note += f" — {result.get('message')}"
        elif result.get("requeued"):
            count = jalali.fa_digits(result["requeued"])
            if watch_bridge.watch_recovery(self.history) == watch_bridge.RECOVERY_MANUAL:
                note += (f" — {count} کار ناتمام «نامطمئن» شد؛ "
                        "بدون تصمیم شما چاپ نمی‌شود")
            else:
                note += f" — {count} کار ناتمام دوباره در صف رفت — خطر چاپ تکراری"
        return note

    def _worker_process(self, path):
        """کال‌بک کارگر صف: پردازش + چاپ در تردِ کارگر؛ نتیجه در ترد اصلی نمایش داده می‌شود."""
        result, parsed = self._process_file(path)
        if not isinstance(parsed, dict):
            parsed = {}
        try:
            self.root.after(0, self._after_process, result, parsed, path)
        except Exception:
            logger.debug("display of worker result failed", exc_info=True)
        done = (app_core.RESULT_PRINTED, app_core.RESULT_WITNESS,
                app_core.RESULT_DUPLICATE, app_core.RESULT_SKIPPED_EMPTY)
        state = "done" if result in done else "failed"
        filename = parsed.get("filename", "")
        if state == "failed":
            # ۱.۶۶.۵۱: جزئیات کارِ ناموفقِ صف باید دلیل را بگوید، نه فقط نام فایل
            reason = parsed.get("print_error") or (
                parsed.get("detail") if parsed.get("witness_code") else "")
            if reason:
                return state, f"{filename} — {reason}" if filename else reason
        return state, filename

    def stop_watch(self):
        if self.watcher:
            self.watcher.stop()
            self.watcher = None
        self.watching = False
        # ۱.۶۶.۵۰: کارگر صف هم تمیز متوقف می‌شود؛ کارهای pending در دیتابیس
        # می‌مانند و اجرای بعدی (خودکار/دستی) بهشان می‌رسد — چیزی گم نمی‌شود.
        worker, self._queue_worker = self._queue_worker, None
        self._queue = None
        if worker is not None:
            try:
                worker.stop()
            except Exception:
                logger.debug("queue worker stop failed", exc_info=True)

    def _restart_watch(self):
        if getattr(self, "_closing", False):
            return
        self.start_watch(mark_existing=True)

    def _on_new_file(self, path):
        """رویداد آماده‌شدن فایل — بر اساس روشِ انتخابیِ تنظیمات.

        روش جدید: فقط ثبت سریع در صف (پردازش/چاپ جداگانه انجام می‌شود).
        روش فعلی: همان پردازش و چاپِ همان لحظه — رفتار قبلی دست‌نخورده.
        هر خطا/نبودِ صف به پردازش مستقیم برمی‌گردد تا گزارشی گم نشود.
        """
        method = getattr(self, "_watch_method", None) or watch_bridge.watch_method(self.history)
        if method != watch_bridge.METHOD_QUEUE or self._queue is None:
            self._process_inline(path)
            return
        sig = watch_queue_worker.signature_of(path)
        if not sig:
            # فایل قبل از ثبت در صف ناپدید/ناخوانا شد ← پردازش مستقیم تا خطا دیده شود
            self._process_inline(path)
            return
        try:
            fresh = self._queue.enqueue(self.var_folder.get().strip(), path, sig)
        except Exception:
            logger.debug("enqueue failed — inline fallback", exc_info=True)
            self._process_inline(path)
            return
        if fresh and self._queue_worker is not None:
            # امضای یکسان از قبل در صف/انجام‌شده است ← تکرار رویداد، چاپ تکراری نمی‌شود
            self._queue_worker.wake()

    def _process_inline(self, path):
        """پردازش مستقیمِ همان لحظه (روش فعلی و مسیرهای بازگشت) — رفتار قبلی."""
        result, parsed = self._process_file(path)
        self.root.after(0, self._after_process, result, parsed, path)

    def _process_file(self, path, dup_auth_info=None):
        """پردازش/چاپِ یک فایل زیر قفل چاپ — هم پایش خودکار و هم چاپِ
        تأییدشدهٔ تکراری (D2b) از همین می‌گذرند؛ تفاوت فقط `dup_auth_info`
        است که دروازهٔ ضدتکرار را برای همین یک بار باز می‌کند."""
        printer = self._printer_name
        pass_tmpl = self._tmpl_pass
        fail_tmpl = self._tmpl_fail
        pox, poy = self._offsets["pass"]
        fox, foy = self._offsets["fail"]
        with self._print_lock:
            # ۱.۴۴.۰: اگر بارکد روی برد با «بارکد قطعهٔ» یک نمونهٔ شاهد بخواند،
            # برگهٔ همان کد چاپ می‌شود (هر بار، بدون ضدتکرار).
            w_store = (witness_store.WitnessStore(self.history.db_path)
                       if witness_bridge.is_enabled(self.history) else None)
            result, parsed = app_core.process_report(
                path, self.history, printer, pass_tmpl, fail_tmpl,
                pox, poy, self._font_px,
                self._font_pass, self._font_fail,
                self._style_pass, self._style_fail,
                pass_render_mode=self.history.get_kv("pass_render_mode", "text"),
                fail_render_mode=self.history.get_kv("fail_render_mode", "text"),
                pass_elements=self.history.get_kv("pass_elements", ""),
                fail_elements=self.history.get_kv("fail_elements", ""),
                **self._paper_kwargs(),
                fail_offset_x_mm=fox, fail_offset_y_mm=foy, user=self.user_code,
                username=self.username, dedup_parts=self._dedup_parts,
                witness_store=w_store, witness_default_font_px=self._font_px,
                datetime_mode=datetime_text.normalize(self.var_datetime_mode.get()),
                dup_auth=dup_auth_info)
        return result, parsed

    def _after_process(self, result, parsed, path=None):
        # ۱.۶۶.۵۱: هیچ نتیجه‌ای نباید نوار وضعیت را کرش بدهد (payload متنی/ناکامل)
        if not isinstance(parsed, dict):
            parsed = {}
        filename = parsed.get("filename", "")
        if result == app_core.RESULT_WITNESS:
            code = parsed.get("witness_code", "")
            self._set_status(f"برگهٔ شاهد «{code}» چاپ شد: {filename}", ok=True)
        elif result == "printed":
            self._set_status(f"چاپ شد: {filename}", ok=True)
        elif result == "duplicate":
            if path:
                # درخواست صاحب پروژه (D2b): باید بپرسد — «می‌خواهید چاپش کنید؟»
                self._set_status(f"تکراری — در انتظار تأیید: {filename}", ok=None)
                self._open_duplicate_dialog(path, parsed)
            else:
                self._set_status(f"تکراری — چاپ نشد: {filename}", ok=None)
        elif result == "failed":
            # ۱.۶۶.۵۱ (بازخورد صاحب پروژه): کاربر باید بداند «چشه» — دلیلِ
            # درایور (خاموش/آفلاین/کاغذ/…) به‌جای پیام کلی نمایش داده می‌شود.
            detail = parsed.get("print_error") or (
                parsed.get("detail") if parsed.get("witness_code") else "")
            if detail:
                self._set_status(f"چاپ ناموفق: {filename} — {detail}", ok=False)
            else:
                self._set_status(f"چاپ ناموفق: {filename} — دوباره تلاش کنید", ok=False)
        elif result == "skipped_empty":
            self._set_status(f"متن چاپ این وضعیت خالی است — چیزی چاپ نشد: {filename}", ok=None)
        else:
            self._set_status(f"فایل خوانا نبود: {filename}", ok=False)
        self._refresh_stats()

    # ------------------------------------------- پنجرهٔ «تأیید چاپ تکراری»
    def _open_duplicate_dialog(self, path, parsed):
        """پنجرهٔ تأیید چاپ تکراری — فقط PASS تکراری (درخواست صاحب پروژه).

        مرحلهٔ ۱: «این لیبل تکراری است — می‌خواهید چاپش کنید؟» + سهمیهٔ باقی‌مانده؛
        «خیر» ← «رد شده» + لاگ؛ «بله» ← مرحلهٔ ۲: رمزِ سرپرست + دلیل الزامی.
        رویدادِ هم‌زمانِ دیگر پشت سر هم صف می‌شود.
        """
        if self._dup_dialog is not None:
            self._dup_pending.append((path, parsed))
            return
        filename = (parsed or {}).get("filename") or os.path.basename(str(path))
        win = tk.Toplevel(self.root)
        win.title(theme.rtl("تأیید چاپ تکراری"))
        win.geometry("560x380")
        win.resizable(False, False)
        win.transient(self.root)
        win.protocol("WM_DELETE_WINDOW", lambda: self._dup_close(win))

        body = tk.Frame(win, bg=_CARD)
        body.pack(fill="both", expand=True, padx=16, pady=14)

        # ---------------- مرحلهٔ ۱: سؤالِ بله/خیر
        frame1 = tk.Frame(body, bg=_CARD)
        frame1.pack(fill="both", expand=True)
        tk.Label(frame1,
                 text=theme.ui("این لیبل تکراری است — می‌خواهید چاپش کنید؟"),
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 11, "bold"),
                 justify="right").pack(fill="x", pady=(0, 8))
        tk.Label(frame1, text=theme.ui(
            f"فایل: {filename}\n"
            f"شناسهٔ یکتا: {(parsed or {}).get('unique_id') or '—'}\n"
            "نتیجه: PASS — چاپ فقط با تأیید سرپرست"),
            bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9),
            justify="right").pack(fill="x", pady=(0, 8))
        var_quota = tk.StringVar(value="")
        tk.Label(frame1, textvariable=var_quota, bg=_CARD, fg=_P["ACCENT"],
                 font=("Vazirmatn", 9, "bold"), justify="right").pack(
            fill="x", pady=(0, 8))
        row1 = tk.Frame(frame1, bg=_CARD)
        row1.pack(fill="x")
        btn_yes = self._flat_button(row1, "بله — می‌خواهم چاپ شود",
                                    lambda: self._dup_to_step2(), kind="accent")
        btn_yes.pack(side="right", padx=(0, 8))
        btn_no = self._flat_button(
            row1, "خیر — چاپ نشود",
            lambda: self._dup_decline(win, path, parsed))
        btn_no.pack(side="right", padx=(0, 8))

        # ---------------- مرحلهٔ ۲: رمز سرپرست + دلیل الزامی
        frame2 = tk.Frame(body, bg=_CARD)
        tk.Label(frame2, text=theme.ui(
            "برای چاپِ این لیبل تکراری، رمز سرپرست را وارد کنید — هر لیبل "
            "تکراری جداگانه تأیید و ثبت می‌شود:"),
            bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9), justify="right",
            wraplength=500).pack(fill="x", pady=(0, 8))
        var_user = tk.StringVar(value=self.username)
        var_pass = tk.StringVar()
        var_reason = tk.StringVar()
        var_err = tk.StringVar(value="")

        def _field(label, var, show=""):
            row = tk.Frame(frame2, bg=_CARD)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=theme.ui(label), bg=_CARD, fg=_TEXT,
                     font=("Vazirmatn", 9), width=20, anchor="e").pack(
                side="right", padx=(0, 6))
            entry = tk.Entry(row, textvariable=var, show=show, width=30, justify="right",
                             font=("Vazirmatn", 10),
                             **theme.entry_widget_kwargs(_P))
            entry.pack(side="right", ipady=2)
            return entry

        entry_user = _field("نام کاربری تأییدکننده", var_user)
        entry_pass = _field("رمز سرپرست", var_pass, show="●")
        entry_reason = _field("دلیل چاپ تکراری (الزامی)", var_reason)
        tk.Label(frame2, textvariable=var_err, bg=_CARD, fg=_ERR,
                 font=("Vazirmatn", 9, "bold"), justify="right",
                 wraplength=500).pack(fill="x", pady=(6, 0))
        row2 = tk.Frame(frame2, bg=_CARD)
        row2.pack(fill="x", pady=(12, 0))
        btn_submit = self._flat_button(
            row2, "تأیید و چاپ",
            lambda: self._dup_submit(win, path, parsed), kind="accent")
        btn_submit.pack(side="right", padx=(0, 8))
        btn_back = self._flat_button(row2, "بازگشت", lambda: self._dup_back())
        btn_back.pack(side="right", padx=(0, 8))

        self._dup_ui = {
            "win": win, "frame1": frame1, "frame2": frame2, "step2": False,
            "quota": var_quota, "err": var_err,
            "var_user": var_user, "var_pass": var_pass, "var_reason": var_reason,
            "entry_user": entry_user, "entry_pass": entry_pass,
            "entry_reason": entry_reason,
            "btn_yes": btn_yes, "btn_no": btn_no,
            "btn_submit": btn_submit, "btn_back": btn_back,
            # همان‌هایی که دکمه‌ها صدا می‌زنند — برای تست و دسترسی بعدی
            "to_step2": lambda: self._dup_to_step2(),
            "back": lambda: self._dup_back(),
            "decline": lambda: self._dup_decline(win, path, parsed),
            "submit": lambda: self._dup_submit(win, path, parsed),
            "close": lambda: self._dup_close(win),
        }
        self._dup_dialog = win

        def _key_accept(_event=None):
            """Enter: ورود به مرحلهٔ رمز، یا تأیید و چاپ از فرم رمز."""
            ui = self._dup_ui
            if not ui:
                return "break"
            (ui["submit"] if ui["step2"] else ui["to_step2"])()
            return "break"

        def _key_cancel(_event=None):
            """Escape: ردکردن لیبل تکراری و ثبت تصمیم، بدون چاپ."""
            ui = self._dup_ui
            if ui:
                ui["decline"]()
            return "break"

        self._dup_ui["key_accept"] = _key_accept
        self._dup_ui["key_cancel"] = _key_cancel
        win.bind("<Return>", _key_accept)
        win.bind("<Escape>", _key_cancel)
        try:
            # پنجره باید حتی اگر تمرکز روی پنجرهٔ دیگری باشد جلوی چشم بیاید.
            win.attributes("-topmost", True)
            win.lift()
            win.focus_force()
        except Exception:
            logger.debug("could not raise duplicate dialog", exc_info=True)

        # سهمیهٔ باقی‌ماندهٔ امروزِ همین کاربر — کاربر باید قبل از تصمیم بداند
        try:
            status = dup_auth.status(self.users, self.history, self.username)
        except Exception:
            status = {"limit": 0, "remaining": 0}
        if status.get("limit", 0) > 0:
            var_quota.set(
                "باقی‌ماندهٔ تأییدهای امروز: "
                f"{jalali.fa_digits(status['remaining'])} از "
                f"{jalali.fa_digits(status['limit'])}")
        else:
            var_quota.set("سهمیهٔ تأیید چاپ تکراری برای حساب شما فعال نیست "
                          "(سهمیهٔ روزانه: ۰)")
        try:
            win.grab_set()
        except Exception:
            logger.debug("dup dialog grab failed", exc_info=True)

    def _dup_to_step2(self):
        """بله ← نمایش فرمِ رمز + دلیل."""
        if not self._dup_ui:
            return
        self._dup_ui["frame1"].pack_forget()
        self._dup_ui["frame2"].pack(fill="both", expand=True)
        self._dup_ui["step2"] = True
        try:
            self._dup_ui["entry_user"].focus_set()
        except Exception:
            logger.debug("could not focus duplicate approver field", exc_info=True)

    def _dup_back(self):
        """بازگشت از مرحلهٔ ۲ به سؤالِ بله/خیر."""
        if not self._dup_ui:
            return
        self._dup_ui["frame2"].pack_forget()
        self._dup_ui["frame1"].pack(fill="both", expand=True)
        self._dup_ui["step2"] = False
        self._dup_ui["err"].set("")

    def _dup_decline(self, win, path, parsed):
        """«خیر» ← «رد شده» در نوار وضعیت + ثبتِ تصمیم در لاگ (بدون چاپ)."""
        filename = (parsed or {}).get("filename") or os.path.basename(str(path))
        try:
            self.users.log_event(
                self.username, "dup_declined", actor=self.username,
                detail=f"{filename} — بدون تأیید رد شد؛ چاپی انجام نشد")
        except Exception:
            logger.debug("dup_declined log failed", exc_info=True)
        self._set_status(f"تکراری — رد شده: {filename}", ok=None)
        self._dup_close(win)

    def _dup_submit(self, win, path, parsed):
        """مرحلهٔ ۲: رمز + دلیل ← authorize ← چاپ با دروازهٔ باز ← لاگ/سهمیه."""
        if not self._dup_ui:
            return
        var_user = self._dup_ui["var_user"]
        var_pass = self._dup_ui["var_pass"]
        var_reason = self._dup_ui["var_reason"]
        var_err = self._dup_ui["err"]
        user = str(var_user.get() or "").strip()
        password = str(var_pass.get() or "")
        reason = str(var_reason.get() or "").strip()
        if not user or not password:
            var_err.set("نام کاربری و رمز سرپرست را کامل وارد کنید.")
            return
        if not reason:
            var_err.set("دلیل چاپ تکراری الزامی است.")
            return
        info = dup_auth.authorize(self.users, self.history, user, password,
                                  reason, actor=self.username)
        if not info.get("ok"):
            var_err.set(info.get("message") or "تأیید انجام نشد.")
            return
        var_err.set("")
        self._dup_close(win)          # صف: پنجرهٔ بعدیِ رویدادها همین‌جا باز می‌شود
        result, parsed2 = self._process_file(path, dup_auth_info=info)
        self._after_duplicate_approved(path, parsed2 or parsed, info, result)

    def _after_duplicate_approved(self, path, parsed, info, result):
        """نتیجهٔ چاپِ تأییدشده: مصرف سهمیه فقط با چاپِ موفق + نمایش باقی‌مانده."""
        filename = (parsed or {}).get("filename") or os.path.basename(str(path))
        if result == app_core.RESULT_PRINTED:
            used = dup_auth.consume(self.users, self.history, info,
                                    detail=f"{filename} · {path}")
            remaining = max(0, int(info["limit"]) - used)
            self._set_status(
                f"چاپ شد — با تأیید سرپرست: {filename} "
                f"({jalali.fa_digits(used)} از {jalali.fa_digits(info['limit'])} "
                f"سهمیهٔ امروزِ «{info['confirmer']}»)", ok=True)
            self._flash_center(
                "تأیید و چاپ انجام شد — باقی‌ماندهٔ تأییدهای امروز: "
                f"{jalali.fa_digits(remaining)}")
        else:
            dup_auth.log_print_failed(self.users, info,
                                      detail=f"{filename} · {result}")
            detail = (parsed or {}).get("print_error") or ""
            text = f"چاپ تکراری انجام نشد: {filename}"
            if detail:
                text += f" — {detail}"
            self._set_status(text, ok=False)
        self._refresh_stats()

    def _dup_close(self, win):
        """بستن پنجرهٔ تأیید (هر دلیلی) — رویدادِ بعدیِ صف همین‌جا باز می‌شود."""
        if self._dup_dialog is win:
            self._dup_dialog = None
            self._dup_ui = None
        try:
            win.destroy()
        except Exception:
            logger.debug("dup dialog destroy failed", exc_info=True)
        if self._dup_dialog is None and self._dup_pending:
            next_path, next_parsed = self._dup_pending.pop(0)
            self._open_duplicate_dialog(next_path, next_parsed)

    def _flash_center(self, text, ms=10000):
        """پیام وسطِ صفحه به مدت ۱۰ ثانیه (درخواست صاحب پروژه)."""
        self._close_center_note()
        note = tk.Toplevel(self.root)
        try:
            note.overrideredirect(True)
            note.attributes("-topmost", True)
        except Exception:
            logger.debug("center note flags failed", exc_info=True)
        try:
            x = self.root.winfo_x() + max(0, (self.root.winfo_width() - 560) // 2)
            y = self.root.winfo_y() + max(0, self.root.winfo_height() // 3)
            note.geometry(f"+{x}+{y}")
        except Exception:
            logger.debug("center note position failed", exc_info=True)
        tk.Label(note, text=theme.ui(text), bg=_CARD, fg=_TEXT,
                 font=("Vazirmatn", 10, "bold"), padx=18, pady=12,
                 relief="flat", bd=1, justify="right").pack()
        self._center_note = note
        note.after(ms, self._close_center_note)

    def _close_center_note(self):
        note = self._center_note
        self._center_note = None
        if note is not None:
            try:
                note.destroy()
            except Exception:
                logger.debug("center note destroy failed", exc_info=True)

    # ------------------------------------------------ آمار و تاریخچه -----
    def _refresh_stats(self):
        # ۱.۴۷.۰ (درخواست صاحب پروژه): PASS و FAIL و برگهٔ شاهد جدا، در «بازهٔ کارت
        # آمار» (پیش‌فرض: از نیمه‌شب امروز ← روزبه‌روز از صفر)
        days = self.history.period_days()
        s = self.history.stats(days=days)
        # ۱.۴۵.۰ (مورد ۳): «ناموفق» گنگ بود — همان‌جا گفته می‌شود یعنی چه
        self.var_stats.set(f"PASS: {s.get('pass_printed', 0)}   •   "
                           f"FAIL: {s.get('fail_printed', 0)}   •   "
                           f"شاهد: {s.get('witness', 0)}   •   "
                           f"ناموفق (خطای پرینتر): {s.get('failed', 0)}   •   "
                           f"تکراری ردشده: {s.get('duplicates', 0)}   •   "
                           f"({storage.period_label(days)})")

    def _set_status(self, text, ok=None):
        # قاعدهٔ واحد RTL: همهٔ متن‌های نوار وضعیت از theme.ui رد می‌شوند
        self.var_status.set(theme.ui(text))
        color = _OK if ok is True else (_ERR if ok is False else _MUTED)
        self.lbl_dot.config(fg=color)

    # ------------------------------------------------ راهنمای کامل ------
    def open_guide(self, section_id=None):
        """پنجرهٔ «راهنمای کامل برنامه» — همان بخش‌های رابط وب، از `guide_content`."""
        if not self.can("guide"):
            return self._admin_only("راهنما")
        win = tk.Toplevel(self.root)
        win.title(theme.rtl(f"راهنمای کامل برنامه — نسخهٔ {guide_content.VERSION}"))
        win.configure(bg=_BG)
        win.geometry("1020x600")
        win.minsize(720, 420)

        head = tk.Frame(win, bg=_CARD)
        head.pack(fill="x", padx=10, pady=(10, 6))
        tk.Label(head, text=theme.rtl("راهنمای کامل برنامه"),
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 12, "bold")).pack(side="right", padx=8)
        tk.Label(head, text=theme.rtl(f"{len(guide_content.ids())} بخش · "
                                      f"نسخهٔ {guide_content.VERSION}"),
                 bg=_CARD, fg=_MUTED, font=("Vazirmatn", 9)).pack(side="right")

        body = tk.Frame(win, bg=_BG)
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # سمت راست: فهرست بخش‌ها (RTL) — سمت چپ: متن همان بخش
        nav = tk.Frame(body, bg=_SURFACE, width=220)
        nav.pack(side="right", fill="y")
        nav.pack_propagate(False)

        text_frame = tk.Frame(body, bg=_CARD)
        text_frame.pack(side="right", fill="both", expand=True, padx=(8, 0))
        text = tk.Text(text_frame, wrap="word", font=("Vazirmatn", 10), padx=10, pady=10,
                       **theme.entry_widget_kwargs(_P))
        theme.rtl_text(text, "right")
        scroll = tk.Scrollbar(text_frame, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        text.pack(side="right", fill="both", expand=True)

        buttons = {}

        def show(sec_id):
            data = guide_content.section(sec_id)
            if data is None:
                return
            for key, button in buttons.items():
                try:
                    button.configure(fg=_P["ACCENT"] if key == sec_id else _MUTED,
                                     bg=_CARD if key == sec_id else _SURFACE)
                except tk.TclError:
                    pass
            text.configure(state="normal")
            text.delete("1.0", "end")
            text.insert("1.0", theme.rtl(guide_content.plain_text(sec_id)))
            text.configure(state="disabled")
            text.yview_moveto(0)

        for index, data in enumerate(guide_content.sections(), start=1):
            button = tk.Button(nav, text=f"{index}. {theme.rtl(data['title'])}",
                               anchor="e", justify="right", relief="flat", bd=0,
                               bg=_SURFACE, fg=_MUTED, activebackground=_BORDER,
                               activeforeground=_TEXT, font=("Vazirmatn", 9),
                               cursor="hand2", padx=8, pady=5,
                               command=lambda sid=data["id"]: show(sid))
            button.pack(fill="x", padx=4, pady=1)
            buttons[data["id"]] = button

        start = section_id if guide_content.section(section_id) else guide_content.ids()[0]
        show(start)

        foot = tk.Frame(win, bg=_BG)
        foot.pack(fill="x", padx=10, pady=(0, 10))
        self._flat_button(foot, "بستن", win.destroy).pack(side="left")
        return win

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
        tree.tag_configure("err", foreground="#d32f4f")

        search_var = tk.StringVar()

        def reload_tree():
            tree.delete(*tree.get_children())
            for r in self.history.history(search=search_var.get().strip()):
                display = result_labels.history_item(
                    r["result"], r.get("test_status") or r.get("status"))
                tags = ("err",) if display["tone"] == "err" and r["result"] == "skipped_empty" else ()
                tree.insert("", "end", values=(jalali.format_datetime(r["created_at"]),
                                               display["label"],
                                               r["status"],
                                               r["unique_id"], r["filename"], r["printer"]),
                            tags=tags)

        bar = tk.Frame(win, bg=_BG)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        tk.Label(bar, text="جستجو:", bg=_BG, fg=_MUTED, font=("Vazirmatn", 9)).pack(side="right")
        tk.Entry(bar, textvariable=search_var, justify="right",
                 **theme.entry_widget_kwargs(_P)).pack(
            side="right", fill="x", expand=True, padx=6, ipady=3)
        self._flat_button(bar, "نمایش", reload_tree).pack(side="right", ipady=2, ipadx=10)

        # کلیک روی بارکد → نمایش گزارش در همان پنجرهٔ تاریخچه؛ نه پنجرهٔ جدا.
        bc_row = tk.Frame(win, bg=_BG)
        bc_row.pack(fill="x", padx=10, pady=(0, 6))
        tk.Label(bc_row, text=theme.rtl("بارکد/سریال:"), bg=_BG, fg=_MUTED,
                 font=("Vazirmatn", 9)).pack(side="right")
        bc_var = tk.StringVar()
        tk.Entry(bc_row, textvariable=bc_var, justify="right",
                 **theme.entry_widget_kwargs(_P)).pack(
            side="right", fill="x", expand=True, padx=6, ipady=3)

        def open_fail_report():
            barcode = bc_var.get().strip()
            if not barcode:
                return
            search_var.set(barcode)
            reload_tree()
            self._show_fail_report(barcode, parent=win)

        self._flat_button(bc_row, "گزارش‌های خطاها", open_fail_report).pack(
            side="left", ipady=2, ipadx=8)

        # ۱.۴۵.۰: راهنمای نتیجه‌ها زیر جدول — «چاپ PASS» با «چاپ برگهٔ شاهد» چه تفاوتی دارد
        legend = tk.Frame(win, bg=_BG)
        legend.pack(fill="x", padx=10, pady=(0, 10))
        tk.Label(legend, text=theme.rtl("راهنمای نتیجه‌ها:"), bg=_BG, fg=_TEXT,
                 font=("Vazirmatn", 9, "bold")).pack(anchor="e")
        for item in result_labels.legend():
            tk.Label(legend, text=theme.rtl(f"• {item['label']} — {item['hint']}"),
                     bg=_BG, fg=_MUTED, font=("Vazirmatn", 8), justify="right",
                     anchor="e", wraplength=900).pack(fill="x")
        reload_tree()

    def _close_fail_report(self):
        """پنهان‌کردن گزارش تعبیه‌شده در همان پنجرهٔ تاریخچه."""
        frame, self._fail_report_frame = self._fail_report_frame, None
        if frame is not None:
            try:
                frame.destroy()
            except Exception:
                logger.debug("fail report frame destroy failed", exc_info=True)

    def _show_fail_report(self, barcode, parent=None):
        """گزارش سریال را داخل همان پنجرهٔ تاریخچه نشان می‌دهد؛ Toplevel تازه نمی‌سازد."""
        parent = parent or self.root
        self._close_fail_report()
        frame = tk.Frame(parent, bg=_BG, bd=0)
        frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        frame.lift()
        self._fail_report_frame = frame

        head = tk.Frame(frame, bg=_CARD)
        head.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(head, text=theme.rtl(f"گزارش خطاها — {barcode}"),
                 bg=_CARD, fg=_TEXT, font=("Vazirmatn", 11, "bold"),
                 anchor="e").pack(side="right", fill="x", expand=True, padx=8)
        close = self._flat_button(head, "بازگشت به تاریخچه",
                                  self._close_fail_report, kind="neutral")
        close.pack(side="left", padx=6, pady=4)

        cols = ("step", "type", "device", "ideal", "ch_p",
                "ch_n", "std", "t_p", "t_n", "meas", "error")
        headers = {"step": "مرحله", "type": "نوع", "device": "قطعه",
                   "ideal": "ایده‌آل", "ch_p": "CH+", "ch_n": "CH-",
                   "std": "STD", "t_p": "T+", "t_n": "T-",
                   "meas": "اندازه", "error": "خطا%"}
        lines = self.history.unique_fail_lines_for_serial(barcode)
        latest = max(lines, key=lambda row: int(row.get("id") or 0), default=None)
        latest_text = storage.fail_run_text(latest) if latest else "—"
        tk.Label(frame,
                 text=theme.rtl(f"{len(lines)} خطای یکتا — آخرین دور: {latest_text}"),
                 bg=_BG, fg=_MUTED, font=("Vazirmatn", 9), anchor="e").pack(
            fill="x", padx=12, pady=(4, 8))
        table = tk.Frame(frame, bg=_BG)
        table.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        tree = ttk.Treeview(table, columns=cols, show="headings")
        for c in cols:
            tree.heading(c, text=headers[c], anchor="e")
            tree.column(c, width=78, anchor="e")
        vsb = ttk.Scrollbar(table, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="left", fill="y")
        if not lines:
            tree.insert("", "end",
                        values=("خطایی برای این بارکد ثبت نشده است",)
                        + ("",) * (len(cols) - 1))
        for row in lines:
            tree.insert("", "end", values=(
                row.get("step") or "", row.get("type") or "",
                row.get("device") or "", row.get("ideal") or "",
                row.get("ch_p") or "", row.get("ch_n") or "",
                row.get("std") or "", row.get("t_p") or "",
                row.get("t_n") or "", row.get("meas") or "",
                row.get("error_pct") or ""))
        frame.bind("<Escape>", lambda _event: self._close_fail_report())
        tree.bind("<Escape>", lambda _event: self._close_fail_report())
        close.bind("<Escape>", lambda _event: self._close_fail_report())
        close.focus_set()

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
        logger.debug("exception swallowed (A14)", exc_info=True)
        pass  # فونت باندل نبود/ثبت نشد ← برنامه با فونت پیش‌فرض اجرا می‌شود
    # حلقهٔ نشست: «خروج» صفحهٔ ورود را دوباره باز می‌کند؛ ضربدر پنجره پایان برنامه است.
    # (۱.۳۴.۰) در حالت بدون ورود (LOGIN_REQUIRED = False) حلقه یک‌بار اجرا و تمام می‌شود.
    while True:
        if config.LOGIN_REQUIRED:
            creds = login.run_login(config.DB_PATH)
            if not creds:
                return  # کاربر پنجرهٔ ورود را بست
            username, role = creds["username"], creds["role"]
            code = creds.get("code", "")
            permissions = creds.get("permissions")
        else:
            username, role, code, permissions = "admin", "admin", "", None
        theme.set_app_user_model_id()       # آیکون مستقل در نوار وظیفهٔ ویندوز
        root = tk.Tk()
        app = PrinterApp(root, username=username, role=role, code=code,
                         permissions=permissions)
        root.mainloop()
        if not (config.LOGIN_REQUIRED and getattr(app, "logged_out", False)):
            return


if __name__ == "__main__":
    import applog
    applog.setup()   # لاگ فایلی (A13) — قبل از شروع برنامه
    main()
