# AEGIS — Final A32 PWA test (v0.4.0)

Live: PWA https://aegis-ebon-psi.vercel.app · Backend https://aegis-production-883ac6d3.up.railway.app (`/health` = healthy/database connected)

## What changed in v0.4.0
- **Stay signed in:** closing/relaunching the installed PWA no longer forces
  Google sign-in every time. The rotating refresh token is stored on-device
  and silently exchanged on launch; replay of a rotated token revokes the
  session family server-side. Logout revokes + clears both tokens.
- **One conversation:** follow-up messages continue the same conversation
  (tap a conversation in the Chat tab to resume it; "New conversation"
  starts fresh) instead of creating a new thread per message.
- **Voice:** 🎙 Voice button uses Chrome's speech recognition (en-NG) and
  sends the transcript; optional "Speak replies aloud" uses device TTS.
  Manual activation only — always-on "Hey Aegis" is NOT implemented.
  Voice recognition in Chrome may use Google's online service; it is not
  guaranteed offline.
- **Honest provider status:** after sign-in the app checks
  `/api/v1/assistant/providers`. Until `NVIDIA_NIM_API_KEY` / `GEMINI_API_KEY`
  are set in Railway Variables (never in chat), it warns that messages are
  stored only. Replies show which provider/model answered.
- **Fixes:** blank API-base override can no longer trap the app on the
  static origin; friendly error messages (no raw JSON); 5-tab nav fits;
  Google button width fits small screens; service worker v2 + update check
  on launch; safe-area padding.

## Test sequence on the Galaxy A32 (screenshot each result)
1. Plug in. Open https://aegis-ebon-psi.vercel.app in **Chrome** (not
   Samsung Internet). Confirm **v0.4.0** shows at the bottom of sign-in.
   If an older version shows, pull-to-refresh / close and reopen the tab.
2. Tap **Install AEGIS app** (or ⋮ → Install app). Launch from home screen.
3. Tap **Continue with Google** once, pick your account, screenshot result.
   - Success = home screen with "How can I help?".
   - If it still says "Invalid Google credential", screenshot it and stop —
     check Railway logs for the failure category before retrying.
4. Close the app fully (swipe away), relaunch from home screen.
   Expected: brief "Restoring your session…", then straight to home —
   **no** Google prompt. This proves v0.4.0 persistence.
5. Send a text message. Expected: reply with provider/model label, or the
   stored-only warning if provider keys are not set in Railway yet.
6. Send a follow-up; open Chat tab — both messages are ONE conversation.
7. Tap 🎙 Voice, allow microphone, speak a short question.
   Expected: transcript sent automatically; reply shown (spoken too if
   "Speak replies aloud" is ticked).
8. Check Tasks (create one), Devices (register this device), Approvals
   (empty state). Then Logout → sign-in screen returns; relaunch stays
   signed out.

## Known limits (honest)
- No provider keys in Railway yet = stored-only chat, no AI replies.
- Railway is a trial deployment (30 days / $5 credit), not permanent hosting.
- Refresh token is JavaScript-readable on-device (rotating + replay
  revocation mitigates); httpOnly cookies need a same-site backend domain.
- No always-on wake word; voice is tap-to-talk.
- Native APK v0.1.2 remains secondary; PWA is the phone client.
