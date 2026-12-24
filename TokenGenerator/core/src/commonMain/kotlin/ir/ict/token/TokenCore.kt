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

/** چهار رقم برای یک خمسهٔ مشخص. */
fun codeForWindow(key: ByteArray, window: Long): String {
    val mac = hmacSha256(key, window.toString().encodeToByteArray())
    var acc = 0L
    for (b in mac) {
        acc = (acc * 256 + (b.toInt() and 0xFF)) % 10000L
    }
    return acc.toString().padStart(4, '0')
}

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
