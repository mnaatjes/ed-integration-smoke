---
title: "SDD-014: ed-harness Repository Scaffold and Invariant Enforcement Design"
status: "draft"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
migration_target: "mnaatjes/ed-harness -> architecture/designs/SDD-001_ed_harness_scaffold_and_invariant_enforcement.md"
related_adrs: ["architecture/adr/0035_ed_harness_standalone_scaffold_and_invariants.md"]
related_rfcs:
  - "architecture/rfcs/0015_portable_corpus_bundle_scraper_architecture.md"
  - "architecture/rfcs/0016_harness_ports_and_sink_adapters_architecture.md"
  - "architecture/rfcs/0017_ed_harness_standalone_package_architecture.md"
  - "architecture/rfcs/0018_ed_harness_architectural_invariants_catalog.md"
---

# SDD-014: `ed-harness` Repository Scaffold and Invariant Enforcement Design

## 1. Executive Summary & Justification

`ed-harness` is a standalone, hexagonal Python package providing stream collection (`IngressPort`), multi-format sink routing (`DataSinkPort`), Stage 2 portable corpus export (`BundleExportPort`), and deterministic offline replay (`JsonlReplayIngressAdapter`).

* **HSL & Template Target:**
  * **Local Path:** `/home/michael/src/github.com/mnaatjes/ed-harness`
  * **GitHub Remote:** `https://github.com/mnaatjes/ed-harness` (owner: `mnaatjes`, branch: `main`)
  * **Template:** `https://github.com/mnaatjes/python-hexagonal-template.git` via `copier`
* **Migration Note:** Upon scaffolding `mnaatjes/ed-harness`, this document and `ADR 0035` are migrated to `SDD-001` and `ADR 0001` inside `ed-harness/architecture/`.

## 2. Copier Scaffolding & UP Governance Workflow

### 2.1 Scaffolding Steps

```bash
# 1. Scaffold repository using copier + python-hexagonal-template
copier copy https://github.com/mnaatjes/python-hexagonal-template.git \
  /home/michael/src/github.com/mnaatjes/ed-harness

# 2. Verify UP architecture/ and Diataxis docs/ roots exist
#    architecture/{adr,api,designs,rfcs,risk,use-cases}/
#    docs/{tutorials,how-to,reference,explanation}/

# 3. Migrate ADR 0035 -> architecture/adr/0001_ed_harness_standalone_scaffold_and_invariants.md
#    Migrate SDD-014 -> architecture/designs/SDD-001_ed_harness_scaffold_and_invariant_enforcement.md
#    Migrate RFCs 0016, 0017, 0018 -> architecture/rfcs/0001..0003_*.md

# 4. Initialize UV environment and pre-commit hooks
uv sync
uv run pre-commit install
```

### 2.2 `pyproject.toml` Dependency & Extra Isolation (`INV-HAR-WHEEL-01`)

* **Core Dependencies:** Minimal runtime dependencies (`pydantic`, `ed-models`, `ed-event-client`, `ed-state-client`, `ed-rules`, `ed-monitor`, `ed-probes`).
* **Optional Extras:**
  * `[otel]`: `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp`
  * `[parquet]`: `pyarrow`
* **Excluded from `ed-harness` Wheel:** `duckdb`, `rich`, `textual`, and all prototype-specific dependencies remain in `ed-integration-smoke`.

## 3. Hexagonal Package Structure

```text
ed-harness/
├── pyproject.toml
├── .importlinter
├── .pre-commit-config.yaml
├── .github/workflows/
│   └── ci.yml
├── architecture/
│   ├── adr/0001_ed_harness_standalone_scaffold_and_invariants.md
│   ├── api/
│   ├── designs/SDD-001_ed_harness_scaffold_and_invariant_enforcement.md
│   ├── rfcs/
│   ├── risk/risk-list.md
│   └── use-cases/
├── docs/
│   ├── explanation/
│   ├── how-to/
│   ├── reference/
│   └── tutorials/
├── src/
│   └── ed_harness/
│       ├── __init__.py                  # Public exports: HarnessEnvelope, ports, factory
│       ├── core/
│       │   ├── models.py                # HarnessEnvelope[T], DataCategory, type aliases
│       │   ├── ports.py                 # IngressPort, DataSinkPort, BundleExportPort
│       │   └── pipeline.py              # StreamCaptureUseCase (zero I/O)
│       ├── adapters/
│       │   ├── ingress/
│       │   │   ├── ed_telemetry.py      # EdTelemetryHttpIngressAdapter
│       │   │   ├── event_client.py      # EdEventClientIngressAdapter
│       │   │   ├── monitor_bus.py       # MonitorBusIngressAdapter
│       │   │   └── jsonl_replay.py      # JsonlReplayIngressAdapter
│       │   ├── sinks/
│       │   │   ├── jsonl.py             # JsonlSinkAdapter
│       │   │   ├── parquet.py           # ParquetSinkAdapter ([parquet])
│       │   │   ├── sqlite.py            # SqliteSinkAdapter
│       │   │   ├── otlp.py              # OtlpSinkAdapter ([otel])
│       │   │   └── composite.py         # CompositeSinkAdapter
│       │   └── export/
│       │       └── corpus_bundle.py     # CorpusBundleExporter (RFC 0015)
│       └── runner/
│           ├── cli.py                   # Composition root CLI
│           └── supervisor.py            # Lifecycle & wiring
└── tests/
    ├── architecture/
    │   └── test_invariants.py           # Automated AST & boundary invariant suite
    ├── unit/                            # Pure core & adapter tests (no network/disk side effects)
    ├── replay/                          # Golden JSONL replay tests via JsonlReplayIngressAdapter
    └── smoke/                           # @pytest.mark.smoke live ed-telemetry wiring checks
```

## 4. Invariant Enforcement Matrix

| Invariant Group | IDs | Enforcement Mechanism |
| :--- | :--- | :--- |
| **Core Zero I/O & Flat Adapters** | `INV-HAR-CORE-01`, `INV-HAR-PKG-01`, `INV-HAR-WHEEL-01` | `.importlinter` forbidden-import contract (`ed_harness.core` cannot import `adapters`, `runner`, `sqlite3`, `httpx`, `pyarrow`, `opentelemetry`); `tests/architecture/test_invariants.py` AST check; CI wheel inspection. |
| **Ingress Isolation & Normalization** | `INV-ING-NORM-01`, `INV-ING-NO-SINK-01`, `INV-ING-PARITY-01` | `.importlinter` independence contract (`adapters.ingress` cannot import `adapters.sinks`); `mypy --strict` checking `IngressPort[T]` return types; replay parity unit tests. |
| **Stage 2 Egress & Bundle Export** | `INV-EGR-STAGE2-01`, `INV-EGR-RO-01`, `INV-EGR-REDACT-01`, `INV-EGR-DET-01` | `.importlinter` (`core.pipeline` cannot import `adapters.export`); SQLite `?mode=ro` URI assertion; redaction & SHA-256 determinism tests in `tests/unit/`. |
| **Sink Typing & Fan-Out Isolation** | `INV-PORT-TYPED-01`, `INV-PORT-ISOLATION-01`, `INV-PORT-OTLP-SCOPE-01`, `INV-SNK-APPEND-01`, `INV-SNK-SQLITE-01`, `INV-PORT-FAILSAFE-01` | `mypy --strict` (`OtlpSinkAdapter: DataSinkPort[MetricRecord]`, `SqliteSinkAdapter: DataSinkPort[RawPayload \| HydratedDomainPayload \| Decision]`); runtime `isinstance` guards; `CompositeSinkAdapter` exception-isolation tests. |
| **Testing & Replay Boundaries** | `INV-TST-OFFLINE-01`, `INV-TST-SMOKE-01`, `INV-TST-FIXTURE-01` | CI runs `pytest -m "not smoke"` offline; `@pytest.mark.smoke` isolates live server tests in `tests/smoke/`. |
| **Prototype Segregation** | `INV-HAR-PROTO-01`, `INV-PROTO-ONEWAY-01`, `INV-PROTO-GRAD-01` | Physical repo separation (`ed-harness` has no `prototypes/` or `incubator/` dirs); `ed-integration-smoke` consumes `ed-harness` as an external dependency. |

## 5. Verification Plan (Post-Scaffold)

1. `uv run ruff check .` — Zero lint errors across `src/` and `tests/`.
2. `uv run mypy src/ tests/` — Strict type checking passes, confirming `OtlpSinkAdapter` and `SqliteSinkAdapter` type gates reject invalid envelope categories.
3. `uv run lint-imports` — All `.importlinter` contracts pass.
4. `uv run pytest -m "not smoke"` — All architecture, unit, and replay tests pass offline.
