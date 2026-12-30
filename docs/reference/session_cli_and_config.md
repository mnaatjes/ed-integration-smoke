---
title: "Reference: Session CLI and Configuration"
tags: ["reference", "diataxis", "ed-integration-smoke", "session", "yaml", "cli"]
created_at: "2026-12-27"
last_updated_at: "2026-12-30"
---

# Reference: Session CLI and Configuration

## 1. CLI Subcommands (`scripts/session.py`)

| Command | Purpose | Key Flags |
| :--- | :--- | :--- |
| `live` | Preflight `ed-telemetry`, start `otel-lgtm`, run `ed-harness capture` | `--url`, `--api-key`, `--ingress`, `--report-dir`, `--no-otel`, `--no-sqlite`, `--out` |
| `replay <file>` | Stream a `.jsonl`/`.jsonl.gz` corpus via `ed-harness replay` | `--otel`, `--max-events`, `--ingress`, `--report-dir`, `--max-gap` |
| `export` | Run `ed_harness.export_corpus_bundle()` using `bundles.yaml` | `--profile`, `--bundles-config`, `--source-dir`, `--out`, `--calculators`, `--compress` |
| `down` | Stop `observability/docker-compose.yml` | `--config` |
| `status` | Show read-only status of `ed-harness`, `ed-telemetry`, OTel, and latest capture | `--config`, `--json`, `--plain`, `--quiet`, `--no-color` |
| `tail` | Tail `ed-harness` capture sink (`sink`, default) or container logs (`otel`) | `--view sink\|otel`, `--topic`, `--event`, `--category`, `--source`, `--include-historical`, `--file`, `--limit`, `--json`, `--plain` |

Global flags: `-V`/`--version`, `--config <path>`, `--json`, `--plain`, `-q`/`--quiet`, `-v`/`--verbose`, `--no-color`.

> **Deprecated `tail` views:** `--view events`, `--view models`, and `--view state` are deprecated in favor of `--view sink --category <raw_telemetry|hydrated_model|state_projection|rule_decision|observability_metric>`.

---

## 2. Configuration Precedence

Settings resolve in this order (highest wins):

1. **CLI flags** (`--url`, `--api-key`, `--no-otel`, `--no-sqlite`, `--out`)
2. **Environment variables** (`ED_TELEMETRY_URL`, `ED_TELEMETRY_API_KEY`)
3. **YAML files** (`--config <path>` -> `session.local.yaml` -> `session.yaml`)
4. **Built-in defaults** (`http://localhost:8080`, `.local/captures/`, `http://localhost:4317`, `jsonl: true`, `sqlite: true`)

---

## 3. `session.yaml` Schema

```yaml
telemetry:
  url: "http://michael-desktop:8080"
  api_key: null
otel:
  enabled: true
  endpoint: "http://localhost:4317"
  compose_file: "observability/docker-compose.yml"
  grafana_port: 3000
capture:
  out_dir: ".local/captures"
  jsonl: true
  sqlite: true
```

---

## 4. `bundles.yaml` Schema & Available Calculators

```yaml
profiles:
  default:
    source_dir: ".local/captures"
    calculators: "all"
    categories: []
    compress: false
```

* **`calculators` values:** `"all"`, `"builtin"`, `"extended"`, or a list/CSV of:
  * **Built-in:** `CoOccurrenceCalculator`, `FrequencyCalculator`
  * **Extended:** `HydrationCoverageCalculator`, `PayloadSizeAndDedupCalculator`, `PropertyInventoryCalculator`, `RuleOutcomeSummaryCalculator`, `SessionProgressionCalculator`, `StatusFlagCoOccurrenceCalculator`
* **`categories` values (`ed_harness.DataCategory`):** `raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric`.
