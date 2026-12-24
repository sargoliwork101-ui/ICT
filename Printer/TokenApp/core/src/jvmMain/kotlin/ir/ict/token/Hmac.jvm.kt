package ir.ict.token

import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** JVM/دسکتاپ: همان پیاده‌سازی، برای اینکه بعداً نسخهٔ ویندوزی هم همین کد را بدهد. */
actual fun hmacSha256(key: ByteArray, message: ByteArray): ByteArray {
    val mac = Mac.getInstance("HmacSHA256")
    mac.init(SecretKeySpec(key, "HmacSHA256"))
    return mac.doFinal(message)
}
