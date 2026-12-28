---
title: "How to Collect Telemetry with ed-harness and View Data in Grafana"
tags: ["how-to", "diataxis", "ed-harness", "grafana", "opentelemetry", "telemetry"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
---

# How to Collect Telemetry with `ed-harness` and View Data in Grafana

**TL;DR:** Start the `observability/` Grafana OTel-LGTM container, run `ed-harness capture --otlp http://localhost:4317` while *Elite Dangerous* and `ed-telemetry` are running, and open **ED Harness Capture Overview** in Grafana (`http://<host>:3000`).

---

## 1. Prerequisites

* **Game & Telemetry Server:** *Elite Dangerous* running with `ed-telemetry` serving HTTP/SSE on port `8080` (for example `http://michael-desktop:8080` or `http://localhost:8080`).
* **Docker:** Docker Engine with `docker compose` available on the workbench host.
* **Workbench Environment:** `.venv/` synced via `uv sync`.

---

## 2. Start the Grafana & OpenTelemetry Stack

1. Start the `otel-lgtm` container in the background:

   ```bash
   docker compose -f observability/docker-compose.yml up -d
   ```

2. Verify the container is listening on ports `3000` (Grafana), `4317` (OTLP gRPC), and `4318` (OTLP HTTP):

   ```bash
   docker compose -f observability/docker-compose.yml ps
   ```

---

## 3. Collect Live Data with `ed-harness`

1. **Recommended (`scripts/session.py`):** Start preflight, `otel-lgtm`, and `ed-harness capture` (JSONL + SQLite + OTLP) in one command:

   ```bash
   .venv/bin/python scripts/session.py live
   ```

   Or launch `ed-harness capture` manually:

   ```bash
   .venv/bin/ed-harness capture \
     --url http://michael-desktop:8080 \
     --out .local/live_session.jsonl \
     --otlp http://localhost:4317
   ```

2. Play *Elite Dangerous* (or trigger journal events such as `FSDJump`, `FSSDiscoveryScan`, `Scan`).
3. Press `Ctrl+C` when finished to flush and close the capture sinks cleanly.

**What this does:** `ed-harness` writes raw envelopes to `.local/live_session.jsonl` for offline replay and streams OpenTelemetry metrics/traces to `localhost:4317` for Grafana. To inspect live `ed_harness_capture_*` counters from the CLI alongside Grafana, run `.venv/bin/python scripts/session.py tail --view metrics`.

---

## 4. Open Grafana from Your Workstation

### Option A: SSH Tunnel (Recommended)

1. Run on your workstation:

   ```bash
   ssh -N -L 3000:localhost:3000 michael@192.168.1.106
   ```

2. Open `http://localhost:3000` in your browser.

### Option B: Direct LAN URL

1. Open `http://192.168.1.106:3000` (replace with your host IP if different).
2. Log in with the default credentials:
   * **Username:** `admin`
   * **Password:** `admin`

---

## 5. Grafana Web UI Workflows

### Workflow 1: View Live Capture Health (**ED Harness Capture Overview**)

1. Click the **Menu** icon (top-left `☰`) -> **Dashboards**.
2. Click **ED Harness Capture Overview** (provisioned from `observability/grafana/dashboards/ed_harness_overview.json`).
3. Set the **Time Range** (top-right clock icon) to **Last 15 minutes** (`now-15m` to `now`).
4. Set **Auto-Refresh** (top-right refresh dropdown) to **`5s`**.
5. Scan the 3 core panels:
   * **Captured Envelopes / sec:** Confirms events are flowing (`ed_harness_capture_envelopes_total` by `category` and `topic`).
   * **Capture Errors:** Must stay at `0` (`ed_harness_capture_errors_total` by `error_type`).
   * **Ingress-to-Sink Latency (p95 ms):** Tracks end-to-end pipeline delay (`ed_harness_capture_latency_ms_bucket`).

### Workflow 2: Isolate a Specific Event Topic or Error

1. Click a **Legend** item below **Captured Envelopes / sec** (e.g., `FSDJump`) to solo that series.
2. Click and drag across any spike on a chart to **zoom into** that exact time window.
3. Click the **Zoom out** button (top-right magnifying glass `-`) to return to the full window.

### Workflow 3: Inspect Raw Metrics, Traces, or Logs in **Explore**

1. Click **Menu** (`☰`) -> **Explore**.
2. Select a data source from the top-left dropdown:
   * **Prometheus:** Run ad-hoc PromQL queries (for example `rate(ed_harness_capture_envelopes_total[1m])`).
   * **Tempo:** Search traces emitted during capture runs.
   * **Loki:** Inspect structured log records ingested via OTLP.
3. Click **Run query** (top-right blue button).

---

## 6. Inspect Captured Game Data Offline (After Playing)

Grafana tracks **pipeline instrumentation** (throughput, errors, latency). To inspect the **game payloads** captured in `.local/live_session.jsonl`:

1. Summarize captured topics with DuckDB:

   ```bash
   .venv/bin/python -m dashboards.replay_explorer --jsonl .local/live_session.jsonl
   ```

2. Replay the session through the Rich cockpit:

   ```bash
   .venv/bin/python -m dashboards.live_cockpit --replay .local/live_session.jsonl
   ```

---

## 7. Stop the Observability Stack

1. Stop and remove the `otel-lgtm` container when you are done:

   ```bash
   docker compose -f observability/docker-compose.yml down
   ```

---

## 8. Quick Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| **Grafana panels show `No data`** | `ed-harness capture` was started without `--otlp http://localhost:4317`, or time window is too narrow | Restart capture with `--otlp http://localhost:4317` and set Grafana time range to **Last 15 minutes** |
| **Workstation cannot reach `:3000`** | Host firewall blocks TCP `3000` | Use the SSH tunnel (`ssh -N -L 3000:localhost:3000 ...`) |
| **`ed-harness capture` fails to connect** | `ed-telemetry` is not running on port `8080` | Start `ed-telemetry` on the game host and pass `--url http://<game-host>:8080` |
