# Environment

**Status:** Draft (Milestone 0)

## Purpose

Verified development environments and known limitations. No secrets in this document.

## Samuel's phone (target + dev device)

- Samsung Galaxy A32 4G, Android 13, One UI 5.1
- Termux with Ubuntu in proot-distro; Free Claude Code (FCC) + Claude Code running experimentally — Termux is not an officially supported Claude Code platform; verify actual behaviour, never claim official support
- Phone FCC model route: NVIDIA NIM GLM-5.3-Flash (working); separate NVIDIA key per machine, Never Expire, values never in chat/screenshots
- Do not assume Docker, PostgreSQL, Redis, Android Studio, or Windows APIs on the phone
- Battery/power is a real constraint; background execution unreliable; Orbot/Tor off during FCC work
- Native Android builds and Windows integrations require supported development environments

## Edith build environment (Milestone 0)

- Linux x86_64, Python 3.12.3, Git 2.43.0, Node v24.22.1 (verified 21 Dec 2026)
- Milestone 0 built and committed locally in `~/workspace/aegis`; no GitHub repo created or pushed by the builder — parent handles that

## Limitations recorded

- A32 cannot host large models; heavy reasoning is cloud, light intents/wake word local.
- Android microphone/foreground-service restrictions limit always-listening designs.
- Free-tier provider models can be degraded/overloaded; gateway failover required.

## OPEN DECISION

- Windows laptop specs/OS version for 0.3 development and testing.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
