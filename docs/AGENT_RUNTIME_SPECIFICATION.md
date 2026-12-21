# Agent Runtime Specification

**Status:** Draft (Milestone 0)

## Purpose

Planner, executor, verifier, scheduler: turning language into reliable, verifiable action.

## Task lifecycle

CREATED → QUEUED → PLANNING → POLICY_CHECK → RUNNING → VERIFYING → COMPLETED, with WAITING_FOR_APPROVAL, FAILED, CANCELLED, RETRYING, EXPIRED as validated alternative states. Every transition is validated by the task service.

## Execution contract

Each tool declares name, description, input/output schemas, required permissions, risk level, target device, timeout, approval requirement, and reversibility. Models propose tool calls; the policy engine authorises; the executor performs; the verifier evaluates outcomes with observable evidence. A task is never marked successful merely because a model says so.

## Runtime capabilities (planned)

Sequential and parallel execution, background/scheduled tasks, persistent task state, retry and recovery, cancellation and emergency stop, execution verification, offline queues. Sprint 01 (0.1) defines task contracts and audit only — no device execution. Runtime proper is 0.2.

## OPEN DECISION

- Worker technology when Redis is unavailable locally (in-process queue first, per amendment).

## Honest state

Nothing in this document is implemented yet. Milestone 0 is repository and documentation foundation only. Capabilities are labelled Planned unless a later milestone proves otherwise with tests and device verification.
