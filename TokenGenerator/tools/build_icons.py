# -*- coding: utf-8 -*-
"""سازندهٔ آیکون اپ «جنراتور کد ادمین» (قابل اجرا روی هر سیستمی، فقط با Pillow).

خروجی‌ها همه در ``androidApp/src/main/res/`` ساخته می‌شوند:

- ``mipmap-*/ic_launcher.png``          ۴۸، ۷۲، ۹۶، ۱۴۴، ۱۹۲ (آیکون قدیمی/جایگزین)
- ``mipmap-*/ic_launcher_round.png``    همان، با قابِ گرد
- ``mipmap-*/ic_launcher_foreground.png لایهٔ روییِ آیکون تطبیقی (۱۰۸dp)
- ``mipmap-anydpi-v26/ic_launcher.xml`` و ``ic_launcher_round.xml``
- ``res/values/colors.xml``             رنگِ پس‌زمینهٔ آیکون تطبیقی

اجرا از ریشهٔ پوشهٔ TokenGenerator:

    python tools/build_icons.py

طرح: مربعِ گِردِ سرمه‌ای (رنگِ خودِ برنامهٔ پرینتر) + حلقهٔ فیروزه‌ای + چهار
مربعِ گِردِ سفید (نمادِ کد ۴ رقمی) که یکی‌شان سبز است.
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "androidApp", "src", "main", "res")

NAVY = (1, 27, 78, 255)        # #011B4E — رنگِ بدنهٔ آیکون پرینتر
CYAN = (3, 215, 253, 255)      # #03D7FD — حلقهٔ نئون
WHITE = (255, 255, 255, 255)
GREEN = (4, 169, 90, 255)      # #04A95A — مربعِ آخر
BG_HEX = "#011B4E"

# اندازه‌های لازم بر اساس چگالی صفحه
LEGACY = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
FOREGROUND = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}

SUPERSAMPLE = 4


def _rounded(draw: ImageDraw.ImageDraw, box, radius, fill):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def _glyph(size: int, background: bool, circle: bool = False) -> Image.Image:
    """طرح اصلی در اندازهٔ ``size`` (چهار برابر رندر و بعد کوچک می‌شود)."""
    scale = size * SUPERSAMPLE
    img = Image.new("RGBA", (scale, scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if background:
        if circle:
            draw.ellipse((0, 0, scale - 1, scale - 1), fill=NAVY)
        else:
            _rounded(draw, (0, 0, scale - 1, scale - 1), radius=int(scale * 0.22), fill=NAVY)

    # حلقهٔ نئون
    ring_w = max(1, int(scale * 0.035))
    inset = int(scale * 0.115)
    draw.ellipse((inset, inset, scale - inset - 1, scale - inset - 1), outline=CYAN, width=ring_w)

    # چهار مربعِ گِرد (کد ۴ رقمی) — ۲×۲
    side = int(scale * 0.150)
    gap = int(scale * 0.058)
    block = side * 2 + gap
    left = (scale - block) // 2
    top = (scale - block) // 2
    radius = int(side * 0.28)
    cells = [
        (left, top, WHITE),
        (left + side + gap, top, WHITE),
        (left, top + side + gap, WHITE),
        (left + side + gap, top + side + gap, GREEN),
    ]
    for x, y, color in cells:
        _rounded(draw, (x, y, x + side, y + side), radius=radius, fill=color)

    return img.resize((size, size), Image.LANCZOS)


def build() -> list[str]:
    written: list[str] = []

    def save(image: Image.Image, folder: str, name: str) -> None:
        path = os.path.join(RES, folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        image.save(path, "PNG", optimize=True)
        written.append(os.path.relpath(path, ROOT))

    for density, size in LEGACY.items():
        save(_glyph(size, background=True), f"mipmap-{density}", "ic_launcher.png")
        save(_glyph(size, background=True, circle=True), f"mipmap-{density}",
             "ic_launcher_round.png")

    # لایهٔ روییِ آیکون تطبیقی: بومِ ۱۰۸dp که طرح فقط در ۶۶٪ میانی آن است
    for density, size in FOREGROUND.items():
        inner = int(round(size * 0.66))
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(_glyph(inner, background=False), ((size - inner) // 2, (size - inner) // 2))
        save(canvas, f"mipmap-{density}", "ic_launcher_foreground.png")

    adaptive = os.path.join(RES, "mipmap-anydpi-v26")
    os.makedirs(adaptive, exist_ok=True)
    for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        with open(os.path.join(adaptive, name), "w", encoding="utf-8") as handle:
            handle.write(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
                '    <background android:drawable="@color/icon_background" />\n'
                '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
                '</adaptive-icon>\n'
            )
        written.append(os.path.relpath(os.path.join(adaptive, name), ROOT))

    values = os.path.join(RES, "values")
    os.makedirs(values, exist_ok=True)
    with open(os.path.join(values, "colors.xml"), "w", encoding="utf-8") as handle:
        handle.write(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<resources>\n"
            f'    <color name="icon_background">{BG_HEX}</color>\n'
            "</resources>\n"
        )
    written.append(os.path.relpath(os.path.join(values, "colors.xml"), ROOT))
    return written


if __name__ == "__main__":
    for path in build():
        print("نوشته شد:", path)
