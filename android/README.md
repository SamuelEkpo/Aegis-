# AEGIS Android

**Status:** Shell built (Sprint 01) — not yet compiled/installed. No JDK/Android SDK was
available in the build environment, so APK build and Galaxy A32 install are unverified.

Kotlin + Jetpack Compose, phone-first, locked orb design (idle/listening/thinking/error/
offline states), manual activation only (no wake word yet).

## What works in code
- Auth + chat against the real backend API (`/api/v1/auth/*`, `/api/v1/assistant/chat`), no mocks.
  If no provider is configured on the backend, the reply is shown honestly as stored-only.
- Backend base URL: editable in-app, persisted; build default from `local.properties`
  `aegis.apiBase=...` (default `http://10.0.2.2:8000`, emulator host). On the Galaxy A32 use
  the PC/phone backend LAN address or deployed URL. Cleartext is enabled for local dev only —
  use HTTPS before any public release.
- Default-assistant stub: `VoiceInteractionService` + session + recognition service registered
  so AEGIS can be selected as assistant; assist opens the app. Recognition fails honestly
  (`ERROR_CLIENT`) — no fake transcripts, no autonomous device actions.

## Build (needs JDK 17 + Android SDK 35)
The Gradle wrapper jar is not vendored; generate it once with a local Gradle 8.9+, or open
in Android Studio:
```
cd android && gradle wrapper --gradle-version 8.9 && ./gradlew :app:testDebugUnitTest :app:assembleDebug
```
APK: `app/build/outputs/apk/debug/app-debug.apk` — install on Galaxy A32, set API base,
sign in, chat. Token is stored in app-private SharedPreferences (move to encrypted storage
before release).

## Round-up 22 Dec 2026
Toolchain installed in VM (JDK17, Gradle 8.9, SDK platform35/build-tools35 via direct zips; sdkmanager proxy auth fails) but Gradle daemon fork dies ("Could not receive a message from the daemon") even on empty project / foreground hangs — APK not built here. On PC/Android Studio or phone Termux with JDK17+SDK: `cd android && gradle wrapper --gradle-version 8.9 && ./gradlew :app:testDebugUnitTest :app:assembleDebug`, install `app/build/outputs/apk/debug/app-debug.apk` on Galaxy A32, set API base to backend LAN/deployed URL, Continue with Google (set aegis.googleClientId=<web client ID> in android/local.properties; backend GOOGLE_CLIENT_ID same value), chat, test manual Activate. Voice wake/STT/TTS are honest stubs.


Google sign-in: single Continue with Google button (Credential Manager). Set `aegis.googleClientId` in `android/local.properties` to the web OAuth client ID; backend env `GOOGLE_CLIENT_ID` must be the same. No client ID = button reports not configured (no fake auth).

Activated 22 Dec 2026: default web client ID `197397806274-kkoenbjd8cjr8ds8h394n4ilqg1f962e.apps.googleusercontent.com` is baked as build fallback (public ID, not secret), so CI APKs have Google sign-in configured. Backend must set env `GOOGLE_CLIENT_ID=197397806274-kkoenbjd8cjr8ds8h394n4ilqg1f962e.apps.googleusercontent.com` (same value) and be reachable from phone; Android OAuth client package `dev.sterling.aegis` + signing SHA-1 must exist in Google Cloud. Override via `aegis.googleClientId` local.properties or `GOOGLE_CLIENT_ID` build env.

## Phase 6 device pairing (23 Dec 2026, `aegis-v2`)
`DeviceClient.kt` adds pairing-code redeem, heartbeat and allowlisted
command poll/ack against `/api/v1/devices/*` (credential in
`X-Device-Credential`, store it via `SecureTokenStore`; only the sha256
fingerprint hash leaves the phone). Statically reviewed only — not
compiled or installed in the Phase 6 environment (no JDK/Android SDK);
APK build + Galaxy A32 pairing remain unverified. No shell, no
accessibility automation; `open_app` is an owner-confirmed request.
