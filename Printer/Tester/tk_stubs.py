# -*- coding: utf-8 -*-
"""tkinter جعلی برای تست پنجره‌های برنامه بدون نمایشگر (لینوکس/سندباکس).

چرا؟ tkinter در محیط تست نصب نیست و پنجره‌های واقعی هم نباید در تست باز شوند.
این ماژول یک نسخهٔ سبک از tkinter/ttk/messagebox و همچنین theme/fonts را
جایگزین می‌کند تا خودِ توابع دکمه‌های پنجره‌ها اجرا و نتیجه‌شان بررسی شود.

نکته: فقط رفتار منطقی سنجیده می‌شود؛ ظاهر/چیدمان باید روی ویندوز دیده شود.
"""
import os
import sys
import types

# همهٔ ویجت‌های ساخته‌شده به ترتیب ساخت (برای پیدا کردن دکمه/فیلد در تست)
CREATED = []

# پاسخ پیش‌فرض messagebox و تاریخچهٔ فراخوانی‌ها
MESSAGEBOX = {"answer": True, "calls": []}

# قلاب اجرای «mainloop»: تابعی که هنگام mainloop صدا زده می‌شود
HOOK = {"fn": None}

PALETTE = {
    "BG": "#101010", "CARD": "#181818", "SURFACE": "#202020", "BANNER": "#0b2b2b",
    "BANNER_SUB": "#9fd6d6", "TEXT": "#ffffff", "MUTED": "#999999",
    "ERROR": "#ff5555", "OK": "#55ff88", "ACCENT": "#00cccc", "ACCENT_DEEP": "#008888",
    "BORDER": "#333333", "WHITE": "#ffffff", "BUTTON": "#333333",
    "BUTTON_HOVER": "#444444", "BANNER_BTN": "#123", "BANNER_BTN_FG": "#fff",
    "BANNER_BTN_HOVER": "#234",
}


class Var:
    """StringVar / BooleanVar / IntVar جعلی."""

    def __init__(self, master=None, value=""):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value

    def trace_add(self, *_args, **_kwargs):
        """مثل Tk واقعی: ثبت شنوندهٔ تغییر. (stub هیچ‌وقت صدا نمی‌زند)"""
        return "trace"

    def trace(self, *_args, **_kwargs):
        return "trace"

    def trace_remove(self, *_args, **_kwargs):
        return None


class Widget:
    def __init__(self, master=None, **kw):
        self.master = master
        self.kw = dict(kw)
        self.children = []
        self.binds = {}
        self.destroyed = False
        CREATED.append(self)
        if isinstance(master, Widget):
            master.children.append(self)

    # ---- چیدمان (در تست معنایی ندارد) ----
    def pack(self, *a, **k):
        self.geometry_info = k
        self.pack_info = k
        return self

    def grid(self, *a, **k):
        self.geometry_info = k
        self.grid_info = k
        return self

    def place(self, *a, **k):
        self.geometry_info = k
        self.place_info = k
        return self

    def pack_propagate(self, *a):
        pass

    def grid_columnconfigure(self, *a, **k):
        pass

    def grid_rowconfigure(self, *a, **k):
        pass

    def config(self, **k):
        self.kw.update(k)

    configure = config

    def cget(self, key):
        return self.kw.get(key)

    def bind(self, sequence, func=None, add=None):
        if func is not None:
            self.binds[sequence] = func

    def bind_all(self, sequence, func=None, add=None):
        """مثل Tk: شنوندهٔ سراسری (برای چرخ ماوس در قاب اسکرول‌شونده)."""
        if func is not None:
            self.binds["all:" + sequence] = func

    def unbind_all(self, sequence):
        self.binds.pop("all:" + sequence, None)

    def winfo_width(self):
        return 1100

    def focus_set(self):
        pass

    def delete(self, *a):
        pass

    def insert(self, *a):
        pass

    def destroy(self):
        self.destroyed = True

    def protocol(self, *a):
        pass

    def after(self, *a):
        pass

    def quit(self):
        pass

    # ---- پنجره ----
    def title(self, text=None):
        self.kw["title"] = text

    def geometry(self, spec):
        self.geometry_spec = spec

    def resizable(self, *a):
        self.resizable_spec = a

    def minsize(self, *a):
        self.minsize_spec = a

    def transient(self, *a):
        pass

    def grab_set(self):
        pass

    def option_add(self, *a):
        pass

    def update_idletasks(self):
        pass

    def wait_window(self, *a):
        pass

    def winfo_rootx(self):
        return 20

    def winfo_rooty(self):
        return 20

    def winfo_width(self):
        return 1100

    def winfo_height(self):
        return 760

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080


class Tk(Widget):
    def mainloop(self):
        hook = HOOK.get("fn")
        if hook:
            HOOK["fn"] = None      # فقط یک‌بار
            hook(self)


class Toplevel(Widget):
    pass


class Frame(Widget):
    pass


class LabelFrame(Widget):
    pass


class Label(Widget):
    pass


class Entry(Widget):
    def select_range(self, *a):
        pass


class Button(Widget):
    def invoke(self):
        return self.kw["command"]()


class Checkbutton(Widget):
    pass


class Treeview(Widget):
    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
        self._rows = {}
        self._order = []
        self._selection = ()
        self._counter = 0

    def heading(self, *a, **k):
        pass

    def tag_configure(self, *a, **k):
        pass

    def column(self, *a, **k):
        pass

    def yview(self, *a):
        pass

    def see(self, *a):
        pass

    def insert(self, parent, index, values=(), **k):
        self._counter += 1
        item = f"I{self._counter}"
        self._rows[item] = tuple(values)
        self._order.append(item)
        return item

    def delete(self, *items):
        for item in items:
            self._rows.pop(item, None)
            if item in self._order:
                self._order.remove(item)
        self._selection = tuple(i for i in self._selection if i in self._rows)

    def get_children(self, *a):
        return tuple(self._order)

    def selection(self):
        return self._selection

    def selection_set(self, items):
        self._selection = tuple(items) if isinstance(items, (list, tuple)) else (items,)

    def item(self, item, option=None):
        if option == "values":
            return self._rows.get(item, ())
        return {}

    # کمکیِ تست
    def row_of(self, first_column_value):
        for item in self._order:
            if self._rows[item] and self._rows[item][0] == first_column_value:
                return item
        return None


class Combobox(Widget):
    pass


class Canvas(Widget):
    """بوم جعلی — برای قاب اسکرول‌شوندهٔ پنجرهٔ کاربران و نوار گرادیانی سربرگ."""

    def __init__(self, *a, **k):
        self.items = []
        super().__init__(*a, **k)

    def create_window(self, *a, **k):
        return 1

    def create_rectangle(self, *a, **k):
        self.items.append(("rectangle", a, k))
        return len(self.items)

    def delete(self, *a, **k):
        self.items = []


    def itemconfigure(self, *a, **k):
        pass

    itemconfig = itemconfigure

    def bbox(self, *a):
        return (0, 0, 400, 400)

    def yview(self, *a):
        pass

    def yview_scroll(self, *a):
        pass


class Scrollbar(Widget):
    def set(self, *a):
        pass


class Style:
    def __init__(self, master=None):
        pass


class TclError(Exception):
    pass


def askyesno(*args, **kwargs):
    MESSAGEBOX["calls"].append((args, kwargs))
    return MESSAGEBOX["answer"]


def _noop(*_a, **_k):
    return None


def install():
    """tkinter/ttk/messagebox/theme/fonts را جایگزین می‌کند (قابل فراخوانی چندباره)."""
    if getattr(sys.modules.get("tkinter"), "_ict_stub", False):
        return

    tk = types.ModuleType("tkinter")
    tk._ict_stub = True
    for name, obj in (("Tk", Tk), ("Toplevel", Toplevel), ("Frame", Frame),
                      ("LabelFrame", LabelFrame), ("Label", Label),
                      ("Entry", Entry), ("Button", Button), ("Checkbutton", Checkbutton),
                      ("Canvas", Canvas),
                      ("StringVar", Var), ("BooleanVar", Var), ("IntVar", Var),
                      ("TclError", TclError),
                      ("LEFT", "left"), ("RIGHT", "right"), ("BOTH", "both"),
                      ("TOP", "top"), ("X", "x"), ("Y", "y")):
        setattr(tk, name, obj)

    ttk = types.ModuleType("tkinter.ttk")
    ttk.Treeview = Treeview
    ttk.Scrollbar = Scrollbar
    ttk.Combobox = Combobox
    ttk.Checkbutton = Checkbutton
    ttk.Style = Style
    ttk.Treeview = Treeview

    messagebox = types.ModuleType("tkinter.messagebox")
    messagebox.askyesno = askyesno
    messagebox.showinfo = _noop
    messagebox.showerror = _noop
    messagebox.showwarning = _noop

    tk.ttk = ttk
    tk.messagebox = messagebox
    sys.modules["tkinter"] = tk
    sys.modules["tkinter.ttk"] = ttk
    sys.modules["tkinter.messagebox"] = messagebox

    # --- theme واقعی برنامه (توابع RTL/پالت/دکمه) — فقط دو تابع وابسته به ویندوز no-op می‌شوند
    code_dir = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                            os.pardir, "Code"))
    if code_dir not in sys.path:
        sys.path.insert(0, code_dir)
    import theme as real_theme      # noqa: E402  (بدون tkinter در سطح ماژول)
    if not hasattr(real_theme, "_ict_original_init_window"):
        real_theme._ict_original_init_window = real_theme.init_window
    if not hasattr(real_theme, "_ict_original_configure_ttk"):
        real_theme._ict_original_configure_ttk = real_theme.configure_ttk
    real_theme.init_window = _noop
    real_theme.configure_ttk = _noop
    real_theme.darken_window_frame = _noop
    sys.modules["theme"] = real_theme
    PALETTE.clear()
    PALETTE.update(real_theme.current())

    # --- fonts واقعی (روی لینوکس فقط بررسی فایل؛ نیازی به ویندوز ندارد)
    try:
        import fonts as real_fonts
    except Exception:
        real_fonts = types.ModuleType("fonts")
        real_fonts.register_fonts = lambda: 0
        real_fonts.UI_FONT = "Vazirmatn"
    sys.modules["fonts"] = real_fonts


# --------------------------------------------------------------------- کمکی‌ها
def widgets(cls=None, master=None):
    return [w for w in CREATED if (cls is None or isinstance(w, cls))
            and (master is None or w.master is master)]


def button(text_part):
    for widget in CREATED:
        if isinstance(widget, Button) and text_part in str(widget.kw.get("text", "")):
            return widget
    raise AssertionError(f"دکمهٔ «{text_part}» پیدا نشد")


def entries():
    return [w for w in CREATED if isinstance(w, Entry)]
