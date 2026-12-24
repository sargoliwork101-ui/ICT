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

# ---- طرحِ تازه (۱.۶۶.۱۲۹): آیکونِ بی‌زمینه ----
WITH_RING = True          # قابِ نئونِ نازک دورِ گلیف (بدون پرشدن)
RING_INSET_RATIO = 0.065  # فاصلهٔ قاب از لبهٔ بوم
RING_STROKE_RATIO = 0.045 # ضخامت قاب
GLYPH_RATIO = 0.66        # نسبتِ گلیف به بوم
GLYPH_GREEN = (0, 166, 84)   # همان سبزِ تیکِ تصویر مادر
RING_TOP = (27, 222, 211)
RING_BOTTOM = (30, 163, 253)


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
    """تغییر اندازه با آلفای پیش‌ضرب‌شده تا لبه‌ها هالهٔ تیره/روشن نگیرند.

    `size` می‌تواند یک عدد (مربع) یا یک جفت `(عرض, ارتفاع)` باشد.

    ۱.۶۶.۱۲۸: نسخهٔ قبلی از `ImageMath.lambda_eval` با تقسیم اعشاری استفاده
    می‌کرد و روی ویندوز (Pillow نصب‌شدهٔ کاربر) با خطای
    «TypeError: color must be int or single-element tuple» ساخت آیکون را
    می‌شکست. حالا فقط از `ImageChops.multiply` (ضرب ۸بیتیِ استاندارد) و یک
    حلقهٔ سادهٔ پایتونی برای تقسیم استفاده می‌شود — روی هر نسخهٔ Pillow کار
    می‌کند و روی اندازه‌های کوچک (حداکثر ۲۵۶×۲۵۶) هزینه‌ای ندارد.
    """
    from PIL import ImageChops
    target = (size, size) if isinstance(size, int) else tuple(size)
    red, green, blue, alpha = image.convert("RGBA").split()
    premultiplied = Image.merge("RGB", (ImageChops.multiply(red, alpha),
                                        ImageChops.multiply(green, alpha),
                                        ImageChops.multiply(blue, alpha)))
    small = premultiplied.resize(target, Image.LANCZOS)
    small_alpha = alpha.resize(target, Image.LANCZOS)
    result = Image.merge("RGBA", small.split() + (small_alpha,))
    pixels = result.load()
    alphas = small_alpha.load()
    for y in range(target[1]):
        for x in range(target[0]):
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


def _is_plate(red, green, blue):
    """آیا این رنگ، «زمینه»ی حذف‌شده است؟ (سرمه‌ایِ بدنه یا فیروزه‌ایِ قاب)"""
    navy = (blue - red) > 40 and green < 130
    teal = (blue > 130 and green > 130 and red < 120
            and (max(red, green, blue) - min(red, green, blue)) > 60)
    return navy or teal


def glyph_sprite(image, min_alpha=90, min_share=0.004):
    """گلیفِ سفید + تیکِ سبز، جدا از زمینه — همان چیزی که می‌ماند.

    ۱.۶۶.۱۲۹: صاحب پروژه گفت «آیکون نباید زمینه داشته باشد». بدنهٔ سرمه‌ای و
    نوارِ فیروزه‌ایِ پشتِ گلیف حذف می‌شوند و فقط خودِ گلیف می‌ماند. برای اینکه
    خرده‌نقطه‌های گوشه (اثرِ قاب) هم نمانند، فقط تکه‌های به‌هم‌پیوستهٔ بزرگ
    نگه داشته می‌شوند.
    """
    image = image.convert("RGBA")
    width, height = image.size
    pixels = image.load()
    mask = [bytearray(width) for _ in range(height)]
    for y in range(height):
        row = mask[y]
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            if alpha >= min_alpha and not _is_plate(red, green, blue):
                row[x] = 1

    keep_above = max(400, int(width * height * min_share))
    sprite = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sprite_pixels = sprite.load()
    seen = [bytearray(width) for _ in range(height)]
    for y in range(height):
        for x in range(width):
            if not mask[y][x] or seen[y][x]:
                continue
            component = []
            queue = deque([(x, y)])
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
                    red, green, blue, _alpha = pixels[px_, py_]
                    # ۱.۶۶.۱۲۹: گلیف تخت است (سفید + سبز). رنگ‌های میانی — لبهٔ
                    # آنتی‌الیاس و سایهٔ نرمِ دورِ پرینتر — به سفیدِ خالص یا سبزِ
                    # خالص تبدیل می‌شوند؛ وگرنه در ۱۶/۲۰ پیکسل یک هالهٔ خاکستری
                    # دورِ گلیف می‌ماند.
                    if green - max(red, blue) > 30:
                        sprite_pixels[px_, py_] = GLYPH_GREEN + (255,)
                    else:
                        sprite_pixels[px_, py_] = (255, 255, 255, 255)
    box = sprite.getbbox()
    return sprite.crop(box) if box else sprite


def neon_ring(size):
    """قابِ نئونِ گرد — فقط یک حلقهٔ نازک، **بدون هیچ پرشدنی**.

    چون زمینه شفاف است، این حلقه تنها چیزی است که آیکون را روی پس‌زمینهٔ روشن
    هم دیده‌شدنی می‌کند (گلیفِ سفیدِ تنها روی میزکارِ سفید محو می‌شود).
    """
    if not WITH_RING:
        return Image.new("RGBA", (size, size), (0, 0, 0, 0))
    from PIL import ImageDraw
    scale = 16 if size <= 24 else 4
    big = size * scale
    inset = max(scale, int(big * RING_INSET_RATIO))
    stroke = max(scale, int(big * RING_STROKE_RATIO))
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [inset, inset, big - 1 - inset, big - 1 - inset],
        radius=int(big * 0.22), outline=255, width=stroke)
    column = Image.new("RGBA", (1, big))
    column_pixels = column.load()
    for y in range(big):
        ratio = y / max(1, big - 1)
        column_pixels[0, y] = tuple(
            int(RING_TOP[i] + (RING_BOTTOM[i] - RING_TOP[i]) * ratio)
            for i in range(3)) + (255,)
    colors = column.resize((big, big))
    ring = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ring.paste(colors, (0, 0), mask)
    return resize_rgba(ring, size)


def simple_glyph(size, supersample=16):
    """گلیفِ سادهٔ دست‌کشیده برای ۱۶/۲۰/۲۴ — مثل آیکون‌های واقعی ویندوز.

    گلیفِ تصویر مادر جزئیاتِ ریز دارد (شکافِ بازوها، لبهٔ برگه)؛ در ۱۶ پیکسل
    همان جزئیات به «لکهٔ خاکستری» تبدیل می‌شود. این‌جا پرینتر با چند شکلِ ساده
    (برگه، لبه، بدنه، سینی) و یک تیکِ سبزِ ضخیم کشیده می‌شود و بعد کوچک می‌شود.
    """
    if not SIMPLE_SIZES or size > max(SIMPLE_SIZES):
        return None
    from PIL import ImageDraw
    big = size * supersample

    def unit(value):
        return int(round(value * big))

    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    white = (255, 255, 255, 255)
    draw.rounded_rectangle([unit(0.31), unit(0.15), unit(0.69), unit(0.50)],
                           radius=unit(0.03), fill=white)          # برگه
    draw.rounded_rectangle([unit(0.19), unit(0.47), unit(0.81), unit(0.57)],
                           radius=unit(0.02), fill=white)          # لبهٔ بالای بدنه
    draw.rounded_rectangle([unit(0.13), unit(0.62), unit(0.87), unit(0.83)],
                           radius=unit(0.04), fill=white)          # بدنه
    draw.rounded_rectangle([unit(0.30), unit(0.85), unit(0.70), unit(0.94)],
                           radius=unit(0.02), fill=white)          # سینی کاغذ
    draw.line([(unit(0.38), unit(0.30)), (unit(0.46), unit(0.38)),
               (unit(0.63), unit(0.20))],
              fill=GLYPH_GREEN + (255,), width=max(1, unit(0.05)), joint="curve")
    return layer.resize((size, size), Image.LANCZOS)


def compose_icon(sprite, size):
    """آیکونِ نهایی: گلیف وسطِ بومِ کاملاً شفاف، با قابِ نئونِ اختیاری."""
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(neon_ring(size))
    simple = simple_glyph(max(1, int(round(size * GLYPH_RATIO))))
    if simple is not None:                 # ۱۶/۲۰/۲۴: گلیفِ دست‌کشیده
        canvas.alpha_composite(simple, ((size - simple.width) // 2,
                                        (size - simple.height) // 2 - int(size * 0.02)))
        return canvas
    scale = 4
    big = size * scale
    target = int(big * GLYPH_RATIO)
    ratio = target / float(max(sprite.width, sprite.height))
    glyph_big = resize_rgba(sprite, (max(1, int(round(sprite.width * ratio))),
                                     max(1, int(round(sprite.height * ratio)))))
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer.alpha_composite(glyph_big, ((big - glyph_big.width) // 2,
                                      (big - glyph_big.height) // 2))
    canvas.alpha_composite(resize_rgba(layer, size))
    return canvas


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


def write_ico(path, sprite):
    """فایل ico را از آیکونِ بی‌زمینه می‌سازد (BMP برای همه، PNG برای ۲۵۶)."""
    import io as _io
    images = []
    for size in ICO_SIZES:
        layer = compose_icon(sprite, size)
        if size == PNG_LAYER:
            buffer = _io.BytesIO()
            layer.save(buffer, format="PNG")
            payload = buffer.getvalue()
        else:
            payload = _bmp_layer(layer)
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
        art = with_margin(drop_faint_alpha(
            bleed_edge_color(clear_white_glow(strip_white_background(source)))))
    art = art.resize((1024, 1024), Image.LANCZOS)
    # ۱.۶۶.۱۲۷: کوچک‌کردنِ نهایی هم لبهٔ روشن می‌سازد، پس پاک‌سازی تکرار می‌شود.
    art = drop_faint_alpha(bleed_edge_color(art, passes=3))

    sprite = glyph_sprite(art)
    if sprite.getbbox() is None:
        raise SystemExit("[خطا] گلیف در تصویر مادر پیدا نشد.")
    compose_icon(sprite, 1024).save(MASTER)
    for path, size in PNG_TARGETS.items():
        compose_icon(sprite, size).save(path)
    for path in ICO_TARGETS:
        write_ico(path, sprite)
    print("آیکون‌ها ساخته شدند: بدون زمینه (شفاف)، گلیف + قابِ نئون، "
          "اندازه‌های ۱۶ تا ۲۵۶.")


if __name__ == "__main__":
    main()
