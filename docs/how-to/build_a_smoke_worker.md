---
title: "How to Build and Register a Headless Smoke Worker"
tags: ["docs", "how-to", "ed-smoke-harness", "workers", "worker-reporter", "diagnostics"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# How to Build and Register a Headless Smoke Worker

This guide walks through creating a compliant headless worker under `src/ed_smoke_harness/workers/`, wiring it to `DiagnosticsStore` and `WorkerReporter`, registering it in `smoke_registry.toml`, and verifying it against the 3-layer compliance gate.

## Prerequisites

- Working checkout of `ed-integration-smoke` with `uv sync` completed.
- Familiarity with [`WorkerReporter` Protocol Reference](../reference/worker_reporter_protocol.md).

---

## 1. Choose the Right Location

Place long-running, non-interactive diagnostic workers exclusively under `src/ed_smoke_harness/workers/`:

- **Do** put headless background consumers/auditors in `src/ed_smoke_harness/workers/<name>.py`.
- **Do not** register interactive CLI viewers (`scripts/tail_events.py`) or full-screen TUI/GUI apps (`apps/*`) in `smoke_registry.toml`—run those in a separate terminal after `uv run ed-smoke-session start` passes preflight.

---

## 2. Implement the Worker Skeleton

Every worker must satisfy four core contracts:

1. **Zero bare `print()` calls:** Use `WorkerReporter("<worker_name>")` for all console/log output.
2. **Zero direct `sqlite3` imports:** Use `DiagnosticsStore` from `ed_smoke_harness.store` for all persistence.
3. **Graceful signal teardown:** Trap `SIGINT` and `SIGTERM` and exit `0` within `5.0s`.
4. **CLI parameterization:** Accept `--base-url` and `--db-path` via `argparse`.

```python
from __future__ import annotations

import argparse
import signal
import sys
import threading
import uuid
from collections.abc import Sequence
from pathlib import Path

from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, collect_ecosystem_versions


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ed_smoke_harness.workers.my_worker")
    parser.add_argument("--base-url", default="http://michael-desktop:8080")
    parser.add_argument("--db-path", default=".local/db/diagnostics.db")
    parser.add_argument("--telemetry-version", default="1.1.0")
    args = parser.parse_args(argv)

    reporter = WorkerReporter("my_worker")
    stop_event = threading.Event()

    def _on_signal(signum: int, _frame: object) -> None:
        reporter.info("signal_received", signum=signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    session_uuid = str(uuid.uuid4())
    versions = collect_ecosystem_versions(ed_telemetry_version=args.telemetry_version)

    with DiagnosticsStore(Path(args.db_path)) as store:
        sid = store.open_session(session_uuid, "my_worker", args.base_url, versions)
        reporter.info("started", session_id=sid, uuid=session_uuid[:8])
        try:
            while not stop_event.is_set():
                # Perform worker unit of work here
                store.record_event_count(sid, "MyMetric", "worker.topic")
                reporter.info("heartbeat", session_id=sid, events=1, errors=0)
                stop_event.wait(timeout=5.0)
        finally:
            store.close_session(sid, exit_status="clean")
            reporter.info("stopped", session_id=sid, status="clean")

    return 0


if __name__ == "__main__":
    sys.exit(main())
```

---

## 3. What Should (and Should Not) Appear in `WorkerReporter` Output

Live `ed-smoke-session` output is designed for **at-a-glance operational health**, while `.local/db/diagnostics.db` stores detailed forensic records. Follow this separation strictly:

| Category | SHOULD Emit via `WorkerReporter` | SHOULD NOT Emit via `WorkerReporter` | Where Prohibited Data Goes Instead |
| :--- | :--- | :--- | :--- |
| **Counts & Rates** | Monotonic counters (`events=142`, `anomalies=2`, `dedup_drops=4`, `ticks=27`) | Per-event raw dumps of high-frequency streams (`Status.json` every 250ms) | Aggregate into `DiagnosticsStore.record_event_count()` |
| **Latency & Timing** | Scalar durations (`latency_ms=1.4`, `reconnect_s=2.0`) | Multi-line stack traces or verbose profiling tables | Full traceback in `DiagnosticsStore.record_anomaly(detail=...)` |
| **Identifiers** | Short IDs (`session_id=1`, `uuid="0acc0307"`, `event="FSDJump"`, `raw_hash="76cc23f1"`) | Full filesystem paths, long URLs, or unbounded strings (`> 48 chars`) | `audit_sessions` / `diagnostic_anomalies` columns |
| **Payloads & Collections** | Never (`WorkerReporter` raises `TypeError` on `dict`/`list`) | Raw JSON blobs (`Market.json`, `Materials`, `Statistics`), nested dicts, lists | `DiagnosticsStore.record_anomaly(raw_payload_json=...)` |
| **State Changes** | Concise lifecycle & fault transitions (`started`, `anomaly_recorded`, `reconnected`, `stopped`) | Free-form prose sentences or multi-line banners | Keep `event` as a short `snake_case` verb |
| **Credentials & PII** | Never | API keys (`ED_API_KEY`), auth headers, bearer tokens | Never log or persist secrets anywhere |

---

## 4. Register in `smoke_registry.toml`

Add a `[[workers]]` block referencing your module under `ed_smoke_harness.workers.*`:

```toml
[[workers]]
name = "my_worker"
module = "ed_smoke_harness.workers.my_worker"
enabled = true
profiles = ["default"]
args = [
    "--base-url", "{base_url}",
    "--db-path", "{db_dir}/diagnostics.db",
]
restart_on_failure = true
```

---

## 5. Verify Compliance & Run

Run the automated 3-layer compliance suite and test live:

```bash
uv run pytest tests/test_worker_compliance.py
uv run ed-smoke-session list
uv run ed-smoke-session start --only my_worker --base-url http://michael-desktop:8080
```
