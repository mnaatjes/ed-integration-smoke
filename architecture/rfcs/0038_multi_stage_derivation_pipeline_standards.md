---
title: "RFC 0038: Multi-Stage Derivation Pipeline Standards & Invariants"
tags: ["rfc", "derivation", "pipeline", "ir", "invariants", "codegen"]
created_at: "2026-12-31"
last_updated_at: "2026-12-31"
---

# RFC 0038: Multi-Stage Derivation Pipeline Standards & Invariants

* **Status:** Draft
* **Date:** 2026-12-31
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0035_fleet_uv_workspace_and_lockfile_standards.md`
  * `architecture/rfcs/0036_fleet_spec_driven_development_and_codegen_standards.md`
  * `architecture/rfcs/0037_universal_spec_driven_codegen_invariants.md`

---

## 1. Context & Problem Statement

Simple Spec-Driven Code Generation compiles a single schema directly into Python. Complex domain packages, however, require **Multi-Stage Derivation** (also known as a **Staged Intermediate Representation (IR) Pipeline** or **Bronze -> Silver -> Gold** synthesis):

1. Sub-process A scans an upstream source (e.g., Python ASTs or OpenAPI specs) and emits a structured summary.
2. Sub-process B mines a second dataset (e.g., empirical logs or runtime corpora in `.local/`) and emits a second summary.
3. A **Join / Resolver** stage merges both intermediate summaries with **HitL Curation Locks** (`rules/*.toml`, `rules/*.yaml`) to resolve conflicts and assign precedence.
4. A final **Code Synthesizer / Compiler** reads the resolved IR and emits `src/<pkg>/_generated/*.py`.

This RFC defines the canonical directory topology, data flow, and universal invariants (`DER-01`..`DER-08`) for any Multi-Stage Derivation Pipeline.

---

## 2. Canonical Multi-Stage Topology

```text
my-python-package/
├── .local/                             # BRONZE: Raw, bulky, gitignored corpora & snapshots
├── rules/                              # HITL LOCKS: Versioned human overrides & declarative rules
├── tools/                              # BUILD PLANE: One uv workspace member per pipeline stage
│   ├── stage-a-extractor/
│   ├── stage-b-profiler/
│   ├── stage-c-resolver/
│   └── stage-d-compiler/
├── data/derived/                       # SILVER (IR): Small, deterministic, fingerprinted JSON IRs
│   ├── stage_a_extractor/
│   │   └── catalog.json
│   ├── stage_b_profiler/
│   │   └── profile.json
│   └── stage_c_resolver/
│       └── resolved_matrix.json
├── docs/reference/derived/             # HUMAN / AGENT VIEWS: Generated Markdown review reports
│   └── stage_c_resolver_review.md
└── src/my_package/_generated/          # GOLD: Final synthesized Python (DO NOT EDIT BY HAND)
```

### Stage Roles & Flow

```mermaid
flowchart TD
    R1[".local/ Raw Corpus (Gitignored)"] --> S2["Stage B: Profiler (tools/)"]
    R2["Upstream Schemas / ASTs"] --> S1["Stage A: Extractor (tools/)"]
    S1 --> IR1["data/derived/stage_a/*.json (IR)"]
    S2 --> IR2["data/derived/stage_b/*.json (IR)"]
    L["rules/*.toml, rules/*.yaml (HitL Curation Locks)"] --> S3
    IR1 --> S3["Stage C: Join & Resolver (tools/)"]
    IR2 --> S3
    S3 --> IR3["data/derived/stage_c/*.json (Joined IR)"]
    S3 --> DOC["docs/reference/derived/*_review.md"]
    IR3 --> S4["Stage D: Code Synthesizer (tools/ build)"]
    L --> S4
    S4 --> GEN["src/<pkg>/_generated/*.py"]
```

---

## 3. Universal Multi-Stage Derivation Invariants (`DER-01`..`DER-08`)

| ID | Invariant | Description & Rationale | Severity |
| :--- | :--- | :--- | :--- |
| **`DER-01`** | **Strict Acyclic DAG** | Pipeline stages MUST form a Directed Acyclic Graph (Extractors -> Join/Resolver -> Compiler). Upstream stages MUST NEVER read downstream IRs or `_generated/` modules. | Error |
| **`DER-02`** | **JSON IR Storage (`data/derived/`)** | Every intermediate artifact shared between stages MUST be written as deterministic JSON under `data/derived/<stage>/` and tracked in git. | Error |
| **`DER-03`** | **Never Parse Markdown Downstream** | `docs/reference/derived/*.md` is strictly for human HitL review and AI context; downstream tools MUST read typed JSON IRs in `data/derived/`, never Markdown tables. | Error |
| **`DER-04`** | **SHA-256 Input Fingerprinting** | Every derived JSON IR MUST embed `input_fingerprints` mapping each consumed file path (upstream IRs and `rules/` locks) to its SHA-256 digest and upstream package version. | Error |
| **`DER-05`** | **Cascading Drift Detection (`check`)** | Every stage MUST expose a read-only `check` command that verifies `input_fingerprints` and re-derived output equality, failing CI immediately if an upstream stage was rebuilt without rebuilding downstream stages. | Error |
| **`DER-06`** | **Offline CI Verifiability** | Downstream stages (`Join/Resolver` and `Compiler`) MUST be able to execute `check` offline in CI using committed `data/derived/` JSON IRs and `rules/` without requiring raw `.local/` corpora. | Error |
| **`DER-07`** | **Deterministic Ordering** | All JSON IRs and synthesized Python modules MUST sort keys, lists, and emitted symbols deterministically so repeated runs yield zero-diff output (`SDD-05`). | Error |
| **`DER-08`** | **Fail-Fast Validation Gate (`gate.py`)** | Each stage MUST validate that HitL keys in `rules/` exist in the upstream IRs before resolving or compiling, failing with an actionable error on typos or schema removals. | Warning |

---

## 4. Best Practices

1. **One Cohesive Stage Per `tools/` Package (or Subcommand):** Keep extraction, empirical profiling, resolution, and Python synthesis cleanly separated so each stage can be unit-tested (`SDD-09`) and re-run independently.
2. **Automate Upstream-to-Downstream Cascade Checks in CI:** CI should iterate all `tools/*` `check` entrypoints so updating Stage A without rebuilding Stage C and Stage D is caught automatically.
3. **Keep `.local/` Out of Git and `.whl`:** Raw multi-MB corpora stay in `.local/` (`gitignored`), while only compact, deterministic JSON IRs live in `data/derived/` (tracked in git, excluded from `.whl` per `RFC 0035` `UV-12`/`UV-13`).
