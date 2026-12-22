# AEGIS security hardening audit — 22 Dec 2026
Fixed: CORS wildcard -> env allowlist (localhost defaults); security headers; tool allowlist (8) risk>=3 approval, non-allowlist 403, file tools confined to AEGIS_AUTHORIZED_ROOT (traversal 403), create doc .txt/.md only/no overwrite/100k cap, open_application queued-for-device honest, audit events; pyproject dependencies syntax fixed.
Verified: auth required tools/voice, cross-user tests existing, Argon2id, refresh SHA-256 hash+revoke, generic login errors, providers no secrets.
Remaining before release: encrypted Android token storage, HTTPS (cleartext dev only), rate limiting, live provider keys in env, APK compile/install on Galaxy A32, real STT/wake/TTS, Alembic migrations, prod CORS/JWT secret >=32 chars.
