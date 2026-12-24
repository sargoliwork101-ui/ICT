package ir.ict.token

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertNotNull

/**
 * بردارهای تست از ``reference/token_reference.py`` گرفته شده‌اند؛ اگر این‌ها پاس
 * شوند، کدِ گوشی و کدِ کامپیوتر همیشه یکی است.
 */
class TokenCoreTest {

    private fun hex(bytes: ByteArray): String =
        bytes.joinToString("") { b ->
            val v = b.toInt() and 0xFF
            val s = v.toString(16)
            if (s.length == 1) "0$s" else s
        }

    @Test
    fun hmacMatchesRfc4231() {
        // بردار رسمی RFC 4231 (case 1)
        val mac = hmacSha256(
            "0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b".hexToBytes(),
            "Hi There".encodeToByteArray(),
        )
        assertEquals("b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7", hex(mac))
    }

    @Test
    fun knownVectors() {
        assertEquals("3616", codeAt("ICT-Printer-Admin-Key", 0))
        assertEquals("3154", codeAt("ICT-Printer-Admin-Key", 1766400000))
        assertEquals("3154", codeAt("ICT-Printer-Admin-Key", 1766400059))
        assertEquals("7889", codeAt("ICT-Printer-Admin-Key", 1766400060))
        assertEquals("9873", codeAt("simplekey", 1234567890))
        assertEquals("5642", codeAt("کلید فارسی من", 1766400000))
        assertEquals("8985", codeAt("x", 1766400000))
    }

    @Test
    fun keyIsTrimmed() {
        assertEquals(codeAt("simplekey", 1234567890), codeAt("  simplekey \r\n", 1234567890))
    }

    @Test
    fun windowIsSixtySeconds() {
        assertEquals(0L, windowOf(0))
        assertEquals(0L, windowOf(59))
        assertEquals(1L, windowOf(60))
        assertEquals(29440000L, windowOf(1766400000))
    }

    @Test
    fun secondsLeftCountsDown() {
        assertEquals(60, secondsLeft(0))
        assertEquals(1, secondsLeft(59))
        assertEquals(60, secondsLeft(60))
        assertEquals(30, secondsLeft(1766400030))
    }

    @Test
    fun codeIsAlwaysFourDigits() {
        var seconds = 1766400000L
        repeat(500) {
            val code = codeAt("ICT-Printer-Admin-Key", seconds)
            assertEquals(4, code.length, "کد باید ۴ رقم باشد: $code")
            assertEquals(true, code.all { it in '0'..'9' })
            seconds += 37
        }
    }

    @Test
    fun keyWarning() {
        assertNotNull(keyWarning(""))
        assertNotNull(keyWarning("   "))
        assertNotNull(keyWarning("abc"))
        assertNull(keyWarning("abcdefgh"))
        assertNull(keyWarning(" ICT-Printer-Admin-Key "))
    }

    private fun String.hexToBytes(): ByteArray {
        val out = ByteArray(length / 2)
        for (i in out.indices) {
            out[i] = substring(i * 2, i * 2 + 2).toInt(16).toByte()
        }
        return out
    }
}
