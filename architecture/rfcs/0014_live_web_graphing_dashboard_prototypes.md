---
title: "RFC 0014: Live Web-Based Graphing Dashboard Prototypes"
tags: ["rfc", "ed-monitor", "ed-probes", "ed-rules", "otlp", "sse", "chartjs", "grafana"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
status: "draft"
---

# RFC 0014: Live Web-Based Graphing Dashboard Prototypes

## 1. Context & Goal

`ed-smoke-session` now emits live `MetricRecord`s (`loop_lag_ms`, `rss_mb`, `apply_event_ms`, `ed_rules` `decision`s) to `.local/metrics.jsonl` and optionally over OTLP (`--otlp`). This RFC documents two minimal prototype options for visualizing those records in a live web-based graphing dashboard.

## 2. Option 1: Minimal Custom Web Prototype (SSE + Chart.js)

```mermaid
flowchart LR
    JSONL[".local/metrics.jsonl"] -->|"tail"| SSE["scripts/web_dashboard.py (GET /stream SSE)"]
    SSE -->|"EventSource('/stream')"| BROWSER["index.html (Chart.js + Decision Table)"]
```

* **Zero DTO translation:** `.local/metrics.jsonl` already contains flat JSON `MetricRecord`s (`timestamp_ns`, `source`, `kind`, `name`, `value`, `detail`).
* **Backend (`scripts/web_dashboard.py`, ~50 lines):** Serves `index.html` at `GET /` and streams new lines from `.local/metrics.jsonl` over `GET /stream` (`text/event-stream`).
* **Frontend (`index.html`):** Opens `new EventSource("/stream")`, parses `JSON.parse(event.data)`, pushes `(timestamp, value)` into **Chart.js** datasets by `record.name`, and calls `chart.update("none")` for real-time live graphing without page reloads.

## 3. Option 2: Zero-Code OTLP Prototype (`grafana/otel-lgtm`)

* Run Grafana's all-in-one OTLP container:
  ```bash
  docker run --rm -p 3000:3000 -p 4317:4317 grafana/otel-lgtm
  ```
* Run `.venv/bin/ed-smoke-session start --otlp`.
* Open `http://localhost:3000` to query and graph `rss_mb`, `loop_lag_ms`, `apply_event_ms`, and `ed_rules.decisions` with zero custom web code.
