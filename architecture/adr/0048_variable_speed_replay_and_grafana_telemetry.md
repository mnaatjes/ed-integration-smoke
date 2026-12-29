---
title: "ADR 0048: Variable-Speed Replay in session.py and Grafana Time-Series Behavior"
tags: ["adr", "ed-integration-smoke", "replay", "session", "grafana", "ed-harness"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "accepted"
---

# ADR 0048: Variable-Speed Replay in `session.py` and Grafana Time-Series Behavior

* **Status:** Accepted
* **Date:** 2026-12-29
* **Deciders:** `@mnaatjes`
* **References:**
  * `architecture/adr/0047_domain_analyzers_and_session_cli_wiring.md`
  * `ed-harness/architecture/adr/0013_variable_speed_replay_pacing.md`

---

## 1. Context and Problem Statement

`ed-harness` (`v0.7.0`, ADR 0013) now supports variable playback speed (`speed: float | None`, `max_gap_s: float | None`) on `JsonlReplayIngressAdapter`, `open_replay(...)`, and `ed-harness replay`. `ed-integration-smoke` must expose this capability in `session.py replay`—both with and without `--analyzer`—and document how paced replay interacts with Grafana dashboards.

---

## 2. Decision

### 2.1 Dependency & Runner Wiring

1. **Bump `ed-harness`:** Update `pyproject.toml` to `tag = "v0.7.0"` and sync `uv.lock`.
2. **`scripts/lib/ingress_runners.py`:** Add `--speed` (`float | None`) and `--max-gap` (`float | None`) to `main()` and forward them to `open_replay(args.replay_file, speed=args.speed, max_gap_s=args.max_gap)`.

### 2.2 `session.py replay` CLI UX

Add two optional flags to `session.py replay` and forward them in `build_replay_cmd(...)` for **both** `ed_harness.bootstrap.cli replay` (no analyzers) and `scripts.lib.ingress_runners` (`--analyzer` enabled):

* **`--speed <value>`:** Accepts `max` / `fast` (`None`, default max-throughput behavior), `realtime` (`1.0`), or any positive float multiplier (e.g. `10.0`, `0.5`). Invalid values fail fast with a CLI error.
* **`--max-gap <seconds>`:** Optional non-negative cap on any single inter-event sleep interval (e.g. `5.0`) so multi-minute AFK pauses in saved captures do not stall paced replays.

### 2.3 Grafana Dashboard Impact

**No changes required** to `observability/grafana/dashboards/ed_harness_analyzers.json` (or `ed_harness_overview.json`). Because `AnalyzerSinkAdapter` emits `MetricRecordDTO`s as envelopes arrive, paced replay naturally spreads OTel periodic metric exports across multiple Prometheus scrape intervals—turning single-point bursts into continuous time-series curves on the existing `avg by (source)` / `max by (source)` panels.

---

## 3. Consequences

* **Positive:** Operators can run fast batch replays (`--speed max`, default) in tests/CI or paced replays (`--speed realtime --max-gap 5`) to watch Grafana curves and `*_findings.jsonl` unfold at human speed.
* **Negative:** None; existing unpaced `session.py replay` invocations retain identical behavior.
