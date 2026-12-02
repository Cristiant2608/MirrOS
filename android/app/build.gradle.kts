import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.chaquo.python")
}

val localProps = Properties().apply {
    val f = rootProject.file("local.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}
val resolvedChaquopyPython: String? =
    (project.findProperty("chaquopyPython") as String?)
        ?: localProps.getProperty("chaquopy.python")
        ?: System.getenv("MIRROS_ANDROID_PYTHON")
        ?: System.getenv("PYTHON312")

android {
    namespace = "com.mirros.android"
    compileSdk = 36
    ndkVersion = "27.1.12297006"

    defaultConfig {
        applicationId = "com.mirros.android"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.4.0-android"

        ndk {
            abiFilters += listOf("arm64-v8a")
        }

        externalNativeBuild {
            cmake {
                arguments += listOf("-DANDROID_STL=c++_shared")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        debug {
            isDebuggable = true
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
        }
    }

    packaging {
        resources {
            excludes += setOf("/META-INF/{AL2.0,LGPL2.1}")
        }
        jniLibs {
            useLegacyPackaging = true
        }
    }
}

chaquopy {
    defaultConfig {
        version = "3.12"
        if (!resolvedChaquopyPython.isNullOrBlank()) {
            buildPython(resolvedChaquopyPython)
        } else {
            val isWin = System.getProperty("os.name").lowercase().contains("win")
            if (isWin) {
                buildPython("py", "-3.12")
            } else {
                buildPython("python3")
            }
        }

        pip {
            options("--no-deps")

            // Prebuilt arm64-v8a native wheels & shared-library deps from Chaquopy PyPI
            install("chaquopy-libffi>=3.3")
            install("chaquopy-libjpeg>=1.5.3")
            install("chaquopy-libpng>=1.6.34")
            install("chaquopy-freetype>=2.9.1")
            install("cffi==1.17.1")
            install("pycparser==2.22")
            install("cryptography==42.0.8")
            install("pillow==11.0.0")
            install("psutil==7.1.3")

            // Pure-Python runtime dependencies for pymobiledevice3 11.32.0 + MirrOS
            install("typing_extensions>=4.1.0")
            install("packaging>=24.0")
            install("asn1>=2.7.0")
            install("enum-compat>=0.0.3")
            install("bpylist2>=4.0.1")
            install("bytestruct>=0.1.0")
            install("six>=1.16.0")
            install("python-dateutil>=2.8.0")
            install("tzdata>=2024.1")
            install("arrow>=1.2.0")
            install("opack2")
            install("pmd-net-addr==0.0.3")
            install("pmd-net-proto==0.0.3")
            install("pmd-pytcp>=0.3.7")
            install("srptools")
            install("hyperframe")
            install("h11>=0.14.0,<1")
            install("wsproto>=1.3.2,<2")
            install("defusedxml")
            install("ifaddr")
            install("idna>=3.0")
            install("certifi>=2023.5.7")
            install("charset-normalizer>=3.0")
            install("urllib3>=2.0,<3")
            install("requests>=2.31.0")
            install("developer-disk-image>=0.3.0")
            install("humanfriendly>=9.1")
            install("coloredlogs")
            install("tqdm")
            install("construct")
            install("click>=8.0")
            install("termcolor")
            install("pygments")

            // Exact pinned pymobiledevice3 required by MirrOS
            install("pymobiledevice3==11.32.0")
        }
    }
    sourceSets {
        getByName("main") {
            // Include BOTH our Android Python glue/stubs AND the original MirrOS src/ directory!
            srcDir("src/main/python")
            srcDir("../../src")
        }
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("com.squareup.okhttp3:mockwebserver:4.12.0")
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("org.json:json:20240303")
}
