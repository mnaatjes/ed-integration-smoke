---
title: "ADR 0045: Semantic Sink Tags and Harness Observability Tail Views"
tags: ["adr", "ed-integration-smoke", "session", "tail", "sink", "harness", "metrics", "logfmt"]
created_at: "2026-12-28"
last_updated_at: "2026-12-28"
status: "proposed"
---

# ADR 0045: Semantic Sink Tags and Harness Observability Tail Views

* **Status:** Proposed
* **Date:** 2026-12-28
* **Deciders:** `@mnaatjes`
* **Partially Supersedes:**
  * `architecture/adr/0044_canonical_sink_and_otel_tail_views.md` (replaces generic `[SINK]` formatting and the inaccurate `state_projection`/`rule_decision` category names with `ed-harness`'s 4 canonical `DataCategory` values, `source`-based `[STATE]` routing, and adds `--view harness` and `--view metrics`)
  * `architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md` (Section 2.2 `tail` views and `[SINK]` tag formatting)

---

## 1. Context and Problem Statement

`session.py tail --view sink` currently prefixes every record with a generic `[SINK]` tag and prints a truncated `payload="..."` string, making it difficult to scan mixed-category streams (`raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric`) or distinguish `GameState` snapshots from event DTOs.

Additionally, `ed-harness` enforces four `DataCategory` values (`raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric`), while backend harness failures and instrumentation signals remain invisible in `session.py tail`:

1. **Ingress and sink errors** (`ingress_runners.py` warnings and `CompositeSinkAdapter` logger warnings) only appear in Terminal 1 `stderr` or Python logs.
2. **Capture pipeline metrics** (`ed_harness_capture_envelopes`, `ed_harness_capture_errors`, `ed_harness_capture_latency_ms`) are exported to `otel-lgtm` Prometheus, whereas `--view otel` only tails `docker logs`.
3. **Package instrumentation** (`ed-monitor` / `ed-probes` `observability_metric` envelopes) lacks dedicated key-value formatting.

No changes to `ed-harness` are required; all improvements live in `ed-integration-smoke`.

---

## 2. Decision

Extend `scripts/session.py tail` and `scripts/lib/tailers.py` with four coordinated enhancements:

### 2.1 Semantic `--view sink` Tags, Event Surfacing, and Payload Flattening

Replace `[SINK]` with semantic category/error tags aligned with `ed-harness`'s `DataCategory` contract, RFC 0022, ADR 0039, and `logfmt` readability rules:

| Envelope Category / Condition | Tag | Rich Color Token |
| :--- | :--- | :--- |
| `raw_telemetry` | `[RAW]` | `info` (cyan) |
| `hydrated_model` (default, e.g., `ed-event-client`) | `[MODEL]` | `ok` (bold green) |
| `hydrated_model` with `source == "ed-state-client"` or `topic == "game_state"` | `[STATE]` | `accent` (cyan) |
| `rule_outcome` | `[RULE]` | `warn` (yellow) |
| `observability_metric` | `[METRIC]` | `muted` (dim) |
| Parse error / error payload | `[ERR]` | `err` (bold red) |

Format each record by output mode:

* **TTY (default):** Surface the unwrapped event name (e.g., unpacking nested `payload["payload"]` JSON for `raw_telemetry`) and flatten key fields into `key=value` pairs:

```text
04:15:25 [RAW] FSDJump source=ed-telemetry StarSystem=Sol JumpDist=12.4
```

* **`--plain` (`logfmt`):** Emit machine-scannable `logfmt` without ANSI styling:

```text
tag=RAW ts=04:15:25 event=FSDJump source=ed-telemetry StarSystem=Sol JumpDist=12.4
```

* **`--json`:** Emit the full, unmodified JSON `HarnessEnvelope` line to preserve 100% machine fidelity.

### 2.2 Dedicated `observability_metric` Formatting

For `observability_metric` envelopes (`MonitorBusIngressAdapter` from `ed-monitor` / `ed-probes`), extract `kind`, `name`, `value`, and `labels` from `payload` so `--view sink --category observability_metric` renders as a scannable `[METRIC]` instrumentation feed.

### 2.3 Harness Lifecycle & Error Sidecar (`--view harness`)

Emit structured JSONL events to `.local/logs/harness_events.jsonl` from:

* `scripts/session.py` (`live`, `down`, `replay`, `export` lifecycle transitions).
* `scripts/lib/ingress_runners.py` (ingress start, stop, and exception warnings).
* A Python `logging.Handler` attached to the `ed_harness` logger inside `ingress_runners.py` to capture `CompositeSinkAdapter` sink-write warnings without modifying `ed-harness`.

Expose `--view harness` in `session.py tail` to tail `.local/logs/harness_events.jsonl` using `[HARNESS]` and `[ERR]` tags.

### 2.4 Live Capture Metrics Tail (`--view metrics`)

Add `--view metrics` to `session.py tail` to poll the local `otel-lgtm` Prometheus HTTP API (`http://localhost:9090/api/v1/query`) on a short interval and display live values/deltas for `ed_harness_capture_envelopes`, `ed_harness_capture_errors`, and `ed_harness_capture_latency_ms`.

---

## 3. Diátaxis Documentation Impact

Implementing this ADR requires updating the following user-facing files in `docs/`:

* **`docs/how-to/run_workbench_sessions.md` (How-To):**
  * Replace invalid `--category state_projection` and `--category rule_decision` examples with `--category hydrated_model --source ed-state-client` and `--category rule_outcome`.
  * Update the **Output:** description from `HH:MM:SS [SINK] <Topic> category=... source=... payload=...` to semantic category/error tags (`[RAW]`, `[MODEL]`, `[STATE]`, `[RULE]`, `[METRIC]`, `[ERR]`), flattened `key=value` TTY output, and `logfmt` `--plain` examples.
  * Add usage examples for `--view harness` (tailing `.local/logs/harness_events.jsonl`) and `--view metrics` (live `ed_harness_capture_*` Prometheus counters).
* **`docs/reference/session_cli_and_config.md` (Reference):**
  * Update the `tail` subcommand row in Section 1 to document `--view sink|otel|harness|metrics`.
  * Update the deprecated views callout to list the 4 canonical `DataCategory` values (`raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric`) plus `--source ed-state-client` for `GameState` snapshots.
* **`docs/how-to/collect_and_view_telemetry_in_grafana.md` (How-To):**
  * Add a brief cross-reference to `session.py tail --view metrics` for CLI inspection of `ed_harness_capture_*` counters alongside Grafana.

---

## 4. Consequences

* **Positive:** Operators gain unified Terminal 2 visibility across game data (`[RAW]`, `[MODEL]`, `[STATE]`), package instrumentation (`[RULE]`, `[METRIC]`), harness lifecycle/errors (`--view harness`), and OTel sink throughput (`--view metrics`) with zero changes to `ed-harness`.
* **Positive:** `--json` remains 100% backwards-compatible for automated consumers.
* **Negative / Trade-off:** `--view metrics` requires `otel-lgtm` to be running; when unreachable, it must emit a clear `[WARN]` diagnostic rather than crashing.
