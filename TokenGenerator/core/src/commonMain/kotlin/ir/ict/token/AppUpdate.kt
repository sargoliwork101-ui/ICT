package ir.ict.token

/**
 * «به‌روزرسانی از داخلِ خودِ اپ» (۱.۳.۰).
 *
 * تصمیم‌های صاحب پروژه: آپدیت از **GitHub Releases** خوانده شود و هیچ‌وقت خودسر
 * نصب نشود؛ اپ فقط می‌گوید «نسخهٔ تازه هست» و با دکمهٔ خودِ کاربر دانلود/نصب
 * می‌کند. هرچیزِ شبکه‌ای فقط با فشردنِ همان دکمه اجرا می‌شود (اپ آفلاین می‌ماند).
 *
 * این فایل هیچ وابستگی‌ای به اندروید ندارد تا روی JVM هم تست شود؛ خواندنِ JSON و
 * دانلود در خودِ اپ (``MainActivity``) انجام می‌شود.
 */
object AppUpdate {

    /** ریپو‌ی عمومی که Releaseها در آن منتشر می‌شوند. */
    const val REPO: String = "sargoliwork101-ui/ICT"

    /** پیشوندِ تگِ Releaseهای این اپ: ``token-v1.3.0`` */
    const val TAG_PREFIX: String = "token-v"

    /** نشانیِ «آخرین Release» در API گیت‌هاب (بدون توکن، فقط خواندن). */
    const val LATEST_RELEASE_URL: String = "https://api.github.com/repos/$REPO/releases/latest"

    /** صفحهٔ Releaseها برای وقتی که کاربر می‌خواهد دستی ببیند. */
    const val RELEASES_PAGE: String = "https://github.com/$REPO/releases"

    /** نامِ فایلِ APK که گردانندهٔ بیلد در Release می‌گذارد. */
    const val APK_EXTENSION: String = ".apk"

    /**
     * متنِ نسخه را به شکلِ قابلِ مقایسه درمی‌آورد: پیشوندِ ``token-v``/``v`` و
     * هر چیزِ اضافه حذف می‌شود. ``token-v1.3.0`` → ``1.3.0`` · ``v1.2`` → ``1.2``
     */
    fun cleanVersion(text: String?): String {
        var value = (text ?: "").trim()
        if (value.startsWith(TAG_PREFIX, ignoreCase = true)) {
            value = value.substring(TAG_PREFIX.length)
        } else if (value.startsWith("token-", ignoreCase = true)) {
            value = value.substring("token-".length)
        }
        if (value.startsWith("v", ignoreCase = true)) value = value.substring(1)
        val digits = StringBuilder()
        for (ch in value) {
            if (ch.isDigit() || ch == '.') {
                digits.append(ch)
            } else {
                break
            }
        }
        return digits.toString().trim('.')
    }

    /** مقایسهٔ دو نسخه: مثبت = a تازه‌تر، صفر = یکی، منفی = b تازه‌تر. */
    fun compareVersions(a: String?, b: String?): Int {
        val left = cleanVersion(a).split('.').map { it.toLongOrNull() ?: 0L }
        val right = cleanVersion(b).split('.').map { it.toLongOrNull() ?: 0L }
        val size = maxOf(left.size, right.size)
        for (index in 0 until size) {
            val one = left.getOrElse(index) { 0L }
            val two = right.getOrElse(index) { 0L }
            if (one != two) return if (one > two) 1 else -1
        }
        return 0
    }

    /** آیا نسخهٔ منتشرشده از نسخهٔ نصب‌شده تازه‌تر است؟ */
    fun isNewer(remote: String?, local: String?): Boolean =
        compareVersions(remote, local) > 0

    /** تگِ Release برای یک نسخه: ``1.3.0`` → ``token-v1.3.0`` */
    fun tagFor(version: String): String = TAG_PREFIX + cleanVersion(version)

    /**
     * از میانِ فایل‌های Release، نخستین APK را برمی‌گرداند.
     * خروجی: جفتِ ``(نام, نشانی دانلود)`` یا ``null``.
     */
    fun pickApkAsset(names: List<String>, urls: List<String>): Pair<String, String>? {
        for (index in names.indices) {
            val name = names[index]
            if (!name.endsWith(APK_EXTENSION, ignoreCase = true)) continue
            val url = urls.getOrElse(index) { "" }
            if (url.isBlank()) continue
            return name to url
        }
        return null
    }
}
