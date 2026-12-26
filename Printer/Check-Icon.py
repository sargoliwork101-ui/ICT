# -------------------------------------------------------------------
# Project: ICT Printer
# Module: بررسی سلامت آیکون برنامه + ساخت پیش‌نمایش برای مقایسه
# Version: 1.66.137
# -------------------------------------------------------------------
"""آیکونی که exe/نصب‌کننده استفاده می‌کند را باز می‌کند و می‌گوید سالم است یا نه.

چرا لازم شد؟ روی دسکتاپِ ویندوز، آیکونِ نصب‌شده با تصویرِ چشمِ ما فرق داشت و
کاربر «مربع سفیدِ پشتِ آیکون» می‌دید. علتش این است که آیکونِ داخلِ exe از همان
لحظهٔ ساخت داخلش می‌نشیند؛ اگر exe با فایلِ قدیمیِ `.ico` ساخته شود یا ویندوز
حافظهٔ آیکون را پاک نکند، همان آیکونِ قدیمی دیده می‌شود.

این اسکریپت دقیقاً همان چیزی را می‌سنجد که چشم می‌بیند:
- گوشهٔ همهٔ لایه‌ها شفاف است؟
- هیچ پیکسل روشنی روی لبه نمانده (قاب/هالهٔ سفید)؟
- لایه‌های کوچک (۱۶/۲۰/۲۴) قابِ نئونِ دیده‌شدنی دارند؟
- لایه‌های ۱۶ تا ۲۵۶ همه حاضرند؟

اجرا:
    python Printer/Check-Icon.py            # بررسی + ساخت Icon-Preview.png
    python Printer/Check-Icon.py --no-preview
کد خروج: ۰ = سالم، ۱ = ایراد، ۲ = ابزار لازم نیست.
"""
import io
import os
import struct
import sys

TARGET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Assets", "ICTPrinter.ico")
PREVIEW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Icon-Preview.png")
NEEDED_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def _layers(path):
    """[(اندازه, نوع 'bmp'|'png', تصویر RGBA)] از فایل ico."""
    from PIL import Image
    with open(path, "rb") as handle:
        data = handle.read()
    _reserved, _kind, count = struct.unpack("<HHH", data[:6])
    layers = []
    for index in range(count):
        start = 6 + index * 16
        width, _height, _c, _r, _p, _b, size, offset = struct.unpack(
            "<BBBBHHII", data[start:start + 16])
        payload = data[offset:offset + size]
        if payload[:4] == b"\x89PNG":
            layers.append((width or 256, "png", Image.open(io.BytesIO(payload)).convert("RGBA")))
            continue
        header = struct.unpack("<IiiHHIIiiII", payload[:40])
        bitmap_w, bitmap_h = header[1], header[2] // 2
        pixels = payload[40:40 + bitmap_w * bitmap_h * 4]
        image = Image.frombytes("RGBA", (bitmap_w, bitmap_h), bytes(pixels), "raw", "BGRA")
        layers.append((bitmap_w, "bmp", image.transpose(Image.FLIP_TOP_BOTTOM)))
    return layers


def _edge_points(image):
    width, height = image.size
    points = [image.getpixel((x, 0)) for x in range(width)]
    points += [image.getpixel((x, height - 1)) for x in range(width)]
    points += [image.getpixel((0, y)) for y in range(height)]
    points += [image.getpixel((width - 1, y)) for y in range(height)]
    return points


def check_icon(path=TARGET):
    """فهرست ایرادها (خالی = سالم) و جدول اطلاعات لایه‌ها."""
    layers = _layers(path)
    problems = []
    rows = []
    sizes = [size for size, _kind, _image in layers]
    for needed in NEEDED_SIZES:
        if needed not in sizes:
            problems.append(f"اندازهٔ {needed}px در .ico نیست")
    for size, kind, image in layers:
        width, height = image.size
        corners = [image.getpixel(point) for point in
                   ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))]
        corner_alpha = max(pixel[3] for pixel in corners)
        light_edge = [pixel for pixel in _edge_points(image)
                      if pixel[3] > 40 and sum(pixel[:3]) / 3 > 150]
        frame = 0
        if size <= 24:
            for y in range(height):
                for x in range(width):
                    red, green, blue, alpha = image.getpixel((x, y))
                    if alpha > 100 and green > 140 and red < 110 and blue > 110:
                        frame += 1
        rows.append((size, kind, corner_alpha, len(light_edge), frame))
        if corner_alpha > 24:
            problems.append(f"{size}px: گوشه شفاف نیست (alpha={corner_alpha})")
        if light_edge:
            problems.append(f"{size}px: {len(light_edge)} پیکسل روشن روی لبه")
        if size <= 24 and frame / float(width * height) < 0.08:
            problems.append(f"{size}px: قابِ نئون محو است ({frame} پیکسل)")
    return problems, rows


def write_preview(path=TARGET, out=PREVIEW):
    """پیش‌نمایش آیکون در اندازه‌های واقعی روی پس‌زمینهٔ رنگی (برای مقایسهٔ چشمی)."""
    from PIL import Image, ImageDraw
    layers = dict((size, image) for size, _kind, image in _layers(path))
    sizes = [size for size in (16, 20, 24, 32, 48, 64, 256) if size in layers]
    cell = 120
    canvas = Image.new("RGB", (cell * len(sizes), cell * 2), (255, 255, 255))
    for index, size in enumerate(sizes):
        big = layers[size].resize((100, 100), Image.LANCZOS)
        for row, color in enumerate(((255, 255, 255), (32, 36, 42))):
            tile = Image.new("RGB", (cell, cell), color)
            tile.paste(big, ((cell - 100) // 2, (cell - 100) // 2), big)
            canvas.paste(tile, (index * cell, row * cell))
    draw = ImageDraw.Draw(canvas)
    draw.text((6, 4), "ICT Printer icon - real sizes 16..256 (top: light, bottom: dark)", fill=(20, 20, 20))
    canvas.save(out)
    return out


def use_utf8_output():
    """کنسول ویندوز (cp1252) چاپِ فارسی را می‌شکند؛ خروجی را UTF-8 می‌کنیم."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    use_utf8_output()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not os.path.isfile(TARGET):
        print(f"[خطا] فایل آیکون پیدا نشد: {TARGET}")
        return 1
    try:
        problems, rows = check_icon(TARGET)
    except Exception as exc:                     # Pillow نصب نیست
        print(f"[خطا] بررسی آیکون انجام نشد: {exc}")
        return 2
    print(f"--- {os.path.basename(TARGET)} ---")
    print(f"{'اندازه':>7} {'نوع':>5} {'آلفای گوشه':>11} {'پیکسل روشنِ لبه':>16} {'قاب':>5}")
    for size, kind, corner_alpha, light_edge, frame in rows:
        print(f"{size:>7} {kind.upper():>5} {corner_alpha:>11} {light_edge:>16} {frame:>5}")
    if "--no-preview" not in argv:
        out = write_preview()
        print(f"پیش‌نمایش: {out}")
    if problems:
        print("\n[ایراد]")
        for problem in problems:
            print(" -", problem)
        return 1
    print("\n[سالم] همهٔ لایه‌ها: گوشهٔ شفاف، لبهٔ بدون سفیدی، قابِ دیده‌شدنی در اندازه‌های کوچک.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
