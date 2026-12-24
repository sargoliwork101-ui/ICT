plugins {
    id("com.android.application")
    kotlin("android")
}

android {
    namespace = "ir.ict.token.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "ir.ict.token"
        minSdk = 24
        targetSdk = 34
        versionCode = 3
        versionName = "1.2.0"
    }

    buildTypes {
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
}
