# Memory and Sync Specification

**Status:** Draft (Milestone 0)

## Purpose

Persistent user-controlled memory and cross-device synchronisation.

## Memory types

Working (current conversation/task), episodic (past interactions/events), semantic (knowledge/learned facts), procedural (approved workflows/routines), device (configurations/preferences), project (project context/history).

## Storage plan

SQLite for local device memory; PostgreSQL + pgvector for cloud semantic retrieval; Redis for short-lived coordination/caching where supported; encrypted local vault for sensitive credentials. Memory requires retention controls, deletion, export, and user inspection. Sensitive data redacted before external provider calls.

## Synchronisation requirements

One AEGIS identity across devices: device registration, secure pairing, real-time task status, shared memory, device presence, notification delivery, conflict resolution, offline queues, revocable device sessions. Example: ask on phone, research runs, report prepared on laptop, phone notified.

## OPEN DECISION

- Conflict-resolution strategy for memory edited on two devices offline.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
