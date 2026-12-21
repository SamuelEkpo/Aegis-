# Windows Application Specification

**Status:** Draft (Milestone 0)

## Purpose

Tauri/React interface plus local Python agent; standard user permissions by default.

## Technology

Tauri desktop interface (React), local Python agent service, FastAPI local API, restricted subprocess runner, Playwright browser automation (later), Windows screen-capture APIs (user-authorised), Python filesystem adapters within authorised roots, SQLite local database.

## Capabilities (planned)

Application launching/management, authorised file/folder operations, allowlisted terminal-adjacent operations (never unrestricted shell initially), browser automation, screenshot analysis with consent, clipboard interaction, development-environment integration, local project indexing, system monitoring, scheduled automation.

## Permission posture

Standard user permissions by default; elevation only for a specific operation that genuinely needs it, with explicit approval. Filesystem access restricted to authorised roots. Every sensitive action audited; cancellation and emergency stop available.

## OPEN DECISION

- Packaging/signing route for Windows distribution when 0.3 approaches.

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
