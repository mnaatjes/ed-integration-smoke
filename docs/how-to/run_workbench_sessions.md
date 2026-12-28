---
title: "How to Run Workbench Sessions"
tags: ["how-to", "diataxis", "ed-integration-smoke", "session", "ed-harness"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
---

# How to Run Workbench Sessions

**TL;DR:** Run `.venv/bin/python scripts/session.py live` while playing *Elite Dangerous* to start Grafana/OTel and capture JSONL + SQLite + OTLP simultaneously, then run prototypes or `replay_explorer.py` in a separate terminal.

---

## 1. Start a Live Capture Session

1. Ensure *Elite Dangerous* and `ed-telemetry` are running on `michael-desktop:8080` (configured in `session.yaml`).
2. Start the live session:

   ```bash
   .venv/bin/python scripts/session.py live
   ```

3. Press `Ctrl+C` when finished to flush and close the `.jsonl` and `.db` sinks cleanly.
4. Stop the Grafana Docker container when done for the day:

   ```bash
   .venv/bin/python scripts/session.py status
   .venv/bin/python scripts/session.py down
   ```

### Tail Captured Envelopes (`--view sink --category ...`)

In a second terminal while `live` is running, tail the exact `HarnessEnvelope` records written by `ed-harness`:

```bash
# Tail all captured envelopes from the latest .local/captures/session_*.jsonl
.venv/bin/python scripts/session.py tail --view sink

# Filter by ed-harness DataCategory or ingress source
.venv/bin/python scripts/session.py tail --view sink --category raw_telemetry
.venv/bin/python scripts/session.py tail --view sink --category hydrated_model
.venv/bin/python scripts/session.py tail --view sink --category hydrated_model --source ed-state-client
.venv/bin/python scripts/session.py tail --view sink --category rule_outcome
.venv/bin/python scripts/session.py tail --view sink --category observability_metric

# Tail harness sidecar logs, live Prometheus capture metrics, or OTel container logs
.venv/bin/python scripts/session.py tail --view harness
.venv/bin/python scripts/session.py tail --view metrics
.venv/bin/python scripts/session.py tail --view otel
```

* **Output:** Prints `[INFO] Tailing <file> | Waiting for new records... (Ctrl+C to stop)`, followed by semantic category/error tags (`[RAW]`, `[MODEL]`, `[STATE]`, `[RULE]`, `[METRIC]`, `[ERR]`) with flattened `key=value` fields (`HH:MM:SS [RAW] FSDJump source=ed-telemetry ...`), `logfmt` with `--plain` (`tag=RAW ts=...`), or unmodified JSON envelopes with `--json`.
* **Deprecated views:** `--view events`, `--view models`, and `--view state` are deprecated (they open a separate connection to `ed-telemetry` instead of reading `ed-harness` output) and emit a `[WARN]` directing you to `--view sink --category <...>`.

---

## 2. View Grafana (Local Display vs. Headless Remote Host)

When `observability/` is active, `scripts/session.py` prints both URLs in the **Observability** row:

* **Local machine with a display:** Open `http://localhost:3000` (default credentials: `admin` / `admin`).
* **Headless remote host (e.g., `prd-mgr-01`):**
  * **Direct LAN:** Open `http://<host-lan-ip>:3000` (e.g., `http://192.168.1.106:3000`).
  * **SSH Tunnel (if TCP `3000` is firewalled):** Run `ssh -N -L 3000:localhost:3000 michael@192.168.1.106` on your workstation and open `http://localhost:3000`.

---

## 3. Run a Prototype in a Separate Terminal

`scripts/session.py` manages capture and observability only. Open a second SSH/`tmux` terminal to run a live or replay prototype:

```bash
PYTHONPATH=prototypes/exobio_scout/src:prototypes/bayesian_pipeline/src \
  .venv/bin/python -m exobio_scout.bayesian_regimes --live
```

---

## 3. Replay a Saved Session

1. Replay a captured `.jsonl` file (add `--otel` if you want OTLP metrics sent to Grafana):

   ```bash
   .venv/bin/python scripts/session.py replay .local/captures/session_20261227_120000.jsonl --otel
   ```

2. Or inspect the file offline with DuckDB:

   ```bash
   .venv/bin/python -m dashboards.replay_explorer --jsonl .local/captures/session_20261227_120000.jsonl
   ```

---

## 4. Export a Stage 2 Bundle

1. Run a named profile from `bundles.yaml`:

   ```bash
   .venv/bin/python scripts/session.py export --profile exobio_audit
   ```

2. Or override calculators ad-hoc:

   ```bash
   .venv/bin/python scripts/session.py export --calculators builtin
   ```

---

## 5. Customize Connection & API Key Settings

* Edit `session.yaml` for shared defaults, or create a gitignored `session.local.yaml` for local overrides (such as an API key):

  ```yaml
  telemetry:
    url: "http://localhost:8080"
    api_key: "your-test-key"
  ```

* Or override any setting on the command line:

  ```bash
  .venv/bin/python scripts/session.py live --url http://localhost:8080 --no-sqlite
  ```
