# -*- coding: utf-8 -*-
"""جای شمارهٔ نسخه در سرصفحهٔ «تنظیمات» — نسخهٔ ۱.۶۶.۹۸.

خواستهٔ صاحب پروژه (اسکرین‌شات): «ورژن نرم‌افزار رو از اون بالا بردار بزار گوشهٔ
سمت راست بالا زیر متن‌ها».

قرارداد:
- شمارهٔ نسخه (`#settings-version`) داخل `.page-title` و **بعد از** عنوان و توضیح
  است (یعنی گوشهٔ بالا-راست، زیر متن‌ها) — نه کنار دکمه‌ها.
- ردیف دکمه‌های سرصفحه فقط دکمهٔ «ذخیرهٔ تنظیمات» را دارد.
- نشانِ نسخه ظاهر یک بَج کوچک دارد (پس‌زمینه، قاب، گوشهٔ گرد، فاصلهٔ بالا).
- مقدارش همان نسخهٔ برنامه است که `app.js` از سرور می‌گیرد.
"""
import io
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.abspath(os.path.join(HERE, "..", "ui"))


def read_ui(name):
    with io.open(os.path.join(UI_DIR, name), encoding="utf-8") as handle:
        return handle.read()


class TestVersionBadgePlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read_ui("index.html")
        cls.css = re.sub(r"/\*.*?\*/", "", read_ui("style.css"), flags=re.S)
        cls.js = read_ui("app.js")
        start = cls.html.index('id="view-settings"')
        head = cls.html[start:cls.html.index("</header>", start)]
        cls.head = head

    def test_badge_is_inside_the_page_title_below_the_texts(self):
        title = self.head[self.head.index('<div class="page-title">'):]
        title = title[:title.index("</div>")]
        self.assertIn('id="settings-version"', title,
                      "شمارهٔ نسخه باید داخل .page-title باشد")
        paragraph = title.index("<p>")
        badge = title.index('id="settings-version"')
        self.assertGreater(badge, paragraph, "باید بعد از متن توضیح بیاید (زیر متن‌ها)")
        self.assertNotIn('class="muted"', title.split('id="settings-version"')[0][-80:])

    def test_badge_is_not_next_to_the_buttons(self):
        actions = self.head[self.head.index('<div class="page-actions">'):]
        self.assertNotIn("settings-version", actions,
                         "شمارهٔ نسخه نباید کنار دکمه‌ها بماند")
        self.assertEqual(actions.count("<button"), 1,
                         "ردیف دکمه‌های سرصفحه فقط «ذخیرهٔ تنظیمات» است")

    def test_badge_has_a_badge_look(self):
        rule = re.search(r"\.page-title \.version-badge\{([^}]*)\}", self.css)
        self.assertIsNotNone(rule, "قاعدهٔ ظاهر بَج نسخه نیست")
        body = rule.group(1)
        for part in ("margin-top", "border-radius", "border:1px solid", "font-size"):
            self.assertIn(part, body, part)

    def test_value_comes_from_the_running_version(self):
        self.assertIn("$('settings-version').textContent = 'نسخه: ' + data.version;", self.js)

    def test_only_one_element_uses_the_id(self):
        self.assertEqual(self.html.count('id="settings-version"'), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
