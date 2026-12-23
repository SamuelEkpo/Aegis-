# 07 — Security & Governance
Risk levels 0 answer / 1 read permitted / 2 edit designated workspace / 3 install/config (policy checks)
/ 4 delete/publish sensitive (human approval) / 5 unauthorised/destructive (blocked).
Approvals action-bound: user+device, tool, exact target, normalised params hash, task id, expiry,
single-use, replay protection; param change = new approval. Per-agent/per-task permissions+budgets,
sandboxing, credential isolation, prompt-injection defence, device revocation, tamper-evident audit,
emergency stop. AEGIS never grants itself permissions. Phase 1: per-device sessions, httpOnly-cookie
browser auth (same-site domain), shared rate limiting, fixed Android keystore.
AEGIS Sentinel (basics Phase 4, full Phase 7/8): SAST/SCA/secret detection/API+auth review/
container scanning/threat modelling/security regression; DAST only on explicitly authorised
targets with recorded authorisation, rate limits, stop control. No unauthorised testing.
Findings labelled confirmed/likely/informational. See `13_ADVANCED_MODULES.md`.
