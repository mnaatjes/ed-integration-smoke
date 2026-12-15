---
title: "Note 0015: Build-Time Derivation Pipelines — Structural & Invariant Considerations"
tags: ["notes", "architecture", "derivation-pipeline", "build-time", "ed-state-client", "invariants"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# Note 0015: Build-Time Derivation Pipelines — Structural & Invariant Considerations

## 1. Plain-Language Definition

A **Build-Time Derivation Pipeline** is an offline, repeatable script (or multi-stage tool) that reads an upstream model and produces structured artifacts **before** the package is tested, packaged, or released.

Think of it like a compiler for domain knowledge:

- **Input:** Pinned `ed-models` definitions (plus optional frozen telemetry statistics or rule specs).
- **Stages:** Validate version -> Inspect schemas -> Score/resolve relationships -> Emit JSON and Markdown artifacts.
- **Output:** Committed, reviewable files that reducers, tests, and developers rely on.

It **never** runs while the player's application is running. At runtime, `ed-state-client` only uses fast, pre-validated code and data.

---

## 2. Structural Considerations

```mermaid
flowchart LR
    S1["1. Version Gate"] --> S2["2. Schema Inspector"]
    S2 --> S3["3. Rule & Fidelity Scorer"]
    S3 --> S4["4. Artifact Synthesizer"]
    S4 --> O1["JSON Data Graph"]
    S4 --> O2["Markdown Reference"]
    S4 --> O3["Optional _generated/ Tables"]
```

1. **Tooling Lives Outside the Runtime Package:**
   - Pipeline code lives under `scripts/pipeline/` (or `tools/`), never inside `src/ed_state_client/`. End users installing `ed-state-client` do not ship or run build-time analysis tools.
2. **Small, Single-Purpose Stages:**
   - Each stage has one clear job (validate, inspect, score, synthesize) so any stage can be unit-tested in isolation.
3. **Dual-Mode Execution (`write` vs. `--check`):**
   - **Local developer mode (default):** Runs on a non-`main` branch and writes updated artifacts to disk for PR review.
   - **CI verification mode (`--check`):** Runs in memory or a temp directory and fails the build if the output differs from what is committed in Git.

---

## 3. Core Invariants (Non-Negotiable Rules)

| Invariant | Plain-English Rule | Why It Matters |
| :--- | :--- | :--- |
| **100% Determinism** | Running the pipeline twice on the same inputs must produce byte-for-byte identical files. | Prevents noisy Git diffs and makes CI drift checks reliable. |
| **No Live Network / Clock Dependencies** | Never embed `datetime.now()`, random UUIDs, or live HTTP calls into generated artifacts. | Offline reproducibility; builds must pass without internet or a running game. |
| **Sorted Output Ordering** | All JSON keys, lists of events, and table rows must be canonically sorted. | Guarantees stable diffs across Python versions and operating systems. |
| **Branch Discipline** | Artifacts are generated on feature/chore branches and reviewed in PRs — never auto-committed directly to `main`. | Humans must inspect changes to derived state rules before they ship. |
| **Zero Runtime Coupling** | Runtime code in `src/` must never import from `scripts/pipeline/`. | Keeps the shipped wheel small, fast, and free of dev-only dependencies. |

---

## 4. Lifecycle: When the Pipeline Runs

1. **Upstream bump:** `ed-models` is upgraded in `pyproject.toml` on a branch (e.g., `chore/sync-ed-models-v0.2.2`).
2. **Local derivation:** Developer runs the pipeline CLI; Git shows the exact diff of added/removed events and state mappings.
3. **Reducer & test update:** Developer updates any affected reducers or mutual-exclusivity rules.
4. **CI drift check:** On PR push, CI runs the pipeline in `--check` mode plus `pytest`, `mypy`, and `ruff`.
5. **Merge & release:** Only after all checks pass is the branch merged to `main`.

---

## 5. Directory Topology & Storage Placement (Best Practices)

When a derivation pipeline grows beyond a single script to include **domain logic, AST analyzers, fidelity scorers, and SQLite/corpus data access**, where those files live matters for typing, packaging, and Git hygiene.

### 5.1 Why `scripts/lib/` Is Avoided

Naming a folder `scripts/lib/` is a common habit from legacy shell repositories, but it is discouraged in typed Python projects:

- **Vague junk-drawer naming:** `lib` communicates nothing about ownership or purpose, encouraging unrelated utilities to pile up in one folder.
- **Import ambiguity:** Relative or bare `from lib import ...` statements confuse `mypy`, IDEs, and `pytest` unless `sys.path` is hacked.
- **No packaging boundary:** Hard to isolate dev-only dependencies from the runtime package.

### 5.2 Three Recognized Strategies

| Strategy | Best Fit When... | Pros | Trade-Offs |
| :--- | :--- | :--- | :--- |
| **A. Named Pipeline Subpackage (`scripts/pipeline/`)** | Small scripts invoked manually via `uv run python scripts/...`. | Zero extra `pyproject.toml` boilerplate. | Cannot register a `[project.scripts]` CLI in root `pyproject.toml` without leaking dev tooling into the published wheel. |
| **B. UV Workspace Dev-Package (`tools/ed-state-derivation/`) — Recommended** | Self-contained derivation pipeline operated via a **formal CLI commandset** (`ed-state-derive build / check / status`) with analyzers and local SQLite adapters. | First-class dev-only CLI (`[project.scripts]` inside `tools/`), clean PEP 8 imports, isolated dev deps, **0% leakage** into the shipped `ed-state-client` wheel. | Requires one small `pyproject.toml` inside `tools/ed-state-derivation/`. |
| **C. Flat `scripts/lib/`** | Quick throwaway scripts only. | Fast to create. | Poor `mypy` resolution, ambiguous imports, blurs boundaries. **Not recommended.** |

### 5.3 Where Database & Corpus Data Goes

**Never store mutable `.db` files inside `scripts/`, `tools/`, or `src/`.** Separate code from data cleanly:

1. **Local Working Databases (`.local/data/` — gitignored):**
   - Large or mutable SQLite databases (e.g., harvested `corpus_cache.db` copied from `ed-integration-smoke` or local analysis caches) live under `.local/data/` and are **never committed to Git**.
2. **Versioned Golden Snapshots (`data/derived/` or `tests/fixtures/`):**
   - Small, deterministic, **plain-text JSON** summaries (e.g., `empirical_cadence_snapshot.json`, `property_event_matrix.v0.2.1.json`) that CI needs for offline `check` runs are committed in Git so every change is diffable in PRs.

### 5.4 Example Topology A — Named Subpackage (`scripts/pipeline/`)

Viable only when no installed CLI commandset is needed (invoked via `uv run python scripts/derive_state_matrix.py`):

```text
ed-state-client/
├── pyproject.toml                       # Pins ed-models; wheel builds ONLY src/ed_state_client/
├── src/
│   └── ed_state_client/                 # Shipped runtime library (zero imports from scripts/)
│       ├── _generated/                  # Optional read-only derived lookup tables (e.g., mutex_groups.py)
│       └── core/                        # Hand-written pure reducers & state engine
├── scripts/
│   ├── derive_state_matrix.py           # Thin CLI entrypoint (calls scripts.pipeline.runner)
│   └── pipeline/                        # Named, domain-specific package (NOT scripts/lib/)
│       ├── __init__.py
│       ├── version_validator.py         # Gate: pyproject.toml == installed ed-models
│       ├── analyzers/
│       │   ├── schema_inspector.py      # Static AST / dataclass reflection
│       │   └── mutex_analyzer.py        # Mutual-exclusivity group verification
│       ├── storage/
│       │   └── corpus_reader.py         # Read-only SQLite reader for optional local corpus DB
│       ├── scorer.py                    # Deterministic fidelity & priority ranking
│       └── synthesizer.py               # Emits sorted JSON, Markdown, and optional _generated/ files
├── data/
│   └── derived/
│       └── property_event_matrix.json   # Committed, version-stamped, diffable JSON artifact
├── docs/
│   └── reference/
│       └── derived/
│           └── canonical_property_map.md    # Committed human-readable reference table
├── tests/
│   ├── fixtures/                        # Tiny deterministic JSON fixtures for offline CI
│   └── architecture/
│       └── test_derivation_invariants.py    # Drift check (--check), version lock, & mutex tests
└── .local/                              # Gitignored! Local scratch SQLite DBs & logs
    └── data/
        └── corpus_cache.db              # Optional local empirical DB (never committed)
```

### 5.5 Example Topology B — UV Workspace Dev-Package (`tools/`) (Recommended)

Because the derivation pipeline should be **self-contained and operated exclusively through a formal CLI commandset** (never by invoking internal pipeline modules ad-hoc), Topology B is the recommended standard for `ed-state-client`:

```text
ed-state-client/
├── pyproject.toml                       # [tool.uv.workspace] members = ["tools/*"]
├── src/
│   └── ed_state_client/                 # Shipped runtime wheel (100% isolated from tools/)
├── tools/
│   └── ed-state-derivation/             # Installable dev-only package (never published to PyPI)
│       ├── pyproject.toml               # Registers `[project.scripts]` -> `ed-state-derive`
│       └── src/
│           └── ed_state_derivation/
│               ├── cli.py               # `uv run ed-state-derive build | check | status`
│               ├── version_validator.py # Gate: root pyproject.toml == installed ed-models
│               ├── analyzers/           # AST inspector, mutex validator
│               ├── storage/             # SQLite corpus adapter (reads .local/data/snapshots/)
│               └── synthesizer.py       # Deterministic artifact emitter
├── data/derived/                        # Committed JSON artifacts (excluded from wheel)
├── docs/reference/derived/              # Committed Markdown tables
└── .local/data/                         # Gitignored local SQLite snapshots & manifest.json
```

**Adopted Standard for `ed-state-client`:** Use **Topology B (`tools/ed-state-derivation/`)** from day one so all derivation operations are formally encapsulated behind `uv run ed-state-derive <command>` without shipping dev tooling in the published `ed-state-client` wheel.

---

## 6. Related Documents

- [Note 0014: Schema-Driven Development](0014_schema_driven_development_invariants.md)
- [Note 0016: Pre-Generation & Static Analysis](0016_pre_generation_and_static_analysis_invariants.md)
- [Derivation Architecture Glossary](../reference/derivation_architecture_glossary.md)
- [RFC 0004: `ed-state-client` Deterministic Derivation Architecture](../rfcs/0004_ed_state_client_deterministic_derivation_architecture.md)
