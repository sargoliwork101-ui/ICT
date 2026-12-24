package ir.ict.token

import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** اندروید: HMAC-SHA256 با ``javax.crypto`` — بدون هیچ کتابخانهٔ اضافه. */
actual fun hmacSha256(key: ByteArray, message: ByteArray): ByteArray {
    val mac = Mac.getInstance("HmacSHA256")
    mac.init(SecretKeySpec(key, "HmacSHA256"))
    return mac.doFinal(message)
}
