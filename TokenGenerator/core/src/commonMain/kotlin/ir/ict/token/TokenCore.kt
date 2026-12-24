package ir.ict.token

/**
 * هستهٔ مشترکِ «کد ادمین» — یک بار نوشته می‌شود، روی گوشی/دسکتاپ/iOS یکی است.
 *
 * قرارداد (نگاه کنید به ``reference/token_reference.py``):
 *   کد = (HMAC-SHA256(کلید, رشتهٔ شمارهٔ پنجره) mod 10000) با صفرِ پیشوند، ۴ رقم.
 *   هر پنجره ۶۰ ثانیه است؛ کلید همان متنِ فایلِ کلید روی کامپیوتر است.
 */

/** طول هر پنجرهٔ زمانی به ثانیه: هر کد دقیقاً ۶۰ ثانیه زنده است. */
const val WINDOW_SECONDS: Int = 60

/** HMAC-SHA256؛ روی اندروید و JVM با ``javax.crypto`` انجام می‌شود (بدون کتابخانهٔ بیرونی). */
expect fun hmacSha256(key: ByteArray, message: ByteArray): ByteArray

/** متنِ کلید (فایلِ کلید) → بایت؛ فاصله‌های دو سر و خطِ جدید حذف می‌شوند. */
fun keyBytes(keyText: String): ByteArray = keyText.trim().encodeToByteArray()

/** شمارهٔ پنجرهٔ ۶۰ ثانیه‌ای برای یک لحظهٔ یونیکس. */
fun windowOf(unixSeconds: Long): Long = unixSeconds / WINDOW_SECONDS

/** ۳۲ بایت هش را به ۴ رقم (صفرِ پیشوند) تبدیل می‌کند. */
fun digits4(mac: ByteArray): String {
    var acc = 0L
    for (b in mac) {
        acc = (acc * 256 + (b.toInt() and 0xFF)) % 10000L
    }
    return acc.toString().padStart(4, '0')
}

/** چهار رقم برای یک خمسهٔ مشخص (کدِ زمانیِ ۶۰ ثانیه‌ای). */
fun codeForWindow(key: ByteArray, window: Long): String =
    digits4(hmacSha256(key, window.toString().encodeToByteArray()))

/**
 * پیشوندِ دامنه: کدِ چالشی و کدِ زمانی با یک کلید ساخته می‌شوند ولی نباید
 * هرگز با هم اشتباه شوند.
 */
const val CHALLENGE_PREFIX: String = "ADMIN|"

/** آیا ورودی همان چالشِ ۴ رقمیِ برنامهٔ پرینتر است؟ */
fun isChallenge(text: String): Boolean {
    val trimmed = text.trim()
    return trimmed.length == 4 && trimmed.all { it in '0'..'9' }
}

/**
 * پاسخِ ۴ رقمی برای چالشی که **برنامهٔ پرینتر** نشان می‌دهد.
 *
 * جریان: پرینتر یک چالشِ ۴ رقمی نشان می‌دهد → در گوشی وارد می‌شود →
 * همین تابع پاسخ را می‌دهد → پاسخ در پرینتر زده می‌شود.
 * پرینتر خودش چالش را یکبارمصرف و ۶۰ ثانیه‌ای می‌کند.
 */
fun responseForChallenge(keyText: String, challenge: String): String =
    digits4(
        hmacSha256(
            keyBytes(keyText),
            (CHALLENGE_PREFIX + challenge.trim()).encodeToByteArray(),
        )
    )

/** چهار رقم برای یک لحظهٔ یونیکس. */
fun codeAt(keyText: String, unixSeconds: Long): String =
    codeForWindow(keyBytes(keyText), windowOf(unixSeconds))

/** ثانیهٔ باقی‌ماندهٔ پنجرهٔ جاری (۱ تا ۶۰). */
fun secondsLeft(unixSeconds: Long): Int =
    (WINDOW_SECONDS - (unixSeconds % WINDOW_SECONDS)).toInt()

/**
 * هشدارِ کلیدِ ضعیف؛ خالی یعنی «مشکلی نیست».
 * کلید کوتاه کار می‌کند، ولی حدس‌زدنش آسان است.
 */
fun keyWarning(keyText: String): String? {
    val trimmed = keyText.trim()
    return when {
        trimmed.isEmpty() -> "کلید خالی است."
        trimmed.length < 8 -> "کلید کوتاه است؛ حداقل ۸ کاراکتر بگذارید."
        else -> null
    }
}
