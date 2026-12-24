package ir.ict.token.app

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.text.InputFilter
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import ir.ict.token.isChallenge
import ir.ict.token.keyWarning
import ir.ict.token.responseForChallenge

/**
 * اپ «جنراتور کد ادمین».
 *
 * جریان ورود ادمین (دو طرفه، کاملاً آفلاین):
 *   ۱. برنامهٔ پرینتر یک **چالش ۴ رقمی** نشان می‌دهد (۶۰ ثانیه معتبر).
 *   ۲. آن چالش را اینجا وارد می‌کنی.
 *   ۳. این اپ **پاسخ ۴ رقمی** می‌دهد.
 *   ۴. پاسخ را در برنامهٔ پرینتر می‌زنی → ادمین.
 *
 * کلید: پیش‌فرض از فایلِ داخل خودِ APK (`assets/admin_key.txt`، همان
 * `androidApp/Key/admin_key.txt`) خوانده می‌شود؛ در صورت نیاز می‌شود یک فایل
 * متنیِ دیگر از گوشی انتخاب کرد یا کلید را دستی زد.
 */
class MainActivity : Activity() {

    private val prefs by lazy { getSharedPreferences("ict_token", Context.MODE_PRIVATE) }
    private var key: String = ""
    private var bundledKey: String = ""

    private lateinit var responseView: TextView
    private lateinit var hintView: TextView
    private lateinit var challengeInput: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.layoutDirection = View.LAYOUT_DIRECTION_RTL
        bundledKey = readBundledKey()
        key = currentKey()
        showMain()
    }

    // ------------------------------------------------------------------ کلیدها

    /** متنِ کلید از فایلِ داخل APK (`assets/admin_key.txt`)؛ اگر نبود، خالی. */
    private fun readBundledKey(): String = try {
        assets.open(ASSET_KEY).bufferedReader(Charsets.UTF_8).use { it.readText() }.trim()
    } catch (e: Exception) {
        ""
    }

    /** کلیدِ فعال: دستی/فایلِ گوشی (اگر باشد) ← کلیدِ داخل برنامه. */
    private fun currentKey(): String {
        val manual = prefs.getString(KEY_TEXT, "") ?: ""
        return if (manual.isNotBlank()) manual else bundledKey
    }

    private fun keySourceLine(): String = when {
        (prefs.getString(KEY_FILE, "") ?: "").isNotBlank() -> {
            val name = prefs.getString(KEY_FILE, "") ?: ""
            "کلید از فایلِ گوشی: $name (${key.trim().length} کاراکتر)"
        }
        (prefs.getString(KEY_TEXT, "") ?: "").isNotBlank() ->
            "کلید دستی (ذخیره‌شده در گوشی) — ${key.trim().length} کاراکتر"
        bundledKey.isNotBlank() -> "کلید از فایلِ داخل برنامه — ${bundledKey.length} کاراکتر"
        else -> "کلیدی تعریف نشده — «تغییر کلید» را بزنید"
    }

    private fun appVersion(): String = try {
        @Suppress("DEPRECATION")
        val info = packageManager.getPackageInfo(packageName, 0)
        @Suppress("DEPRECATION")
        val code = if (android.os.Build.VERSION.SDK_INT >= 28) {
            info.longVersionCode
        } else {
            info.versionCode.toLong()
        }
        "نسخهٔ ${info.versionName} ($code)"
    } catch (e: Exception) {
        "نسخه نامعلوم"
    }

    // ---------------------------------------------------------------- ابزارک‌ها

    private fun dp(value: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

    private fun column(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        setPadding(dp(24), dp(28), dp(24), dp(24))
        setBackgroundColor(Color.parseColor("#F4F6FB"))
    }

    private fun label(text: String, size: Float, color: String, bold: Boolean = false): TextView =
        TextView(this).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
            setTextColor(Color.parseColor(color))
            gravity = Gravity.CENTER
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

    private fun button(text: String, onClick: () -> Unit): Button =
        Button(this).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
            setOnClickListener { onClick() }
        }

    private fun setRoot(view: View) {
        setContentView(ScrollView(this).apply { addView(view) })
    }

    private fun gap(parent: LinearLayout, height: Int) {
        parent.addView(View(this), LinearLayout.LayoutParams(1, dp(height)))
    }

    // ----------------------------------------------------------- صفحهٔ اصلی

    private fun showMain() {
        val root = column()

        root.addView(label("جنراتور کد ادمین", 24f, "#011B4E", bold = true))
        gap(root, 6)
        root.addView(label("کد ورودِ ۴ رقمی برای برنامهٔ پرینتر", 14f, "#5A6B8C"))
        gap(root, 20)

        root.addView(
            label(
                "۱) کد ۴ رقمی که برنامهٔ پرینتر نشان می‌دهد را اینجا بزنید\n" +
                    "۲) کدِ زیر را بگیرید و در برنامهٔ پرینتر وارد کنید",
                13f, "#5A6B8C",
            )
        )
        gap(root, 14)

        challengeInput = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_NUMBER
            filters = arrayOf(InputFilter.LengthFilter(4))
            hint = "کدِ برنامهٔ پرینتر"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f)
            gravity = Gravity.CENTER
            layoutParams = LinearLayout.LayoutParams(dp(180), LinearLayout.LayoutParams.WRAP_CONTENT)
        }
        root.addView(challengeInput)
        gap(root, 10)

        hintView = label("", 13f, "#B3261E")
        root.addView(hintView)
        gap(root, 6)

        root.addView(button("ساختن کد ورود") { buildResponse() })
        gap(root, 18)

        responseView = label("----", 64f, "#0E7C4A", bold = true).apply {
            typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
            letterSpacing = 0.15f
        }
        root.addView(responseView)
        gap(root, 12)

        root.addView(label("این کد را در برنامهٔ پرینتر وارد کنید.", 13f, "#5A6B8C"))
        gap(root, 4)
        root.addView(label("کدِ خودِ پرینتر تا ۶۰ ثانیه معتبر است؛ بعد از آن «کد تازه».", 12f, "#8592A8"))
        gap(root, 20)

        root.addView(button("پاک‌کردن") {
            challengeInput.setText("")
            responseView.text = "----"
            hintView.text = ""
        })
        gap(root, 26)

        root.addView(label(keySourceLine(), 12f, "#8592A8"))
        gap(root, 4)
        root.addView(label(appVersion(), 12f, "#8592A8"))
        gap(root, 14)

        root.addView(button("انتخاب فایل کلید از گوشی (txt)") { pickKeyFile() })
        gap(root, 8)
        root.addView(button("تغییر کلید دستی") { showKeyEditor() })
        if (bundledKey.isNotBlank() && (prefs.getString(KEY_TEXT, "") ?: "").isNotBlank()) {
            gap(root, 8)
            root.addView(button("استفاده از کلیدِ داخل برنامه") {
                prefs.edit().remove(KEY_TEXT).remove(KEY_FILE).apply()
                key = currentKey()
                showMain()
            })
        }

        setRoot(root)
    }

    private fun buildResponse() {
        val challenge = challengeInput.text.toString().trim()
        if (!isChallenge(challenge)) {
            hintView.text = "کد باید دقیقاً ۴ رقم باشد."
            responseView.text = "----"
            return
        }
        val problem = keyWarning(key)
        if (problem != null) {
            hintView.text = problem
            responseView.text = "----"
            return
        }
        hintView.text = ""
        responseView.text = responseForChallenge(key, challenge)
    }

    // ------------------------------------------------------------ فایلِ کلید

    private fun pickKeyFile() {
        val intent = Intent(Intent.ACTION_GET_CONTENT).apply {
            type = "text/plain"
            addCategory(Intent.CATEGORY_OPENABLE)
        }
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(Intent.createChooser(intent, "انتخاب فایل کلید"), REQ_KEY_FILE)
        } catch (e: Exception) {
            hintView.text = "انتخاب فایل روی این گوشی ممکن نشد."
        }
    }

    @Deprecated("برای Activity بدون AndroidX")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQ_KEY_FILE || resultCode != RESULT_OK) return
        val uri: Uri = data?.data ?: return
        val text = readTextFile(uri)
        if (text == null) {
            hintView.text = "فایل خوانده نشد."
            return
        }
        val problem = keyWarning(text)
        if (problem != null) {
            hintView.text = problem
            return
        }
        val name = uri.lastPathSegment?.substringAfterLast('/') ?: "فایل کلید"
        prefs.edit().putString(KEY_TEXT, text.trim()).putString(KEY_FILE, name).apply()
        key = currentKey()
        showMain()
        hintView.text = "کلید از فایل «$name» خوانده شد."
    }

    private fun readTextFile(uri: Uri): String? = try {
        contentResolver.openInputStream(uri)?.use { stream ->
            stream.readBytes().toString(Charsets.UTF_8).removePrefix("\uFEFF")
        }
    } catch (e: Exception) {
        null
    }

    // ------------------------------------------------------------ ویرایش دستی

    private fun showKeyEditor() {
        val root = column()
        root.addView(label("تغییر کلید", 22f, "#011B4E", bold = true))
        gap(root, 10)
        root.addView(
            label(
                "کلیدِ پیش‌فرض داخل خودِ برنامه است (androidApp/Key/admin_key.txt).\n" +
                    "اینجا فقط اگر بخواهید کلید دیگری در همین گوشی بگذارید.",
                13f, "#5A6B8C",
            )
        )
        gap(root, 14)

        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT
            hint = "کلید"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            setText(prefs.getString(KEY_TEXT, "") ?: "")
            gravity = Gravity.CENTER
        }
        root.addView(input)
        gap(root, 12)

        val warning = label("", 13f, "#B3261E")
        root.addView(warning)
        gap(root, 10)

        root.addView(button("ذخیره") {
            val problem = keyWarning(input.text.toString())
            if (problem != null) {
                warning.text = problem
                return@button
            }
            prefs.edit().putString(KEY_TEXT, input.text.toString().trim()).remove(KEY_FILE).apply()
            key = currentKey()
            showMain()
        })
        gap(root, 8)
        root.addView(button("برگشت") { showMain() })

        setRoot(root)
    }

    private companion object {
        const val KEY_TEXT = "key_text"
        const val KEY_FILE = "key_file"
        const val ASSET_KEY = "admin_key.txt"
        const val REQ_KEY_FILE = 1001
    }
}
