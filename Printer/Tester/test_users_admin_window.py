# -*- coding: utf-8 -*-
"""تست عملکردی پنجرهٔ مدیریت کاربران با tkinter جعلی (بدون نمایشگر).

tkinter در محیط تست نصب نیست؛ یک نسخهٔ سبک از آن جایگزین می‌شود تا مسیر واقعی
دکمه‌های «افزودن کاربر / ذخیرهٔ نقش و کد / تغییر رمز / حذف» اجرا و بررسی شود.
این تست‌ها فقط رفتار منطقی را می‌سنجند؛ ظاهر پنجره باید روی ویندوز دیده شود.
"""
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import helpers  # noqa: F401,E402  (Code را به sys.path اضافه می‌کند)

# ---------------------------------------------------------------------------
# tkinter جعلی
# ---------------------------------------------------------------------------
CREATED = []


class _Var:
    def __init__(self, master=None, value=""):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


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

    # چیدمان — در تست معنایی ندارد
    def pack(self, *a, **k):
        self.geometry_info = k

    def grid(self, *a, **k):
        self.geometry_info = k

    def place(self, *a, **k):
        pass

    def config(self, **k):
        self.kw.update(k)

    configure = config

    def bind(self, sequence, func, add=None):
        self.binds[sequence] = func

    def focus_set(self):
        pass

    def destroy(self):
        self.destroyed = True

    def title(self, text=None):
        self.kw["title"] = text

    def geometry(self, spec):
        self.geometry_spec = spec

    def resizable(self, *a):
        pass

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


class Treeview(Widget):
    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
        self._rows = {}
        self._order = []
        self._selection = ()
        self._counter = 0

    def heading(self, *a, **k):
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
    def row_of(self, username):
        for item in self._order:
            if self._rows[item] and self._rows[item][0] == username:
                return item
        return None


class Button(Widget):
    def invoke(self):
        return self.kw["command"]()


class Label(Widget):
    pass


class Entry(Widget):
    pass


class Frame(Widget):
    pass


class LabelFrame(Widget):
    pass


class Combobox(Widget):
    pass


class Scrollbar(Widget):
    def set(self, *a):
        pass


class Toplevel(Widget):
    pass


class Style:
    def __init__(self, master=None):
        pass


class TclError(Exception):
    pass


MESSAGEBOX = {"answer": True, "calls": []}


def askyesno(*args, **kwargs):
    MESSAGEBOX["calls"].append((args, kwargs))
    return MESSAGEBOX["answer"]


def _install_stubs():
    tk = types.ModuleType("tkinter")
    for name, obj in (("Toplevel", Toplevel), ("Frame", Frame), ("Label", Label),
                      ("Entry", Entry), ("Button", Button), ("LabelFrame", LabelFrame),
                      ("StringVar", _Var), ("TclError", TclError),
                      ("LEFT", "left"), ("RIGHT", "right"), ("BOTH", "both")):
        setattr(tk, name, obj)

    ttk = types.ModuleType("tkinter.ttk")
    ttk.Treeview = Treeview
    ttk.Scrollbar = Scrollbar
    ttk.Combobox = Combobox
    ttk.Style = Style

    messagebox = types.ModuleType("tkinter.messagebox")
    messagebox.askyesno = askyesno
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showerror = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None

    tk.ttk = ttk
    tk.messagebox = messagebox
    sys.modules["tkinter"] = tk
    sys.modules["tkinter.ttk"] = ttk
    sys.modules["tkinter.messagebox"] = messagebox

    palette = {"BG": "#101010", "CARD": "#181818", "SURFACE": "#202020",
               "TEXT": "#ffffff", "MUTED": "#999999", "ERROR": "#ff5555",
               "OK": "#55ff88", "ACCENT": "#00cccc", "BORDER": "#333333",
               "WHITE": "#ffffff"}
    theme = types.ModuleType("theme")
    theme.current = lambda name=None: palette
    theme.init_window = lambda root, p=None: None
    theme.configure_ttk = lambda style, p=None: None
    theme.entry_widget_kwargs = lambda p=None: {"bg": "#181818", "fg": "#ffffff",
                                                "insertbackground": "#ffffff"}
    theme.flat_button = lambda kind="neutral", p=None: ("#333333", "#ffffff", "#444444")
    sys.modules["theme"] = theme

    fonts = types.ModuleType("fonts")
    fonts.register_fonts = lambda: 0
    fonts.UI_FONT = "Vazirmatn"
    sys.modules["fonts"] = fonts


_install_stubs()
import auth          # noqa: E402
import users_admin   # noqa: E402


class UsersWindowTest(unittest.TestCase):
    def setUp(self):
        CREATED.clear()
        MESSAGEBOX["answer"] = True
        MESSAGEBOX["calls"].clear()
        self.tmp = tempfile.mkdtemp(prefix="ict_users_win_")
        self.users = auth.UserStore(os.path.join(self.tmp, "test.db"))
        self.changed = []
        self.parent = Toplevel()
        self.win = users_admin.open_users_window(
            self.parent, self.users, "admin", on_changed=lambda: self.changed.append(1))
        self.tree = next(w for w in CREATED if isinstance(w, Treeview))
        self.entries = [w for w in CREATED if isinstance(w, Entry)]
        self.status = next(w for w in CREATED
                           if isinstance(w, Label) and w.master is self.win
                           and w.kw.get("anchor") == "e")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------- کمکی‌ها
    def button(self, text_part):
        for widget in CREATED:
            if isinstance(widget, Button) and text_part in widget.kw.get("text", ""):
                return widget
        raise AssertionError(f"دکمهٔ «{text_part}» پیدا نشد")

    def var(self, index):
        return self.entries[index].kw["textvariable"]

    def var_username(self):
        return self.var(0)

    def var_code(self):
        return self.var(1)

    def var_password(self):
        return self.var(2)

    def var_confirm(self):
        return self.var(3)

    def reopen(self, current="admin"):
        """پنجره را دوباره باز می‌کند (جدول از دیتابیس تازه خوانده می‌شود)."""
        self.win.destroy()
        CREATED.clear()
        self.win = users_admin.open_users_window(self.parent, self.users, current)
        self.tree = next(w for w in CREATED if isinstance(w, Treeview))
        self.entries = [w for w in CREATED if isinstance(w, Entry)]
        self.status = next(w for w in CREATED
                           if isinstance(w, Label) and w.master is self.win
                           and w.kw.get("anchor") == "e")
        return self.win

    def select(self, username):
        item = self.tree.row_of(username)
        if item is None:  # کاربر بعد از باز شدن پنجره ساخته شده → تازه‌سازی
            self.reopen()
            item = self.tree.row_of(username)
        self.assertIsNotNone(item, f"«{username}» در جدول نیست")
        self.tree.selection_set((item,))
        self.tree.binds["<<TreeviewSelect>>"](None)

    # ------------------------------------------------------------- تست‌ها
    def test_window_lists_existing_users(self):
        self.assertIsNotNone(self.tree.row_of("admin"))
        self.assertIsNotNone(self.tree.row_of("operator"))
        text = self.tree.item(self.tree.row_of("admin"), "values")
        self.assertEqual(text[0], "admin")
        self.assertEqual(text[1], "ادمین")

    def test_add_user_with_code(self):
        self.var_username().set("ali")
        self.var_code().set("1024")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()

        user = self.users.get_user("ali")
        self.assertIsNotNone(user)
        self.assertEqual(user["code"], "1024")
        self.assertEqual(self.users.verify("ali", "pass1234"), "operator")
        self.assertIsNotNone(self.tree.row_of("ali"))
        self.assertIn("ساخته شد", self.status.kw.get("text", ""))
        self.assertTrue(self.changed, "on_changed صدا زده نشد")

    def test_add_user_validation_error_is_shown(self):
        self.var_username().set("ab")
        self.var_password().set("1234")
        self.button("افزودن کاربر").invoke()
        self.assertIsNone(self.users.get_user("ab"))
        self.assertNotEqual(self.status.kw.get("text", ""), "")
        self.assertEqual(self.status.kw.get("fg"), "#ff5555")

    def test_selection_fills_form_with_code(self):
        ok, _ = self.users.create_user("sara", "pass1234", "operator", code="S-9")
        self.assertTrue(ok)
        self.reopen()
        self.select("sara")
        self.assertEqual(self.var_username().get(), "sara")
        self.assertEqual(self.var_code().get(), "S-9")
        self.assertEqual(self.var_password().get(), "")

    def test_empty_code_shows_dash_but_reads_empty(self):
        self.select("admin")
        row = self.tree.item(self.tree.row_of("admin"), "values")
        self.assertEqual(row[2], "—")
        self.assertEqual(self.var_code().get(), "")

    def test_save_updates_code_and_role(self):
        self.assertTrue(self.users.create_user("reza", "pass1234", "operator")[0])
        self.select("reza")
        self.var_code().set("R-77")
        self._role_var().set("ادمین")
        self.button("ذخیره").invoke()

        user = self.users.get_user("reza")
        self.assertEqual(user["code"], "R-77")
        self.assertEqual(user["role"], "admin")
        self.assertIn("ذخیره شد", self.status.kw.get("text", ""))

    def test_save_without_selection_warns(self):
        self.var_code().set("X")
        self.button("ذخیره").invoke()
        self.assertIn("انتخاب", self.status.kw.get("text", ""))

    def test_reset_password(self):
        self.assertTrue(self.users.create_user("nina", "pass1234", "operator")[0])
        self.select("nina")
        self.var_password().set("newpass9")
        self.var_confirm().set("newpass9")
        self.button("تغییر رمز").invoke()
        self.assertEqual(self.users.verify("nina", "newpass9"), "operator")
        self.assertIsNone(self.users.verify("nina", "pass1234"))

    def test_reset_password_mismatch(self):
        self.assertTrue(self.users.create_user("nina", "pass1234", "operator")[0])
        self.select("nina")
        self.var_password().set("newpass9")
        self.var_confirm().set("other")
        self.button("تغییر رمز").invoke()
        self.assertIn("یکسان نیست", self.status.kw.get("text", ""))
        self.assertEqual(self.users.verify("nina", "pass1234"), "operator")

    def test_delete_asks_for_confirmation(self):
        self.assertTrue(self.users.create_user("omid", "pass1234", "operator")[0])
        MESSAGEBOX["answer"] = False
        self.select("omid")
        self.button("حذف کاربر").invoke()
        self.assertIsNotNone(self.users.get_user("omid"))
        self.assertTrue(MESSAGEBOX["calls"], "تأیید حذف پرسیده نشد")

    def test_delete_current_user_blocked(self):
        self.assertTrue(self.users.create_user("boss", "pass1234", "admin")[0])
        self.reopen(current="boss")
        self.select("boss")
        self.button("حذف کاربر").invoke()
        self.assertIn("خودتان", self.status.kw.get("text", ""))
        self.assertIsNotNone(self.users.get_user("boss"))

    def test_delete_removes_user_and_refreshes(self):
        self.assertTrue(self.users.create_user("omid", "pass1234", "operator")[0])
        self.select("omid")
        self.button("حذف کاربر").invoke()
        self.assertIsNone(self.users.get_user("omid"))
        self.assertIsNone(self.tree.row_of("omid"))

    def _role_var(self):
        for widget in CREATED:
            if isinstance(widget, Combobox):
                return widget.kw["textvariable"]
        raise AssertionError("کمبوباکس نقش پیدا نشد")


if __name__ == "__main__":
    unittest.main(verbosity=2)
