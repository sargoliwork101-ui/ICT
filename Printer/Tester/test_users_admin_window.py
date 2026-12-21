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
from tk_stubs import (CREATED, MESSAGEBOX, Button, Canvas, Checkbutton, Combobox, Entry,
                      Frame, Label, LabelFrame, Toplevel, Treeview, Widget)
import tk_stubs      # noqa: E402
tk_stubs.install()
# ماژول‌های پنجره ممکن است قبلاً با Tk جعلیِ تست دیگری وارد شده باشند؛ این‌جا
# باید هر دو از همین کلاس‌های ویجت/لیست CREATED استفاده کنند.
for _module in ("users_admin", "login_log"):
    sys.modules.pop(_module, None)

import auth          # noqa: E402
import dedup         # noqa: E402
import permissions as perms   # noqa: E402
import storage       # noqa: E402
import theme         # noqa: E402
import users_admin   # noqa: E402


class UsersWindowTest(unittest.TestCase):
    def setUp(self):
        # تست‌های Tk دیگر ممکن است tkinter را جایگزین کنند؛ پنجره باید با همان
        # کلاس‌های جعلی‌ای ساخته شود که این تست برای بررسی CREATED استفاده می‌کند.
        tk_stubs.install()
        sys.modules.pop("login_log", None)
        import importlib
        importlib.reload(users_admin)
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

    def part_check(self, key):
        """چک‌باکس «بخش شناسهٔ تکرار» با کلید انگلیسی."""
        text = theme.ui(dedup.LABELS[key])
        for widget in CREATED:
            if isinstance(widget, Checkbutton) and widget.kw.get("text") == text:
                return widget
        raise AssertionError(f"تیک «{key}» پیدا نشد")

    def part_var(self, key):
        return self.part_check(key).kw["variable"]

    def search_entry(self):
        """کادر جستجو: تنها Entry ای که روی آن رویداد تایپ (KeyRelease) نشسته است."""
        for widget in CREATED:
            if isinstance(widget, Entry) and "<KeyRelease>" in widget.binds:
                return widget
        raise AssertionError("کادر جستجو پیدا نشد")

    def quota_var(self):
        """فیلد «سهمیهٔ تأیید چاپ تکراری» — پنجمین فرمِ پنجره (بعد از رمز/تکرار)."""
        return self.var(4)

    def type_search(self, text):
        """متن جستجو را می‌نویسد و رویداد تایپ را می‌فرستد (حالت کاربر واقعی)."""
        entry = self.search_entry()
        entry.kw["textvariable"].set(text)
        handler = entry.binds.get("<KeyRelease>")
        self.assertIsNotNone(handler, "رویداد تایپ به فیلتر وصل نیست")
        handler(None)
        return entry

    def visible_users(self):
        return [self.tree.item(item, "values")[0] for item in self.tree.get_children()]

    def assert_table(self, expected):
        """جدول دقیقاً همان کاربران مورد انتظار را نشان می‌دهد."""
        self.assertEqual(sorted(self.visible_users()), sorted(expected))

    def select(self, username):
        item = self.tree.row_of(username)
        if item is None:  # کاربر بعد از باز شدن پنجره ساخته شده → تازه‌سازی
            self.reopen()
            item = self.tree.row_of(username)
        self.assertIsNotNone(item, f"«{username}» در جدول نیست")
        self.tree.selection_set((item,))
        self.tree.binds["<<TreeviewSelect>>"](None)

    # ------------------------------------------------------------- تست‌ها
    def test_window_is_resizable_and_has_scroll_area(self):
        """چیدمان تازه (۱.۳۴.۰): پنجره قابل تغییر اندازه + ناحیهٔ فرم اسکرول‌شونده."""
        self.assertEqual(self.win.resizable_spec, (True, True))
        self.assertEqual(self.win.minsize_spec, (900, 620))
        # بوم اسکرول + بوم باریک نوار گرادیانی سربرگ (۱.۳۷.۰) — فقط اولی اسکرول دارد
        canvases = [w for w in CREATED if isinstance(w, Canvas) and w.kw.get("height") != 4]
        self.assertEqual(len(canvases), 1, "بوم اسکرول ساخته نشد")
        self.assertIn("yscrollcommand", canvases[0].kw)
        self.assertIn("all:<MouseWheel>", self.win.binds, "چرخ ماوس وصل نشد")

    def test_table_does_not_stretch_to_fill_the_window(self):
        """باگ «فضای خالی غول‌آسا زیر جدول» (۱.۳۵.۰): جدول باید ثابت باشد، فرم بزرگ شود."""
        table_card = self.tree.master.master
        self.assertNotIn("expand", table_card.pack_info)
        self.assertEqual(table_card.pack_info.get("fill"), "x")
        self.assertNotIn("expand", self.tree.master.master.pack_info)
        # ارتفاع جدول با تعداد کاربران هماهنگ است (۲ کاربر پیش‌فرض → ۳ ردیف)
        self.assertEqual(self.tree.kw.get("height"), 3)

    def test_header_band_and_footer_cards_exist(self):
        """ظاهر تازه: نوار سرصفحهٔ هم‌رنگ بنر + فوتر تیره + کارت‌های کادر نازک."""
        header = next(w for w in CREATED if isinstance(w, Frame)
                      and w.kw.get("bg") == tk_stubs.PALETTE["BANNER"]
                      and w.pack_info.get("fill") == "x")
        self.assertIsNotNone(header)
        self.assertEqual(self.status.kw.get("bg"), tk_stubs.PALETTE["SURFACE"])
        labels = {w.kw.get("text"): w for w in CREATED if isinstance(w, LabelFrame)}
        perm = labels[theme.ui(" سطح دسترسی ")]
        self.assertEqual(perm.kw.get("highlightbackground"), tk_stubs.PALETTE["BORDER"])
        self.assertEqual(perm.kw.get("bd"), 0)

    def test_neon_gradient_strip_under_header(self):
        """ظاهر Analyzer: نوار باریک گرادیانی (سایان→آبی) زیر سربرگ کشیده می‌شود."""
        strip = next((w for w in CREATED if isinstance(w, tk_stubs.Canvas)
                      and w.kw.get("height") == 4), None)
        self.assertIsNotNone(strip, "نوار گرادیانی نئونی ساخته نشد")
        self.assertIn("<Configure>", strip.binds, "گرادیان با تغییر عرض دوباره کشیده نمی‌شود")
        canvas = tk_stubs.Canvas()
        theme.paint_gradient(canvas, 300, 4, theme.current()["ACCENT"],
                             theme.current()["ACCENT_DEEP"])
        self.assertTrue(canvas.items, "هیچ قطعه‌ای روی بوم کشیده نشد")

    def test_permission_and_dedup_boxes_are_side_by_side(self):
        """دو کادر «سطح دسترسی» و «شناسهٔ تکرار» باید هم‌ردیف باشند (نه پشت هم)."""
        labels = {w.kw.get("text"): w for w in CREATED if isinstance(w, LabelFrame)}
        perm = labels[theme.ui(" سطح دسترسی ")]
        dedup_box = labels[theme.ui(" بخش‌های شناسهٔ تکرار PASS این کاربر ")]
        self.assertIs(perm.master, dedup_box.master)
        self.assertEqual(perm.geometry_info, {"row": 0, "column": 0, "sticky": "nsew",
                                              "padx": (0, 8)})
        self.assertEqual(dedup_box.geometry_info, {"row": 0, "column": 1, "sticky": "nsew"})

    def test_status_and_buttons_are_anchored_to_bottom(self):
        self.assertEqual(self.status.pack_info.get("side"), "bottom")
        buttons = next(w for w in CREATED if isinstance(w, Button)
                       and theme.strip_bidi(w.kw.get("text", "")) == "بستن").master
        self.assertEqual(buttons.pack_info.get("side"), "bottom")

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
        self.assertEqual(self.status.kw.get("fg"), tk_stubs.PALETTE["ERROR"])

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

    # -------------------------------------- سهمیهٔ تأیید چاپ تکراری (D2b)
    def test_quota_field_exists_with_zero_default(self):
        """فیلد سهمیه در پنجرهٔ کاربران هست و پیش‌فرضش صفر است (۰ = بدون مجاز)."""
        self.assertEqual(self.quota_var().get(), "0")

    def test_add_user_saves_quota(self):
        self.var_username().set("boss")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.quota_var().set("7")
        self.button("افزودن کاربر").invoke()
        user = self.users.get_user("boss")
        self.assertIsNotNone(user)
        self.assertEqual(user["dup_quota_daily"], 7)

    def test_select_loads_quota_and_save_updates_it(self):
        self.assertTrue(self.users.create_user(
            "boss", "pass1234", "operator", dup_quota_daily=3)[0])
        self.reopen()
        self.select("boss")
        self.assertEqual(self.quota_var().get(), "3")
        self.quota_var().set("5")
        self.button("ذخیره").invoke()
        self.assertEqual(self.users.get_user("boss")["dup_quota_daily"], 5)
        self.assertIn("ذخیره شد", self.status.kw.get("text", ""))

    def test_invalid_quota_is_rejected_and_keeps_old_value(self):
        self.assertTrue(self.users.create_user(
            "boss", "pass1234", "operator", dup_quota_daily=3)[0])
        self.reopen()
        self.select("boss")
        self.quota_var().set("abc")
        self.button("ذخیره").invoke()
        self.assertEqual(self.users.get_user("boss")["dup_quota_daily"], 3)
        self.assertIn("سهمیه", self.status.kw.get("text", ""))
        self.assertEqual(self.status.kw.get("fg"), tk_stubs.PALETTE["ERROR"])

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

    # ------------------------------------------------- سطح دسترسی
    def perm_check(self, key):
        title = theme.ui(perms.label(key))
        for widget in CREATED:
            if isinstance(widget, Checkbutton) and title in str(widget.kw.get("text", "")):
                return widget
        raise AssertionError(f"چک‌باکس «{title}» پیدا نشد")

    def perm_var(self, key):
        return self.perm_check(key).kw["variable"]

    # ------------------------------------------------ جستجوی آنلاین (v1.31.3)
    def test_search_filters_live_while_typing(self):
        """با تایپ «op»، جدول همان لحظه فقط اپراتور را نشان می‌دهد."""
        self.assert_table(["admin", "operator"])
        self.type_search("op")
        self.assert_table(["operator"])

    def test_search_empty_shows_all_again(self):
        self.type_search("op")
        self.assert_table(["operator"])
        self.type_search("")
        self.assert_table(["admin", "operator"])

    def test_search_matches_role_in_persian(self):
        """نقش فارسی («ادمین») هم قابل جستجو است — همان چیزی که در جدول دیده می‌شود."""
        self.type_search("ادمین")
        self.assert_table(["admin"])

    def test_search_matches_code_with_persian_digits(self):
        """کاربر با کد 1024 باید با تایپ «۱۰۲۴» پیدا شود."""
        self.var_username().set("reza")
        self.var_code().set("1024")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()
        self.type_search("۱۰۲۴")
        self.assert_table(["reza"])

    def test_search_no_match_shows_empty_table(self):
        self.type_search("کاربری که نیست")
        self.assert_table([])

    def test_search_is_case_insensitive(self):
        self.type_search("OP")
        self.assert_table(["operator"])

    def test_search_survives_user_change(self):
        """بعد از افزودن کاربر، فیلتر فعال دوباره اعمال می‌شود (جدول قفل نمی‌کند)."""
        self.type_search("op")
        self.var_username().set("newop")
        self.var_code().set("5555")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()
        self.assertIn("newop", self.visible_users(), "کاربر تازه با فیلتر فعال دیده نشد")

    def test_typing_then_selecting_still_fills_form(self):
        """جستجو نباید انتخاب ردیف و پر شدن فرم را خراب کند."""
        self.type_search("op")
        self.select("operator")
        self.assertEqual(self.var_username().get(), "operator")
        self.assertEqual(self.var_code().get(), self.users.get_user("operator")["code"] or "")

    def test_permission_boxes_exist_for_all_permissions(self):
        for key in perms.KEYS:
            self.assertIsNotNone(self.perm_check(key))

    def test_add_user_with_selected_permissions(self):
        self.var_username().set("kamran")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        for key in perms.KEYS:
            self.perm_var(key).set(key in ("print", "folder"))
        self.button("افزودن کاربر").invoke()
        self.assertEqual(self.users.permissions_for("kamran"), frozenset({"print", "folder"}))

    def test_default_operator_permissions_preselected(self):
        # بدون انتخاب دستی، کاربر جدید پیش‌فرض اپراتور را می‌گیرد
        self.var_username().set("sina")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()
        self.assertEqual(self.users.permissions_for("sina"),
                         frozenset(perms.DEFAULT_OPERATOR))

    def test_select_admin_locks_permission_boxes(self):
        self.select("admin")
        self.assertEqual(self.perm_check("print").kw.get("state"), "disabled")
        self.assertTrue(self.perm_var("print").get())
        self.assertTrue(self.perm_var("settings").get())

    def test_select_operator_enables_boxes(self):
        self.select("operator")
        self.assertIn(self.perm_check("print").kw.get("state"), (None, "normal"))
        # ۱.۶۶.۵۴: پیش‌فرض اپراتور دیگر چاپ نیست (فقط تاریخچه + خواندن کدها)
        self.assertTrue(self.perm_var("history").get())
        self.assertTrue(self.perm_var("view_codes").get())
        self.assertFalse(self.perm_var("print").get())
        self.assertFalse(self.perm_var("settings").get())

    def test_save_updates_permissions(self):
        self.assertTrue(self.users.create_user("nima", "pass1234", "operator")[0])
        self.select("nima")
        for key in perms.KEYS:
            self.perm_var(key).set(key == "export_csv")
        self.button("ذخیره").invoke()
        self.assertEqual(self.users.permissions_for("nima"), frozenset({"export_csv"}))

    def test_role_table_shows_permission_summary(self):
        row = self.tree.item(self.tree.row_of("operator"), "values")
        self.assertEqual(len(row), 7)            # + «آخرین ورود» و «تشخیص تکرار PASS»
        self.assertNotEqual(row[6], "")
        self.assertEqual(row[5], "سریال + تاریخ + ساعت")   # پیش‌فرض تاریخی (۱.۳۳.۰)

    # ------------------------------------- بخش‌های شناسهٔ تکرار PASS (۱.۳۳.۰)
    def test_dedup_box_has_four_parts_with_historical_default(self):
        for key in dedup.KEYS:
            self.assertIsNotNone(self.part_check(key))
        self.assertTrue(self.part_var("serial").get())
        self.assertTrue(self.part_var("date").get())
        self.assertTrue(self.part_var("time").get())
        self.assertFalse(self.part_var("filename").get())

    def test_add_user_with_no_parts_means_dedup_off(self):
        for key in dedup.KEYS:
            self.part_var(key).set(False)
        self.var_username().set("net1")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()
        self.assertEqual(self.users.get_user("net1")["role"], "operator")
        self.assertEqual(self.users.dedup_parts_for("net1"), [])

    def test_add_user_with_own_parts(self):
        for key in dedup.KEYS:
            self.part_var(key).set(key == "filename")
        self.var_username().set("net2")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()
        self.assertEqual(self.users.dedup_parts_for("net2"), ["filename"])

    def test_select_shows_saved_parts(self):
        self.assertTrue(self.users.create_user("net3", "pass1234", "network",
                                               dedup_parts=["date", "time"])[0])
        self.select("net3")
        self.assertFalse(self.part_var("serial").get())
        self.assertTrue(self.part_var("date").get())
        self.assertTrue(self.part_var("time").get())
        self.assertFalse(self.part_var("filename").get())

    def test_save_stores_parts(self):
        self.assertTrue(self.users.create_user("net4", "pass1234", "network")[0])
        self.select("net4")
        for key in dedup.KEYS:
            self.part_var(key).set(key == "time")
        self.button("ذخیره").invoke()
        self.assertEqual(self.users.dedup_parts_for("net4"), ["time"])

    def test_table_column_shows_dedup_summary(self):
        self.assertTrue(self.users.create_user("net5", "pass1234", "network",
                                               dedup_parts=[])[0])
        self.reopen()
        off_row = self.tree.item(self.tree.row_of("net5"), "values")
        self.assertEqual(off_row[5], "خاموش")
        on_row = self.tree.item(self.tree.row_of("operator"), "values")
        self.assertEqual(on_row[5], "سریال + تاریخ + ساعت")

    def test_role_change_does_not_touch_parts(self):
        self.assertTrue(self.users.create_user("net6", "pass1234", "network",
                                               dedup_parts=["filename"])[0])
        self.select("net6")
        self._role_var().set("کیفیت")
        [w for w in CREATED if isinstance(w, Combobox)][0].binds["<<ComboboxSelected>>"](None)
        self.assertTrue(self.part_var("filename").get())     # دست نخورد
        self.button("ذخیره").invoke()
        self.assertEqual(self.users.dedup_parts_for("net6"), ["filename"])
        self.assertEqual(self.users.get_user("net6")["role"], "quality")

    # ------------------------------------------------- نقش‌ها و لاگ ورود
    def test_role_combo_has_all_five_roles(self):
        combo = [w for w in CREATED if isinstance(w, Combobox)][0]
        self.assertEqual(list(combo.kw["values"]),
                         ["ادمین", "اپراتور", "تعمیرات", "نت", "کیفیت"])

    def test_new_role_gets_no_permissions_by_default(self):
        self._role_var().set("کیفیت")
        # تغییر نقش → چک‌باکس‌ها به پیش‌فرض همان نقش برمی‌گردند (هیچ)
        for key in perms.KEYS:
            self.perm_var(key).set(False)
        self.var_username().set("reza")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()
        self.assertEqual(self.users.permissions_for("reza"), frozenset())
        self.assertEqual(self.users.get_user("reza")["role"], "quality")

    def test_role_change_resets_checkboxes_to_role_defaults(self):
        combo = [w for w in CREATED if isinstance(w, Combobox)][0]
        self._role_var().set("تعمیرات")
        combo.binds["<<ComboboxSelected>>"](None)      # همان کاری که Tk با انتخاب آیتم می‌کند
        for key in perms.KEYS:
            self.assertFalse(self.perm_var(key).get(), f"«{key}» نباید پیش‌فرض تیک داشته باشد")
        self._role_var().set("ادمین")
        combo.binds["<<ComboboxSelected>>"](None)
        for key in perms.KEYS:
            self.assertTrue(self.perm_var(key).get())
            self.assertEqual(self.perm_check(key).kw.get("state"), "disabled")

    def test_create_and_delete_are_logged(self):
        self.var_username().set("hadi")
        self.var_password().set("pass1234")
        self.var_confirm().set("pass1234")
        self.button("افزودن کاربر").invoke()
        actions = [row["action"] for row in self.users.list_events()]
        self.assertIn("user_create", actions)
        self.select("hadi")
        self.button("حذف").invoke()
        actions = [row["action"] for row in self.users.list_events()]
        self.assertIn("user_delete", actions)

    def test_login_log_button_opens_window(self):
        self.users.log_event("admin", "login_ok", detail="تست")
        before = [w for w in CREATED if isinstance(w, Toplevel)]
        self.button("لاگ ورود").invoke()
        windows = [w for w in CREATED if isinstance(w, Toplevel)]
        self.assertEqual(len(windows), len(before) + 1, "پنجرهٔ لاگ باز نشد")
        log_tree = [w for w in CREATED if isinstance(w, Treeview)
                    and len(w._rows) >= 1][-1]
        self.assertEqual(len(log_tree._rows), 1)
        values = list(log_tree._rows.values())[0]
        self.assertEqual(len(values), 5)                 # تاریخ، کاربر، رویداد، توسط، توضیح
        self.assertEqual(values[1], "admin")
        self.assertEqual(values[2], "ورود موفق")
        self.assertIn("۱۴۰", values[0])                  # تاریخ شمسی

    def test_last_login_column_is_jalali(self):
        self.users.log_event("operator", "login_ok")
        self.tree.refresh() if hasattr(self.tree, "refresh") else None
        # جدول بعد از هر تغییر تازه می‌شود؛ یک تغییر بی‌خطر ایجاد می‌کنیم
        self.assertTrue(self.users.create_user("zara", "pass1234", "operator")[0])
        self.select("operator")
        self.button("ذخیره").invoke()
        row = self.tree.item(self.tree.row_of("operator"), "values")
        self.assertIn("۱۴۰", row[4])          # تاریخ شمسی
        self.assertIn("—", row[4])            # با ساعت: «۱۴۰۵/۰۹/۱۸ — HH:MM»

    def _role_var(self):
        for widget in CREATED:
            if isinstance(widget, Combobox):
                return widget.kw["textvariable"]
        raise AssertionError("کمبوباکس نقش پیدا نشد")



class UserProfileWindow147(unittest.TestCase):
    """۱.۴۷.۰ — «می‌خوام بتونم کاربر رو کامل ترک کنم»: پروندهٔ کاربر از پنجرهٔ لاگ."""

    def setUp(self):
        CREATED.clear()
        MESSAGEBOX["answer"] = True
        MESSAGEBOX["calls"].clear()
        self.tmp = tempfile.mkdtemp(prefix="ict_profile_")
        db = os.path.join(self.tmp, "profile.db")
        self.users = auth.UserStore(db)
        self.history = storage.PrintHistory(db)
        self.users.create_user("nina", "pass1234", "operator", permissions=["print"])
        self.users.log_event("nina", "login_ok")
        self.users.log_event("nina", "login_fail", detail="wrong_password")
        self.users.log_event("admin", "login_ok")
        self.history.record_printed("N1", "a.txt", "PASS", "POSTEK", user="nina")
        self.history.record_event("N2", "b.txt", "FAIL", "printed", "POSTEK", "", user="nina")
        self.history.record_event("A1", "c.txt", "PASS", "printed", "POSTEK", "", user="admin")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def lines(self, username="nina"):
        import login_log
        return login_log._profile_lines(self.users, self.history, username)

    def test_profile_lines_count_only_that_user(self):
        text = "\n".join(self.lines())
        self.assertIn("کاربر: nina", text)
        self.assertIn("تست‌ها (PASS+FAIL): ۲", text)   # ارقام فارسی
        self.assertIn("PASS: ۱", text)
        self.assertIn("FAIL: ۱", text)
        self.assertIn("نرخ موفقیت PASS: ۵۰٪", text)
        self.assertIn("مجوزها: ۱ مورد", text)
        self.assertIn("ورود موفق: ۱", text)
        self.assertIn("ورود ناموفق: ۱", text)
        self.assertIn("بازهٔ شمارش:", text)

    def test_unknown_user_gives_zeros_not_an_error(self):
        text = "\n".join(self.lines("ghost"))
        self.assertIn("کاربر: ghost", text)
        self.assertIn("تست‌ها (PASS+FAIL): ۰", text)
        self.assertIn("نرخ موفقیت PASS: —", text)

    def test_profile_lines_are_rtl_safe_strings(self):
        for line in self.lines():
            self.assertIsInstance(line, str)
            self.assertNotIn("→", line)
            self.assertNotIn("nan", line)

    def test_open_log_window_accepts_a_history_and_builds_one(self):
        import inspect
        import login_log
        params = inspect.signature(login_log.open_log_window).parameters
        self.assertEqual(list(params), ["parent", "users", "current_username", "history"])
        self.assertEqual(params["history"].default, None)
        src = open(os.path.join(helpers.CODE_DIR, "login_log.py"), encoding="utf-8").read()
        self.assertIn("storage.PrintHistory", src)
        self.assertIn("پروندهٔ کاربر", src)

    def test_window_with_history_has_a_profile_button(self):
        import login_log
        window = login_log.open_log_window(Toplevel(), self.users, "admin",
                                           history=self.history)
        self.assertIsNotNone(window)
        buttons = [w for w in CREATED if isinstance(w, Button)
                   and "پروندهٔ کاربر" in w.kw.get("text", "")]
        self.assertEqual(len(buttons), 1, "دکمهٔ پروندهٔ کاربر ساخته نشد")
        trees = [w for w in CREATED if isinstance(w, Treeview)]
        self.assertTrue(any(key.strip("<>") == "Double-1" for w in trees for key in w.binds),
                        "دوبار کلیک روی ردیف لاگ باید پرونده را باز کند")

    def test_window_without_history_is_still_usable(self):
        import login_log
        window = login_log.open_log_window(Toplevel(), self.users, "admin", history=None)
        self.assertIsNotNone(window)
        self.users.log_event("nina", "logout")
        # هیچ خطایی نباید رخ دهد حتی وقتی دیتابیس چاپ در دسترس نیست


if __name__ == "__main__":
    unittest.main(verbosity=2)
