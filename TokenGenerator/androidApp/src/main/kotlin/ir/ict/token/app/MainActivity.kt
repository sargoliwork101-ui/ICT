package ir.ict.token.app

import android.app.Activity
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import ir.ict.token.codeAt
import ir.ict.token.keyWarning
import ir.ict.token.secondsLeft

/**
 * اپ گوشی «کد ادمین ICT».
 *
 * - بار اول کلید را تایپ می‌کنی (همان متنِ فایلِ کلید روی کامپیوتر).
 * - بعد از آن، صفحه فقط ۴ رقم + شمارندهٔ ۶۰ ثانیه نشان می‌دهد.
 * - هیچ اینترنتی لازم نیست؛ همه‌چیز روی خودِ گوشی حساب می‌شود.
 */
class MainActivity : Activity() {

    private val prefs by lazy { getSharedPreferences("ict_token", Context.MODE_PRIVATE) }
    private val handler = Handler(Looper.getMainLooper())
    private var running = false
    private var key: String = ""
    /** کلیدِ همراهِ اپ: همان فایل androidApp/Key/admin_key.txt که هنگام بیلد داخل APK می‌رود. */
    private var bundledKey: String = ""

    private lateinit var codeView: TextView
    private lateinit var secondsView: TextView
    private lateinit var progress: ProgressBar

    private val tick = object : Runnable {
        override fun run() {
            if (!running) return
            renderCode()
            handler.postDelayed(this, 250L)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.layoutDirection = View.LAYOUT_DIRECTION_RTL
        bundledKey = readBundledKey()
        key = prefs.getString(KEY_TEXT, "") ?: ""
        if (key.isBlank()) key = bundledKey
        if (key.isBlank()) showSetup() else showCode()
    }

    override fun onResume() {
        super.onResume()
        running = true
        handler.post(tick)
    }

    override fun onPause() {
        running = false
        handler.removeCallbacks(tick)
        super.onPause()
    }

    /** متنِ کلید از فایلِ داخل APK (`assets/admin_key.txt`)؛ اگر نبود، خالی. */
    private fun readBundledKey(): String = try {
        assets.open(ASSET_KEY).bufferedReader(Charsets.UTF_8).use { it.readText() }.trim()
    } catch (e: Exception) {
        ""
    }

    // ---------------------------------------------------------------- ابزارک‌ها

    private fun dp(value: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

    private fun column(): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        setPadding(dp(24), dp(32), dp(24), dp(24))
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
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            setOnClickListener { onClick() }
        }

    private fun setRoot(view: View) {
        setContentView(ScrollView(this).apply { addView(view) })
    }

    // ------------------------------------------------------------ صفحهٔ ثبت کلید

    private fun showSetup() {
        val root = column()

        root.addView(label("کد ادمین ICT", 26f, "#122447", bold = true))
        root.addView(label("کلید را یک بار وارد کنید", 16f, "#5A6B8C"))
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(16)))

        root.addView(
            label(
                "کلید به‌طور پیش‌فرض از فایلِ داخل خودِ برنامه خوانده می‌شود " +
                    "(androidApp/Key/admin_key.txt).\n" +
                    "فقط اگر خواستید کلید دیگری در همین گوشی بگذارید، اینجا تایپ کنید.",
                14f, "#5A6B8C",
            )
        )
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(16)))

        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT
            hint = "کلید"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            setText(prefs.getString(KEY_TEXT, "") ?: "")
            gravity = Gravity.CENTER
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT,
            )
        }
        root.addView(input)
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(16)))

        val warning = label("", 13f, "#B3261E")
        root.addView(warning)
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(8)))

        root.addView(button("ذخیره") {
            val text = input.text.toString()
            val problem = keyWarning(text)
            if (problem != null) {
                warning.text = problem
                return@button
            }
            key = text.trim()
            prefs.edit().putString(KEY_TEXT, key).apply()
            showCode()
        })

        if (bundledKey.isNotBlank()) {
            root.addView(View(this), LinearLayout.LayoutParams(1, dp(8)))
            root.addView(button("استفاده از کلیدِ داخل برنامه") {
                prefs.edit().remove(KEY_TEXT).apply()
                key = bundledKey
                showCode()
            })
        }

        setRoot(root)
    }

    // ------------------------------------------------------------- صفحهٔ نمایش کد

    private fun showCode() {
        val root = column()

        root.addView(label("کد ادمین ICT", 22f, "#122447", bold = true))
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(24)))

        codeView = label("----", 64f, "#0E7C4A", bold = true).apply {
            typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
            letterSpacing = 0.15f
        }
        root.addView(codeView)
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(12)))

        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 60
            layoutParams = LinearLayout.LayoutParams(dp(220), dp(8))
        }
        root.addView(progress)
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(12)))

        secondsView = label("۶۰ ثانیه", 16f, "#5A6B8C")
        root.addView(secondsView)
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(24)))

        root.addView(label(keySourceLine(), 12f, "#8592A8"))
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(6)))
        root.addView(label("این کد فقط ۶۰ ثانیه کار می‌کند و خودش عوض می‌شود.", 13f, "#8592A8"))
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(8)))
        root.addView(label("ساعت گوشی و کامپیوتر باید خودکار تنظیم شده باشد.", 13f, "#8592A8"))
        root.addView(View(this), LinearLayout.LayoutParams(1, dp(24)))

        root.addView(button("تغییر کلید") { showSetup() })

        setRoot(root)
        renderCode()
    }

    private fun keySourceLine(): String {
        val manual = prefs.getString(KEY_TEXT, "") ?: ""
        return when {
            manual.isNotBlank() -> "کلید دستی (ذخیره‌شده در گوشی) — ${manual.trim().length} کاراکتر"
            bundledKey.isNotBlank() -> "کلید از فایلِ برنامه — ${bundledKey.length} کاراکتر"
            else -> "کلیدی تعریف نشده"
        }
    }

    private fun renderCode() {
        if (key.isBlank() || !::codeView.isInitialized) return
        val now = System.currentTimeMillis() / 1000L
        codeView.text = codeAt(key, now)
        val left = secondsLeft(now)
        secondsView.text = "$left ثانیه"
        progress.progress = left
    }

    private companion object {
        const val KEY_TEXT = "key_text"
        const val ASSET_KEY = "admin_key.txt"
    }
}
