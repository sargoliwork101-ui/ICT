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
        versionCode = 1
        versionName = "1.0.0"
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
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    implementation(project(":core"))
}
