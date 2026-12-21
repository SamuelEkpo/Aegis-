# Android Application Specification

**Status:** Draft (Milestone 0)

## Purpose

Kotlin/Jetpack Compose client; Galaxy A32 first target; supported APIs only.

## Technology

Kotlin, Jetpack Compose, Room database, WorkManager, Android intents and supported system APIs, WebSocket communication, foreground services where permitted.

## Capabilities (planned)

| Feature | Implementation route |
|---|---|
| Activation | Manual button first; local wake-word prototype later |
| App launching | Android intents |
| Wi-Fi/Bluetooth/hotspot | Supported system APIs/settings panels; direct hotspot control may need privileged access |
| Notifications | Notification listener with consent |
| Reminders | Local scheduling |
| Contacts/calls | Contacts provider/dialer intents with permission |
| Messaging | Share intents and supported integrations; approval before sending |
| Screen understanding | User-authorised screen capture only |
| Files | Storage Access Framework |
| Location | Runtime-authorised location APIs |

## Platform constraints (honest)

A normal Android app cannot keep its microphone running invisibly and indefinitely; foreground-service and while-in-use microphone restrictions apply. Wake word needs explicit user-enabled lifecycle, visible status, battery testing, graceful recovery. Standard `SpeechRecognizer` is not for continuous recognition. Google Play restricts general-purpose autonomous Accessibility Service interaction — AEGIS will not be built around unrestricted accessibility automation; supported APIs, intents, user-approved interactions, and narrow deterministic workflows only.

The A32 is client + voice + light local intents, never a host for large models.

## OPEN DECISION

- Minimum Android version to support beyond the A32 (Android 13).

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
