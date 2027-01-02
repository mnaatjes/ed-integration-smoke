---
title: "Use-Case Specification: UC-05 Outbound Translation and Connector Routing Controls"
use_case_id: "UC-05"
status: "draft"
version: "1.0.0"
level: "sea_level"
primary_actor: "Operator / Downstream Client Application"
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# Use-Case Specification: `UC-05` Outbound Translation and Connector Routing Controls

## 1. Goal & Scope

Translate eligible telemetry events (`ed-translator`) and route them to configured third-party Elite Dangerous networks (`ed-connector`: e.g., EDDN, Inara, EDSM) with per-connector enable/disable toggles and a `--dry-run` recording mode for safe testing.

## 2. Pre-Conditions

1. `ed-runtime` is ingesting typed events (`UC-04` or `UC-06`).
2. `ed-translator` and `ed-connector` are installed and configured with target connector toggles (and credentials where required, or `--dry-run` enabled).

## 3. Basic Flow (Main Success Scenario)

1. For each inbound event produced by `UC-04`, `ed-runtime` evaluates translation rules via `ed-translator` against current Commander state.
2. When a translated payload is produced, `ed-runtime` checks enabled connector targets (`ConnectorRoutingConfig`).
3. If `--dry-run` is disabled, `ed-runtime` dispatches the payload through `ed-connector` to each enabled target and records delivery outcome metrics/status.
4. If `--dry-run` is enabled, `ed-runtime` records the translated payload in memory (or a test sink) without making any external HTTPS requests.
5. The primary actor can inspect connector delivery status/counts or toggle connectors on/off at runtime.

## 4. Alternative Flows (Extensions)

* **1a. Event is not eligible for external reporting (e.g., private/unmapped event or missing required context):**
  1. `ed-runtime` skips translation/dispatch silently and records it as filtered rather than failed.
* **3a. Outbound connector request fails (rate limit, timeout, or invalid credentials):**
  1. `ed-runtime` records the failure on that connector's status summary without halting local state reduction (`UC-04`) or other enabled connectors.

## 5. Post-Conditions

* **Success:** Eligible events are translated and routed to enabled connectors (or captured in `--dry-run` mode) with observable delivery status.
* **Failure:** Outbound network/auth failures are isolated per connector and never crash the core runtime.
