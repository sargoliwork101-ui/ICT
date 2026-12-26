plugins {
    id("com.android.application")
    kotlin("android")
}

// ۱.۴.۲: امضای ثابت برای «به‌روزرسانی از داخل اپ». اندروید فقط وقتی نسخهٔ تازه را
// روی نسخهٔ قبلی نصب می‌کند که با یک کلید امضا شده باشد. کلید از متغیرهای محیطی
// (Secret گیت‌هاب) می‌آید؛ اگر تنظیم نشده باشد، بیلد مثل قبل با کلید دیباگ است.
val updateKeystorePath: String? = System.getenv("ICT_KEYSTORE_PATH")?.takeIf { it.isNotBlank() }

android {
    namespace = "ir.ict.token.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "ir.ict.token"
        minSdk = 24
        targetSdk = 34
        versionCode = 10
        versionName = "1.4.5"
    }

    signingConfigs {
        if (updateKeystorePath != null) {
            create("ictUpdate") {
                storeFile = file(updateKeystorePath)
                storePassword = System.getenv("ICT_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ICT_KEY_ALIAS")
                keyPassword = System.getenv("ICT_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        getByName("debug") {
            if (updateKeystorePath != null) {
                signingConfig = signingConfigs.getByName("ictUpdate")
            }
        }
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    // پوشهٔ کلید در بالای خودِ androidApp است (نه توی src/main/assets) تا پیدا کردن
    // و عوض کردنش ساده باشد؛ هنگام بیلد داخل APK می‌رود و اپ خودش می‌خواندش.
    sourceSets.getByName("main") {
        assets.srcDir("Key")
    }
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    implementation(project(":core"))
    // ۱.۳.۰: فقط برای FileProvider (دادنِ فایلِ APK دانلودشده به نصب‌کنندهٔ اندروید)
    implementation("androidx.core:core:1.13.1")
}
