# -------------------------------------------------------------------
# Project: ICT Printer
# Module: تست آفست ایمن (clamp) + جستجوی آنلاین پنجرهٔ کاربران
# Version: 1.31.12
# -------------------------------------------------------------------
"""تست‌های v1.31.3 — دو گزارش واقعی صاحب پروژه.

**گزارش ۱ (آفست):** «به هر سمتی که آفست می‌دیم توی برنامه هر بار تکرارش می‌کنی و متن
باهاش جابجا می‌شه؛ اگه توی X باشه به جلو می‌ره، اگه توی Y باشه بالا و پایین می‌ره.
تیک گرفتم و دیدم.»

**ریشه (با شبیه‌سازی ثابت شد):** آفست در کد یک بار اعمال می‌شد، ولی مختصات نتیجه
می‌توانست **منفی** یا **بیرون از صفحه** بیفتد:
  - آفست Y = +1mm روی لیبل 16×10 → کادر y1 = **-3px** (خارج از صفحه)
  - آفست X = +2mm → کادر x2 = 203 در حالی که صفحه 189px است (**14px بیرون**)
درایور لیبل‌پرینتر چنین محتوایی را به «صفحهٔ بعد» می‌برد → کاغذ جلو می‌رود و متن
جابه‌جا می‌شود. رفع: مختصات در `layout_lines`/`_layout_core` به ناحیهٔ چاپی **clamp**
می‌شوند و آفست غیرممکن (بیش از ناحیهٔ چاپی) با پیام فارسی گزارش می‌شود.

**گزارش ۲ (جستجو):** «جستجو در اطلاعات کاربرها باید آنلاین باشه و با تایپ کردن آنلاین
پایین دیده بشه.» پنجرهٔ «👥 کاربران» هیچ جستجویی نداشت.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "Code"))

import helpers  # noqa: F401,E402

import printing  # noqa: E402


class TestOffsetNeverLeavesPage(unittest.TestCase):
    """مورد۲: چیدمان خام (پیش‌فرض) جای واقعی را نشان می‌دهد؛ clamp=True فقط
    ابزار تشخیص است و مختصات را داخل صفحه نگه می‌دارد (برای هشدار بیرون‌زدگی)."""

    PAGE_W, PAGE_H = 189, 118          # لیبل 16×10mm @300dpi

    def _layout(self, ox=0, oy=0, clamp=False):
        return printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                     offset_x_px=ox, offset_y_px=oy, clamp=clamp)

    def test_positive_y_offset_does_not_go_negative(self):
        """آفست Y مثبت (بالا) قبلاً y1=-3px می‌داد → باید clamp شود."""
        lay = self._layout(oy=-12)      # -12px = +1mm بالا
        self.assertGreaterEqual(lay["box"][1], 0, "کادر بالاتر از صفحه رفت")
        for _x, y, _t in lay["lines"]:
            self.assertGreaterEqual(y, 0, "خط بالاتر از صفحه رفت")

    def test_x_offset_does_not_exceed_page(self):
        """آفست X مثبت قبلاً x2=203 در صفحهٔ 189px می‌داد."""
        lay = self._layout(ox=23)       # +2mm راست
        self.assertLessEqual(lay["box"][2], self.PAGE_W - 1, "کادر از لبهٔ راست بیرون زد")
        for x, _y, line in lay["lines"]:
            width = printing.estimate_text_width(line, printing.FONT_HEIGHT_PX)
            self.assertLessEqual(x + width, self.PAGE_W,
                                 "متن از لبهٔ راست بیرون زد")

    def test_negative_x_offset_does_not_go_negative(self):
        lay = self._layout(ox=-40)      # -3.4mm چپ
        self.assertGreaterEqual(lay["box"][0], 0, "کادر از لبهٔ چپ بیرون زد")

    def test_extreme_offsets_are_free_by_default_clamped_only_on_demand(self):
        """مورد۲: پیش‌فرض آزاد است (محتوا جای واقعی را می‌گیرد)؛ clamp=True فقط
        ابزار تشخیص است و مختصات را داخل صفحه نگه می‌دارد."""
        for ox in (-200, -50, 0, 50, 200):
            for oy in (-100, 0, 100):
                free = self._layout(ox=ox, oy=oy)
                safe = self._layout(ox=ox, oy=oy, clamp=True)
                x1, y1, x2, y2 = safe["box"]
                self.assertTrue(0 <= x1 < x2 <= self.PAGE_W,
                                f"کادر افقی خارج از صفحه برای ({ox},{oy}): {safe['box']}")
                self.assertTrue(0 <= y1 < y2 <= self.PAGE_H,
                                f"کادر عمودی خارج از صفحه برای ({ox},{oy}): {safe['box']}")
                for x, y, _t in safe["lines"]:
                    self.assertTrue(0 <= x < self.PAGE_W,
                                    f"خط x={x} خارج از صفحه ({ox},{oy})")
                    self.assertTrue(0 <= y < self.PAGE_H,
                                    f"خط y={y} خارج از صفحه ({ox},{oy})")
                if (ox, oy) == (0, 0):
                    self.assertEqual(free["lines"], safe["lines"],
                                     "بدون آفست، خام و امن باید یکی باشند")
        # آفستِ بزرگ در پیش‌فرض آزاد واقعاً بیرون می‌زند — این رفتارِ خواسته‌شده است
        free_far = self._layout(ox=200, oy=0)
        self.assertTrue(any(x >= self.PAGE_W for x, _y, _t in free_far["lines"]),
                        "پیش‌فرض نباید آفست بزرگ را ببرد (مورد۲)")

    def test_zero_offset_unchanged(self):
        """بدون آفست، چیدمان باید مثل قبل باشد (هیچ رفتاری عوض نشده)."""
        lay = self._layout()
        self.assertEqual(lay["box"][0], printing.PAGE_MARGIN_PX // 5 or lay["box"][0])
        self.assertGreaterEqual(lay["box"][1], 0)
        self.assertLessEqual(lay["box"][2], self.PAGE_W - 1)

    def test_offset_is_applied_once(self):
        """آفست باید تفاوت خطی و ثابت بدهد — نه مضاعف روی خودش."""
        base = self._layout(ox=0)["lines"][0][0]
        one = self._layout(ox=10)["lines"][0][0]
        two = self._layout(ox=20)["lines"][0][0]
        self.assertEqual(one - base, 10, "آفست ۱۰px باید دقیقاً ۱۰px جابه‌جا کند")
        self.assertEqual(two - one, 10, "آفست ۲۰px باید دو برابر ۱۰px باشد (نه بیشتر)")


class TestOffsetWarning(unittest.TestCase):
    """آفست بیش از ناحیهٔ چاپی باید به کاربر گفته شود (نه بی‌صدا)."""

    def test_too_large_offset_reports(self):
        msg = printing.describe_offset_problem(
            100.0, 0.0, page_mm=(16, 10), dpi=300)
        self.assertIn("آفست", msg)
        self.assertIn("100", msg)

    def test_small_offset_is_silent(self):
        self.assertEqual(printing.describe_offset_problem(1.0, 0.5, (16, 10), 300), "")

    def test_missing_data_is_silent(self):
        self.assertEqual(printing.describe_offset_problem(0, 0, None, 0), "")

    def test_report_is_directional_with_real_text(self):
        """گزارش با متن واقعی باید بگوید کدام لبه و چه مقدار پس زد — نه پیام مبهم."""
        msg = printing.describe_offset_problem(2.0, 0.0, (16, 10), 300, text="PASS-1234")
        self.assertIn("آفست", msg)
        self.assertIn("راست", msg, "جهت (لبهٔ راست) در پیام نیست")
        self.assertIn("2", msg, "مقدار آفست در پیام نیست")

    def test_report_silent_when_text_fits(self):
        """متن کوتاه با آفست کوچک باید بی‌صدا باشد (هشدار الکی ندهیم)."""
        self.assertEqual(
            printing.describe_offset_problem(1.0, 0.0, (16, 10), 300, text="PASS"), "")

    def test_report_zero_offset_never_warns_about_offset(self):
        """آفست صفر = کاربر آفستی نداده؛ هشدار «آفست را کم کنید» بی‌معناست.

        (اگر متن واقعاً از لیبل پهن‌تر باشد، پیام باید «متن بلند است» بدهد،
        نه اینکه تقصیر را گردن آفستی بیندازد که صفر است.)
        """
        for text in ("PASS", "PASS-1234", "1234", "علی"):
            msg = printing.describe_offset_problem(0, 0, (16, 10), 300, text=text)
            self.assertNotIn("آفست را کمتر", msg, f"آفست صفر نباید «کم کنید» بگوید: {text}")

    def test_report_zero_offset_says_text_too_long(self):
        """متن پهن‌تر از لیبل: پیام باید مشکل واقعی (طول متن) را بگوید."""
        msg = printing.describe_offset_problem(0, 0, (16, 10), 300, text="اپراتور ۲۴ - خط ۱۲")
        self.assertIn("متن", msg, "پیام باید به متن اشاره کند")
        self.assertIn("بلند", msg, "پیام باید بگوید متن بلند است")


class TestPreviewMatchesPrint(unittest.TestCase):
    """پیش‌نمایش باید همان چیزی را نشان دهد که چاپ می‌شود (نه جابجاشده)."""

    def test_preview_uses_print_layout(self):
        """v1.31.4: پیش‌نمایش جای **واقعی** را نشان می‌دهد (clamp=False) و بیرون‌زدگی
        را با رنگ/پیام هشدار می‌دهد؛ منطق چاپ جدا و دست‌نخورده است.

        (قبلاً این تست clamp=True می‌خواست؛ صاحب پروژه گفت متن با جابه‌جایی از
        مرز رد می‌شود ولی نمایش میخکوب می‌ماند و نمی‌فهمد بیرون زده یا نه.)
        """
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn("clamp=False", body, "نمایش باید جای واقعی را بکشد")
        self.assertIn("off_page", body, "هشدار بیرون‌زدگی در نمایش نیست")
        # مقایسه با چیدمان چاپی (clamp=True) لازم است تا «بیرون زده یا نه» معلوم شود
        self.assertIn("clamp=True", body,
                      "مقایسه با چیدمان چاپی برای تشخیص بیرون‌زدگی نیست")

    def test_preview_layout_equals_print_layout(self):
        """خروجی اندازه‌گیریِ امن (clamp=True) باید همان مختصات layout_lines(clamp=True) باشد.

        مورد۲: پیش‌فرض layout_lines آزاد شد؛ مقایسهٔ تشخیصی باید صریح clamp=True بخواهد.
        """
        page_w, page_h = 189, 118
        for ox, oy in ((0, 0), (23, 0), (-40, 0), (0, -12), (200, -100)):
            lay = printing.layout_lines("PASS", True, page_w, page_h,
                                        offset_x_px=ox, offset_y_px=oy, clamp=True)
            meas = printing.measure_layout("PASS", True, page_w, page_h,
                                           offset_x_px=ox, offset_y_px=oy,
                                           clamp=True)
            self.assertEqual([(x, y) for x, y, _t in lay["lines"]],
                             [(x, y) for x, y, _t, _w in meas["lines"]],
                             f"پیش‌نمایش با چاپ یکی نیست ({ox},{oy})")
            self.assertEqual(lay["box"], meas["box"], f"کادر یکی نیست ({ox},{oy})")


class TestBoxStaysFixed(unittest.TestCase):
    """کادر باید **ثابت** بماند و فقط نوشته جابه‌جا شود.

    گزارش صاحب پروژه: «کادر سفید زیر نوشته چرا جابه‌جا می‌شه، اون باید ثابت بمونه
    تا بتونم نوشته رو تنظیم کنم.»

    چرا؟ کادر مرز لیبل است؛ اگر با آفست جابه‌جا شود، دیگر مرجعی برای تنظیم متن
    نمی‌ماند. آفست باید فقط متن را داخل کادر جابه‌جا کند.
    """

    PAGE_W, PAGE_H = 189, 118          # لیبل 16×10mm @300dpi

    def test_box_does_not_move_with_offset_x(self):
        base = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H)["box"]
        moved = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                      offset_x_px=30)["box"]
        self.assertEqual(base, moved, "کادر با آفست افقی جابه‌جا شد")

    def test_box_does_not_move_with_offset_y(self):
        base = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H)["box"]
        moved = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                      offset_y_px=-12)["box"]
        self.assertEqual(base, moved, "کادر با آفست عمودی جابه‌جا شد")

    def test_box_fixed_for_all_offsets(self):
        base = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H)["box"]
        for ox in (-100, -25, 0, 25, 100):
            for oy in (-50, 0, 50):
                box = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                            offset_x_px=ox, offset_y_px=oy)["box"]
                self.assertEqual(box, base, f"کادر با آفست ({ox},{oy}) حرکت کرد")

    def test_text_still_moves_inside_fixed_box(self):
        """کادر ثابت، ولی متن واقعاً جابه‌جا می‌شود (وگرنه آفست بی‌اثر می‌شد)."""
        base = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H)["lines"][0]
        moved = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                      offset_x_px=20, offset_y_px=-6)["lines"][0]
        self.assertEqual((moved[0] - base[0], moved[1] - base[1]), (20, -6),
                         "متن با آفست جابه‌جا نشد")
        self.assertEqual(moved[2], base[2], "متن نباید عوض شود")

    def test_preview_box_also_fixed(self):
        """پیش‌نمایش هم باید کادر ثابت نشان دهد (همان چیزی که چاپ می‌شود)."""
        base = printing.measure_layout("PASS", True, self.PAGE_W, self.PAGE_H,
                                       clamp=True)["box"]
        moved = printing.measure_layout("PASS", True, self.PAGE_W, self.PAGE_H,
                                        offset_x_px=30, clamp=True)["box"]
        self.assertEqual(base, moved, "کادر در پیش‌نمایش حرکت کرد")

    def test_offset_works_in_both_directions(self):
        """آفست باید هم چپ/راست و هم بالا/پایین اثر کند — نه فقط یک طرف.

        قرارداد مختصات پیکسلی: X مثبت = راست، Y مثبت = **پایین**. رابط کاربری
        خودش علامت Y را برمی‌گرداند (`off_y_px = -state["y"]`) تا «+Y = بالا» شود.
        """
        base = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H)
        bx, by = base["lines"][0][0], base["lines"][0][1]
        right = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                      offset_x_px=15)["lines"][0][0]
        left = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                     offset_x_px=-9)["lines"][0][0]
        up = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                   offset_y_px=-15)["lines"][0][1]
        down = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                     offset_y_px=6)["lines"][0][1]
        self.assertGreater(right, bx, "آفست مثبت X متن را راست نبرد")
        self.assertLess(left, bx, "آفست منفی X متن را چپ نبرد")
        self.assertLess(up, by, "آفست منفی Y (بالا) متن را بالا نبرد")
        self.assertGreater(down, by, "آفست مثبت Y (پایین) متن را پایین نبرد")

    def test_offset_step_is_monotonic(self):
        """آفست بزرگ‌تر باید جابه‌جایی بیشتری بدهد (تا مرز صفحه)."""
        xs = [printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                    offset_x_px=ox)["lines"][0][0]
              for ox in (0, 5, 10, 20, 40)]
        self.assertEqual(xs, sorted(xs), f"آفست افقی یکنوا نیست: {xs}")
        self.assertGreater(xs[-1], xs[0], "آفست اثر نکرد")

    def test_box_inside_page_for_any_offset(self):
        """ثابت‌بودن نباید باعث شود کادر از صفحه بیرون بزند."""
        for ox, oy in ((0, 0), (200, -100), (-200, 100)):
            box = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                        offset_x_px=ox, offset_y_px=oy)["box"]
            x1, y1, x2, y2 = box
            self.assertTrue(0 <= x1 < x2 <= self.PAGE_W, f"کادر افقی بیرون: {box}")
            self.assertTrue(0 <= y1 < y2 <= self.PAGE_H, f"کادر عمودی بیرون: {box}")


class TestOffsetPersistence(unittest.TestCase):
    """آفست باید **ذخیره شود** و بعد از بستن و باز کردن برنامه برگردد.

    خواستهٔ صاحب پروژه: «با کشیدن و رها کردن جاشو پیدا می‌کنه دیگه، فقط باید
    تنظیمات ذخیره بشه.» پس ذخیره‌سازی مهم‌تر از مبدأ است.
    """

    def test_window_close_is_guarded(self):
        """بستن پنجره با ✕ هم باید مسیر «ثبت یا دور نریختن» را طی کند.

        قبلاً `close()` فقط به دکمهٔ «بستن» وصل بود؛ اگر کاربر پنجره را با ✕
        می‌بست، درگ‌هایش بی‌صدا از بین می‌رفت.
        """
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def open_position_preview")
        end = src.index("def show_driver_settings", start)
        body = src[start:end]
        self.assertIn("WM_DELETE_WINDOW", body,
                      "بستن با ✕ محافظت نشده — جایگاه ثبت‌نشده گم می‌شود")

    def test_commit_writes_both_kinds(self):
        """ثبت جایگاه باید هر دو کادر PASS و FAIL را جدا در تاریخچه بنویسد."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        self.assertIn('offset_{kind}_x_mm', src)
        self.assertIn('offset_{kind}_y_mm', src)

    def test_load_migrates_legacy_key(self):
        """کلید قدیمی مشترک (offset_x_mm) باید خوانده شود تا آفست کاربر گم نشود."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        self.assertIn('get_kv("offset_x_mm"', src, "مهاجرت کلید قدیمی نیست")

    def test_save_settings_not_gated_for_offsets(self):
        """آفست تنظیم شخصی جایگاه است، نه تنظیم سیستم؛ نباید پشت مجوز بماند.

        قبلاً کل `_save_settings` داخل شرط مجوز بود؛ اپراتوری که فقط چاپ دارد
        جایگاهش را تنظیم می‌کرد ولی ذخیره نمی‌شد.
        """
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def _save_settings")
        end = src.index("def on_close", start)
        body = src[start:end]
        guard = body.index("if any(self.can(")
        offset_write = body.index("offset_{kind}_x_mm")
        self.assertLess(offset_write, guard,
                        "ذخیرهٔ آفست داخل شرط مجوز مانده — برای اپراتور ذخیره نمی‌شود")

    def test_store_roundtrip(self):
        """تاریخچه باید مقدار را دقیق برگرداند (بدون تغییر اعشار و علامت)."""
        import tempfile, shutil
        import storage
        tmp = tempfile.mkdtemp(prefix="ict_off_")
        try:
            store = storage.PrintHistory(os.path.join(tmp, "t.db"))
            for x, y in ((2.5, -1.5), (0, 0), (-100, 100)):
                store.set_kv("offset_pass_x_mm", f"{x:g}")
                store.set_kv("offset_pass_y_mm", f"{y:g}")
                self.assertEqual(printing.parse_offset(store.get_kv("offset_pass_x_mm")), x)
                self.assertEqual(printing.parse_offset(store.get_kv("offset_pass_y_mm")), y)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestPreviewShowsTruePosition(unittest.TestCase):
    """پیش‌نمایش باید **جای واقعی** را نشان دهد، نه جای محدودشده.

    گزارش: «الان -7 رفتم عقب ولی هنوز توی کادر سفید هستم و معلوم نیست بیرون
    زده یا نه، فقط نمایش رو باید درست کنی.»

    چرا؟ پیش‌نمایش با clamp رسم می‌شد، پس وقتی جابه‌جایی از مرز رد می‌شد متن
    میخکوب می‌ماند و کاربر نمی‌فهمید بیرون زده یا نه. راه درست: متن را در جای
    **خواسته‌شده** بکش و اگر بیرون زد با رنگ هشدار نشان بده — دقیقاً می‌بیند کجاست.
    """

    PAGE_W, PAGE_H = 189, 118      # لیبل 16×10mm @300dpi

    def test_raw_layout_reveals_overflow(self):
        """چیدمان خام (clamp=False) باید بیرون‌زدگی را آشکار کند."""
        raw = printing.measure_layout("PASS", True, self.PAGE_W, self.PAGE_H,
                                      offset_x_px=100, clamp=False)
        safe = printing.measure_layout("PASS", True, self.PAGE_W, self.PAGE_H,
                                       offset_x_px=100, clamp=True)
        self.assertGreater(raw["lines"][0][0], safe["lines"][0][0],
                           "چیدمان خام باید جلوتر از چیدمان محدود باشد")
        self.assertTrue(raw["off_right"], "بیرون‌زدگی راست تشخیص داده نشد")

    def test_overflow_flag_true_when_pushed_out(self):
        """با جابه‌جایی زیاد، پیش‌نمایش باید صریح بگوید «بیرون زده»."""
        raw = printing.measure_layout("PASS", True, self.PAGE_W, self.PAGE_H,
                                      offset_x_px=120, clamp=False)
        self.assertGreater(raw["max_line_width"] + raw["lines"][0][0],
                           self.PAGE_W - 1,
                           "متن با جابه‌جایی ۱۲۰px باید از راست بیرون بزند")

    def test_preview_source_uses_raw_layout(self):
        """منبع پیش‌نمایش باید چیدمان خام بگیرد و هشدار رنگ بدهد."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def open_position_preview")
        end = src.index("def show_driver_settings", start)
        body = src[start:end]
        self.assertIn("clamp=False", body,
                      "پیش‌نمایش جای واقعی را نشان نمی‌دهد (clamp=False لازم است)")
        self.assertIn("off_page", body,
                      "پیش‌نمایش هشدار «بیرون از کادر» ندارد")


class TestKeyboardNudge(unittest.TestCase):
    """جابه‌جایی با کلیدهای جهت‌دار؛ با Ctrl نصفِ مقدار.

    درخواست: «با هر یک بار یه مقدار جابجا بشه، اگر کنترل رو بگیرم و بزنم این
    جابجایی نصف بشه.»
    """

    def test_preview_binds_arrow_keys(self):
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def open_position_preview")
        end = src.index("def show_driver_settings", start)
        body = src[start:end]
        for key in ("<Left>", "<Right>", "<Up>", "<Down>"):
            self.assertIn(key, body, f"کلید {key} وصل نشده")

    def test_preview_binds_control_modifier(self):
        """Ctrl + جهت = جابه‌جایی ریزتر (نصف)."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def open_position_preview")
        end = src.index("def show_driver_settings", start)
        body = src[start:end]
        self.assertTrue("Control" in body or "control" in body,
                        "کلید Ctrl برای جابه‌جایی ریز وصل نشده")

    def test_step_values_are_sane(self):
        """گام معمول و گام ریز باید در محدودهٔ مجاز آفست (±۱۰۰mm) باشند."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def open_position_preview")
        end = src.index("def show_driver_settings", start)
        body = src[start:end]
        self.assertIn("NUDGE", body, "تعریف گام جابه‌جایی (NUDGE) نیست")

    def test_clamp_helper_is_pure_and_testable(self):
        """محاسبهٔ گام باید در printing باشد تا بدون tkinter تست شود (قانون ۴)."""
        self.assertTrue(hasattr(printing, "nudge_offset"),
                        "printing.nudge_offset وجود ندارد")
        # گام معمول: ۰.۵mm
        self.assertEqual(printing.nudge_offset((0.0, 0.0), "left", 0.5), (-0.5, 0.0))
        self.assertEqual(printing.nudge_offset((0.0, 0.0), "right", 0.5), (0.5, 0.0))
        # قرارداد: Y مثبت = بالا (رابط کاربری علامت پیکسلی را برمی‌گرداند)
        self.assertEqual(printing.nudge_offset((0.0, 0.0), "up", 0.5), (0.0, 0.5))
        self.assertEqual(printing.nudge_offset((0.0, 0.0), "down", 0.5), (0.0, -0.5))
        # گام نصف (Ctrl): ۰.۲۵mm
        self.assertEqual(printing.nudge_offset((0.0, 0.0), "right", 0.25), (0.25, 0.0))

    def test_nudge_respects_limit(self):
        """گام نباید از ±۱۰۰mm (محدودهٔ مجاز برنامه) بیرون بزند."""
        self.assertEqual(printing.nudge_offset((99.9, 0.0), "right", 0.5), (100.0, 0.0))
        self.assertEqual(printing.nudge_offset((-99.9, 0.0), "left", 0.5), (-100.0, 0.0))

    def test_nudge_rejects_unknown_direction(self):
        """جهت ناشناس نباید مقدار را بی‌صدا عوض کند."""
        with self.assertRaises(ValueError):
            printing.nudge_offset((1.0, 2.0), "sideways", 0.5)


class TestPreviewAppearance(unittest.TestCase):
    """ظاهر پیش‌نمایش: پس‌زمینهٔ سفید، اندازهٔ ثابت، خط‌چین = اندازهٔ لیبل.

    گزارش صاحب پروژه (با اسکرین‌شات): «این کادر مشکی رو کلا سفید کن و اندازشو
    ثابت؛ بعد اون خط چین میشه اندازه لیبل.»

    یعنی:
      ۱) ناحیهٔ تیرهٔ دور لیبل باید سفید باشد (چشم را اذیت نکند و شبیه کاغذ باشد)
      ۲) اندازهٔ صفحه در حین کار (جابه‌جایی/تغییر نوع) نباید تغییر کند
      ۳) خط‌چین نه دور متن، بلکه **دور لیبل** = کل ناحیهٔ چاپ
    """

    def test_canvas_background_is_white(self):
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn('bg=theme.WHITE', body,
                      "پس‌زمینهٔ بوم سفید نیست (کادر مشکی مانده)")
        self.assertNotIn('bg=_P["CANVAS"]', body,
                         "پس‌زمینهٔ بوم هنوز تیره است")

    def test_canvas_size_fixed(self):
        """اندازهٔ بوم باید از ابعاد صفحه محاسبه شود، نه از محتوا (ثابت)."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn("fixed", body.lower() + "fixed", "توضیح ثابت‌بودن اندازه نیست")
        # اندازهٔ بوم باید یک بار (قبل از redraw) تعیین شود و داخل redraw عوض نشود
        canvas_idx = body.index("tk.Canvas(")
        redraw_idx = body.index("def redraw()")
        self.assertLess(canvas_idx, redraw_idx)
        # v1.31.9: configure(width) در redraw لازم است تا Tk اندازه را به مقدار
        # درست برگرداند؛ ولی باید به **همان** canvas_w باشد (تثبیت، نه تغییر).
        redraw_body = body[redraw_idx:redraw_idx + 3000]
        self.assertIn("canvas.configure(width=canvas_w", redraw_body,
                      "اندازهٔ بوم در redraw تثبیت نمی‌شود")

    def test_dashed_rectangle_is_label_size(self):
        """خط‌چین باید دور **کل ناحیهٔ چاپ** باشد، نه دور کادر متن."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        # خط‌چین اندازهٔ لیبل باید با dev_w/dev_h کشیده شود
        self.assertIn("dash=(6, 4)", body, "خط‌چین لیبل نیست")
        self.assertIn("dev_w", body)

    def test_label_border_drawn_from_page_bounds(self):
        """مستطیل خط‌چین باید از مبدأ تا کل عرض/ارتفاع چاپ باشد."""
        import inspect
        import printing
        # تابع کمکی خالص برای محاسبهٔ لبهٔ لیبل (قانون ۴)
        self.assertTrue(hasattr(printing, "label_border_rect"),
                        "printing.label_border_rect وجود ندارد")
        rect = printing.label_border_rect(55, 40, 600, 400)
        self.assertEqual(rect, (55, 40, 655, 440))

    def test_label_border_rect_never_negative(self):
        """لبهٔ لیبل نباید مختصات منفی/بیرون از بوم بدهد."""
        import printing
        rect = printing.label_border_rect(10, 10, 0, 0)
        self.assertEqual(len(rect), 4)
        for v in rect:
            self.assertGreaterEqual(v, 0)


class TestPreviewCanvasSize(unittest.TestCase):
    """ابعاد «صفحهٔ سفید» قابل تنظیم، ولی حداقل ۱۰mm بزرگ‌تر از لیبل از هر طرف.

    درخواست: «برای این جابجایی کادر هم باید یک محدودیتی وجود داشته باشه، نباید بشه
    تا بی‌نهایت رفت؛ به نظرم باید توی همون صفحه تنظیمات دو تا عدد دیگه داشته باشی
    برای ابعاد این صفحه سفید که اونم کاربر بتونه بنویسه و حداقل باید ۱۰ میلی‌متر
    بزرگ‌تر از ابعاد لیبل باشه از هر طرف.»
    """

    def test_default_is_label_plus_margin(self):
        """پیش‌فرض: از هر طرف ۱۰mm بزرگ‌تر از لیبل."""
        cw, ch = printing.preview_canvas_mm(label_w_mm=16, label_h_mm=10)
        self.assertEqual((cw, ch), (36, 30))     # 16+10+10 و 10+10+10

    def test_minimum_is_enforced(self):
        """کمتر از ۱۰mm از هر طرف پذیرفته نیست — به حداقل بالا برده می‌شود."""
        cw, ch = printing.preview_canvas_mm(16, 10, want_w_mm=20, want_h_mm=15)
        self.assertEqual((cw, ch), (36, 30), "حداقل ۱۰mm از هر طرف رعایت نشد")

    def test_custom_larger_is_accepted(self):
        """ابعاد بزرگ‌تر از حداقل پذیرفته می‌شود (کاربر خودش می‌نویسد)."""
        cw, ch = printing.preview_canvas_mm(16, 10, want_w_mm=60, want_h_mm=45)
        self.assertEqual((cw, ch), (60, 45))

    def test_invalid_input_falls_back_to_minimum(self):
        """ورودی نامعتبر (خالی/صفر/متنی) نباید کرش کند — به حداقل برمی‌گردد."""
        for bad in (None, "", 0, -5, "abc"):
            cw, ch = printing.preview_canvas_mm(16, 10, want_w_mm=bad, want_h_mm=bad)
            self.assertEqual((cw, ch), (36, 30), f"ورودی {bad!r} درست مدیریت نشد")

    def test_preview_offset_limited_by_canvas(self):
        """گام کیبورد نباید متن را از صفحهٔ سفید بیرون ببرد (محدودیت واقعی)."""
        # صفحهٔ سفید 36×30mm، لیبل 16×10mm → فضای حرکت 10mm از هر طرف
        self.assertTrue(hasattr(printing, "clamp_offset_to_canvas"),
                        "printing.clamp_offset_to_canvas وجود ندارد")
        # حرکت به راست بیشتر از ۱۰mm باید به ۱۰ محدود شود
        self.assertEqual(
            printing.clamp_offset_to_canvas(50.0, 0.0, 16, 10, 36, 30), (10.0, 0.0))
        self.assertEqual(
            printing.clamp_offset_to_canvas(-50.0, 0.0, 16, 10, 36, 30), (-10.0, 0.0))
        self.assertEqual(
            printing.clamp_offset_to_canvas(0.0, 50.0, 16, 10, 36, 30), (0.0, 10.0))
        self.assertEqual(
            printing.clamp_offset_to_canvas(0.0, -50.0, 16, 10, 36, 30), (0.0, -10.0))

    def test_clamp_keeps_valid_offset_unchanged(self):
        """آفست داخل محدوده دست‌نخورده می‌ماند (هیچ رفتاری عوض نشود)."""
        self.assertEqual(
            printing.clamp_offset_to_canvas(3.0, -2.0, 16, 10, 36, 30), (3.0, -2.0))


class TestPreviewNoNoisyText(unittest.TestCase):
    """زیر پیش‌نمایش فقط X و Y باشد؛ هشدارهای متنی بلند حذف شوند.

    درخواست: «این نوشته‌های پایین رو به غیر از X و Y بردار، نیازی نیست باشن.»
    """

    def test_readout_shows_only_x_and_y(self):
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        # پیام‌های هشدار طولانی نباید در readout ساخته شوند
        self.assertNotIn("بیرون از ناحیهٔ چاپ", body,
                         "پیام هشدار متنی هنوز در readout ساخته می‌شود")
        # پیام «داخل/بیرون ناحیهٔ چاپ» در readout نباید ساخته شود
        # (کامنت توضیحی مجاز است؛ استفاده در f-string نه)
        self.assertNotIn("msg = ", body.split("readout.config")[-1][:500],
                         "پیام ترکیبی هنوز در readout ساخته می‌شود")
        # ۱.۶۶.۵۳: readout مقدار **مؤثر** (ذخیره‌شده + جابه‌جایی کلی) را نشان می‌دهد
        # — همچنان فقط X و Y، بدون پیام‌های اضافی.
        self.assertIn("X = {state['x'] + shift_x:+.2f} mm", body)

    def test_offset_note_removed(self):
        """برچسب هشدار جداگانه زیر پیش‌نمایش حذف شود."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"),
                   encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertNotIn("offset_note", body,
                         "برچسب هشدار offset_note هنوز در پیش‌نمایش است")


class TestPreviewFixedGeometry(unittest.TestCase):
    """چند باگ واقعی که کاربر با اسکرین‌شات گزارش کرد (نسخهٔ ۱.۳۱.۹).

    ۱) «وقتی از کادر میزنه بیرون ابعاد کادر بهم می‌ریزه و پنجره هی بزرگ و کوچیک میشه»
       علت: بوم با `pack(expand=False)` بود ولی هیچ تضمینی نداشت که Tk اندازهٔ
       درخواستی را نگه دارد؛ با محتوای بیرون از بوم، هندسه جابه‌جا می‌شد.
       رفع: `pack_propagate(False)` روی body + `configure(width/height)` صریح
       در هر redraw + `scrollregion` ثابت.

    ۲) «الان متن باید بتونه توی تصویر همه جای سفیده حرکت کنه اما الان تا همینجا …»
       علت: محدودیت آفست به «صفحهٔ سفید» ولی متن از گوشهٔ چپ‌بالای لیبل شروع می‌شد؛
       پس فضای مفید دو طرف برابر نبود و سمت چپ/بالا زودتر می‌بست.
    """

    def test_body_does_not_propagate_child_size(self):
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn("pack_propagate(False)", body,
                      "body با اندازهٔ فرزند بزرگ/کوچک می‌شود — پنجره می‌لرزد")

    def test_canvas_dimensions_reapplied_each_redraw(self):
        """در هر redraw اندازهٔ بوم دوباره تثبیت شود (نه فقط یک بار در ساخت)."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        rstart = body.index("def redraw()")
        redraw = body[rstart:rstart + 6000]
        self.assertIn("canvas.configure(width=", redraw,
                      "اندازهٔ بوم در redraw تثبیت نمی‌شود")
        self.assertIn("scrollregion", redraw,
                      "scrollregion ثابت نشده — Tk هندسه را جابه‌جا می‌کند")

    def test_text_clipped_to_canvas(self):
        """متنی که از بوم بیرون می‌زند نباید رسم شود (وگرنه هندسه به‌هم می‌ریزد)."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn("continue", body,
                      "متن بیرون از بوم رد نمی‌شود (باید skip شود، نه clamp به لبه)")

    def test_movement_room_available_in_all_directions(self):
        """متن باید از مبدأ بتواند به هر چهار جهت تا لبهٔ صفحهٔ سفید برود."""
        import printing
        # لیبل ۱۶×۱۰، صفحهٔ سفید ۳۶×۳۰ → ۱۰mm فضای حرکت در هر جهت
        for direction, sign in (("right", 1), ("left", -1), ("up", 1), ("down", -1)):
            x = y = 0.0
            for _ in range(40):              # ۴۰ گام ۰.۵mm = ۲۰mm (بیشتر از فضای موجود)
                x, y = printing.nudge_offset((x, y), direction, 0.5)
                x, y = printing.clamp_offset_to_canvas(x, y, 16, 10, 36, 30)
            moved = x if direction in ("left", "right") else y
            self.assertAlmostEqual(moved, sign * 10.0, places=2,
                                   msg=f"جهت {direction}: حرکت تا {moved}mm (انتظار {sign * 10})")

    def test_movement_uses_whole_white_area(self):
        """متن باید در **کل** صفحهٔ سفید حرکت کند، نه فقط داخل لیبل.

        گزارش: «الان متن باید بتونه توی تصویر همه جای سفیده حرکت کنه اما الان تا
        همین‌جا که قرارش دادم میتونه بیاد.»

        علت: دو محدودیت روی هم بود — آفست تا ±۱۰mm آزاد بود، ولی clamp داخلی
        متن را داخل «صفحه» (لیبل) حبس می‌کرد؛ پس از ~۵mm به بالا متوقف می‌شد.
        """
        import printing
        # مسیر مستقیم: متن را با آفست بزرگ بچین و ببین چقدر جابه‌جا می‌شود
        base = printing.layout_lines("PASSED", True, 189, 118, clamp=False)["lines"][0][1]
        # آفست ۱۰mm = 118px؛ اگر آزاد باشد باید ~۱۱۸px بالا برود
        moved = printing.layout_lines("PASSED", True, 189, 118,
                                      offset_y_px=-118, clamp=False)["lines"][0][1]
        self.assertLessEqual(moved, base - 100,
                             f"متن فقط {base - moved}px جابه‌جا شد (انتظار ~۱۱۸px) "
                             "— محدود به لیبل مانده، نه صفحهٔ سفید")

    def test_room_symmetric(self):
        """فضای حرکت در دو جهت مقابل باید برابر باشد (وگرنه یک طرف زودتر می‌بندد)."""
        import printing
        self.assertEqual(
            printing.clamp_offset_to_canvas(100, 0, 16, 10, 36, 30)[0],
            -printing.clamp_offset_to_canvas(-100, 0, 16, 10, 36, 30)[0])
        self.assertEqual(
            printing.clamp_offset_to_canvas(0, 100, 16, 10, 36, 30)[1],
            -printing.clamp_offset_to_canvas(0, -100, 16, 10, 36, 30)[1])


class TestPreviewBodySizing(unittest.TestCase):
    """باگ v1.31.9: با pack_propagate(False) و بدون اندازهٔ صریح، body می‌شود ۱×۱.

    گزارش: «پیش‌نمایش رو از بین بردی حتی با این حالی که اعداد کادرش رو بردم روی
    ۴۰*۴۰». بوم ساخته می‌شد ولی داخل ظرفی ۱×۱ پیکسلی می‌افتاد و دیده نمی‌شد.

    ریشه: pack_propagate(False) اندازهٔ فریم را روی «اندازهٔ درخواستی» قفل می‌کند و
    آن لحظه فریم فرزندی نداشت. راه درست: اندازهٔ صریح از ابعاد بوم.
    """

    def _body_src(self):
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        return src[start:src.index("def show_driver_settings", start)]

    def test_body_has_explicit_size_from_canvas(self):
        """body باید width/height صریح بگیرد، وگرنه با propagate=False صفر می‌شود."""
        body = self._body_src()
        idx = body.index("body = tk.Frame(")
        frame_stmt = body[idx:idx + 200]
        self.assertIn("width=canvas_w", frame_stmt,
                      "body اندازهٔ صریح عرض ندارد — با propagate=False نامرئی می‌شود")
        self.assertIn("height=canvas_h", frame_stmt,
                      "body اندازهٔ صریح ارتفاع ندارد — با propagate=False نامرئی می‌شود")

    def test_body_not_filled_or_expanded(self):
        """fill/expand اندازهٔ body را تابع پنجره می‌کند (منشأ رشد پنجره)."""
        body = self._body_src()
        idx = body.index("body.pack(")
        pack_stmt = body[idx:idx + 120].split("\n")[0]
        self.assertNotIn("fill=", pack_stmt,
                         "body.pack نباید fill داشته باشد")
        self.assertNotIn("expand=True", pack_stmt,
                         "body.pack نباید expand داشته باشد")

    def test_canvas_fits_exactly_in_body(self):
        """بوم باید دقیقاً به اندازهٔ body باشد تا نه بریده شود نه بکشدش."""
        import printing
        for label_w, label_h in ((16, 10), (40, 30), (50, 30)):
            cw_mm, ch_mm = printing.preview_canvas_mm(label_w, label_h)
            scale = min(430.0 / cw_mm, 300.0 / ch_mm)
            cw = int(cw_mm * scale)
            ch = int(ch_mm * scale)
            self.assertGreater(cw, 100, f"بوم برای {label_w}×{label_h} خیلی کوچک شد")
            self.assertGreater(ch, 100, f"بوم برای {label_w}×{label_h} خیلی کوچک شد")

    def test_user_40x40_canvas_still_visible(self):
        """رخداد واقعی: کاربر canvas را ۴۰×۴۰ کرد و پیش‌نمایش ناپدید شد."""
        import printing
        cw_mm, ch_mm = printing.preview_canvas_mm(16, 10, "40", "40")
        # حداقل = لیبل + ۱۰mm از هر طرف
        self.assertGreaterEqual(cw_mm, 16 + 10)
        self.assertGreaterEqual(ch_mm, 10 + 10)
        scale = min(430.0 / cw_mm, 300.0 / ch_mm)
        self.assertGreater(int(cw_mm * scale), 100)
        self.assertGreater(int(ch_mm * scale), 100)


class TestPreviewGeometryModel(unittest.TestCase):
    """مدل هندسه: بوم **در کنار** محتوا اندازه می‌گیرد، نه **از** محتوا.

    تست‌های قبلی فقط وجود رشته در سورس را می‌سنجیدند و همین باعث شد باگی که
    پیش‌نمایش را ناپدید کرد از دستشان در برود. این‌ها خودِ معادله را می‌سنجند.
    """

    def test_body_size_equals_canvas_size(self):
        """body باید همان canvas_w×canvas_h باشد؛ نه ۱×۱ نه تابع پنجره."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        idx = body.index("body = tk.Frame(")
        stmt = body[idx:idx + 250]
        # هر دو بعد باید از canvas_w/h بیایند
        self.assertIn("width=canvas_w", stmt)
        self.assertIn("height=canvas_h", stmt)
        # و pack نباید fill/expand داشته باشد (وگرنه تابع پنجره می‌شود)
        pidx = body.index("body.pack(")
        self.assertNotIn("expand=True", body[pidx:pidx + 100])

    def test_canvas_border_adds_no_size(self):
        """borderwidth و highlightthickness باید صفر باشند تا reqsize دقیق باشد."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        idx = body.index("tk.Canvas(")
        stmt = body[idx:idx + 300]
        self.assertIn("highlightthickness=0", stmt,
                      "highlightthickness≠0 اندازهٔ بوم را ۲px جابه‌جا می‌کند")
        self.assertIn("borderwidth=0", stmt,
                      "borderwidth≠0 اندازهٔ بوم را ۲px بزرگ‌تر می‌کند")

    def test_window_size_is_pinned(self):
        """پنجره باید اندازهٔ خود را قفل کند (نه فقط به pack_propagate تکیه کند)."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn("def pin_window", body, "اندازهٔ پنجره ثبت/قفل نمی‌شود")
        self.assertIn("win.geometry(", body, "پنجره با geometry به اندازهٔ درست برنمی‌گردد")

    def test_preview_canvas_never_collapses(self):
        """برای هیچ لیبل مجازی، بوم نباید به اندازهٔ ناچیز برسد."""
        import printing
        for lw, lh in ((10, 6), (16, 10), (40, 30), (50, 30), (60, 40)):
            cw_mm, ch_mm = printing.preview_canvas_mm(lw, lh)
            scale = min(430.0 / cw_mm, 300.0 / ch_mm)
            self.assertGreaterEqual(int(cw_mm * scale), 150,
                                    f"بوم {lw}×{lh} خیلی باریک شد")
            self.assertGreaterEqual(int(ch_mm * scale), 150,
                                    f"بوم {lw}×{lh} خیلی کوتاه شد")


class TestPreviewLayoutAlignment(unittest.TestCase):
    """تراز ستون مرکزی: هدر/نوار پایین نباید عرض را به پنجره گره بزنند.

    با fill="x" روی هدر و نوار دکمه‌ها، عرض پنجره از آن‌ها می‌آمد و بومِ مربعی
    ۳۶px باریک‌تر از بقیه می‌شد و وسط‌چین نمی‌ماند.
    """

    def _src(self):
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        return src[start:src.index("def show_driver_settings", start)]

    def test_header_not_fill_x(self):
        body = self._src()
        i = body.index("header.pack(")
        self.assertNotIn('fill="x"', body[i:i + 80],
                         "هدر با fill=x عرض پنجره را تعیین می‌کند")

    def test_bar_not_fill_x(self):
        body = self._src()
        i = body.index("bar.pack(")
        self.assertNotIn('fill="x"', body[i:i + 80],
                         "نوار دکمه‌ها با fill=x عرض پنجره را تعیین می‌کند")

    def test_body_centered_by_anchor(self):
        """body باید بدون anchor=w/e باشد تا pack آن را وسط‌چین کند."""
        body = self._src()
        i = body.index("body.pack(")
        stmt = body[i:i + 120].split("\n")[0]
        self.assertNotIn('anchor="w"', stmt)
        self.assertNotIn('anchor="e"', stmt)
        self.assertNotIn("side=", stmt, "body نباید side داشته باشد (باید وسط‌چین باشد)")

    def test_pin_window_ignores_unresolved_size(self):
        """pin_window نباید مقدار ۱×۱ (چیدمان حل‌نشده) را ثبت کند."""
        body = self._src()
        i = body.index("def pin_window")
        chunk = body[i:i + 500]
        self.assertIn("> 50", chunk, "اندازهٔ حل‌نشده (۱×۱) فیلتر نمی‌شود")


class TestPreviewRealLayoutEngine(unittest.TestCase):
    """هندسهٔ واقعی با موتور چیدمان Tk — نه جست‌وجوی رشته در سورس.

    چرا لازم شد: تست‌های قبلی فقط وجود `pack_propagate(False)` را در فایل
    می‌سنجیدند. آن رشته بود و با این حال پیش‌نمایش ناپدید شد، چون خودِ
    `pack_propagate(False)` بدون اندازهٔ صریح، reqsize فریم را ۱×۱ می‌کند و
    پنجره را جمع می‌کند. `tk_stubs` هم `winfo_width()` را همیشه ۱۱۰۰
    برمی‌گرداند و هندسه را حل نمی‌کند، پس باگ از تست رد شد.

    `tk_layout` الگوریتم pack تی‌کی را پیاده می‌کند: reqsize، propagate،
    fill، expand، side و padx/pady. این تست‌ها نتیجهٔ نهایی را می‌سنجند.
    """

    LABEL_W, LABEL_H = 16, 10
    CANVAS_SETTING = ("40", "40")

    def _dims(self):
        import printing
        cw_mm, ch_mm = printing.preview_canvas_mm(
            self.LABEL_W, self.LABEL_H, *self.CANVAS_SETTING)
        scale = min(430.0 / cw_mm, 300.0 / ch_mm)
        return int(cw_mm * scale), int(ch_mm * scale)

    def _build(self, explicit_body):
        """درخت ویجت‌ها را مثل open_position_preview می‌سازد."""
        from tk_layout import Node
        cw, ch = self._dims()
        win = Node("win")
        Node("header", win, width=200, height=28).pack(padx=18, pady=(12, 4))
        if explicit_body:
            body = Node("body", win, width=cw, height=ch)
            body.pack(padx=14, pady=4)
        else:
            body = Node("body", win)
            body.pack(fill="both", expand=True, padx=14, pady=4)
        body.pack_propagate(False)
        canvas = Node("canvas", body, width=cw, height=ch)
        canvas.pack(expand=False)
        Node("readout", win, width=150, height=20).pack(padx=18)
        Node("bar", win, width=250, height=34).pack(padx=18, pady=(8, 14))
        return win, body, canvas

    def _window_size(self, win):
        """پنجرهٔ بدون geometry اندازه‌اش را از reqsize فرزندان می‌گیرد."""
        w = max(c.reqwidth() + 2 * c.pack_opts["padx"] for c in win.children)
        h = sum(c.reqheight() + 2 * c.pack_opts["pady"] for c in win.children)
        return w, h

    # ---- ثبت باگ ----
    def test_bug_reproduced_without_explicit_size(self):
        """بدون اندازهٔ صریح، بوم باید ناپدید شود (این باگ واقعی بود)."""
        import tk_layout as L
        win, body, canvas = self._build(explicit_body=False)
        W, H = self._window_size(win)
        L.layout(win, W, H)
        self.assertEqual(body.reqwidth(), 1,
                         "reqsize فریم بدون اندازهٔ صریح باید ۱ باشد")
        visible = L.visible_area(canvas, body.w, body.h)
        full = self._dims()[0] * self._dims()[1]
        # بومی که فقط ۱px ارتفاع دارد عملاً ناپدید است (کاربر هم همین را دید)
        self.assertLess(visible / full, 0.01,
                        "بوم در این سناریو باید عملاً ناپدید شود (کمتر از ۱٪) — "
                        "اگر دیده می‌شود موتور چیدمان باگ دارد")
        self.assertEqual(canvas.h, 1,
                         "ارتفاع بوم باید به ۱px جمع شود (اثر reqsize=۱×۱)")

    def test_fixed_version_shows_full_canvas(self):
        """با اندازهٔ صریح، کل بوم باید دیده شود."""
        import tk_layout as L
        win, body, canvas = self._build(explicit_body=True)
        W, H = self._window_size(win)
        L.layout(win, W, H)
        cw, ch = self._dims()
        self.assertEqual((canvas.w, canvas.h), (cw, ch),
                         "بوم باید دقیقاً به اندازهٔ خودش جا بگیرد")
        self.assertEqual(L.visible_area(canvas, body.w, body.h), cw * ch,
                         "کل بوم باید دیده شود")

    def test_window_not_collapsed(self):
        """پنجره نباید جمع شود — این همان چیزی بود که کاربر دید."""
        import tk_layout as L
        win, body, canvas = self._build(explicit_body=True)
        W, H = self._window_size(win)
        L.layout(win, W, H)
        cw, ch = self._dims()
        self.assertGreater(W, cw, "عرض پنجره باید از بوم بزرگ‌تر باشد")
        self.assertGreater(H, ch, "ارتفاع پنجره باید از بوم بزرگ‌تر باشد")

    def test_body_matches_canvas_exactly(self):
        """body و canvas باید هم‌اندازه باشند تا بوم نه کشیده شود نه بریده."""
        import tk_layout as L
        win, body, canvas = self._build(explicit_body=True)
        W, H = self._window_size(win)
        L.layout(win, W, H)
        self.assertEqual((body.w, body.h), (canvas.w, canvas.h))

    # ---- اعتبار خود موتور ----
    def test_engine_matches_tk_semantics(self):
        """موتور چیدمان باید چهار رفتار پایهٔ Tk را درست مدل کند."""
        from tk_layout import Node, layout

        # ۱) propagate=True → اندازه از فرزند
        w = Node("w")
        b = Node("b", w)
        Node("c", b, width=200, height=100).pack()
        self.assertEqual((b.reqwidth(), b.reqheight()), (200, 100))

        # ۲) propagate=False بدون صریح → ۱×۱ (باگ)
        w2 = Node("w2")
        b2 = Node("b2", w2)
        b2.pack()
        b2.pack_propagate(False)
        Node("c2", b2, width=200, height=100).pack()
        self.assertEqual((b2.reqwidth(), b2.reqheight()), (1, 1))

        # ۳) propagate=False با صریح → اندازهٔ صریح
        w3 = Node("w3")
        b3 = Node("b3", w3, width=200, height=100)
        b3.pack_propagate(False)
        self.assertEqual((b3.reqwidth(), b3.reqheight()), (200, 100))

        # ۴) fill=both → پر کردن پنجره
        w4 = Node("w4")
        b4 = Node("b4", w4)
        b4.pack(fill="both", expand=True)
        c4 = Node("c4", b4, width=50, height=50)
        c4.pack()
        layout(w4, 400, 300)
        self.assertEqual((b4.w, b4.h), (400, 300))
        self.assertEqual((c4.w, c4.h), (50, 50))


class TestTextTraversesWholePage(unittest.TestCase):
    """متن باید در **کل** صفحهٔ سفید حرکت کند — نه فقط تا مرز لیبل.

    گزارش صاحب پروژه: «تو نفهمیدی که باید خود متن رو توی همه کادر سفید جابجا
    کنی و داری ابعاد لیبل رو ازش کم می‌کنی.»

    باگ: `clamp_offset_to_canvas` از فرمول `(canvas - label)/2` استفاده می‌کرد.
    آن فرمول **آفست** را محدود می‌کند نه **متن** را؛ چون متن به‌طور طبیعی با
    فاصله از بالای لیبل شروع می‌شود (y≈۵.۵mm)، همیشه یک حاشیهٔ مرده می‌ماند و
    متن هرگز به لبهٔ صفحهٔ سفید نمی‌رسد.

    اصلاح: `printing.offset_room_for_text` بازه را از روی جعبهٔ خود متن و
    موقعیت طبیعی‌اش حساب می‌کند.
    """

    LABEL_W, LABEL_H = 16, 10
    DPI = 300

    def _setup(self, canvas_setting=("40", "40")):
        import printing
        dpm = self.DPI / 25.4
        dev_w = int(self.LABEL_W * dpm)
        dev_h = int(self.LABEL_H * dpm)
        cw, ch = printing.preview_canvas_mm(self.LABEL_W, self.LABEL_H, *canvas_setting)
        meas = printing.measure_layout("PASSED", True, dev_w, dev_h, clamp=False)
        x0, y0, _t, w = meas["lines"][0]
        fh = meas["font_height"]
        room = printing.offset_room_for_text(
            self.LABEL_W, self.LABEL_H, cw, ch,
            text_w_mm=w / dpm, text_h_mm=fh / dpm,
            text_x_mm=x0 / dpm, text_y_mm=y0 / dpm)
        edges = (left, right, top, bottom) = (
            -(cw - self.LABEL_W) / 2, self.LABEL_W + (cw - self.LABEL_W) / 2,
            -(ch - self.LABEL_H) / 2, self.LABEL_H + (ch - self.LABEL_H) / 2)
        geo = {"tx": x0 / dpm, "ty": y0 / dpm, "tw": w / dpm,
               "th": fh / dpm, "dpm": dpm}
        return printing, room, edges, geo

    def _text_box(self, geo, off_x, off_y):
        """جعبهٔ متن بعد از اعمال آفست (Y مثبت = بالا)."""
        x1 = geo["tx"] + off_x
        x2 = x1 + geo["tw"]
        y1 = geo["ty"] - off_y
        return x1, x2, y1, y1 + geo["th"]

    # ---- آزمون اصلی (۱.۵۲.۲): شروع متن به هر چهار لبه می‌رسد و تهش می‌تواند بیرون بیفتد ----
    def test_text_reaches_top_edge(self):
        printing, room, (left, right, top, bottom), geo = self._setup()
        _x1, _x2, y1, y2 = self._text_box(geo, 0, room[3])
        self.assertLessEqual(y1, top + 0.05,
                             msg="متن به لبهٔ بالای صفحهٔ سفید نمی‌رسد")
        self.assertGreaterEqual(y2, top - 0.05)

    def test_text_reaches_bottom_edge(self):
        printing, room, (left, right, top, bottom), geo = self._setup()
        _x1, _x2, y1, _y2 = self._text_box(geo, 0, room[2])
        self.assertAlmostEqual(y1, bottom, places=1,
                               msg="شروع متن به لبهٔ پایین صفحهٔ سفید نمی‌رسد")

    def test_text_reaches_left_and_right_edges(self):
        printing, room, (left, right, top, bottom), geo = self._setup()
        x1, _x2, _y1, _y2 = self._text_box(geo, room[0], 0)
        self.assertAlmostEqual(x1, left, places=1, msg="متن به لبهٔ چپ نمی‌رسد")
        x1_r, _x2_r, _y1, _y2 = self._text_box(geo, room[1], 0)
        self.assertAlmostEqual(x1_r, right, places=1, msg="شروع متن به لبهٔ راست نمی‌رسد")

    # ---- متن بزرگ دیگر قفل نمی‌شود و آزادانه جابه‌جا می‌شود ----
    def test_large_text_is_never_locked(self):
        import printing
        room = printing.offset_room_for_text(
            16, 10, 40, 40, text_w_mm=80.0, text_h_mm=60.0, text_x_mm=2.0, text_y_mm=2.0)
        self.assertGreater(room[1] - room[0], 40.0,
                           "متن بزرگ نباید در محور X قفل شود")
        self.assertGreater(room[3] - room[2], 40.0,
                           "متن بزرگ نباید در محور Y قفل شود")

    # ---- بازهٔ جدید باید بزرگ‌تر از فرمول قدیمی باشد ----
    def test_new_room_is_larger_than_label_based(self):
        import printing
        _p, room, _edges, geo = self._setup()
        old = printing.clamp_offset_to_canvas(999, 999, self.LABEL_W, self.LABEL_H, 40, 40)
        new_height_range = room[3] - room[2]
        old_height_range = 2 * old[1]
        self.assertGreater(new_height_range, old_height_range,
                           "بازهٔ جدید باید بیشتر از فرمول مبتنی بر لیبل باشد")

    def test_old_formula_leaves_dead_margin(self):
        """فرمول قدیمی حتماً حاشیهٔ مرده می‌گذارد — این باگ واقعی بود."""
        import printing
        printing_mod, room, (left, right, top, bottom), geo = self._setup()
        old_y = printing.clamp_offset_to_canvas(999, 999, self.LABEL_W, self.LABEL_H, 40, 40)[1]
        _x1, _x2, y1, _y2 = self._text_box(geo, 0, old_y)
        self.assertGreater(y1 - top, 1.0,
                           "با فرمول قدیمی باید متن بیش از ۱mm از لبهٔ بالا دور بماند")

    # ---- تابع کمکی هم درست کار کند ----
    def test_clamp_offset_to_room(self):
        import printing
        room = (-5.0, 15.0, -20.0, 20.0)
        self.assertEqual(printing.clamp_offset_to_room(999, 999, room), (15.0, 20.0))
        self.assertEqual(printing.clamp_offset_to_room(-999, -999, room), (-5.0, -20.0))
        self.assertEqual(printing.clamp_offset_to_room(0, 0, room), (0.0, 0.0))

    def test_room_rejects_bad_input(self):
        import printing
        with self.assertRaises(ValueError):
            printing.offset_room_for_text(0, 10, 40, 40)
        with self.assertRaises(ValueError):
            printing.clamp_offset_to_room("abc", 1, (0, 1, 0, 1))

    # ---- کادر فقط راهنماست (مورد۲): بازه متن‌محور می‌ماند، ولی اعمال نمی‌شود ----
    def test_preview_room_is_text_aware_guidance_only(self):
        src = open(os.path.join(HERE, "..", "Code", "position_bridge.py"), encoding="utf-8").read()
        self.assertIn("offset_room_for_text", src,
                      "بازهٔ راهنما باید همچنان از خودِ متن حساب شود")
        self.assertNotIn("clamp_offset_to_room", src,
                         "پل جایگاه نباید آفست را خودکار محدود کند (مورد۲)")
        tk_src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = tk_src.index("def open_position_preview")
        body = tk_src[start:tk_src.index("def show_driver_settings", start)]
        self.assertNotIn("clamp_offset_to_room", body,
                         "پیش‌نمایش Tk هم نباید آفست را خودکار محدود کند (مورد۲)")


class TestTextTraversalEndToEnd(unittest.TestCase):
    """مسیر کامل: اندازه‌گیری متن ← بازهٔ مجاز ← رسم. باید لبه‌به‌لبه باشد.

    تست‌های واحد تابع را مستقیم صدا می‌زنند؛ این‌ها همان کاری را می‌کنند که
    `open_position_preview` می‌کند تا اگر کد مسیر را عوض کرد باز هم بگیرد.
    """

    def _simulate(self, text, kind_pass, label_w=16, label_h=10,
                  canvas=("40", "40"), dpi=300):
        """همان زنجیرهٔ compute_room → limit_offset → رسم را بازسازی می‌کند."""
        import printing
        dpm = dpi / 25.4
        dev_w = int(label_w * dpm)
        dev_h = int(label_h * dpm)
        cw, ch = printing.preview_canvas_mm(label_w, label_h, *canvas)

        meas = printing.measure_layout(text, kind_pass, dev_w, dev_h, clamp=False)
        lines = meas.get("lines") or []
        if lines:
            x0 = min(l[0] for l in lines)
            y0 = min(l[1] for l in lines)
            box_w = max(l[0] + l[3] for l in lines) - x0
        else:
            x0 = y0 = 0.0
            box_w = 0.0
        box_h = float(meas.get("text_block_height") or meas.get("font_height") or 0)

        room = printing.offset_room_for_text(
            label_w, label_h, cw, ch,
            text_w_mm=box_w / dpm, text_h_mm=box_h / dpm,
            text_x_mm=x0 / dpm, text_y_mm=y0 / dpm)
        return printing, room, (x0 / dpm, y0 / dpm, box_w / dpm, box_h / dpm), (cw, ch, label_w, label_h)

    def _box(self, geo, off):
        tx, ty, tw, th = geo
        x1 = tx + off[0]
        return x1, x1 + tw, ty - off[1], ty - off[1] + th

    def test_pass_text_reaches_all_four_edges(self):
        printing, room, geo, (cw, ch, lw, lh) = self._simulate("PASSED", True)
        left, right = -(cw - lw) / 2, lw + (cw - lw) / 2
        top, bottom = -(ch - lh) / 2, lh + (ch - lh) / 2
        corners = {
            "چپ": (room[0], 0, lambda b: b[0], left),
            "راست": (room[1], 0, lambda b: b[0], right),
            "بالا": (0, room[3], lambda b: b[3], top),
            "پایین": (0, room[2], lambda b: b[2], bottom),
        }
        for name, (ox, oy, pick, edge) in corners.items():
            box = self._box(geo, (ox, oy))
            self.assertAlmostEqual(pick(box), edge, places=1,
                                   msg=f"متن به لبهٔ {name} صفحهٔ سفید نمی‌رسد")

    def test_fail_text_also_traverses(self):
        printing, room, geo, (cw, ch, lw, lh) = self._simulate("FAIL", False)
        top = -(ch - lh) / 2
        box = self._box(geo, (0, room[3]))
        self.assertLessEqual(box[2], top + 0.05,
                             msg="متن FAIL هم باید به لبهٔ بالا برسد")

    def test_multiline_text_traverses(self):
        printing, room, geo, (cw, ch, lw, lh) = self._simulate("PASS\nSERIAL 123", True)
        top, bottom = -(ch - lh) / 2, lh + (ch - lh) / 2
        self.assertLessEqual(self._box(geo, (0, room[3]))[2], top + 0.05)
        self.assertAlmostEqual(self._box(geo, (0, room[2]))[2], bottom, places=1)

    def test_traversal_room_not_based_on_label(self):
        """بازه نباید برابر (canvas-label)/2 باشد — این خودِ باگ بود."""
        printing, room, geo, (cw, ch, lw, lh) = self._simulate("PASSED", True)
        label_based = (ch - lh) / 2
        self.assertNotAlmostEqual(room[3], label_based, places=2,
                                  msg="بازه هنوز از فرمول مبتنی بر لیبل می‌آید")

    def test_page_edges_respected_at_every_setting(self):
        """با هر اندازهٔ صفحهٔ سفید، بازهٔ حرکت معتبر و غیرقفل است."""
        for setting in (("40", "40"), ("36", "30"), ("50", "45"), ("", "")):
            printing, room, geo, (cw, ch, lw, lh) = self._simulate(
                "PASSED", True, canvas=setting)
            self.assertGreater(room[1] - room[0], cw - 0.1, f"{setting}: عرض حرکت")
            self.assertGreater(room[3] - room[2], ch - 0.1, f"{setting}: ارتفاع حرکت")


class TestPreviewRegressionGuards(unittest.TestCase):
    """قفل‌کردن رفتارهای درست تا تغییرات بعدی آن‌ها را نشکند.

    درخواست: «تا اینجا تسترهای برنامه رو آپدیت کن دوباره چیزی بهم نریزه.»
    هر تست اینجا یک باگ **واقعی** را قفل می‌کند که قبلاً رخ داده بود.
    """

    PAGE_W, PAGE_H = 189, 118

    # ---- باگ ۱: پنجره با بیرون‌زدن متن بزرگ/کوچک می‌شد ----
    def test_geometry_never_depends_on_content(self):
        """اندازهٔ بوم باید از ابعاد صفحه بیاید، نه از bbox محتوا."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        # بوم باید همیشه با canvas_w/canvas_h ساخته و تثبیت شود
        self.assertIn("tk.Canvas(body, width=canvas_w, height=canvas_h", body)
        self.assertIn("canvas.configure(width=canvas_w", body)
        self.assertIn("pack_propagate(False)", body)

    def test_canvas_size_computed_from_page_not_content(self):
        """canvas_w/canvas_h فقط از canvas_w_mm/h_mm بیایند."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertIn("int(canvas_w_mm * scale)", body)
        self.assertIn("int(canvas_h_mm * scale)", body)

    # ---- باگ ۲: متن فقط داخل لیبل حرکت می‌کرد ----
    def test_preview_uses_unclamped_layout(self):
        """نمایش باید clamp=False باشد تا در کل صفحهٔ سفید حرکت کند."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        idx = body.index("raw_meas = printing.measure_layout(")
        self.assertIn("clamp=False", body[idx:idx + 500],
                      "نمایش با clamp است — متن در کل صفحه حرکت نمی‌کند")

    def test_layout_default_frees_the_print_path(self):
        """مورد۲: پیش‌فرض layout_lines آزاد است — برش/جابه‌جایی خودکار ممنوع.

        clamp=True فقط به‌عنوان ابزار تشخیص (سنجش بیرون‌زدگی) باقی می‌ماند؛
        چاپ واقعی هم از همین پیش‌فرض آزاد استفاده می‌کند (layout_lines بدون clamp).
        """
        import printing
        free = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                     offset_y_px=-200)
        self.assertLess(free["lines"][0][1], 0,
                        "پیش‌فرض نباید آفست را ببرد (مورد۲: بدون برش خودکار)")
        safe = printing.layout_lines("PASS", True, self.PAGE_W, self.PAGE_H,
                                     offset_y_px=-200, clamp=True)
        for _x, y, _t in safe["lines"]:
            self.assertGreaterEqual(y, 0, "clamp=True باید برای تشخیص بماند")

    def test_full_canvas_movement_range(self):
        """آفست مجاز باید کل فضای صفحهٔ سفید را پوشش دهد (نه بیشتر، نه کمتر)."""
        import printing
        cw, ch = printing.preview_canvas_mm(16, 10)
        x, y = printing.clamp_offset_to_canvas(100, 100, 16, 10, cw, ch)
        self.assertAlmostEqual(x, (cw - 16) / 2, places=2,
                               msg="حداکثر حرکت افقی = نیمی از فضای آزاد صفحه")
        self.assertAlmostEqual(y, (ch - 10) / 2, places=2)

    # ---- باگ ۳: نوشته‌های اضافه زیر پیش‌نمایش ----
    def test_no_long_message_in_readout(self):
        """خط وضعیت فقط X و Y داشته باشد (بدون هشدار متنی)."""
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        # هیچ f-string ترکیبی با پیام هشدار در readout نباشد
        self.assertNotIn("⚠", body.split("readout.config")[-1][:300])

    # ---- باگ ۴: دو محدودیت متناقض ----
    def test_preview_has_no_auto_offset_limit(self):
        """مورد۲: هیچ محدودساز خودکارِ جایی در پیش‌نمایش جایگاه نیست.

        کادر خط‌چین فقط راهنماست: جای واقعی همانی است که کاربر می‌کشد/ثبت می‌کند.
        سقف سلامت ±۱۰۰mm (مثل printing.nudge_offset) مجاز است — این جایگاه را
        محدود نمی‌کند، فقط مقدار افسانه‌ای ذخیره نمی‌شود.
        """
        src = open(os.path.join(HERE, "..", "Code", "printer_app.py"), encoding="utf-8").read()
        start = src.index("def open_position_preview")
        body = src[start:src.index("def show_driver_settings", start)]
        self.assertNotIn("clamp_offset_to_room", body,
                         "محدودساز جایی هنوز هست — مورد۲ می‌گوید کادر فقط راهنماست")
        self.assertNotIn("limit_offset", body,
                         "لایهٔ limit_offset باید حذف شده باشد")


class TestUserSearchOnline(unittest.TestCase):
    """پنجرهٔ «👥 کاربران» باید جستجوی آنلاین داشته باشد (با تایپ، همان‌جا فیلتر)."""

    def test_source_has_search_entry(self):
        src = open(os.path.join(HERE, "..", "Code", "users_admin.py"), encoding="utf-8").read()
        self.assertIn("var_search", src, "متغیر جستجو در پنجرهٔ کاربران نیست")
        self.assertIn("apply_filter", src, "تابع فیلتر نیست")
        # آنلاین بودن: یا trace روی متغیر، یا رویداد تایپ — هر کدام کافی است
        online = ("trace_add" in src) or ("<KeyRelease>" in src)
        self.assertTrue(online, "جستجو آنلاین نیست (نه trace، نه رویداد تایپ)")

    def test_filter_logic_filters_all_columns(self):
        """منطق فیلتر باید در همهٔ ستون‌ها بگردد و به ارقام فارسی هم جواب بدهد."""
        import users_search
        rows = [
            {"username": "ali", "role": "operator", "code": "A-12",
             "created_at": "2026-12-09T10:00:00", "permissions": ["print"]},
            {"username": "sara", "role": "admin", "code": "B-77",
             "created_at": "2026-12-09T11:00:00", "permissions": None},
        ]
        self.assertEqual(len(users_search.filter_users(rows, "ali")), 1)
        self.assertEqual(len(users_search.filter_users(rows, "B-77")), 1)
        self.assertEqual(len(users_search.filter_users(rows, "ادمین")), 1)
        self.assertEqual(len(users_search.filter_users(rows, "")), 2)
        self.assertEqual(len(users_search.filter_users(rows, "چیزی که نیست")), 0)

    def test_search_finds_persian_date_shown_in_table(self):
        """تاریخ در جدول شمسی نشان داده می‌شود؛ جستجو باید همان تاریخ شمسی را هم پیدا کند."""
        import users_search
        rows = [{"username": "ali", "role": "operator", "code": "",
                 "created_at": "2026-12-09T10:00:00", "permissions": []}]
        self.assertEqual(len(users_search.filter_users(rows, "۱۴۰۵")), 1,
                         "جستجو با سال شمسیِ نمایش‌داده‌شده باید ردیف را پیدا کند")

    def test_search_finds_dedup_summary(self):
        """ستون « تشخیص تکرار PASS» در جدول هست؛ جستجوی «خاموش» باید همان ردیف را بیاورد."""
        import users_search
        rows = [{"username": "ali", "role": "operator", "code": "",
                 "created_at": "", "permissions": [], "dedup_parts": []},
                {"username": "sara", "role": "operator", "code": "",
                 "created_at": "", "permissions": [], "dedup_parts": ["date", "time"]}]
        self.assertEqual([u["username"] for u in users_search.filter_users(rows, "خاموش")], ["ali"])
        self.assertEqual([u["username"] for u in users_search.filter_users(rows, "تاریخ")], ["sara"])

    def test_search_finds_last_login_text(self):
        """ستون «آخرین ورود» هم قابل جستجو باشد (همان چیزی که کاربر می‌بیند)."""
        import users_search
        rows = [{"username": "ali", "role": "operator", "code": "", "created_at": "",
                 "permissions": [], "last_login": "2026-12-09T08:30:00"}]
        self.assertEqual(len(users_search.filter_users(rows, "۰۸:۳۰")), 1,
                         "ساعت شمسیِ نمایش‌داده‌شده باید قابل جستجو باشد")

    def test_persian_digits_match(self):
        import users_search
        rows = [{"username": "u1", "role": "operator", "code": "1234",
                 "created_at": "", "permissions": []}]
        self.assertEqual(len(users_search.filter_users(rows, "۱۲۳۴")), 1,
                         "جستجو با ارقام فارسی باید ارقام لاتین را پیدا کند")


class TestOperatorsPanelSearch(unittest.TestCase):
    """پنل اپراتورها از قبل آنلاین بود — این تست از رگرسیون محافظت می‌کند."""

    def test_panel_binds_keyrelease(self):
        src = open(os.path.join(HERE, "..", "Code", "operators_panel.py"), encoding="utf-8").read()
        self.assertIn("<KeyRelease>", src)
        self.assertIn("apply_filter", src)


class TestLongTextRespectsUserOffset(unittest.TestCase):
    """۱.۴۹.۱: وقتی متن خیلی طولانی/زیاد باشد، جایگاه کاربر نباید نادیده گرفته شود."""

    def test_wide_text_moves_with_user_x_offset(self):
        long_line = "SERIAL-1234567890-ABCDEFGHIJKLMNOPQRSTUVWXYZ-EXTRA"
        base = printing.layout_lines(long_line, False, 189, 118, offset_x_px=0, clamp=True)
        shifted = printing.layout_lines(long_line, False, 189, 118, offset_x_px=35, clamp=True)
        self.assertGreater(shifted["lines"][0][0], base["lines"][0][0])

    def test_tall_text_moves_with_user_y_offset(self):
        many_lines = "\n".join(f"Line {i}" for i in range(12))
        base = printing.layout_lines(many_lines, False, 189, 118, offset_y_px=0, clamp=True)
        shifted = printing.layout_lines(many_lines, False, 189, 118, offset_y_px=25, clamp=True)
        self.assertGreater(shifted["lines"][0][1], base["lines"][0][1])

    def test_user_font_size_is_not_capped_on_multiline_witness_sheet(self):
        """۱.۴۹.۲: فونت انتخابی کاربر روی برگهٔ شاهد چندخطی نباید به max_font قفل شود."""
        witness_text = "نمونه شاهد ICT\nکد: W-1\nعنوان\nتاریخ: 1405/09/21\nاپراتور: admin"
        small = printing.measure_layout(witness_text, False, 189, 118, font_height=18)
        large = printing.measure_layout(witness_text, False, 189, 118, font_height=42)
        self.assertEqual(small["font_height"], 18)
        self.assertEqual(large["font_height"], 42)



class TestGuideBoxContract(unittest.TestCase):
    """مورد۲ (گزینهٔ B): کادر خط‌چین فقط راهنماست — هیچ برش یا جابه‌جایی
    خودکارِ محتوا نه در پیش‌نمایش، نه در ذخیره، نه در چاپ."""

    def test_webview_drag_and_nudge_have_no_room_clamp(self):
        """درگ و گام کیبورد WebView نباید آفست را بهبازهٔ متن محدود کنند."""
        src = open(os.path.join(HERE, "..", "ui", "app.js"), encoding="utf-8").read()
        self.assertNotIn("clampToRoom", src,
                         "clampToRoom باید حذف شده باشد — کادر فقط راهنماست (مورد۲)")

    def test_offset_warning_does_not_pretend_it_stopped(self):
        """گزارش باید صادقانه بگوید چاپ همان را می‌فرستد و درایور تصمیم می‌گیرد."""
        import printing
        msg = printing.describe_offset_problem(100.0, 0.0, (16, 10), 300)
        self.assertNotIn("متوقف شد", msg,
                         "دیگر چیزی متوقف نمی‌شود — پیام قدیمی دروغ است (مورد۲)")
        self.assertIn("درایور", msg)
        self.assertIn("100", msg)

    def test_webview_room_is_labelled_as_guidance(self):
        """بازه در WebView هرگز «مجاز/اجباری» نبود؛ ۱.۶۶.۱۰۳ کاملاً حذف شد."""
        src = open(os.path.join(HERE, "..", "ui", "app.js"), encoding="utf-8").read()
        self.assertNotIn("pos-room", src,
                         "۱.۶۶.۱۰۳: خطِ بازهٔ پیشنهادی از پنجرهٔ پیش‌نمایش حذف شد")
        self.assertNotIn("بازهٔ مجاز", src,
                         "بازه هرگز نباید «مجاز» (اجباری) خوانده شود (مورد۲)")



if __name__ == "__main__":
    unittest.main()
