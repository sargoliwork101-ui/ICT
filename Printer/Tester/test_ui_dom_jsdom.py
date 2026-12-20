# -*- coding: utf-8 -*-
"""تست رفتارِ واقعیِ رابط با DOM واقعی (jsdom) — نسخهٔ ۱.۶۶.۹۰.

خواستهٔ صاحب پروژه: «برای تست‌هات هرچی که نیاز هست رو نصب کن که بتونی تست‌هاتو
کامل‌تر بگیری».

این تست «متنِ فایل» را نمی‌سنجد؛ خودِ ``app.js`` را در یک DOM واقعی اجرا می‌کند
(حالت DEMO خودش) و رفتار را می‌بیند: ورود، رفتن به تاریخچه، رندر ردیف‌ها، خلاصهٔ
۵ کلمه‌ای با تولتیپ، باز/بسته‌شدن پنجرهٔ «توضیح رویداد»، برچسب وضعیت چاپ، و
دسته‌بندی صفحه‌های تنظیمات. اسکریپت: ``Printer/Tester/ui_tests/run_dom_tests.js``.

اگر ``node`` یا بستهٔ ``jsdom`` نصب نبود، تست **skip** می‌شود (نصب: داخل پوشهٔ
``Printer/Tester/ui_tests`` دستور ``npm install``).
"""
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "ui_tests", "run_dom_tests.js")


class TestRealDom(unittest.TestCase):
    def test_dom_behaviour(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node نصب نیست — jsdom اجرا نمی‌شود")
        if not os.path.isdir(os.path.join(HERE, "ui_tests", "node_modules", "jsdom")):
            self.skipTest("jsdom نصب نیست — در Tester/ui_tests دستور npm install را بزنید")
        result = subprocess.run([node, SCRIPT], capture_output=True, text=True, cwd=HERE,
                                timeout=180)
        raw = (result.stdout or "").strip()
        self.assertTrue(raw, "خروجی تست DOM خالی است — stderr: " + (result.stderr or "")[-800:])
        try:
            data = json.loads(raw)
        except ValueError:
            self.fail("خروجی JSON نبود:\n" + raw[:1500])
        failed = [item for item in data.get("checks", []) if not item.get("ok")]
        details = "\n".join("• %s — %s" % (item["name"], item.get("note", ""))
                            for item in failed)
        self.assertEqual(data.get("ok"), True, "ایرادهای رابط:\n" + details
                         + ("\nخطا: " + str(data.get("errors")) if data.get("errors") else ""))
        self.assertGreaterEqual(len(data.get("checks", [])), 34,
                                "همهٔ بررسی‌های DOM اجرا شوند")


if __name__ == "__main__":
    unittest.main(verbosity=2)
