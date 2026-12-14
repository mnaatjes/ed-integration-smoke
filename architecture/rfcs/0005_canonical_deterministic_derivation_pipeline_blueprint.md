---
title: "RFC 0005: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)"
tags: ["rfc", "architecture", "blueprint", "derivation-pipeline", "determinism", "static-analysis", "packaging"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# RFC 0005: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)

## 1. Purpose & Decoupling Principle

Across a multi-package software ecosystem, several distinct engineering problems require deriving structured, trustworthy artifacts *before* runtime — for example: inspecting upstream data schemas, mining empirical event histories into frozen profiles, auditing mutual-exclusivity rules, or synthesizing lookup tables and test contracts.

If each problem invents its own ad-hoc scripts, directory layouts, and storage habits, repositories quickly accumulate fragile `scripts/lib/` folders, untyped side effects, non-deterministic diffs, and dev-only dependencies leaking into shipped packages.

This RFC defines the **Canonical ("Ur") Deterministic Derivation Pipeline Architecture**: a **domain-agnostic structural blueprint** completely decoupled from any specific business logic. Every concrete derivation pipeline in the fleet (such as `ed-state-client` in [RFC 0004](0004_ed_state_client_deterministic_derivation_architecture.md), empirical corpus miners, or contract auditors) instantiates this single blueprint by plugging in its own inputs, rules, and output formats.

---

## 2. Canonical Five-Stage Pipeline Model

Every derivation pipeline is modeled as a **linear, unidirectional, offline compiler** wrapped behind a single formal CLI front door:

```mermaid
flowchart TD
    subgraph INPUTS["Frozen Inputs (Read-Only)"]
        I1["Primary Upstream Source\n(Pinned Package / Schema / Frozen Snapshot)"]
        I2["Declarative Domain Specs\n(Versioned TOML / YAML Rules)"]
        I3["Optional Local Working Data\n(.local/data/*.db — Never Committed)"]
    end

    subgraph PIPELINE["Dev-Only Derivation Package (tools/<pipeline-pkg>/ — Formal CLI)"]
        S0["Stage 0: Formal CLI Entrypoint\n(uv run <tool-cli> build | check | status)"]
        S1["Stage 1: Input & Version Gate\n(Verify pins, checksums, and input integrity)"]
        S2["Stage 2: Pure Extraction & Analysis\n(Read-only AST / reflection / query -> Immutable IR)"]
        S3["Stage 3: Deterministic Resolution\n(Apply rules, scoring, ranking, & invariant checks)"]
        S4["Stage 4: Pure Deterministic Synthesis\n(Canonical sort -> Emit bytes or diff in memory)"]
        S0 --> S1 --> S2 --> S3 --> S4
    end

    subgraph OUTPUTS["Derived Artifacts (Read-Only, Never Hand-Edited)"]
        O1["Machine-Readable Graph\n(architecture/reference/data/*.json)"]
        O2["Human Reference Docs\n(docs/reference/*.md)"]
        O3["Optional Runtime Tables\n(src/<pkg>/_generated/*.py)"]
    end

    subgraph GATES["CI & Architecture Gates (Read-Only)"]
        G1["Drift Gate: uv run <tool-cli> check"]
        G2["Contract & Invariant Tests\n(tests/architecture/)"]
    end

    I1 --> S1
    I2 --> S3
    I3 -.->|"Explicit --input flag only"| S2
    S4 --> O1
    S4 --> O2
    S4 --> O3
    O1 -.-> G2
    O3 -.-> G2
```

---

## 3. Sequential Stages: Inputs, Processes, & Outputs

Each stage has a strict **single responsibility** and communicates with the next stage via **immutable in-memory data structures** (Intermediate Representations / IRs). No stage may bypass the preceding stage.

| Stage | Inputs | Planned Processes | Outputs |
| :--- | :--- | :--- | :--- |
| **Stage 0: Formal CLI Entrypoint** | CLI subcommand (`build`, `check`, `status`) and explicit flags. | • Parse and validate CLI arguments.<br>• Enforce strict stage ordering (`1 -> 2 -> 3 -> 4`).<br>• Translate failures into clear, non-zero exit codes. | Structured exit code (`0` = pass, non-zero = gate/drift failure) and concise console summary. |
| **Stage 1: Input & Version Gate** | Declared dependency pins (`pyproject.toml`), installed package metadata, and/or frozen input artifact headers. | • Verify declared upstream versions match installed versions.<br>• Verify required declarative rule files exist and parse cleanly.<br>• Fail fast on any version mismatch or missing prerequisite. | Immutable `ValidatedInputManifest` (exact version strings & input fingerprints). |
| **Stage 2: Pure Extraction & Analysis** | `ValidatedInputManifest` + read-only primary source (AST/types, frozen JSON, or explicit local SQLite DB). | • Inspect source structures without executing runtime application code.<br>• Normalize extracted entities, fields, types, and structural relationships.<br>• Perform zero writes and zero domain/policy decisions. | Immutable `ExtractedCatalog` (normalized in-memory IR). |
| **Stage 3: Deterministic Resolution** | `ExtractedCatalog` + versioned declarative rule specs (overrides, constraints, invariants). | • Evaluate domain rules, constraints, and mutual-exclusivity checks.<br>• Perform all **scoring, weighting, and ranking** decisions.<br>• Explicitly flag unmapped items, conflicts, or rule violations. | Immutable `ResolvedModel` (final, decision-complete IR). |
| **Stage 4: Pure Deterministic Synthesis** | `ResolvedModel` + target output paths + execution mode (`build` vs. `check`). | • Canonically sort all keys, lists, and table rows.<br>• Render exact output bytes with **zero timestamps or random values**.<br>• In `build` mode: write artifacts atomically to disk.<br>• In `check` mode: compare rendered bytes in memory against committed files and fail on any diff. | Committed plain-text artifacts (JSON, Markdown, optional `_generated/` Python) or exact diff report. |

---

## 4. Universal Invariants (Non-Negotiable Rules)

Every concrete pipeline adopting this blueprint **must** satisfy all seven invariants:

1. **Byte-for-Byte Determinism:** Given identical inputs, running the pipeline twice on any machine or OS must produce byte-for-byte identical outputs. Never embed wall-clock timestamps, random UUIDs, or unsorted set iterations.
2. **Input Version Lock:** Every derived artifact must stamp the exact version (or content hash) of its upstream inputs. Stage 1 fails fast if the environment drifts from declared pins.
3. **Strict Decision/Formatting Separation:** All domain decisions, scoring, and ranking live exclusively in **Stage 3**. **Stage 4** is strictly a deterministic formatter that makes zero domain decisions.
4. **Formal CLI Only (No Ad-Hoc Stage Execution):** Developers and CI interact with the pipeline exclusively through its registered CLI (`uv run <tool-cli> build | check | status`), never by executing internal submodules directly.
5. **Zero Runtime & Wheel Leakage:** Shipped library code (`src/<pkg>/`) must never import from `tools/<pipeline-pkg>/`, and the published wheel must never include pipeline code or dev-only CLI entrypoints.
6. **Non-`main` Generation & CI Drift Gate:** Artifacts are generated locally on feature/chore branches and reviewed via PR. CI runs `check` mode (read-only, never auto-committing) on every PR and `main`, failing immediately if committed artifacts are stale or hand-edited.
7. **Zero Hand-Edits to Derived Outputs:** Derived artifacts are treated as read-only build outputs. Changes are made by updating upstream inputs, declarative rules, or pipeline logic and re-running `build`.

---

## 5. Canonical Directory Topology

To provide a first-class, self-contained CLI without leaking dev tooling into the published library wheel, every repository implementing this blueprint uses a **UV Workspace Dev-Package under `tools/`**:

```text
<repository-root>/
├── pyproject.toml                       # Root runtime package + [tool.uv.workspace] members = ["tools/<pipeline-pkg>"]
├── src/
│   └── <runtime_pkg>/                   # Shipped runtime wheel (ZERO imports from tools/)
│       ├── _generated/                  # Optional, tiny, read-only derived lookup tables (never hand-edited)
│       └── core/                        # Hand-written domain logic consuming or verified against artifacts
├── tools/
│   └── <pipeline-pkg>/                  # Self-contained dev-only package (never published to PyPI)
│       ├── pyproject.toml               # Registers `[project.scripts]` -> `<tool-cli>` & isolated dev deps
│       ├── rules/                       # Human-authored, versioned declarative rule specs (*.toml / *.yaml)
│       └── src/
│           └── <pipeline_pkg>/
│               ├── cli.py               # Stage 0: Formal CLI (`build`, `check`, `status`)
│               ├── gate.py              # Stage 1: Input & Version Validator
│               ├── extractors/          # Stage 2: Pure read-only AST / snapshot / SQLite extractors
│               ├── resolvers/           # Stage 3: Rule evaluation, scoring, ranking, invariant checks
│               ├── synthesizer.py       # Stage 4: Pure deterministic byte emitter & `check` diff engine
│               └── storage/             # Optional read-only adapters for local `.local/data/` DBs
├── architecture/
│   └── reference/
│       └── data/                        # Committed, version-stamped, diffable JSON artifacts
├── docs/
│   └── reference/                       # Committed human-readable Markdown reference tables
├── tests/
│   ├── fixtures/                        # Small, deterministic plain-text test fixtures for offline CI
│   └── architecture/                    # Automated drift, version-lock, & invariant verification tests
└── .local/                              # Gitignored! Mutable local SQLite DBs, raw corpora, & scratch logs
    └── data/
```

---

## 6. Data Storage Practices (Three-Tier Isolation)

Mutable operational data and version-controlled derived knowledge must never occupy the same directory:

| Storage Tier | Location | Committed to Git? | Format | Purpose |
| :--- | :--- | :---: | :--- | :--- |
| **Tier 1: Mutable Local Working Data** | `.local/data/` | **No** (gitignored) | Binary SQLite (`.db`), raw logs | Large harvested corpora or temporary local analysis databases used as explicit `--input` sources during periodic local runs. |
| **Tier 2: Frozen Derived Artifacts & Snapshots** | `architecture/reference/data/` & `docs/reference/` | **Yes** (read-only) | Sorted plain-text JSON & Markdown | Version-stamped, human-diffable outputs consumed by CI gates, architecture tests, documentation, or downstream derivation pipelines. |
| **Tier 3: Shipped Runtime Lookup Tables (Optional)** | `src/<runtime_pkg>/_generated/` | **Yes** (read-only) | Minimal typed Python constants | Tiny, zero-dependency constant tables imported by runtime code when runtime enforcement is needed. |

**Hard Rule:** Never commit binary `.db` files or mutable scratch caches into `scripts/`, `tools/`, `src/`, or `architecture/`. If a pipeline mines a local SQLite database, it emits a compact, deterministic **Tier 2 JSON snapshot** that downstream pipelines and CI consume offline.

---

## 7. Chaining Multiple Derivation Pipelines

When a domain problem requires **multiple distinct derivation pipelines** (for example, an *Empirical Mining Pipeline* producing timing/co-occurrence statistics, and a *Final Synthesis Pipeline* combining those statistics with static schemas and curated rules), pipelines compose cleanly **only through Tier 2 Frozen JSON Artifacts**:

```mermaid
flowchart LR
    DB[".local/data/\n(Mutable Raw Corpus DB)"] -->|"Periodic Local Run"| P1["Pipeline A:\nEmpirical Miner\n(uv run <miner-cli> build)"]
    P1 -->|"Emits Frozen Snapshot"| F1["architecture/reference/data/\nempirical_profile.json\n(Committed, Versioned)"]
    F1 -->|"Frozen Read-Only Input"| P2["Pipeline B:\nBuild-Time Synthesizer\n(uv run <synth-cli> build | check)"]
    UP["Pinned Upstream Schema"] --> P2
    RU["Curated Rule Specs\n(tools/.../rules/*.toml)"] --> P2
    P2 -->|"Deterministic Output"| F2["Final Derived Artifacts\n& Contract Tests"]
```

This decoupling guarantees that:

- **Pipeline A** can run periodically against gigabytes of local `.local/data/*.db` without ever requiring those databases in CI.
- **Pipeline B** remains 100% offline, fast, and deterministic in CI because it only reads frozen, versioned inputs.
- **Human review** sits explicitly between empirical discovery and curated domain rules.

---

## 8. Conformance Checklist for Concrete Pipelines

Any future RFC or ADR proposing a concrete derivation pipeline must declare compliance with RFC 0005 by specifying:

1. **Package & CLI Name:** Exact `tools/<pipeline-pkg>/` path and `<tool-cli>` subcommands (`build`, `check`, `status`).
2. **Stage 1–4 Mapping:** Concrete inputs, IRs, resolution rules, and synthesized outputs for each stage.
3. **Tier 1–3 Storage Map:** Exact paths for any gitignored `.local/data/` inputs, committed JSON/Markdown artifacts, and optional `_generated/` modules.
4. **CI Gate Command:** The exact read-only `uv run <tool-cli> check` command wired into CI and `tests/architecture/`.

---

## 9. Related Documents

- [Note 0014: Schema-Driven Development](../notes/0014_schema_driven_development_invariants.md)
- [Note 0015: Build-Time Derivation Pipelines](../notes/0015_build_time_derivation_pipelines_invariants.md)
- [Note 0016: Pre-Generation & Static Analysis](../notes/0016_pre_generation_and_static_analysis_invariants.md)
- [Derivation Architecture Glossary](../reference/derivation_architecture_glossary.md)
- [RFC 0004: `ed-state-client` Deterministic Derivation Architecture (Concrete Instantiation)](0004_ed_state_client_deterministic_derivation_architecture.md)
