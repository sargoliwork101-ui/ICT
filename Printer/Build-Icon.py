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
# ۱.۶۶.۱۲۷: تصویر مادر و خروجی از هم جدا شدند. قبلاً هر اجرا حاشیهٔ شفافِ
# خروجی را دوباره اضافه می‌کرد و آیکون هر ساخت کمی کوچک‌تر می‌شد.
SOURCE = os.path.join(ASSETS, "icon-source-1024.png")   # تصویر اصلی کاربر (دست‌نخورده)
MASTER = os.path.join(ASSETS, "icon-1024.png")          # خروجی پردازش‌شده
ICO_TARGETS = (os.path.join(ASSETS, "ICTPrinter.ico"),)   # همان که spec و config می‌خوانند
PNG_TARGETS = {os.path.join(ASSETS, "icon-256.png"): 256,
               os.path.join(ASSETS, "icon-64.png"): 64,
               os.path.join(ASSETS, "icon-32.png"): 32,
               os.path.join(UI, "favicon.png"): 32}
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SIMPLE_SIZES = (16, 20, 24)   # این اندازه‌ها جدا کشیده می‌شوند، نه کوچک‌شدهٔ ۱۰۲۴
PNG_LAYER = 256          # فقط بزرگ‌ترین لایه PNG است؛ بقیه BMP
MARGIN_RATIO = 0.04      # حاشیهٔ شفاف تا آیکون به لبه نچسبد
MIN_GLOW_ALPHA = 8       # آلفای کمتر از این، هالهٔ ناچیز است و پاک می‌شود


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


def clear_white_glow(image, glow_above=110):
    """هالهٔ روشنِ نیمه‌شفافِ بیرونِ بدنه را برمی‌دارد («سفیدیِ کنارِ آیکون»).

    تصویر مادر یک درخششِ روشن دورِ مربع دارد: پیکسل‌هایی با آلفای ~۹٪ و رنگِ
    آبی‌خاکستریِ روشن، درست بیرونِ لبه. روی میزکارِ سفید دیده نمی‌شوند، ولی در
    نوار وظیفهٔ تیره یک حلقهٔ سفید دور آیکون می‌سازند — همان چیزی که صاحب پروژه
    «پیکسل‌های سفید کنارش» می‌نامید.

    مرزِ کار **هندسی** است: هر چیزی بیرونِ مربعِ گردِ آیکون «بیرون» حساب می‌شود
    (پس گلیفِ سفیدِ داخل و حلقهٔ نئون دست نمی‌خورند). جداسازیِ ماتِ سفید
    (color-to-alpha): آلفای واقعی از کمینهٔ کانال‌ها به‌دست می‌آید و رنگِ اصلی از
    همان بازسازی می‌شود؛ نتیجه: همان لبه، ولی بدونِ سفیدی.
    """
    from PIL import ImageDraw
    width, height = image.size
    solid = image.split()[3].point(lambda value: 255 if value >= 200 else 0)
    box = solid.getbbox()
    if not box:
        return image
    left, top, right, bottom = box
    side = max(right - left, bottom - top)
    pad = 0          # مرز دقیقاً لبهٔ خودِ مربع است؛ لبهٔ تیرهٔ آیکون به‌هرحال رد می‌شود
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [left - pad, top - pad, right + pad, bottom + pad],
        radius=int(side * 0.19), fill=255)
    inside = mask.load()

    pixels = image.load()
    for y in range(height):
        for x in range(width):
            if inside[x, y]:
                continue
            red, green, blue, alpha = pixels[x, y]
            if not (0 < alpha < 255):
                continue
            if (red + green + blue) / 3 <= glow_above:
                continue
            if min(red, green, blue) <= 120:
                continue
            keep = 1.0 - min(red, green, blue) / 255.0
            new_alpha = int(round(alpha * keep))
            # ۱.۶۶.۱۲۷: آلفای ناچیز (۱ تا ۷) همان هالهٔ سفیدِ ریز است. اگر بماند،
            # رنگش به سفیدِ کامل تقویت می‌شود و روی نوار وظیفهٔ تیره نقطه‌های
            # روشن دیده می‌شود. پس کامل پاک می‌شود.
            if new_alpha < MIN_GLOW_ALPHA:
                pixels[x, y] = (0, 0, 0, 0)
                continue
            base = 255.0 * (1.0 - keep)
            channels = []
            for value in (red, green, blue):
                restored = (value - base) / keep if keep > 0 else 0
                channels.append(max(0, min(255, int(round(restored)))))
            pixels[x, y] = (channels[0], channels[1], channels[2], new_alpha)
    return image


def bleed_edge_color(image, solid_alpha=200, passes=8):
    """رنگِ لبهٔ نیمه‌شفاف را از بدنهٔ ماتِ مجاور می‌گیرد (ضدِ هالهٔ سفید).

    مشکل: وقتی پس‌زمینهٔ سفید حذف می‌شود، لبهٔ آنتی‌الیاس‌شده رنگِ روشنِ خود را
    نگه می‌دارد و آلفایش کم می‌شود. روی میزکارِ سفید دیده نمی‌شود، ولی روی
    نوار وظیفهٔ تیره یک خطِ نازکِ روشن دور آیکون می‌سازد — دقیقاً همان چیزی که
    صاحب پروژه روی لبهٔ راست و پایینِ آیکون دید.

    راه‌حلِ درست: آلفا دست‌نخورده، ولی رنگِ هر پیکسلِ نیمه‌شفاف از رنگِ
    پیکسل‌های ماتِ همسایه پر می‌شود (color bleed). این کار همان کاری است که
    ابزارهای حرفه‌ای آیکون انجام می‌دهند تا لبه در هر پس‌زمینه‌ای تمیز بماند.
    """
    image = image.convert("RGBA")
    width, height = image.size
    pixels = image.load()
    colors = [[None] * width for _ in range(height)]
    alphas = [[0] * width for _ in range(height)]
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            alphas[y][x] = alpha
            if alpha >= solid_alpha:
                colors[y][x] = (red, green, blue)
    for _ in range(passes):
        updates = []
        for y in range(height):
            row = colors[y]
            for x in range(width):
                if row[x] is not None or alphas[y][x] == 0:
                    continue
                total = [0, 0, 0]
                count = 0
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < width and 0 <= ny < height:
                        neighbour = colors[ny][nx]
                        if neighbour is not None:
                            total[0] += neighbour[0]
                            total[1] += neighbour[1]
                            total[2] += neighbour[2]
                            count += 1
                if count:
                    updates.append((x, y, (total[0] // count, total[1] // count,
                                           total[2] // count)))
        if not updates:
            break
        for x, y, color in updates:
            colors[y][x] = color
    for y in range(height):
        for x in range(width):
            color = colors[y][x]
            alpha = alphas[y][x]
            if color is None:
                pixels[x, y] = (0, 0, 0, 0)
            elif pixels[x, y][3] < 255:
                pixels[x, y] = (color[0], color[1], color[2], alpha)
    return image


def drop_faint_alpha(image, floor=MIN_GLOW_ALPHA):
    """هر پیکسل با آلفای ناچیز را کاملاً شفاف می‌کند (حاشیهٔ سفیدِ نامرئی)."""
    image = image.convert("RGBA")
    pixels = image.load()
    width, height = image.size
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            if 0 < alpha < floor:
                pixels[x, y] = (0, 0, 0, 0)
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
    """کوچک‌کردن با آلفای پیش‌ضرب‌شده تا لبه‌ها هالهٔ تیره/روشن نگیرند.

    ۱.۶۶.۱۲۸: نسخهٔ قبلی از `ImageMath.lambda_eval` با تقسیم اعشاری استفاده
    می‌کرد و روی ویندوز (Pillow نصب‌شدهٔ کاربر) با خطای
    «TypeError: color must be int or single-element tuple» ساخت آیکون را
    می‌شکست. حالا فقط از `ImageChops.multiply` (ضرب ۸بیتیِ استاندارد) و یک
    حلقهٔ سادهٔ پایتونی برای تقسیم استفاده می‌شود — روی هر نسخهٔ Pillow کار
    می‌کند و روی اندازه‌های کوچک (حداکثر ۲۵۶×۲۵۶) هزینه‌ای ندارد.
    """
    from PIL import ImageChops
    red, green, blue, alpha = image.convert("RGBA").split()
    premultiplied = Image.merge("RGB", (ImageChops.multiply(red, alpha),
                                        ImageChops.multiply(green, alpha),
                                        ImageChops.multiply(blue, alpha)))
    small = premultiplied.resize((size, size), Image.LANCZOS)
    small_alpha = alpha.resize((size, size), Image.LANCZOS)
    result = Image.merge("RGBA", small.split() + (small_alpha,))
    pixels = result.load()
    alphas = small_alpha.load()
    for y in range(size):
        for x in range(size):
            opacity = alphas[x, y]
            if opacity == 0:
                pixels[x, y] = (0, 0, 0, 0)
                continue
            red_value, green_value, blue_value = pixels[x, y][:3]
            scale = 255.0 / opacity
            pixels[x, y] = (min(255, int(round(red_value * scale))),
                            min(255, int(round(green_value * scale))),
                            min(255, int(round(blue_value * scale))),
                            opacity)
    return result


def glyph_mask(image, min_light=140, max_spread=45):
    """نقشِ گلیف (پرینتر سفید + تیک) — پیکسل‌های روشنِ **بی‌رنگ**، نه نئون رنگی.

    نوارِ نئونِ آیکون هم روشن است (فیروزه‌ای/آبی)، پس فقط «روشن بودن» کافی نیست؛
    گلیف تقریباً بی‌رنگ است (اختلاف کانال‌ها کم) و نوار رنگی است. بزرگ‌ترین
    تکهٔ به‌هم‌پیوسته نگه داشته می‌شود تا خرده‌نقطه‌های گوشه حذف شوند.
    """
    from collections import deque as _queue
    width, height = image.size
    pixels = image.load()
    mask = [bytearray(width) for _ in range(height)]
    for y in range(height):
        row = mask[y]
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            if alpha > 100 and min(red, green, blue) > min_light \
                    and (max(red, green, blue) - min(red, green, blue)) < max_spread:
                row[x] = 1

    # گلیف از چند تکهٔ جدا تشکیل شده است (بدنه، برگه، تیک، سینی کاغذ)؛ همهٔ
    # تکه‌های «بزرگ» نگه داشته می‌شوند و فقط خرده‌نقطه‌های تصادفی حذف می‌شوند.
    keep_above = max(40, int(width * height * 0.0002))
    solid = Image.new("L", (width, height), 0)
    solid_pixels = solid.load()
    seen = [bytearray(width) for _ in range(height)]
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            component = []
            queue = _queue([(x, y)])
            seen[y][x] = 1
            while queue:
                cx, cy = queue.popleft()
                component.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < width and 0 <= ny < height and mask[ny][nx] \
                            and not seen[ny][nx]:
                        seen[ny][nx] = 1
                        queue.append((nx, ny))
            if len(component) >= keep_above:
                for px_, py_ in component:
                    solid_pixels[px_, py_] = 255
    return solid


def simple_icon(size, glyph, scale=8):
    """آیکونِ اندازهٔ کوچک — دست‌کشیده، نه کوچک‌شدهٔ تصویر ۱۰۲۴.

    ریشهٔ ایراد: در ۱۰۲۴ نوارِ نئون فقط ۱٫۵٪ عرض دارد؛ در ۱۶ پیکسل می‌شود
    کسری از یک پیکسل و گلیفِ سفید تا لبه می‌رسد — نتیجه: یک لکهٔ سفید با قاب
    نازک. این‌جا قاب با ضخامت واقعیِ یک پیکسل و گلیفِ کوچک‌تر (با حاشیهٔ سرمه‌ای)
    دوباره کشیده می‌شود، بعد کوچک می‌شود؛ هیچ پیکسل سفیدی به لبه نمی‌رسد.
    """
    from PIL import ImageDraw
    big = size * scale
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))

    # بدنهٔ گردِ سرمه‌ای با گرادیان عمودی
    body = Image.new("RGBA", (big, big))
    body_pixels = body.load()
    top, bottom = (2, 28, 82), (2, 48, 96)
    for y in range(big):
        ratio = y / max(1, big - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
        for x in range(big):
            body_pixels[x, y] = color + (255,)
    body_mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(body_mask).rounded_rectangle([0, 0, big - 1, big - 1],
                                                radius=int(big * 0.18), fill=255)
    canvas.paste(body, (0, 0), body_mask)

    # نوارِ نئون: یک حلقهٔ واقعاً یک‌پیکسلی (بالا فیروزه‌ای، پایین آبی)
    inset = max(scale // 2, int(big * 0.07))
    stroke = max(scale // 2, int(big * 0.05))
    ring = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ring_pixels = ring.load()
    ring_mask = Image.new("L", (big, big), 0)
    draw_mask = ImageDraw.Draw(ring_mask)
    draw_mask.rounded_rectangle([inset, inset, big - 1 - inset, big - 1 - inset],
                                radius=max(1, int(big * 0.14)), outline=255,
                                width=stroke)
    ring_top, ring_bottom = (27, 222, 211), (30, 190, 253)
    for y in range(big):
        ratio = y / max(1, big - 1)
        color = tuple(int(ring_top[i] + (ring_bottom[i] - ring_top[i]) * ratio)
                      for i in range(3))
        for x in range(big):
            ring_pixels[x, y] = color + (255,)
    canvas.paste(ring, (0, 0), ring_mask)

    # گلیفِ سفید، کوچک‌تر از قاب، با حاشیهٔ سرمه‌ای در اطراف
    if glyph is not None:
        box = glyph.getbbox()
        if box:
            sprite = glyph.crop(box)
            target_w = int(big * 0.56)
            target_h = max(1, int(target_w * sprite.height / sprite.width))
            white = Image.new("RGBA", (target_w, target_h), (255, 255, 255, 255))
            sprite = sprite.resize((target_w, target_h), Image.LANCZOS)
            canvas.paste(white, ((big - target_w) // 2, (big - target_h) // 2 - int(big * 0.02)),
                         sprite)

    return canvas.resize((size, size), Image.LANCZOS)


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


def write_ico(path, master, glyph=None):
    """فایل ico با لایه‌های BMP (و ۲۵۶ به‌صورت PNG) می‌نویسد."""
    import io as _io
    images = []
    for size in ICO_SIZES:
        # اندازه‌های کوچک دست‌کشیده‌اند (قابِ یک‌پیکسلی + گلیفِ کوچک‌تر)
        small = simple_icon(size, glyph) if size in SIMPLE_SIZES \
            else resize_rgba(master, size)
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


def use_utf8_output():
    """کنسول ویندوز خطِ فرمان را cp1252 می‌بیند و چاپ فارسی می‌شکند."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main():
    use_utf8_output()
    source_path = SOURCE if os.path.isfile(SOURCE) else MASTER
    if source_path == MASTER:
        print("[هشدار] تصویر مادر (icon-source-1024.png) نیست؛ از خروجی قبلی استفاده می‌شود.")
    with Image.open(source_path) as source:
        master = with_margin(drop_faint_alpha(
            bleed_edge_color(clear_white_glow(strip_white_background(source)))))
    master = master.resize((1024, 1024), Image.LANCZOS)
    # ۱.۶۶.۱۲۷: کوچک‌کردنِ نهایی هم لبهٔ روشن می‌سازد (رنگِ درخششِ تصویر مادر با
    # آلفای کم بین پیکسل‌ها پخش می‌شود). پس پاک‌سازی روی نسخهٔ نهایی هم تکرار
    # می‌شود تا هیچ لایه‌ای هالهٔ روشن نگیرد.
    master = drop_faint_alpha(bleed_edge_color(master, passes=3))
    master.save(MASTER)
    glyph = glyph_mask(master)
    for path, size in PNG_TARGETS.items():
        resize_rgba(master, size).save(path)
    for path in ICO_TARGETS:
        write_ico(path, master, glyph)
    print("آیکون‌ها ساخته شدند: گوشه‌های شفاف، لایه‌های کوچک BMP و اندازه‌های "
          "۱۶/۲۰/۲۴ دست‌کشیده.")


if __name__ == "__main__":
    main()
