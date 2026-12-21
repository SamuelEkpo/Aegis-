# Deployment and Operations

**Status:** Draft (Milestone 0)

## Purpose

Local-first development, cloud later; no production claims without evidence.

## Stages

1. Local development: SQLite, in-process queue, backend on Edith's Linux environment / Samuel's laptop; phone as client.
2. Cloud backend (later): PostgreSQL + pgvector, Redis worker, Docker Compose or managed equivalent, TLS, secrets manager, backups, monitoring.
3. Clients: Android APK/AAB through supported build environment; Windows packaged Tauri app.

## Operations requirements (planned)

Structured JSON logging without secrets, health checks, provider availability/latency/cost monitoring, audit review, dependency update process, backup/restore drills before production, incident/emergency-stop procedure, device revocation procedure.

## Cost posture

Free tiers first; paid services only from revenue and Samuel's explicit spend decision. Provider usage tracked from Sprint 01.

## OPEN DECISION

- Cloud provider/region and monthly budget ceiling when backend leaves local development.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
