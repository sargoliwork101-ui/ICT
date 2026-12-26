# -*- coding: utf-8 -*-
"""سازندهٔ آیکون اپ «جنراتور کد ادمین» — طرحِ تازهٔ ۱.۴.۰ (قابل اجرا روی هر سیستمی، فقط با Pillow).

خروجی‌ها همه در ``androidApp/src/main/res/`` ساخته می‌شوند:

- ``mipmap-*/ic_launcher.png``          ۴۸، ۷۲، ۹۶، ۱۴۴، ۱۹۲ (آیکون قدیمی/جایگزین)
- ``mipmap-*/ic_launcher_round.png``    همان، با قابِ گرد
- ``mipmap-*/ic_launcher_foreground.png لایهٔ روییِ آیکون تطبیقی (۱۰۸dp)
- ``mipmap-anydpi-v26/ic_launcher.xml`` و ``ic_launcher_round.xml``
- ``res/values/colors.xml``             رنگِ پس‌زمینهٔ آیکون تطبیقی
- ``Icon-Preview.png``                  برگهٔ پیش‌نمایش (چند اندازه، روی دو زمینه)

اجرا از ریشهٔ پوشهٔ TokenGenerator:

    python tools/build_icons.py

طرح (از اول، ۱.۴.۰): همان کاری که اپ می‌کند — **صفحهٔ کدِ ۴ رقمی**:
کارتِ نئونیِ فیروزه‌ای روی زمینهٔ سرمه‌ایِ تیرهٔ خودِ اپ (``#0b1120``) و داخلِ کارت
چهار خانهٔ کد که سه‌تای اول فیروزه‌ای‌اند و خانهٔ آخر سبزِ روشن — یعنی «کد آماده
است». نشانهٔ تیک فقط در اندازه‌های بزرگ کشیده می‌شود (در ۴۸ پیکسل به لکه تبدیل
می‌شد). حلقهٔ قبلی و چیدمان ۲×۲ کامل کنار گذاشته شد.
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "androidApp", "src", "main", "res")

# پالتِ خودِ اپ (MainActivity) — تا آیکون و برنامه یک خانواده باشند
BG_TOP = (11, 17, 32)          # #0B1120
BG_BOTTOM = (4, 8, 16)         # #040810
CARD = (15, 23, 42)            # #0F172A
CYAN = (0, 242, 255)           # #00F2FF
GREEN = (0, 255, 153)          # #00FF99
INK = (4, 34, 42)              # #04222A — روی سبز
BG_HEX = "#0B1120"

LEGACY = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
FOREGROUND = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}

SUPERSAMPLE = 4


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def _background(size: int, circle: bool) -> Image.Image:
    """زمینهٔ سرمه‌ای با گرادیان عمودی + هالهٔ نئونیِ نرم در بالا."""
    sheet = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gradient = Image.new("RGB", (1, size))
    for y in range(size):
        gradient.putpixel((0, y), _lerp(BG_TOP, BG_BOTTOM, y / max(1, size - 1)))
    gradient = gradient.resize((size, size))

    # هالهٔ فیروزه‌ای: چند بیضیِ کم‌رنگ روی هم
    glow = Image.new("RGB", (size, size), (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx, cy = size * 0.5, size * 0.42
    for step, alpha in ((0.62, 0.16), (0.48, 0.22), (0.34, 0.30)):
        radius = size * step
        gdraw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                      fill=(int(CYAN[0] * alpha), int(CYAN[1] * alpha), int(CYAN[2] * alpha)))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(1, size // 14)))
    base = Image.blend(gradient.convert("RGB"), glow, 0.55).convert("RGBA")

    mask = Image.new("L", (size, size), 0)
    mdraw = ImageDraw.Draw(mask)
    if circle:
        mdraw.ellipse((0, 0, size - 1, size - 1), fill=255)
    else:
        mdraw.rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * 0.235), fill=255)
    sheet.paste(base, (0, 0), mask)
    return sheet


def _glyph(size: int, background: bool, circle: bool = False) -> Image.Image:
    """طرحِ اصلی در اندازهٔ ``size`` (چهار برابر رندر و بعد کوچک می‌شود)."""
    scale = size * SUPERSAMPLE
    img = Image.new("RGBA", (scale, scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if background:
        img.paste(_background(scale, circle), (0, 0))

    # کارتِ کد: مستطیلِ گِردِ وسطِ آیکون (بزرگ‌تر تا در ۴۸ پیکسل هم خوانا باشد)
    card_w = scale * 0.78
    card_h = scale * 0.50
    left = (scale - card_w) / 2
    top = (scale - card_h) / 2 + scale * 0.01
    box = (left, top, left + card_w, top + card_h)
    radius = card_h * 0.34

    # هالهٔ نئونی دورِ کارت (سه لایه با ضخامت/شفافیتِ کم‌شونده)
    glow_layer = Image.new("RGBA", (scale, scale), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    for grow, alpha in ((0.045, 60), (0.030, 90), (0.016, 140)):
        grow_px = scale * grow
        gdraw.rounded_rectangle(
            (box[0] - grow_px, box[1] - grow_px, box[2] + grow_px, box[3] + grow_px),
            radius=radius + grow_px,
            outline=(CYAN[0], CYAN[1], CYAN[2], alpha),
            width=max(1, int(scale * 0.012)),
        )
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(1, int(scale * 0.012))))
    img.alpha_composite(glow_layer)

    draw.rounded_rectangle(box, radius=radius, fill=CARD + (255,))
    draw.rounded_rectangle(box, radius=radius, outline=CYAN + (255,),
                           width=max(1, int(scale * 0.018)))

    # چهار خانهٔ کد داخلِ کارت — خانهٔ آخر سبز (کد آماده است)
    cell = scale * 0.150
    gap = scale * 0.035
    total = cell * 4 + gap * 3
    cell_left = (scale - total) / 2
    cell_top = (scale - cell) / 2 + scale * 0.01
    cell_radius = cell * 0.30
    for index in range(4):
        x = cell_left + index * (cell + gap)
        cell_box = (x, cell_top, x + cell, cell_top + cell)
        if index < 3:
            draw.rounded_rectangle(cell_box, radius=cell_radius,
                                   fill=(CYAN[0], CYAN[1], CYAN[2], 38),
                                   outline=CYAN + (215,),
                                   width=max(1, int(scale * 0.010)))
        else:
            draw.rounded_rectangle(cell_box, radius=cell_radius, fill=GREEN + (255,))
            if size >= 96:      # در اندازه‌های کوچک تیک به لکه تبدیل می‌شد
                cx = x + cell / 2
                cy = cell_top + cell / 2
                stroke = max(1, int(scale * 0.014))
                draw.line(
                    [(cx - cell * 0.20, cy + cell * 0.02),
                     (cx - cell * 0.04, cy + cell * 0.18),
                     (cx + cell * 0.22, cy - cell * 0.16)],
                    fill=INK + (255,), width=stroke, joint="curve",
                )

    return img.resize((size, size), Image.LANCZOS)


def _preview() -> Image.Image:
    """برگهٔ پیش‌نمایش: اندازه‌های واقعی روی زمینهٔ روشن و تیره."""
    sizes = [48, 72, 96, 144, 192]
    padding = 18
    width = sum(sizes) + padding * (len(sizes) + 1) + 190
    height = 192 + padding * 2
    sheet = Image.new("RGB", (width, height * 2), (242, 246, 252))
    dark = Image.new("RGB", (width, height), (7, 12, 22))
    sheet.paste(dark, (0, height))

    for row in range(2):
        x = padding
        base_y = row * height + padding
        for size in sizes:
            icon = _glyph(size, background=True)
            y = base_y + (192 - size) // 2
            sheet.paste(icon, (x, y), icon)
            x += size + padding
        big = _glyph(176, background=True)
        sheet.paste(big, (x + 6, base_y + 8), big)
    return sheet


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

    preview_path = os.path.join(ROOT, "Icon-Preview.png")
    _preview().save(preview_path, "PNG", optimize=True)
    written.append(os.path.relpath(preview_path, ROOT))
    return written


if __name__ == "__main__":
    for path in build():
        print("نوشته شد:", path)
