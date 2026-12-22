import java.util.Properties
plugins { id("com.android.application"); id("org.jetbrains.kotlin.android"); id("org.jetbrains.kotlin.plugin.compose") }
val local = Properties().apply { val f = rootProject.file("local.properties"); if (f.exists()) f.inputStream().use { load(it) } }
val apiBase = (local.getProperty("aegis.apiBase") ?: "http://127.0.0.1:8000").trimEnd('/')
val googleClientId = local.getProperty("aegis.googleClientId") ?: System.getenv("GOOGLE_CLIENT_ID") ?: "197397806274-kkoenbjd8cjr8ds8h394n4ilqg1f962e.apps.googleusercontent.com" // public web OAuth client ID (not a secret); override via local.properties/env
android {
    namespace = "dev.sterling.aegis"; compileSdk = 35
    defaultConfig {
        applicationId = "dev.sterling.aegis"; minSdk = 26; targetSdk = 35; versionCode = 3; versionName = "0.1.2"
        buildConfigField("String", "API_BASE", "\"$apiBase\"")
        buildConfigField("String", "GOOGLE_CLIENT_ID", "\"$googleClientId\"")
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    buildTypes { release { isMinifyEnabled = false } }
    buildFeatures { compose = true; buildConfig = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
}
dependencies {
    val bom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(bom); androidTestImplementation(bom)
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.compose.ui:ui"); implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("androidx.credentials:credentials:1.3.0")
    implementation("androidx.credentials:credentials-play-services-auth:1.3.0")
    implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")
    testImplementation("junit:junit:4.13.2")
}
