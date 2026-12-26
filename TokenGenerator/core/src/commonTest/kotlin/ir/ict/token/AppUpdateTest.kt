package ir.ict.token

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * تستِ «به‌روزرسانی از داخلِ اپ» (۱.۳.۰) — بدون اندروید، فقط منطقِ مقایسهٔ نسخه.
 *
 * قانون: کوچک‌ترین اشتباه در مقایسه یعنی یا آپدیتِ الکی نشان داده شود یا نسخهٔ
 * تازه هیچ‌وقت دیده نشود؛ پس مرزها این‌جا قفل می‌شوند.
 */
class AppUpdateTest {

    @Test
    fun cleanVersion_strips_tag_prefixes() {
        assertEquals("1.3.0", AppUpdate.cleanVersion("token-v1.3.0"))
        assertEquals("1.3.0", AppUpdate.cleanVersion("v1.3.0"))
        assertEquals("1.3.0", AppUpdate.cleanVersion("1.3.0"))
        assertEquals("1.3.0", AppUpdate.cleanVersion("  token-1.3.0  "))
        assertEquals("1.3.0", AppUpdate.cleanVersion("token-v1.3.0-beta"))
        assertEquals("", AppUpdate.cleanVersion(null))
        assertEquals("", AppUpdate.cleanVersion("بدون نسخه"))
    }

    @Test
    fun compareVersions_handles_missing_parts() {
        assertEquals(1, AppUpdate.compareVersions("1.3", "1.2.9"))
        assertEquals(-1, AppUpdate.compareVersions("1.2", "1.2.1"))
        assertEquals(0, AppUpdate.compareVersions("1.2", "1.2.0"))
        assertEquals(1, AppUpdate.compareVersions("2.0.0", "1.99.99"))
        assertEquals(-1, AppUpdate.compareVersions("1.10", "1.9.9"))
        assertEquals(0, AppUpdate.compareVersions("1.2.0", "1.2.0"))
    }

    @Test
    fun compareVersions_compares_numbers_not_strings() {
        // رشته‌ای مقایسه‌کردن «10» و «9» را برعکس می‌گرفت
        assertEquals(1, AppUpdate.compareVersions("1.10.0", "1.9.0"))
        assertEquals(-1, AppUpdate.compareVersions("1.9.0", "1.10.0"))
        assertEquals(1, AppUpdate.compareVersions("token-v1.10.0", "v1.9.0"))
    }

    @Test
    fun isNewer_against_the_installed_version() {
        assertTrue(AppUpdate.isNewer("token-v1.3.0", "1.2.0"))
        assertFalse(AppUpdate.isNewer("token-v1.2.0", "1.2.0"))
        assertFalse(AppUpdate.isNewer("token-v1.1.9", "1.2.0"))
        assertFalse(AppUpdate.isNewer(null, "1.2.0"))
        assertFalse(AppUpdate.isNewer("", "1.2.0"))
    }

    @Test
    fun tagFor_round_trips() {
        assertEquals("token-v1.3.0", AppUpdate.tagFor("1.3.0"))
        assertEquals("token-v1.3.0", AppUpdate.tagFor("token-v1.3.0"))
        assertEquals("token-v1.3.0", AppUpdate.cleanVersion(AppUpdate.tagFor("v1.3.0")).let {
            "token-v" + it
        })
    }

    @Test
    fun pickApkAsset_skips_non_apk_and_empty_urls() {
        val picked = AppUpdate.pickApkAsset(
            listOf("notes.txt", "ICT-Token-token-v1.3.0.apk", "second.apk"),
            listOf("https://example/notes", "https://example/first", "https://example/second"),
        )
        assertEquals("ICT-Token-token-v1.3.0.apk", picked?.first)
        assertEquals("https://example/first", picked?.second)

        assertNull(AppUpdate.pickApkAsset(listOf("notes.txt"), listOf("https://example")))
        assertNull(AppUpdate.pickApkAsset(listOf("x.apk"), listOf("")))
        assertNull(AppUpdate.pickApkAsset(emptyList(), emptyList()))
    }

    @Test
    fun constants_point_at_the_public_repo() {
        assertTrue(AppUpdate.LATEST_RELEASE_URL.startsWith("https://api.github.com/repos/"))
        assertEquals(AppUpdate.REPO, "sargoliwork101-ui/ICT")
        assertEquals("token-v1.3.0", AppUpdate.TAG_PREFIX + "1.3.0")
    }
}
