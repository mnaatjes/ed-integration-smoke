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

## 5. Related Documents

- [Note 0014: Schema-Driven Development](0014_schema_driven_development_invariants.md)
- [Note 0016: Pre-Generation & Static Analysis](0016_pre_generation_and_static_analysis_invariants.md)
- [Derivation Architecture Glossary](../reference/derivation_architecture_glossary.md)
- [RFC 0004: `ed-state-client` Deterministic Derivation Architecture](../rfcs/0004_ed_state_client_deterministic_derivation_architecture.md)
