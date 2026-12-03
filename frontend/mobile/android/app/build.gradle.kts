plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Firebase is optional at build time (P0-05 R8): google-services.json is never committed.
// With the file present the Google Services plugin is applied and push works;
// without it the app still builds and skips Firebase init at runtime.
if (file("google-services.json").exists()) {
    apply(plugin = "com.google.gms.google-services")
} else {
    logger.lifecycle("google-services.json not found: building without Firebase (push disabled)")
}

android {
    // Must equal package_name in the team's google-services.json (Firebase project citypulse-18e16).
    namespace = "com.citypulse"
    // 37: required by permission_handler_android 14.x (Flutter 3.50 default is lower).
    compileSdk = 37
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "com.citypulse"
        // 24 = highest minimum among the plugins in pubspec.yaml
        // (flutter_secure_storage, maplibre_gl, firebase_*, record, permission_handler, url_launcher).
        minSdk = 24
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    buildTypes {
        release {
            // TODO(P7): real signing config. Debug keys keep `flutter run --release` working.
            signingConfig = signingConfigs.getByName("debug")
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
