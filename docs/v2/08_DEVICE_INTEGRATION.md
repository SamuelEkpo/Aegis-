# 08 — Device Integration (phone/web only)
Android Kotlin/Compose + PWA. **Windows excluded until Samuel restores it.**
Pairing with per-device credentials/revocation; approved APIs/intents only; no unrestricted
Accessibility automation; foreground-service/mic restrictions respected; WorkManager for background.
Manual voice first; "Hey Aegis" = battery-measured experiment on A32, never claimed before proof.
Offline tier: local intents, Android TTS, candidate offline STT/wake (openWakeWord/Vosk/sherpa) after benchmark.
Web Command Centre (large-screen PWA) + Mobile Control Centre (PWA/Android), web↔phone
session handoff, remote sandbox execution, consent-gated screen/visual debugging.
IDE intelligence = future API/MCP surface only, deferred; no desktop client stage.
