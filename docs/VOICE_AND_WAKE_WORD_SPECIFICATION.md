# Voice and Wake Word Specification

**Status:** Draft (Milestone 0)

## Purpose

Voice pipeline plus the explicit offline tier Samuel required.

## Voice pipeline (planned)

Wake-word detection → audio capture → voice activity detection → speech-to-text → intent/context processing → agent execution → text-to-speech → spoken response. Activation phrase: "Hey Aegis." Manual activation always remains available.

## Offline tier (explicit amendment)

- Local wake word: openWakeWord or comparable embedded keyword engine (candidate, to evaluate)
- Offline speech-to-text: Whisper tiny/base or Vosk (candidates, to evaluate on A32)
- Speech synthesis: Android TTS initially; higher-quality cloud TTS optional online
- Voice activity detection: Silero VAD or equivalent (candidate)
- Local intents with no internet: open app, torch, reminder/alarm, call a contact, volume/settings panels, take a note, simple device status
- Cloud models only for reasoning beyond local capability; degrade gracefully and say so honestly when offline

## Constraints

Manual activation first (0.4), wake-word prototype in 0.5. Measure false-positive rate, recognition accuracy, and battery impact on the Galaxy A32 before any always-listening claim. Respect Android microphone/foreground-service restrictions; visible listening status.

## OPEN DECISION

- Offline STT engine choice after A32 benchmarking (Whisper vs Vosk).

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
