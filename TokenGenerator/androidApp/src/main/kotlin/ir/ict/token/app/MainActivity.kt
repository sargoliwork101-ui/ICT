package ir.ict.token.app

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.net.Uri
import android.os.Bundle
import android.text.InputFilter
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import ir.ict.token.CHALLENGE_PREFIX
import ir.ict.token.isChallenge
import ir.ict.token.keyWarning
import ir.ict.token.responseForChallenge

/**
 * اپ «جنراتور کد ادمین» — ظاهر تیرهٔ هم‌خانوادهٔ ICT Printer / ICT Analyzer (۱.۲.۰).
 *
 * دو تب:
 *   ۱) «کد ورود»: چالشِ ۴ رقمیِ برنامهٔ پرینتر را می‌گیری و پاسخِ ۴ رقمی می‌دهی.
 *   ۲) «کلید»: منبعِ کلید (فایلِ داخل برنامه / فایلِ گوشی / دستی) — تبِ جدا، طبق
 *      خواستهٔ صاحب پروژه.
 *
 * رنگ‌ها همان توکن‌های تمِ تیرهٔ برنامهٔ پرینتر هستند: پس‌زمینهٔ #0b1120،
 * کارتِ #0f172a، پنلِ #1e293b، لهجهٔ فیروزه‌ای #00f2ff، موفق #00ff99.
 */
class MainActivity : Activity() {

    // ------------------------------------------------------------- پالتِ تیره
    private val bgDeep = Color.parseColor("#020617")
    private val bg = Color.parseColor("#0b1120")
    private val card = Color.parseColor("#0f172a")
    private val panel = Color.parseColor("#1e293b")
    private val line = Color.parseColor("#1b2a44")
    private val accent = Color.parseColor("#00f2ff")
    private val accentInk = Color.parseColor("#04222a")
    private val success = Color.parseColor("#00ff99")
    private val danger = Color.parseColor("#ff0055")
    private val textColor = Color.parseColor("#f8fafc")
    private val muted = Color.parseColor("#94a3b8")

    private val prefs by lazy { getSharedPreferences("ict_token", Context.MODE_PRIVATE) }
    private var key: String = ""
    private var bundledKey: String = ""
    private var activeTab: String = TAB_CODE

    private lateinit var content: LinearLayout
    private lateinit var tabCode: TextView
    private lateinit var tabKey: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bgDeep
        window.navigationBarColor = bgDeep
        window.decorView.layoutDirection = View.LAYOUT_DIRECTION_RTL
        bundledKey = readBundledKey()
        key = currentKey()
        buildShell()
        showTab(TAB_CODE)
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

    private fun keySourceTitle(): String = when {
        (prefs.getString(KEY_FILE, "") ?: "").isNotBlank() ->
            "کلید از فایلِ گوشی: ${prefs.getString(KEY_FILE, "")}"
        (prefs.getString(KEY_TEXT, "") ?: "").isNotBlank() -> "کلید دستی (ذخیره‌شده در گوشی)"
        bundledKey.isNotBlank() -> "کلید از فایلِ داخل برنامه"
        else -> "کلیدی تعریف نشده"
    }

    private fun appVersion(): String = try {
        @Suppress("DEPRECATION")
        val info = packageManager.getPackageInfo(packageName, 0)
        @Suppress("DEPRECATION")
        val code = if (android.os.Build.VERSION.SDK_INT >= 28) info.longVersionCode
        else info.versionCode.toLong()
        "نسخهٔ ${info.versionName} ($code)"
    } catch (e: Exception) {
        "نسخه نامعلوم"
    }

    // ---------------------------------------------------------------- ابزارک‌ها

    private fun dp(value: Int): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value.toFloat(), resources.displayMetrics).toInt()

    private fun fill(color: Int, radius: Int = 0, stroke: Int = 0, strokeColor: Int = line): GradientDrawable =
        GradientDrawable().apply {
            shape = GradientDrawable.RECTANGLE
            cornerRadius = dp(radius).toFloat()
            setColor(color)
            if (stroke > 0) setStroke(dp(stroke), strokeColor)
        }

    private fun ripple(color: Int, radius: Int = 0, strokeColor: Int = line, rippleColor: Int = 0x33FFFFFF): RippleDrawable =
        RippleDrawable(ColorStateList.valueOf(rippleColor), fill(color, radius, 1, strokeColor), null)

    private fun label(text: String, size: Float, color: Int, bold: Boolean = false, mono: Boolean = false): TextView =
        TextView(this).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
            setTextColor(color)
            gravity = Gravity.CENTER
            typeface = when {
                mono -> Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
                bold -> Typeface.create("sans-serif-medium", Typeface.NORMAL)
                else -> Typeface.DEFAULT
            }
        }

    private fun body(text: String, size: Float = 13f, color: Int = muted): TextView =
        TextView(this).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
            setTextColor(color)
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
            setLineSpacing(dp(3).toFloat(), 1f)
        }

    private fun card(radius: Int = 18): LinearLayout = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        background = fill(card, radius, 1, line)
        setPadding(dp(18), dp(16), dp(18), dp(16))
        layoutParams = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT,
        ).apply { bottomMargin = dp(12) }
    }

    private fun gap(parent: LinearLayout, height: Int) {
        parent.addView(View(this), LinearLayout.LayoutParams(1, dp(height)))
    }

    private fun button(text: String, primary: Boolean = false, weight: Float = 0f,
                       onClick: () -> Unit): TextView =
        TextView(this).apply {
            this.text = text
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
            gravity = Gravity.CENTER
            typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
            setTextColor(if (primary) accentInk else textColor)
            background = ripple(if (primary) accent else panel, 14, if (primary) accent else line)
            isClickable = true
            isFocusable = true
            setPadding(dp(14), dp(13), dp(14), dp(13))
            setOnClickListener { onClick() }
            layoutParams = if (weight > 0f) {
                LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, weight)
                    .apply { marginEnd = dp(8); bottomMargin = dp(8) }
            } else {
                LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                ).apply { bottomMargin = dp(8) }
            }
        }

    // ------------------------------------------------------------------ پوسته

    private fun buildShell() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(bg)
        }

        // سربرگ
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(bgDeep)
            setPadding(dp(20), dp(22), dp(20), dp(16))
        }
        header.addView(label("جنراتور کد ادمین", 20f, textColor, bold = true).apply {
            gravity = Gravity.START
        })
        header.addView(body("کد ۴ رقمیِ ورودِ ادمین برای برنامهٔ پرینتر", 12f).apply {
            gravity = Gravity.START
        })
        gap(header, 10)
        header.addView(label(appVersion(), 11f, muted).apply {
            gravity = Gravity.START
            background = fill(panel, 20, 1, line)
            setPadding(dp(10), dp(3), dp(10), dp(3))
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT,
            )
        })
        root.addView(header)

        // نوار تب‌ها
        val tabs = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            background = fill(card, 16, 1, line)
            setPadding(dp(4), dp(4), dp(4), dp(4))
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT,
            ).apply {
                leftMargin = dp(18)
                rightMargin = dp(18)
                bottomMargin = dp(12)
            }
        }
        tabCode = tabButton("کد ورود", TAB_CODE)
        tabKey = tabButton("کلید", TAB_KEY)
        tabs.addView(tabCode)
        tabs.addView(tabKey)
        root.addView(tabs)

        // محتوا
        content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(2), dp(18), dp(18))
        }
        root.addView(ScrollView(this).apply {
            isFillViewport = true
            addView(content, FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ))
        }, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f,
        ))

        setContentView(root)
    }

    private fun tabButton(title: String, id: String): TextView =
        TextView(this).apply {
            text = title
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            gravity = Gravity.CENTER
            typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
            setPadding(dp(10), dp(11), dp(10), dp(11))
            isClickable = true
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            setOnClickListener { showTab(id) }
        }

    private fun paintTabs() {
        for ((view, id) in listOf(tabCode to TAB_CODE, tabKey to TAB_KEY)) {
            val on = id == activeTab
            view.setTextColor(if (on) accentInk else muted)
            view.background = ripple(if (on) accent else Color.TRANSPARENT, 12, line)
        }
    }

    private fun showTab(id: String) {
        activeTab = id
        paintTabs()
        content.removeAllViews()
        if (id == TAB_CODE) renderCodeTab() else renderKeyTab()
    }

    // -------------------------------------------------------------- تبِ کد ورود

    private fun renderCodeTab() {
        val step1 = card()
        step1.addView(body("۱ — کد ۴ رقمی‌ای که برنامهٔ پرینتر نشان می‌دهد", 13f, textColor))
        gap(step1, 12)

        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_NUMBER
            filters = arrayOf(InputFilter.LengthFilter(4))
            hint = "----"
            setHintTextColor(Color.parseColor("#3b4a63"))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 30f)
            setTextColor(accent)
            gravity = Gravity.CENTER
            typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
            background = fill(panel, 14, 1, line)
            setPadding(dp(12), dp(10), dp(12), dp(10))
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT,
            )
        }
        step1.addView(input)
        gap(step1, 12)
        val error = label("", 12f, danger)
        error.visibility = View.GONE
        step1.addView(error)
        step1.addView(button("ساختن کد ورود", primary = true) {
            val challenge = input.text.toString()
            if (!isChallenge(challenge)) {
                error.text = "کد باید دقیقاً ۴ رقم باشد."
                error.visibility = View.VISIBLE
                return@button
            }
            val problem = keyWarning(key)
            if (problem != null) {
                error.text = problem
                error.visibility = View.VISIBLE
                return@button
            }
            error.visibility = View.GONE
            renderResult(challenge.trim())
        })
        content.addView(step1)

        val step2 = card()
        step2.addView(body("۲ — این کد را در برنامهٔ پرینتر وارد کنید", 13f, textColor))
        gap(step2, 10)

        val resultCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            background = fill(Color.parseColor("#0a1a2f"), 16, 1, accent)
            setPadding(dp(16), dp(18), dp(16), dp(18))
        }
        val result = label("----", 56f, success, mono = true).apply { letterSpacing = 0.18f }
        resultCard.addView(result)
        step2.addView(resultCard)
        gap(step2, 10)
        step2.addView(body("کدِ برنامهٔ پرینتر ۶۰ ثانیه معتبر است؛ بعد از آن «کد تازه» بگیرید.", 11f))
        step2.addView(body("این کد فقط با همان چالش کار می‌کند و یک‌بارمصرف است.", 11f))
        content.addView(step2)

        val tools = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        tools.addView(button("پاک‌کردن", primary = false, weight = 1f) {
            input.setText("")
            result.text = "----"
            error.visibility = View.GONE
        })
        tools.addView(button("کپی کد", primary = true, weight = 1f) {
            val value = result.text.toString()
            if (value != "----") {
                copyToClipboard(value)
                Toast.makeText(this, "کد کپی شد", Toast.LENGTH_SHORT).show()
            }
        })
        content.addView(tools)

        content.addView(label(keySourceTitle(), 11f, muted).apply {
            gravity = Gravity.CENTER
            setPadding(0, dp(6), 0, 0)
        })

        input.requestFocus()
    }

    private fun renderResult(challenge: String) {
        // پاک‌کردنِ محتوای تب و ساختنِ دوباره با نتیجه (ساده و بدون وضعیتِ پیچیده)
        content.removeAllViews()
        val cardResult = card()
        cardResult.addView(body("چالشِ برنامهٔ پرینتر: $challenge", 12f, muted))
        gap(cardResult, 10)
        val value = responseForChallenge(key, challenge)
        val big = label(value, 58f, success, mono = true).apply { letterSpacing = 0.18f }
        cardResult.addView(big)
        gap(cardResult, 8)
        cardResult.addView(label("این کد را در برنامهٔ پرینتر وارد کنید", 13f, textColor))
        content.addView(cardResult)

        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        actions.addView(button("کپی کد", primary = true, weight = 1f) {
            copyToClipboard(value)
            Toast.makeText(this, "کد کپی شد", Toast.LENGTH_SHORT).show()
        })
        actions.addView(button("چالشِ دیگر", primary = false, weight = 1f) { showTab(TAB_CODE) })
        content.addView(actions)

        content.addView(body(
            "یادآوری: چالش را پرینتر می‌سازد و ۶۰ ثانیه معتبر است. اگر پرینتر پیام «منقضی» داد، " +
                "روی پرینتر «کد تازه» را بزنید و چالشِ تازه را این‌جا وارد کنید.",
            11f,
        ))
        content.addView(body("فرمول: " + CHALLENGE_PREFIX + "چالش با کلیدِ شما امضا می‌شود؛ بدون گوشی کد ساخته نمی‌شود.", 11f))
    }

    private fun copyToClipboard(value: String) {
        val manager = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        manager.setPrimaryClip(ClipData.newPlainText("code", value))
    }

    // ------------------------------------------------------------------ تبِ کلید

    private fun renderKeyTab() {
        val status = card()
        status.addView(body(keySourceTitle(), 14f, textColor))
        gap(status, 6)
        status.addView(body("طولِ کلید: ${key.trim().length} کاراکتر", 12f, muted))
        gap(status, 6)
        status.addView(body(
            "کلیدِ پیش‌فرض داخل خودِ برنامه است (androidApp/Key/admin_key.txt). " +
                "همین متن باید در فایل admin_key.txt کنار برنامهٔ پرینتر هم باشد.",
            11f,
        ))
        content.addView(status)

        val manual = card()
        manual.addView(body("کلید دستی", 14f, textColor))
        gap(manual, 8)
        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT
            hint = "کلید (حداقل ۸ کاراکتر)"
            setHintTextColor(Color.parseColor("#3b4a63"))
            setText(prefs.getString(KEY_TEXT, "") ?: "")
            setTextColor(textColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
            gravity = Gravity.CENTER
            background = fill(panel, 14, 1, line)
            setPadding(dp(12), dp(10), dp(12), dp(10))
        }
        manual.addView(input)
        gap(manual, 8)
        val warn = label("", 12f, danger)
        warn.visibility = View.GONE
        manual.addView(warn)
        manual.addView(button("ذخیرهٔ کلید دستی", primary = true) {
            val problem = keyWarning(input.text.toString())
            if (problem != null) {
                warn.text = problem
                warn.visibility = View.VISIBLE
                return@button
            }
            prefs.edit().putString(KEY_TEXT, input.text.toString().trim()).remove(KEY_FILE).apply()
            key = currentKey()
            showTab(TAB_KEY)
            Toast.makeText(this, "کلید ذخیره شد", Toast.LENGTH_SHORT).show()
        })
        manual.addView(button("انتخاب فایل کلید از گوشی (txt)") { pickKeyFile() })
        if (key.isNotBlank() && (prefs.getString(KEY_TEXT, "") ?: "").isNotBlank()) {
            manual.addView(button("استفاده از کلیدِ داخل برنامه") {
                prefs.edit().remove(KEY_TEXT).remove(KEY_FILE).apply()
                key = currentKey()
                showTab(TAB_KEY)
                Toast.makeText(this, "به کلید داخل برنامه برگشت", Toast.LENGTH_SHORT).show()
            })
        }
        content.addView(manual)

        val hints = card()
        hints.addView(body("نکته‌ها", 14f, textColor))
        gap(hints, 6)
        hints.addView(body("• کلید در هر دو دستگاه (گوشی و کامپیوتر) باید یکی باشد."))
        hints.addView(body("• اگر خواستی کلید را برای همه عوض کنی، فایل داخل برنامه را عوض کن و پوش کن؛ گیت‌هاب APK تازه می‌سازد."))
        hints.addView(body("• فایل کلید را جایی نگه دار که بقیه به آن دسترسی نداشته باشند."))
        content.addView(hints)

        val about = card()
        about.addView(body(appVersion(), 12f, muted))
        about.addView(body("ICT Token — ساخت صاحب پروژهٔ ICT", 11f, muted))
        content.addView(about)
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
            Toast.makeText(this, "انتخاب فایل روی این گوشی ممکن نشد.", Toast.LENGTH_LONG).show()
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
            Toast.makeText(this, "فایل خوانده نشد.", Toast.LENGTH_LONG).show()
            return
        }
        val problem = keyWarning(text)
        if (problem != null) {
            Toast.makeText(this, problem, Toast.LENGTH_LONG).show()
            return
        }
        val name = uri.lastPathSegment?.substringAfterLast('/') ?: "فایل کلید"
        prefs.edit().putString(KEY_TEXT, text.trim()).putString(KEY_FILE, name).apply()
        key = currentKey()
        showTab(TAB_KEY)
        Toast.makeText(this, "کلید از «$name» خوانده شد", Toast.LENGTH_SHORT).show()
    }

    private fun readTextFile(uri: Uri): String? = try {
        contentResolver.openInputStream(uri)?.use { stream ->
            stream.readBytes().toString(Charsets.UTF_8).removePrefix("\uFEFF")
        }
    } catch (e: Exception) {
        null
    }

    private companion object {
        const val KEY_TEXT = "key_text"
        const val KEY_FILE = "key_file"
        const val ASSET_KEY = "admin_key.txt"
        const val REQ_KEY_FILE = 1001
        const val TAB_CODE = "code"
        const val TAB_KEY = "key"
    }
}
