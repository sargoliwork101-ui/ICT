# -------------------------------------------------------------------
# Project: ICT Printer
# Module: ساخت فایل‌های آیکون برنامه از یک تصویر مادر (Assets/icon-1024.png)
# Version: 1.66.121
# -------------------------------------------------------------------
"""آیکون برنامه را از تصویر مادر می‌سازد — بدون گوشهٔ سفید.

خواستهٔ صاحب پروژه: «این فضا سفید گوشهٔ آیکون رو بردار؛ الآن الکی سفید دیده می‌شود.»

چرا این اسکریپت؟
- تصویر مادر (`Assets/icon-1024.png`) پس‌زمینهٔ **سفید** داشت؛ همان چهار گوشه در
  نوار وظیفه و روی میزکار به‌شکل قاب سفید دیده می‌شد. این‌جا پس‌زمینهٔ بیرونی
  (هر پیکسلِ نزدیک‌به‌سفید که از لبه به داخل راه دارد) **شفاف** می‌شود و شکل با
  یک حاشیهٔ شفاف کوچک وسط تصویر می‌نشیند.
- لایه‌های کوچک `.ico` باید **BMP/DIB** باشند، نه PNG؛ وگرنه Tk و لودرهای قدیمی
  ویندوز آیکون پنجره را نشان نمی‌دهند (تست `test_packaging` همین را می‌سنجد).
  Pillow ۱۳ همه را PNG می‌نویسد، پس این‌جا خودمان می‌نویسیم.

اجرا:  python Printer/Build-Icon.py
"""
import os
import struct
import sys
from collections import deque

try:
    from PIL import Image
except Exception:                       # pragma: no cover — فقط ابزار ساخت است
    sys.exit("Pillow لازم است:  pip install pillow")

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "Assets")
UI = os.path.join(HERE, "ui")
CODE = os.path.join(HERE, "Code")
MASTER = os.path.join(ASSETS, "icon-1024.png")
ICO_TARGETS = (os.path.join(ASSETS, "ICTPrinter.ico"),)   # همان که spec و config می‌خوانند
PNG_TARGETS = {os.path.join(ASSETS, "icon-256.png"): 256,
               os.path.join(ASSETS, "icon-64.png"): 64,
               os.path.join(ASSETS, "icon-32.png"): 32,
               os.path.join(UI, "favicon.png"): 32}
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
PNG_LAYER = 256          # فقط بزرگ‌ترین لایه PNG است؛ بقیه BMP
MARGIN_RATIO = 0.04      # حاشیهٔ شفاف تا آیکون به لبه نچسبد


def strip_white_background(image, threshold=200):
    """پس‌زمینهٔ سفیدِ متصل به لبه را شفاف می‌کند (سفیدیِ داخل شکل دست‌نخورده می‌ماند)."""
    image = image.convert("RGBA")
    width, height = image.size
    pixels = image.load()
    seen = bytearray(width * height)
    queue = deque()

    def is_background(x, y):
        red, green, blue, alpha = pixels[x, y]
        return alpha > 0 and red >= threshold and green >= threshold and blue >= threshold

    for x in range(width):
        for y in (0, height - 1):
            if is_background(x, y) and not seen[y * width + x]:
                seen[y * width + x] = 1
                queue.append((x, y))
    for y in range(height):
        for x in (0, width - 1):
            if is_background(x, y) and not seen[y * width + x]:
                seen[y * width + x] = 1
                queue.append((x, y))
    while queue:
        x, y = queue.popleft()
        pixels[x, y] = (0, 0, 0, 0)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < width and 0 <= ny < height and not seen[ny * width + nx] \
                    and is_background(nx, ny):
                seen[ny * width + nx] = 1
                queue.append((nx, ny))
    return image


def with_margin(image, ratio=MARGIN_RATIO):
    """شکل را وسط یک بومِ شفاف می‌نشاند تا حاشیهٔ تنفس داشته باشد."""
    box = image.getbbox()
    shape = image.crop(box) if box else image
    side = int(max(shape.size) * (1 + 2 * ratio))
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(shape, ((side - shape.width) // 2, (side - shape.height) // 2), shape)
    return canvas


def resize_rgba(image, size):
    """کوچک‌کردن با آلفای پیش‌ضرب‌شده تا لبه‌ها هالهٔ تیره/روشن نگیرند."""
    from PIL import ImageMath
    red, green, blue, alpha = image.convert("RGBA").split()

    def multiply(channel):
        return ImageMath.lambda_eval(
            lambda args: args["a"] * args["b"] / 255.0, a=channel, b=alpha).convert("L")

    premultiplied = Image.merge("RGB", (multiply(red), multiply(green), multiply(blue)))
    small = premultiplied.resize((size, size), Image.LANCZOS)
    small_alpha = alpha.resize((size, size), Image.LANCZOS)
    sr, sg, sb = small.split()

    def divide(channel):
        return ImageMath.lambda_eval(
            lambda args: (args["b"] * 255.0 / (args["a"] if args["a"] > 0 else 1))
            if args["a"] > 0 else 0, a=small_alpha, b=channel).convert("L")

    return Image.merge("RGBA", (divide(sr), divide(sg), divide(sb), small_alpha))


def _bmp_layer(image):
    """یک لایهٔ ۳۲بیتی BMP/DIB (با ماسک AND) برای فایل ico."""
    width, height = image.size
    pixels = image.convert("RGBA").load()
    rows = []
    for y in range(height - 1, -1, -1):          # BMP از پایین به بالا
        row = bytearray()
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            row += bytes((blue, green, red, alpha))
        rows.append(bytes(row))
    pixels_data = b"".join(rows)
    mask_row = ((width + 31) // 32) * 4           # ماسک ۱بیتی، هر ردیف مضرب ۴ بایت
    mask = b"\x00" * (mask_row * height)
    header = struct.pack("<IiiHHIIiiII",
                         40, width, height * 2, 1, 32, 0, len(pixels_data) + len(mask),
                         0, 0, 0, 0)
    return header + pixels_data + mask


def write_ico(path, master):
    """فایل ico با لایه‌های BMP (و ۲۵۶ به‌صورت PNG) می‌نویسد."""
    import io as _io
    images = []
    for size in ICO_SIZES:
        small = resize_rgba(master, size)
        if size == PNG_LAYER:
            buffer = _io.BytesIO()
            small.save(buffer, format="PNG")
            payload = buffer.getvalue()
        else:
            payload = _bmp_layer(small)
        images.append((size, payload))
    header = struct.pack("<HHH", 0, 1, len(images))
    directory = b""
    offset = 6 + 16 * len(images)
    for size, payload in images:
        directory += struct.pack("<BBBBHHII", size if size < 256 else 0,
                                 size if size < 256 else 0, 0, 0, 1, 32,
                                 len(payload), offset)
        offset += len(payload)
    with open(path, "wb") as handle:
        handle.write(header + directory + b"".join(payload for _size, payload in images))


def main():
    with Image.open(MASTER) as source:
        master = with_margin(strip_white_background(source))
    master.resize((1024, 1024), Image.LANCZOS).save(MASTER)
    for path, size in PNG_TARGETS.items():
        resize_rgba(master, size).save(path)
    for path in ICO_TARGETS:
        write_ico(path, master)
    print("آیکون‌ها ساخته شدند: گوشه‌ها شفاف، لایه‌های کوچک BMP.")


if __name__ == "__main__":
    main()
