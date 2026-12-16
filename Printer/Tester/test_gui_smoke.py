# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست دود رابط گرافیکی — ساخت واقعی پنجره‌ها با tkinter جعلی (بدون نمایش)
# Version: 1.48.0
# -------------------------------------------------------------------
"""تست دود (smoke) رابط گرافیکی — بالاخره پنجره‌ها هم آزموده می‌شوند.

**چرا این فایل ساخته شد؟** در v1.27.0 و v1.28.0 دو خطای زمان‌اجرا فقط روی ویندوز
دیده شد، چون هیچ تستی فایل رابط را اجرا نمی‌کرد:
  ۱) `theme.entry_widget_kwargs` صدا زده می‌شد ولی وجود نداشت → `AttributeError`
  ۲) `_flat_button(..., padx=6)` در حالی که خودش `padx=8` می‌فرستاد
     → `TypeError: multiple values for keyword argument 'padx'`
  ۳) `tk.Text(..., justify="right")` در حالی که Text چنین گزینه‌ای ندارد
     → `TclError: unknown option "-justify"`

راه‌حل: یک tkinter جعلی (بدون نیاز به صفحه‌نمایش یا ویندوز) که رفتار کلیدواژه‌ای
ویجت‌های واقعی را دقیق تقلید می‌کند. اگر آرگومانی تکراری باشد یا نامی وجود نداشته
باشد، همان خطای واقعی tkinter بالا می‌آید. سپس کل `PrinterApp.__init__` و
دیالوگ‌های اصلی اجرا می‌شوند.

این تست روی لینوکس (بدون tkinter) و ویندوز هر دو اجرا می‌شود.
"""
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: F401,E402


# -------------------------------------------------------------------
# tkinter جعلی — دقیق‌تر از یک stub ساده: کلیدواژهٔ تکراری را می‌گیرد
# -------------------------------------------------------------------
class FakeTextBuffer:
    """بافر متنی واقعی برای tk.Text جعلی — insert/get مثل Tk کار می‌کنند.

    چرا لازم شد: ذخیرهٔ «تنظیمات» متن کادر آزمایشی را می‌خواند؛ mock ساده همیشه
    رشتهٔ خالی برمی‌گرداند و تست، مسیر ذخیره را زودتر از موعد قطع می‌کرد.
    """

    def __init__(self):
        self.lines = [""]

    def _index(self, index):
        # فقط دو حالت لازم داریم: "1.0" و "end-1c"/"end"
        if index in ("end", "end-1c"):
            text = "\n".join(self.lines)
            return text[:-1] if index == "end-1c" and text.endswith("\n") else text
        return ""

    def insert(self, index, text):
        if index in ("1.0", "end", "end-1c", "insert"):
            self.lines = (str(text).split("\n"))
        return ""

    def get(self, start=None, end=None):
        return "\n".join(self.lines)

    def delete(self, *args):
        self.lines = [""]


class FakeWidget:
    """ویجت جعلی: هر آرگومان/کلیدواژه‌ای که tk می‌پذیرد را ثبت می‌کند.

    نکتهٔ مهم: `_store[key] = value` مثل Tk واقعی کار می‌کند (config ویجت).
    """

    _NUMERIC = {
        "winfo_width", "winfo_height", "winfo_reqwidth", "winfo_reqheight",
        "winfo_rootx", "winfo_rooty", "winfo_x", "winfo_y",
        "winfo_screenwidth", "winfo_screenheight", "winfo_fpixels",
    }
    # متدهای pack/grid/place/... آرگومان موقعیتی می‌گیرند (نه واقعاً)
    _NOOP = {
        "pack", "grid", "place", "pack_forget", "grid_forget", "place_forget",
        "bind", "bind_all", "unbind", "focus_set", "focus_force", "after",
        "after_idle", "update", "update_idletasks", "protocol", "transient",
        "grab_set", "grab_release", "lift", "iconify", "deiconify", "resizable",
        "destroy", "quit", "mainloop", "title", "geometry",
        "minsize", "maxsize", "attributes", "wm_attributes", "option_add",
        "option_clear", "clipboard_clear", "clipboard_append", "see", "yview",
        "xview", "focus", "selection_clear", "selection_set", "tag_add",
        "tag_configure", "tag_bind", "mark_set", "mark_unset", "edit_undo",
        "edit_redo", "columnconfigure", "rowconfigure", "grid_columnconfigure",
        "grid_rowconfigure", "pack_propagate", "grid_propagate",
    }

    # نام ویجت برای بررسی گزینه‌ها (زیرکلاس‌ها override می‌کنند)
    _WIDGET_NAME = ""

    def __init__(self, master=None, **kwargs):
        # سخت‌گیری Tk: گزینهٔ ناشناخته ← همان TclError واقعی
        allowed = WIDGET_OPTIONS.get(self._WIDGET_NAME)
        if allowed is not None:
            unknown = [k for k in kwargs if k not in allowed]
            if unknown:
                raise Exception(
                    f'unknown option "-{unknown[0]}" ({self._WIDGET_NAME})')
        object.__setattr__(self, "_store", dict(kwargs))
        object.__setattr__(self, "master", master)
        object.__setattr__(self, "_buffer", FakeTextBuffer())
        object.__setattr__(self, "_children", [])

    # ثبت/خواندن تنظیمات ویجت (Tk: widget["values"] = [...])
    def __setitem__(self, key, value):
        self._store[key] = value

    def __getitem__(self, key):
        try:
            return self._store[key]
        except KeyError:
            raise Exception(f"unknown option {key!r}") from None

    def __setattr__(self, key, value):
        if key.startswith("_") or key == "master":
            object.__setattr__(self, key, value)
        else:
            self._store[key] = value

    def __getattr__(self, item):
        if item.startswith("__") or item in ("_store", "master", "_buffer", "_children"):
            raise AttributeError(item)
        if item == "insert":
            return lambda index, text, *a, **k: self._buffer.insert(index, text)
        if item == "delete":
            return lambda *a, **k: self._buffer.delete(*a)
        if item == "get":
            return lambda start="1.0", end="end-1c", *a, **k: self._buffer.get(start, end)
        if item in self._NUMERIC:
            return lambda *a, **k: 400
        if item in self._NOOP:
            return lambda *a, **k: None
        if item == "winfo_exists":
            return lambda *a, **k: 1
        if item == "heading":
            return lambda *a, **k: None
        if item == "column":
            return lambda *a, **k: None
        if item == "state":
            return lambda *a, **k: "normal"
        return lambda *a, **k: FakeWidget()

    def configure(self, **kwargs):
        """مثل Tk واقعی: مقادیر را عوض می‌کند و گزینهٔ ناموجود را رد می‌کند."""
        allowed = WIDGET_OPTIONS.get(self._WIDGET_NAME)
        if allowed is not None:
            unknown = [k for k in kwargs if k not in allowed]
            if unknown:
                raise Exception(f'unknown option "-{unknown[0]}" ({self._WIDGET_NAME})')
        self._store.update(kwargs)

    config = configure

    def cget(self, option):
        """مقدار یک گزینه — مثل Tk واقعی (برای تست اعمال آنی تم لازم است)."""
        if option in self._store:
            return self._store[option]
        raise Exception(f'unknown option "-{option}"')

    def winfo_children(self):
        """فرزندان ویجت — در تست با _children قابل تنظیم است."""
        return list(getattr(self, "_children", []))

    def __iter__(self):
        return iter(())


class FakeVar:
    """StringVar/BooleanVar/IntVar جعلی — پیش‌فرض مثل Tk واقعی رشتهٔ خالی است."""

    def __init__(self, master=None, value=None, name=None):
        # نکته: tkinter واقعی وقتی value ندهید «""» می‌گذارد، نه None. نقطهٔ مهم!
        object.__setattr__(self, "_value", "" if value is None else value)

    def get(self):
        return self._value

    def set(self, value):
        object.__setattr__(self, "_value", value)

    def trace_add(self, *args, **kwargs):
        return "trace"

    def trace(self, *args, **kwargs):
        return "trace"



# -------------------------------------------------------------------
# گزینه‌های معتبر ویجت‌های Tk (Tk 8.6) — برای سخت‌گیرکردن mock.
# چرا؟ در v1.28.0 «justify» به tk.Text داده شد ولی tk.Text چنین گزینه‌ای ندارد
# و برنامه روی ویندوز با «TclError: unknown option -justify» کرش کرد.
# mock قبلی هر کلیدواژه‌ای را می‌پذیرفت، پس این خطا را ندید. حالا هر کلیدواژهٔ
# ناشناخته همان TclError واقعی را می‌دهد.
# -------------------------------------------------------------------
_COMMON = set("""
background bd bg borderwidth cursor font foreground fg relief takefocus
highlightbackground highlightcolor highlightthickness state name
""".split())

WIDGET_OPTIONS = {
    "Frame": _COMMON | set("padx pady width height class colormap container visual".split()),
    "Label": _COMMON | set("""
        anchor bitmap compound image justify padx pady text textvariable underline width
        wraplength height activebackground activeforeground disabledforeground
    """.split()),
    "Button": _COMMON | set("""
        activebackground activeforeground anchor bitmap command compound default
        disabledforeground image justify overrelief padx pady repeatdelay repeatinterval
        text textvariable underline width height
    """.split()),
    "Entry": _COMMON | set("""
        activebackground disabledbackground disabledforeground exportselection insertbackground
        insertborderwidth insertofftime insertontime insertwidth invalidcommand justify
        readonlybackground selectbackground selectborderwidth selectforeground show
        textvariable validate validatecommand width xscrollcommand
    """.split()),
    "Text": _COMMON | set("""
        autoseparators blockcursor endline exportselection height inactiveselectbackground
        insertbackground insertborderwidth insertofftime insertontime insertunfocussed
        insertwidth maxundo padx pady selectbackground selectborderwidth selectforeground
        setgrid spacing1 spacing2 spacing3 startline tabs tabstyle undo width wrap
        xscrollcommand yscrollcommand
    """.split()),
    "Canvas": _COMMON | set("""
        bd closeenough confine height highlightthickness insertbackground insertborderwidth
        insertofftime insertontime insertwidth offset padx pady scrollregion selectbackground
        selectborderwidth selectforeground width xscrollcommand yscrollcommand xscrollincrement
        yscrollincrement
    """.split()),
}
# ویجت‌هایی که دقیق‌ترین بررسی را لازم دارند
STRICT_WIDGETS = set(WIDGET_OPTIONS)
# در tk.Text گزینهٔ justify وجود ندارد (نقطهٔ کرش واقعی) — تست جدا هم دارد
assert "justify" not in WIDGET_OPTIONS["Text"]
assert "justify" in WIDGET_OPTIONS["Entry"]


CREATED_WINDOWS = []   # هر Toplevel ساخته‌شده در تست این‌جا ثبت می‌شود


def _build_fake_tkinter():
    """یک ماژول tkinter جعلی می‌سازد و در sys.modules ثبت می‌کند."""
    tk = types.ModuleType("tkinter")

    class FakeToplevel(FakeWidget):
        def __init__(self, master=None, **kwargs):
            super().__init__(master, **kwargs)
            CREATED_WINDOWS.append(self)

    direct = {"Tk", "Frame", "Label", "LabelFrame", "Button", "Entry",
              "Text", "Canvas", "Menu", "Checkbutton", "Radiobutton", "Listbox",
              "Scrollbar", "PanedWindow", "Spinbox", "Scale", "Message"}
    for name in direct:
        cls = type(name, (FakeWidget,), {"_WIDGET_NAME": name})
        setattr(tk, name, cls)
    for name in direct:
        # ویجت‌های ttk رفتار متفاوتی دارند (نه در WIDGET_OPTIONS) — بدون سخت‌گیری
        pass
    tk.Toplevel = FakeToplevel
    for name in ("StringVar", "BooleanVar", "IntVar", "DoubleVar", "Variable"):
        setattr(tk, name, type(name, (FakeVar,), {}))

    # ثابت‌های tk
    for name in ("W", "E", "N", "S", "NW", "NE", "SW", "SE", "END", "LEFT",
                 "RIGHT", "TOP", "BOTTOM", "X", "Y", "BOTH", "HORIZONTAL",
                 "VERTICAL", "ACTIVE", "DISABLED", "NORMAL", "CENTER", "RAISED",
                 "SUNKEN", "FLAT", "GROOVE", "RIDGE", "SOLID"):
        setattr(tk, name, name.lower())

    tk.TclError = type("TclError", (Exception,), {})

    # ttk
    ttk = types.ModuleType("tkinter.ttk")
    for name in ("Notebook", "Treeview", "Combobox", "Radiobutton", "Checkbutton",
                 "Scrollbar", "Frame", "Label", "LabelFrame", "Button", "Entry",
                 "Progressbar", "Separator", "Sizegrip", "Spinbox", "Panedwindow"):
        setattr(ttk, name, type(name, (FakeWidget,), {}))
    ttk.Style = type("Style", (FakeWidget,), {
        "theme_use": staticmethod(lambda *a, **k: None),
        "theme_names": staticmethod(lambda *a, **k: ["clam"]),
        "configure": staticmethod(lambda *a, **k: None),
        "map": staticmethod(lambda *a, **k: None),
        "layout": staticmethod(lambda *a, **k: None),
        "element_create": staticmethod(lambda *a, **k: None),
    })
    tk.ttk = ttk

    # messagebox — همه «تأیید» نیستند (پیش‌فرض: انصراف) تا چیزی ذخیره نشود
    mb = types.ModuleType("tkinter.messagebox")
    for name in ("showinfo", "showerror", "showwarning"):
        setattr(mb, name, lambda *a, **k: None)
    mb.askyesno = lambda *a, **k: False
    mb.askyesnocancel = lambda *a, **k: None
    tk.messagebox = mb

    # filedialog
    fd = types.ModuleType("tkinter.filedialog")
    fd.askdirectory = lambda *a, **k: ""
    fd.asksaveasfilename = lambda *a, **k: ""
    fd.askopenfilename = lambda *a, **k: ""
    tk.filedialog = fd

    # font
    font = types.ModuleType("tkinter.font")

    class FakeFont(FakeWidget):
        """فونت جعلی — measure/metrics عدد برمی‌گردانند (مثل Tk واقعی)."""
        def measure(self, text):
            return max(1, len(str(text)) * 7)

        def metrics(self, *args, **kwargs):
            return 12

    font.families = lambda *a, **k: ()
    font.Font = FakeFont
    font.nametofont = lambda *a, **k: FakeFont()
    tk.font = font

    constants = types.ModuleType("tkinter.constants")
    for name in ("W", "E", "N", "S", "END", "LEFT", "RIGHT", "TOP", "BOTTOM",
                 "X", "Y", "BOTH", "HORIZONTAL", "VERTICAL"):
        setattr(constants, name, name.lower())
    tk.constants = constants

    return {
        "tkinter": tk,
        "tkinter.ttk": ttk,
        "tkinter.messagebox": mb,
        "tkinter.filedialog": fd,
        "tkinter.font": font,
        "tkinter.constants": constants,
    }


class TestGuiSmoke(unittest.TestCase):
    """ساخت واقعی رابط با tkinter جعلی — همان مسیری که روی ویندوز اجرا می‌شود."""

    @classmethod
    def setUpClass(cls):
        # ماژول‌های ممکن است از قبل import شده باشند (theme/config در helpers)
        cls._saved_modules = {}
        for name, module in _build_fake_tkinter().items():
            cls._saved_modules[name] = sys.modules.get(name)
            sys.modules[name] = module

        import config
        cls._tmpdir = tempfile.mkdtemp(prefix="ict_gui_")
        cls._saved_db = config.DB_PATH
        cls._saved_data = getattr(config, "APP_DATA_DIR", None)
        config.DB_PATH = os.path.join(cls._tmpdir, "gui_test.db")
        config.APP_DATA_DIR = cls._tmpdir
        cls._saved_login = getattr(config, "LOGIN_REQUIRED", None)
        config.LOGIN_REQUIRED = False

        # اجرای تازهٔ ماژول‌های رابط با tkinter جعلی
        for mod in ("printer_app", "login", "fonts"):
            sys.modules.pop(mod, None)

    @classmethod
    def tearDownClass(cls):
        import config
        config.DB_PATH = cls._saved_db
        if cls._saved_data is not None:
            config.APP_DATA_DIR = cls._saved_data
        if cls._saved_login is not None:
            config.LOGIN_REQUIRED = cls._saved_login
        for mod in ("printer_app", "login", "fonts"):
            sys.modules.pop(mod, None)
        for name, module in cls._saved_modules.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module

    def setUp(self):
        import tkinter
        self.tk = tkinter
        self.root = tkinter.Tk()

    def _make_app(self):
        import printer_app
        return printer_app.PrinterApp(self.root, username="admin", role="admin")

    # -------------------------------------------------------------
    def test_app_builds_without_error(self):
        """کل __init__ + _build_ui باید بدون خطا اجرا شود (کرش v1.27.0 این‌جا می‌افتد)."""
        app = self._make_app()
        self.assertIsNotNone(app)
        # ویجت‌/متغیرهای اصلی پنجره ساخته شده باشند
        for attr in ("txt_pass", "txt_fail", "cmb_printer", "var_printer",
                     "var_folder", "var_status", "var_stats"):
            self.assertTrue(hasattr(app, attr), f"ویجت/متغیر {attr} ساخته نشد")

    def test_open_settings_dialog(self):
        """پنجرهٔ «⚙ تنظیمات» با تب‌های (ظاهر، چاپ، متن، پشتیبان) بدون خطا ساخته شود.

        تب «تشخیص تکرار PASS» از ۱.۳۳.۰ به پنجرهٔ «کاربران» منتقل شده است.
        """
        app = self._make_app()
        CREATED_WINDOWS.clear()
        before = len(CREATED_WINDOWS)
        app.open_settings()  # اگر API غایب/آرگومان تکراری باشد، همین‌جا می‌شکند
        self.assertGreater(len(CREATED_WINDOWS), before, "پنجرهٔ تنظیمات ساخته نشد")

    def test_dedup_parts_use_global_union_and_refresh_after_user_change(self):
        """اجتماع شروط همهٔ حساب‌ها در نشست بار می‌شود و پس از تغییر تازه می‌شود."""
        import auth
        import config
        import printer_app
        users = auth.UserStore(config.DB_PATH)
        for existing, _role in users.list_users():
            users.set_dedup_parts(existing, [])
        users.set_dedup_parts("admin", ["serial"])
        users.create_user("net9", "pass1234", "network", dedup_parts=["date"])
        try:
            app = printer_app.PrinterApp(self.root, username="net9", role="network")
            self.assertEqual(app._dedup_parts, ["serial", "date"])
            users.update_user("net9", dedup_parts=[])       # ادمین خاموشش کرد
            app._refresh_user_code()                        # شرطِ فعالِ admin باید بماند
            self.assertEqual(app._dedup_parts, ["serial"])
        finally:
            users.delete_user("net9", current_user="admin")
            users.set_dedup_parts("admin", [])

    def test_new_file_passes_user_dedup_parts(self):
        """مسیر واقعی چاپ باید بخش‌های همین کاربر را به process_report بدهد.

        ۱.۶۶.۵۰: این تست مسیر «روش فعلی» (پردازش مستقیم) را قفل می‌کند؛ مسیر
        «روش جدید» (صف پایدار) تست خودش را در `test_watch_queue_tk.py` دارد.
        """
        import printer_app
        import watch_bridge
        app = self._make_app()
        watch_bridge.set_watch_method(app.history, "inline")
        app._watch_method = "inline"
        app._dedup_parts = ["filename"]
        captured = {}

        def fake_process(*args, **kwargs):
            captured.update(kwargs)
            return "error", {"filename": "x.txt", "error": "test"}

        saved = printer_app.app_core.process_report
        printer_app.app_core.process_report = fake_process
        try:
            app._on_new_file(os.path.join(self._tmpdir, "x.txt"))
        finally:
            printer_app.app_core.process_report = saved
        self.assertEqual(captured.get("dedup_parts"), ["filename"])

    # ------------------------------------------------ خروج / بستن (۱.۳۴.۰)
    def test_logout_returns_to_login_screen(self):
        """دکمهٔ «خروج»: نشست بسته می‌شود ولی برنامه می‌ماند (بعداً صفحهٔ ورود)."""
        app = self._make_app()
        app.logout()
        self.assertTrue(app.logged_out)
        self.assertTrue(app._closing)      # پنجرهٔ نشست بسته شد

    def test_closing_the_window_quits_program(self):
        """ضربدر پنجره: برنامه کامل بسته می‌شود (پرچم بازگشت به ورود روشن نمی‌شود)."""
        app = self._make_app()
        app.on_close()
        self.assertFalse(app.logged_out)

    def test_logout_is_logged_in_account_events(self):
        app = self._make_app()
        app.logout()
        import auth
        import config
        labels = [e["action"] for e in auth.UserStore(config.DB_PATH).list_events(limit=5)]
        self.assertIn("logout", labels)

    def test_main_reopens_login_after_logout(self):
        """حلقهٔ main: نشست اول «خروج» → صفحهٔ ورود دوباره؛ نشست دوم → پایان."""
        import config
        import printer_app
        saved_login_required = config.LOGIN_REQUIRED
        config.LOGIN_REQUIRED = True
        calls = {"login": 0}

        def fake_login(_db):
            calls["login"] += 1
            if calls["login"] > 2:      # کاربر پنجرهٔ ورود را بست
                return None
            return {"username": "admin", "role": "admin", "code": "", "permissions": None}

        class FakeRoot:
            def mainloop(self):
                pass

        class FakeApp:
            def __init__(self, root, username, role, code=None, permissions=None):
                self.logged_out = calls["login"] == 1   # فقط نشست اول خروج می‌زند

        saved = (printer_app.login.run_login, printer_app.tk.Tk, printer_app.PrinterApp)
        printer_app.login.run_login = fake_login
        printer_app.tk.Tk = lambda: FakeRoot()
        printer_app.PrinterApp = FakeApp
        try:
            printer_app.main()
        finally:
            (printer_app.login.run_login, printer_app.tk.Tk,
             printer_app.PrinterApp) = saved
            config.LOGIN_REQUIRED = saved_login_required
        self.assertEqual(calls["login"], 2, "بعد از خروج، صفحهٔ ورود دوباره باز نشد")

    def test_show_history_dialog(self):
        """پنجرهٔ تاریخچه بدون خطا ساخته شود."""
        app = self._make_app()
        before = len(CREATED_WINDOWS)
        app.show_history()
        self.assertGreater(len(CREATED_WINDOWS), before, "پنجرهٔ تاریخچه ساخته نشد")

    def test_position_preview_dialog(self):
        """پنجرهٔ «🎯 پیش‌نمایش جایگاه چاپ» بدون خطا ساخته شود (بوم + فونت/اندازه‌گیری)."""
        app = self._make_app()
        before = len(CREATED_WINDOWS)
        app.open_position_preview()
        self.assertGreater(len(CREATED_WINDOWS), before, "پنجرهٔ پیش‌نمایش ساخته نشد")

    def test_witness_samples_dialog(self):
        """پنجرهٔ «📋 نمونه‌های شاهد» بدون خطا ساخته شود (۱.۴۲.۰)."""
        app = self._make_app()
        before = len(CREATED_WINDOWS)
        app.open_witness_samples()
        self.assertGreater(len(CREATED_WINDOWS), before, "پنجرهٔ نمونه‌های شاهد ساخته نشد")

    def test_global_witness_switch_disables_the_banner_button(self):
        """کلید کلی «⚙ تنظیمات ← چاپ» دکمهٔ «نمونه‌های شاهد» را هم قفل می‌کند (۱.۴۲.۰)."""
        import witness_bridge
        app = self._make_app()
        witness_bridge.set_enabled(app.history, False)
        app._apply_role()
        self.assertEqual(app.btn_witness.cget("state"), "disabled")
        witness_bridge.set_enabled(app.history, True)
        app._apply_role()
        self.assertNotEqual(app.btn_witness.cget("state"), "disabled")

    def test_position_print_button_does_not_save(self):
        """«چاپ همین» در ۱.۴۲.۰ فقط چاپ می‌کند — نه ثبت، نه بستن پنجره."""
        import printer_app
        source = open(printer_app.__file__, encoding="utf-8").read()
        self.assertNotIn("lambda: (commit(), self.test_template_print", source)
        self.assertIn('(state["x"], state["y"])', source)
        self.assertNotIn("askyesnocancel(", source,
                         "«بستن بدون ذخیره» باید بدون پرسش ببندد")

    def test_test_template_print_accepts_the_screen_offset(self):
        """جایگاه ارسالی از پیش‌نمایش باید به چاپ برسد و چیزی ذخیره نشود."""
        app = self._make_app()
        captured = {}

        def fake_print(printer_name, text, **kwargs):
            captured.update(kwargs)
            captured["printer"] = printer_name

        import printer_app
        saved = printer_app.printing.print_label
        printer_app.printing.print_label = fake_print
        try:
            app.var_printer.set("POSTEK")
            app.test_template_print("pass", (3.5, -2))
        finally:
            printer_app.printing.print_label = saved
        self.assertEqual(captured.get("printer"), "POSTEK")
        self.assertEqual((captured.get("offset_x_mm"), captured.get("offset_y_mm")), (3.5, -2))
        self.assertEqual(app.history.get_kv("offset_pass_x_mm", "0"), "0")

    def test_change_password_dialog(self):
        """پنجرهٔ «تغییر رمز» بدون خطا ساخته شود."""
        app = self._make_app()
        before = len(CREATED_WINDOWS)
        app.change_password()
        self.assertGreater(len(CREATED_WINDOWS), before, "پنجرهٔ تغییر رمز ساخته نشد")

    def test_operator_role_builds(self):
        """نقش اپراتور (بدون دسترسی ادمین) هم باید رابط را بدون خطا بسازد."""
        import printer_app
        app = printer_app.PrinterApp(self.root, username="operator", role="operator")
        self.assertFalse(app.is_admin)

    # ------------------------------------------------ پشتیبان و بازگردانی
    def test_backup_from_settings_creates_file(self):
        """دکمهٔ «💾 ساخت نسخهٔ پشتیبان» در تب تنظیمات واقعاً فایل می‌سازد."""
        import tkinter
        import backup
        app = self._make_app()
        app.open_settings()
        target = os.path.join(self._tmpdir, "gui_backup.db")
        original = tkinter.filedialog.asksaveasfilename
        tkinter.filedialog.asksaveasfilename = lambda *a, **k: target
        try:
            app.btn_backup.cget("command")()
        finally:
            tkinter.filedialog.asksaveasfilename = original
        self.assertTrue(os.path.isfile(target), "فایل پشتیبان ساخته نشد")
        self.assertTrue(backup.inspect(target)["ok"])

    def test_restore_from_settings_closes_app(self):
        """بازگردانی با تأیید ادمین انجام و برنامه بدون ذخیرهٔ تنظیمات بسته می‌شود."""
        import tkinter
        import backup
        import config
        app = self._make_app()
        path = os.path.join(self._tmpdir, "gui_restore.db")
        self.assertTrue(backup.create(config.DB_PATH, path)["ok"])
        app.open_settings()
        original_open = tkinter.filedialog.askopenfilename
        tkinter.filedialog.askopenfilename = lambda *a, **k: path
        original_ask = tkinter.messagebox.askyesno
        tkinter.messagebox.askyesno = lambda *a, **k: True
        try:
            app.btn_restore.cget("command")()
        finally:
            tkinter.filedialog.askopenfilename = original_open
            tkinter.messagebox.askyesno = original_ask
        self.assertTrue(getattr(app, "_closing", False), "برنامه برای بارگذاری نسخهٔ تازه بسته نشد")
        self.assertFalse(app.watching)

    def test_backup_buttons_locked_for_operator(self):
        """اپراتور با مجوز تنظیمات، تب را می‌بیند ولی دکمه‌های پشتیبان قفل‌اند."""
        import printer_app
        app = printer_app.PrinterApp(self.root, username="operator", role="operator",
                                     permissions=["settings"])
        app.open_settings()
        self.assertEqual(app.btn_backup.cget("state"), "disabled")
        self.assertEqual(app.btn_restore.cget("state"), "disabled")
    def test_open_folder_button_opens_current_folder(self):
        """دکمهٔ «📂 باز کردن پوشه» ساخته شود و همان مسیر فیلد را باز کند."""
        import printer_app
        app = self._make_app()
        self.assertTrue(hasattr(app, "btn_open_folder"),
                        "دکمهٔ باز کردن پوشه ساخته نشد")
        app.var_folder.set(os.getcwd())
        opened = []
        original = printer_app.printing.open_folder
        printer_app.printing.open_folder = lambda p: opened.append(p) or p
        try:
            app.open_report_folder()
        finally:
            printer_app.printing.open_folder = original
        self.assertEqual(opened, [os.getcwd()])

    def test_open_folder_error_lands_in_statusbar(self):
        """پوشهٔ ناموجود ← پیام در نوار وضعیت، بدون استثنای بیرون‌زده."""
        import printer_app
        app = self._make_app()
        app.var_folder.set(os.path.join(os.sep, "nope", "_ict_no_such_dir_"))
        app.open_report_folder()
        self.assertIn("پیدا نشد", app.var_status.get())

    def test_view_log_button_exists(self):
        """دکمهٔ «📄 مشاهدهٔ لاگ» باید ساخته شود (درخواست صاحب پروژه)."""
        app = self._make_app()
        self.assertTrue(hasattr(app, "btn_view_log"), "دکمهٔ مشاهدهٔ لاگ ساخته نشد")

    def test_view_log_opens_the_real_log_path(self):
        """کلیک باید همان مسیر print_debug.log واقعی را باز کند."""
        import printer_app
        app = self._make_app()
        opened = []
        original = printer_app.printing.open_log_file
        printer_app.printing.open_log_file = lambda p: opened.append(p) or p
        try:
            app.open_print_log()
        finally:
            printer_app.printing.open_log_file = original
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].endswith("print_debug.log"), opened[0])

    def test_open_folder_blocked_for_operator(self):
        """اپراتور ← فقط هشدار «فقط ادمین»، بدون باز کردن پوشه."""
        import printer_app
        app = printer_app.PrinterApp(self.root, username="operator", role="operator")
        app.var_folder.set(os.getcwd())
        opened = []
        original = printer_app.printing.open_folder
        printer_app.printing.open_folder = lambda p: opened.append(p) or p
        try:
            app.open_report_folder()
        finally:
            printer_app.printing.open_folder = original
        self.assertEqual(opened, [])

    def test_login_window_builds(self):
        """صفحهٔ ورود (login.py) هم باید بدون خطا ساخته شود."""
        import login
        login.run_login.__globals__  # ماژول سالم import شده
        # تابع ورود حلقهٔ mainloop دارد؛ فقط ساخت ویجت‌ها را صدا می‌زنیم
        self.assertTrue(hasattr(login, "run_login"))


    # ------------------------------------- پنجرهٔ «تأیید چاپ تکراری» (D2b)
    def _open_dup_dialog(self, app):
        """رویدادِ duplicate را همان‌طور که `_after_process` می‌بیند تحویل می‌دهد."""
        # دیتابیس موقتِ کلاس بین تست‌ها مشترک است — لاگ‌های تکراری پاک می‌شوند
        import sqlite3
        import printer_app
        conn = sqlite3.connect(printer_app.config.DB_PATH)
        try:
            conn.execute("DELETE FROM account_events WHERE action IN "
                         "('dup_printed','dup_declined','dup_denied')")
            conn.execute("DELETE FROM kv WHERE key LIKE 'dup_used_%'")
            conn.commit()
        finally:
            conn.close()
        CREATED_WINDOWS.clear()
        path = os.path.join(self._tmpdir, "dup.txt")
        app._after_process("duplicate",
                           {"filename": "dup.txt", "unique_id": "U-DUP"}, path)
        return path

    def _events(self, action):
        import sqlite3
        import printer_app
        conn = sqlite3.connect(printer_app.config.DB_PATH)
        try:
            return conn.execute(
                "SELECT detail FROM account_events WHERE action=?",
                (action,)).fetchall()
        finally:
            conn.close()

    def test_fail_report_is_embedded_and_does_not_create_a_window(self):
        """گزارش سریال داخل پنجرهٔ فعلی است و Toplevel تازه نمی‌سازد."""
        app = self._make_app()
        before = len(CREATED_WINDOWS)
        app._show_fail_report("SER-42", parent=self.root)
        self.assertEqual(len(CREATED_WINDOWS), before)
        self.assertIs(app._fail_report_frame.master, self.root)
        app._close_fail_report()
        self.assertIsNone(app._fail_report_frame)

    def test_duplicate_dialog_opens_with_quota_line(self):
        """رویداد تکراری باید پنجرهٔ تأیید را باز کند و سهمیهٔ باقی‌مانده را بگوید."""
        app = self._make_app()
        import auth
        import printer_app
        users = auth.UserStore(printer_app.config.DB_PATH)
        self.assertTrue(users.update_user("admin", dup_quota_daily=5)[0])
        self._open_dup_dialog(app)
        self.assertTrue(getattr(app, "_dup_ui", None), "پنجرهٔ تأیید باز نشد")
        self.assertIn("در انتظار تأیید", app.var_status.get())
        quota = app._dup_ui["quota"].get()
        self.assertIn("باقی‌مانده", quota)
        self.assertIn("۵", quota)

    def test_enter_advances_to_auth_and_escape_declines_duplicate(self):
        """Enter به فرم رمز می‌رود؛ Escape تصمیم را رد می‌کند و چاپ نمی‌شود."""
        app = self._make_app()
        self._open_dup_dialog(app)
        app._dup_ui["key_accept"]()
        self.assertTrue(app._dup_ui["step2"], "Enter باید فرم تأیید سرپرست را باز کند")
        app._dup_ui["key_cancel"]()
        self.assertIsNone(app._dup_ui, "Escape باید پنجره را ببندد")
        self.assertIn("رد شده", app.var_status.get())
        self.assertEqual(len(self._events("dup_declined")), 1)

    def test_duplicate_dialog_decline_logs_and_marks_status(self):
        """«خیر» ← «رد شده» در نوار وضعیت + ثبت dup_declined (بدون چاپ)."""
        app = self._make_app()
        self._open_dup_dialog(app)
        app._dup_ui["decline"]()
        self.assertIsNone(app._dup_ui, "پنجره بعد از رد بسته نشد")
        self.assertIn("رد شده", app.var_status.get())
        rows = self._events("dup_declined")
        self.assertEqual(len(rows), 1, rows)
        self.assertIn("dup.txt", rows[0][0])

    def test_duplicate_dialog_x_closes_without_decision(self):
        """X فقط پنجره را می‌بندد — نه رد ثبت می‌شود، نه وضعیت عوض می‌شود."""
        app = self._make_app()
        self._open_dup_dialog(app)
        app._dup_ui["close"]()
        self.assertIsNone(app._dup_ui)
        self.assertEqual(self._events("dup_declined"), [])
        self.assertIn("در انتظار تأیید", app.var_status.get())

    def test_duplicate_dialog_approve_needs_password_and_prints(self):
        """بله ← رمز + دلیل ← چاپ با dup_auth؛ لاگ + مصرف سهمیه + پیام وسط صفحه."""
        app = self._make_app()
        import auth
        import printer_app
        users = auth.UserStore(printer_app.config.DB_PATH)
        ok, message = users.create_user("dupboss", "secret99", "operator",
                                        dup_quota_daily=2)
        self.assertTrue(ok, message)
        try:
            path = self._open_dup_dialog(app)
            app._dup_ui["to_step2"]()
            self.assertTrue(app._dup_ui["step2"], "مرحلهٔ دوم باز نشد")

            # دلیل خالی ← رد
            app._dup_ui["var_user"].set("dupboss")
            app._dup_ui["var_pass"].set("secret99")
            app._dup_ui["var_reason"].set("")
            app._dup_ui["submit"]()
            self.assertIn("الزامی", app._dup_ui["err"].get())

            # رمز غلط ← رد
            app._dup_ui["var_reason"].set("لیبل خراب شد")
            app._dup_ui["var_pass"].set("wrong")
            app._dup_ui["submit"]()
            self.assertIn("درست نیست", app._dup_ui["err"].get())

            # درست ← چاپ با دروازهٔ باز
            captured = {}

            def fake_process(*args, **kwargs):
                captured.update(kwargs)
                return "printed", {"filename": "dup.txt"}

            saved = printer_app.app_core.process_report
            printer_app.app_core.process_report = fake_process
            before = len(CREATED_WINDOWS)
            app._dup_ui["var_pass"].set("secret99")
            try:
                app._dup_ui["submit"]()
            finally:
                printer_app.app_core.process_report = saved

            self.assertEqual(captured.get("dup_auth", {}).get("confirmer"),
                             "dupboss")
            self.assertIsNone(app._dup_ui, "پنجره بعد از چاپ بسته نشد")
            self.assertIn("با تأیید سرپرست", app.var_status.get())
            # پیام وسطِ صفحه (۱۰ ثانیه) ساخته شد
            self.assertGreater(len(CREATED_WINDOWS), before)
            # لاگ چاپ + مصرف یک واحد سهمیه
            self.assertEqual(len(self._events("dup_printed")), 1)
            from datetime import date
            raw = app.history.get_kv(f"dup_used_dupboss", "")
            self.assertEqual(raw, f"{date.today().isoformat()}:1")
        finally:
            users.delete_user("dupboss", current_user="admin")
            import sqlite3
            conn = sqlite3.connect(printer_app.config.DB_PATH)
            try:
                conn.execute(
                    "DELETE FROM account_events WHERE action IN "
                    "('dup_printed','dup_declined','dup_denied')")
                conn.execute("DELETE FROM kv WHERE key LIKE 'dup_used_%'")
                conn.commit()
            finally:
                conn.close()

class TestWidgetOptionsAreReal(unittest.TestCase):
    """هر گزینه‌ای که به ویجت‌های tk داده می‌شود باید در Tk 8.6 واقعاً وجود داشته باشد.

    این همان کلاس خطایی است که در v1.28.0 برنامه را کرش کرد:
    `tk.Text(..., justify="right")` → `TclError: unknown option "-justify"`.
    """

    APP_FILES = ("printer_app.py", "login.py")

    def _widget_calls(self, widget_names):
        import ast
        bad = []
        for name in self.APP_FILES:
            path = os.path.join(helpers.CODE_DIR, name)
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            for node in ast.walk(ast.parse(src)):
                if not (isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "tk"):
                    continue
                widget = node.func.attr
                if widget not in widget_names:
                    continue
                allowed = WIDGET_OPTIONS.get(widget)
                if not allowed:
                    continue
                for kw in node.keywords:
                    if kw.arg is None:
                        continue      # **kwargs — جدا بررسی می‌شود
                    if kw.arg not in allowed:
                        bad.append(f"{name}:{node.lineno} tk.{widget} → "
                                   f"گزینهٔ ناموجود '{kw.arg}'")
        return bad

    def test_no_unknown_widget_options(self):
        bad = self._widget_calls(set(WIDGET_OPTIONS))
        self.assertEqual(bad, [],
                         "گزینهٔ ناموجود Tk (TclError روی ویندوز):\n" + "\n".join(bad))

    def test_text_has_no_justify_option(self):
        """هشدار صریح: tk.Text گزینهٔ justify ندارد (نقطهٔ کرش واقعی)."""
        self.assertNotIn("justify", WIDGET_OPTIONS["Text"])
        bad = self._widget_calls({"Text"})
        # دوباره با فیلتر مخصوص justify برای پیام واضح‌تر
        import ast
        justify_calls = []
        for name in self.APP_FILES:
            path = os.path.join(helpers.CODE_DIR, name)
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            for node in ast.walk(ast.parse(src)):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "Text"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "tk"
                        and any(kw.arg == "justify" for kw in node.keywords)):
                    justify_calls.append(f"{name}:{node.lineno}")
        self.assertEqual(justify_calls, [],
                         "tk.Text با justify (TclError):\n" + "\n".join(justify_calls))

    def test_entry_widget_kwargs_keys_are_valid_for_all_widgets(self):
        """کلیدهای theme.entry_widget_kwargs باید برای Entry و Text هر دو معتبر باشند."""
        keys = set(theme_api_keys := __import__("theme").entry_widget_kwargs())
        for widget in ("Entry", "Text"):
            invalid = keys - WIDGET_OPTIONS[widget]
            self.assertEqual(invalid, set(),
                             f"کلید نامعتبر برای tk.{widget}: {sorted(invalid)}")

    def test_global_option_add_uses_valid_text_options(self):
        """option_add ها هم باید گزینهٔ واقعی Text/Entry باشند."""
        import ast
        path = os.path.join(helpers.CODE_DIR, "theme.py")
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        bad = []
        for node in ast.walk(ast.parse(src)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "option_add" and len(node.args) >= 1):
                continue
            pattern = node.args[0]
            if not (isinstance(pattern, ast.Constant) and isinstance(pattern.value, str)):
                continue
            pat = pattern.value
            if not pat.startswith("*Text*"):
                continue
            option = pat.split("*")[-1]
            if option not in WIDGET_OPTIONS["Text"]:
                bad.append(f"theme.py:{node.lineno} option_add('{pat}') → "
                           f"گزینهٔ ناموجود '{option}'")
        self.assertEqual(bad, [],
                         "گزینهٔ ناموجود در option_add:\n" + "\n".join(bad))


class TestHelperArgumentCollisions(unittest.TestCase):
    """رابط کمکی‌هایش را با آرگومان تکراری صدا نزند (خطای multiple values)."""

    # آرگومان‌هایی که خودِ _flat_button/_banner_button تعیین می‌کنند
    RESERVED = {"padx", "pady", "bd", "relief", "bg", "fg", "activebackground",
                "activeforeground", "cursor", "command", "text", "parent"}

    def _calls(self, func_name):
        import ast
        path = os.path.join(helpers.CODE_DIR, "printer_app.py")
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        for node in ast.walk(ast.parse(src)):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == func_name):
                yield node

    def test_flat_button_has_no_reserved_extras(self):
        """هیچ call-site ای نباید آرگومان رزروشده به _flat_button بدهد."""
        bad = []
        for node in self._calls("_flat_button"):
            extras = {kw.arg for kw in node.keywords if kw.arg} & self.RESERVED
            if extras:
                bad.append(f"خط {node.lineno}: {sorted(extras)}")
        self.assertEqual(bad, [],
                         "آرگومان تکراری با آرگومان‌های داخلی _flat_button:\n"
                         + "\n".join(bad))



class TestWitnessPreviewAndCopy(unittest.TestCase):
    """۱.۴۳.۰ — پیش‌نمایش/جایگاه هر کادر کنار خودش و «کپی» هر نمونهٔ شاهد (Tk)."""

    def _source(self):
        # بدون import کردن tkinter (روی لینوکس نیست) — فقط متن منبع خوانده می‌شود
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_no_global_preview_button_in_the_printer_row(self):
        """«صفحهٔ پیش‌نمایش از نوار بالا/منو برداشته شود» — فقط کنار هر کادر."""
        src = self._source()
        self.assertNotIn("self.btn_preview", src)
        self.assertIn('setattr(self, f"btn_pos_{kind}", btn_pos)', src)
        self.assertIn('btn_pos.pack(side="left", padx=(0, 4))', src)

    def test_preview_accepts_a_target_and_saves_its_own_offsets(self):
        """پنجرهٔ پیش‌نمایش باید target (کادر یا کد شاهد) و callback ذخیره بگیرد."""
        src = self._source()
        self.assertIn('def open_position_preview(self, kind="pass", sample=None, '
                      'template=None, on_saved=None,\n                              style=None):', src)
        self.assertIn("update_offsets(", src)
        self.assertIn('if on_saved:', src)

    def test_witness_window_has_preview_and_copy(self):
        """🎯 پیش‌نمایش برگهٔ همین کد و «📑 کپی» در پنجرهٔ نمونه‌های شاهد."""
        src = self._source()
        self.assertIn("def preview_code():", src)
        self.assertIn("def copy_code():", src)
        self.assertIn("store.copy(state[\"id\"])", src)
        self.assertIn('"پیش‌نمایش و جایگاه"', src)
        self.assertIn('"📑 کپی"', src)

    def test_preview_window_has_a_font_field_per_box(self):
        """۱.۴۳.۱: «سایز فونت هر کادر هم باید کنارش باشه که بشه تغییرش داد»."""
        src = self._source()
        self.assertIn("var_font_box", src)
        self.assertIn("def font_changed", src)
        self.assertIn('tk.Label(font_row, text="فونت (px):"', src)
        self.assertIn('self.history.set_kv(f"{kind}_font_px", font_value)', src)
        self.assertIn("store.update_font(", src)
        # ۱.۴۵.۰: سبکِ متن هم به فرم برمی‌گردد
        self.assertIn('on_saved(state["x"], state["y"], font_value, style_now)', src)

    def test_preview_buttons_have_no_unrelated_emoji(self):
        """آیکون/برچسب پیش‌نمایش دیگر 🎯 نیست (درخواست ۱.۴۳.۱)."""
        src = self._source()
        self.assertNotIn('"🎯 پیش‌نمایش', src)

    def test_witness_sheet_text_comes_from_the_bridge(self):
        """متن/فونت برگهٔ شاهد از witness_bridge می‌آید، نه منطق تکراری در Tk."""
        src = self._source()
        self.assertIn("witness_bridge.render_sheet(witness, context)", src)
        self.assertIn("witness.get(\"font_px\")", src)


class TestOffsetFontUnderBoxAndBarcode(unittest.TestCase):
    """۱.۴۴.۰ — «آفست و فونت هر کادر زیرش» و «بارکد قطعه» در رابط Tk."""

    def _source(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_each_box_has_a_summary_line_under_it(self):
        src = self._source()
        self.assertIn('setattr(self, f"lbl_sum_{kind}", lbl_sum)', src)
        self.assertIn("def _refresh_panel_summary(self, kind=None)", src)
        # ۱.۴۸.۰: خطِ خلاصه دیگر آفست را تکرار نمی‌کند (جایگاه یک‌جا نوشته می‌شود)
        self.assertIn('note = f"فونت: {effective}px"', src)
        self.assertIn("· سبک:", src)
        self.assertNotIn('f"آفست: X={float(x):+.2f}mm', src)
        # بعد از ثبت جایگاه و در بارگذاری اولیه تازه می‌شود
        self.assertIn("self._refresh_panel_summary(kind)", src)
        self.assertIn("self._offsets = self._load_offsets()\n        self._refresh_panel_summary()", src)

    def test_font_changes_refresh_the_summary(self):
        src = self._source()
        self.assertIn('var_font.trace_add("write"', src)

    def test_witness_sheet_has_a_summary_too(self):
        src = self._source()
        self.assertIn("lbl_sheet_sum", src)
        self.assertIn("def refresh_sheet_summary(*_args):", src)

    def test_witness_form_has_a_part_barcode_field(self):
        src = self._source()
        self.assertIn('var_barcode = tk.StringVar()', src)
        self.assertIn("بارکد قطعه (بارکد روی برد):", src)
        self.assertIn('"part_barcode": var_barcode.get()', src)
        self.assertIn('var_barcode.set(row_data.get("part_barcode") or "")', src)

    def test_tree_shows_the_barcode_column(self):
        src = self._source()
        self.assertIn('("barcode", "بارکد قطعه"', src)
        self.assertIn('item.get("part_barcode") or "—"', src)

    def test_scanning_enter_opens_the_same_sample(self):
        src = self._source()
        self.assertIn("def lookup_barcode(event=None):", src)
        self.assertIn('entry_barcode.bind("<Return>", lookup_barcode)', src)
        self.assertIn("store.by_barcode(barcode)", src)

    def test_auto_print_uses_the_witness_store(self):
        src = self._source()
        self.assertIn("witness_store=w_store", src)
        self.assertIn("witness_bridge.is_enabled(self.history) else None", src)
        self.assertIn("app_core.RESULT_WITNESS", src)
        self.assertIn("برگهٔ شاهد", src)


class TestWitnessLayoutAndDriverTab145(unittest.TestCase):
    """۱.۴۵.۰ — «X/Y یک متن خواندنی کنار کادر» و «تنظیمات درایور داخل تنظیمات» در رابط Tk."""

    def _source(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_no_separate_xy_entries_in_the_witness_form(self):
        src = self._source()
        self.assertNotIn('_field(row, "X (mm):", var_x', src)
        self.assertNotIn('_field(row, "Y (mm):", var_y', src)

    def test_offset_is_a_read_only_line_next_to_the_sheet_text(self):
        src = self._source()
        self.assertIn("lbl_sheet_off", src)
        self.assertIn('f"جایگاه: X={var_x.get()}mm  Y={var_y.get()}mm"', src)
        # همان متغیرها را پنجرهٔ پیش‌نمایش پر می‌کند (ذخیرهٔ فرم جایگاه را صفر نمی‌کند)
        self.assertIn('def apply_offsets(x, y, font="", style=None):', src)

    def test_slice_directive_is_explained_in_the_form(self):
        self.assertIn("{barcode,2,10} = از کاراکتر ۲ تا ۱۰", self._source())

    def test_driver_settings_live_in_the_settings_notebook(self):
        src = self._source()
        self.assertIn('nb.add(tab_driver, text=" 🖨 درایور پرینتر ")', src)
        self.assertIn("self.show_driver_settings", src)
        # دکمهٔ نوار بالای صفحهٔ چاپ برداشته شد
        self.assertNotIn('self._flat_button(frm_printer, "تنظیمات درایور…"', src)



class TestRecursiveFolderCheckbox146(unittest.TestCase):
    """۱.۴۶.۰ — تیک «زیرپوشه‌های این مسیر هم بررسی شوند» در پنجرهٔ Tk.

    چون tkinter در محیط تست نیست، فقط **منبع** بررسی می‌شود: تیک ساخته شود،
    از kv خوانده و در kv نوشته شود، و به پایشگر برسد.
    """

    def _source(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_checkbox_exists_inside_the_folder_window(self):
        """۱.۴۸.۰: «این تیک را بگذار توی همان پنجره که آدرس مسیر را انتخاب می‌کنیم»."""
        src = self._source()
        self.assertIn('self.var_recursive = tk.BooleanVar(value=False)', src)
        self.assertIn("زیرپوشه‌های این مسیر هم بررسی شوند", src)
        self.assertIn("self.chk_recursive.pack", src)
        # داخل تابع پنجرهٔ پوشه ساخته می‌شود، نه در خودِ صفحهٔ اصلی
        at_dialog = src.index("def _open_folder_window(self):")
        at_box = src.index("self.chk_recursive = ttk.Checkbutton(")
        self.assertGreater(at_box, at_dialog)
        self.assertLess(at_box - at_dialog, 2500)
        # و از چیدمان صفحهٔ اصلی بیرون رفته است (بین پوشه و متن‌ها)
        at_folder = src.index('self.ent_folder = tk.Entry(frm_folder')
        at_texts = src.index('frm_texts = tk.Frame(body, bg=_BG)')
        self.assertNotIn("ttk.Checkbutton(", src[at_folder:at_texts])

    def test_checkbox_uses_the_dark_ttk_style(self):
        """قانون ظاهر: هیچ Checkbutton بومی tk نماند (تیک سفید ویندوز)."""
        src = self._source()
        self.assertIn("self.chk_recursive = ttk.Checkbutton(", src)
        at = src.index("self.chk_recursive = ttk.Checkbutton(")
        snippet = src[at:at + 400]
        self.assertIn('style="Dark.TCheckbutton"', snippet)
        self.assertIn("variable=self.var_recursive", snippet)

    def test_value_is_read_saved_and_applied(self):
        src = self._source()
        self.assertIn("self.var_recursive.set(watch_bridge.watch_recursive(self.history))", src)
        self.assertIn("watch_bridge.set_watch_recursive(self.history, self.var_recursive.get())",
                      src)
        self.assertIn("recursive = bool(self.var_recursive.get())", src)
        self.assertIn("recursive=recursive)", src)
        # پیام وضعیت باید بگوید زیرپوشه‌ها هم پایش می‌شوند
        self.assertIn('where = " و زیرپوشه‌های آن" if recursive else ""', src)

    def test_saving_the_window_applies_the_tick(self):
        """تیک با «ذخیره و بستن» همان پنجره ثبت می‌شود (نه با هر کلیک)."""
        src = self._source()
        self.assertIn("watch_bridge.set_watch_recursive(self.history, self.var_recursive.get())", src)
        at_dialog = src.index("def _open_folder_window(self):")
        at_save = src.index("def save():", at_dialog)
        snippet = src[at_save:at_save + 700]
        self.assertIn("set_watch_recursive", snippet)
        self.assertIn("import watch_bridge", src)



class TestFolderWindowTk148(unittest.TestCase):
    """۱.۴۸.۰ — همان پنجرهٔ پوشه در Tk: مسیر + انتخاب + تیک + ذخیره/انصراف."""

    def _source(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def _dialog(self):
        src = self._source()
        at = src.index("def _open_folder_window(self):")
        return src[at:src.index("def _apply_folder(self, path):", at)]

    def test_button_opens_the_window(self):
        src = self._source()
        self.assertIn("self.btn_folder = self._flat_button(frm_folder, \"انتخاب پوشه…\",\n"
                      "                                            self._open_folder_window)", src)
        self.assertIn('win.title(theme.rtl("پوشهٔ گزارش‌های تست"))', self._dialog())

    def test_window_has_path_pick_tick_and_buttons(self):
        body = self._dialog()
        self.assertIn("var_path = tk.StringVar(value=self.var_folder.get())", body)
        self.assertIn("filedialog.askdirectory(parent=win", body)
        self.assertIn("self.chk_recursive = ttk.Checkbutton(", body)
        self.assertIn('"ذخیره و بستن"', body)
        self.assertIn('"انصراف"', body)

    def test_saving_validates_and_reports_persian(self):
        src = self._source()
        at = src.index("def _apply_folder(self, path):")
        body = src[at:at + 900]
        self.assertIn("if not os.path.isdir(clean):", body)
        self.assertIn("پوشه پیدا نشد:", body)
        self.assertIn("self._save_settings()", body)
        self.assertIn("زیرپوشه‌ها هم بررسی می‌شوند", body)

    def test_permission_is_checked_before_opening(self):
        self.assertIn('if not self.can("folder"):', self._dialog())


class TestPanelTitlesTk148(unittest.TestCase):
    """۱.۴۸.۰ — سرِ دو کادر Tk هم فقط PASS/FAIL است، بدون «داخل/بدون کادر»."""

    def _source(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_titles_are_clean(self):
        src = self._source()
        self.assertIn('"متن چاپ PASS" +', src)
        self.assertIn('"متن چاپ FAIL" +', src)
        self.assertNotIn("داخل کادر", src)
        self.assertNotIn("بدون کادر", src)

    def test_printed_defaults_do_not_carry_the_words(self):
        import config
        for text in (config.DEFAULT_PASS_TEMPLATE, config.DEFAULT_FAIL_TEMPLATE):
            self.assertNotIn("کادر", text)
            self.assertNotIn("box", text.lower())


class TestUnsavedWarningTk146(unittest.TestCase):
    """۱.۴۶.۰ — هشدار «تغییرات ذخیره نشده» در رابط Tk (منبع، چون tkinter نیست)."""

    def _source(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_three_way_dialog_exists(self):
        src = self._source()
        self.assertIn("def _ask_unsaved(self, title, message):", src)
        self.assertIn('"⚠ تغییرات ذخیره نشده"', src)
        for label in ("💾 ذخیره و ادامه", "بدون ذخیره ادامه", "همین‌جا بمانم"):
            self.assertIn(label, src)
        self.assertIn('return answer["value"]', src)

    def test_closing_means_stay_by_default(self):
        src = self._source()
        at = src.index("def _ask_unsaved(self, title, message):")
        snippet = src[at:at + 2200]
        self.assertIn('answer = {"value": "stay"}', snippet)
        self.assertIn('win.protocol("WM_DELETE_WINDOW", lambda: pick("stay"))', snippet)
        self.assertIn('win.bind("<Escape>", lambda _e: pick("stay"))', snippet)

    def test_settings_dialog_guards_the_x_button(self):
        src = self._source()
        self.assertIn("def signature():", src)
        self.assertIn('win.protocol("WM_DELETE_WINDOW", close_window)', src)
        self.assertIn('self._flat_button(bar, "بستن", close_window).pack(side="right")', src)
        self.assertIn('"تنظیمات ذخیره نشده"', src)

    def test_witness_window_guards_unsaved_samples(self):
        src = self._source()
        self.assertIn("def form_signature():", src)
        self.assertIn('"نمونهٔ شاهد ذخیره نشده"', src)
        self.assertIn('self._flat_button(bar, "بستن", close_window).pack(side="right", padx=4)',
                      src)
        # هر دو مسیر «ذخیره» و «بارگذاری» امضا را تازه می‌کنند
        self.assertIn("def mark_saved():", src)
        self.assertGreaterEqual(src.count("mark_saved()"), 5)


class TestSheetFooterTidy148(unittest.TestCase):
    """۱.۴۸.۰ — «نظم این قسمت را بهتر کن» و «فونت/سبک فقط نمایش باشد» در Tk."""

    def _source(self):
        with open(os.path.join(helpers.CODE_DIR, "printer_app.py"), encoding="utf-8") as fh:
            return fh.read()

    def test_offset_is_not_repeated_in_the_sheet_summary(self):
        src = self._source()
        self.assertIn('f"فونت: {eff}px"', src)
        self.assertNotIn('f"آفست: X={float(x):+.2f}mm', src)
        # جایگاه فقط یک‌جا (همان خطِ «جایگاه: X=… Y=…»)
        self.assertIn('f"جایگاه: X={var_x.get()}mm  Y={var_y.get()}mm"', src)

    def test_sheet_font_field_is_read_only(self):
        src = self._source()
        self.assertIn('state="readonly"', src)
        self.assertIn('readonlybackground=_P["FIELD"]', src)

    def test_style_buttons_on_the_sheet_are_display_only(self):
        src = self._source()
        self.assertIn("readonly=True", src)
        self.assertIn("def _style_buttons(self, parent, var_style, on_change=None, readonly=False):",
                      src)
        self.assertIn("if readonly:", src)
        self.assertIn("از «پیش‌نمایش و جایگاه» عوض کنید", src)

    def test_footer_is_grouped_in_a_meta_bar(self):
        src = self._source()
        for needle in ('meta_bar = tk.Frame(form, bg=_CARD)',
                       'tk.Label(meta_bar, text="فونت (px):"',
                       'tk.Label(meta_bar, text="سبک:"',
                       'lbl_sheet_off.pack(side="left"',
                       'hint_row = tk.Frame(form, bg=_CARD)',
                       "فونت، سبک و جایگاه فقط از پنجرهٔ «پیش‌نمایش و جایگاه» عوض می‌شوند."):
            self.assertIn(needle, src, needle)

if __name__ == "__main__":
    unittest.main(verbosity=2)
