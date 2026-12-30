---
title: "RFC 0032: Fleet Agent & LLM Context Standards, Authoring Pipeline, and Enforcement"
tags: ["rfc", "agent-context", "gemini", "skills", "llm", "standards", "fleet"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# RFC 0032: Fleet Agent & LLM Context Standards, Authoring Pipeline, and Enforcement

* **Status:** Draft
* **Date:** 2026-12-30
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0030_fleet_facade_standards_and_invariants.md`
  * `architecture/rfcs/0031_fleet_cli_standards_and_conventions.md`
  * `https://agentskills.io/`

---

## 1. Context and Goal

Across the 12 `ed-*` repositories, Agent & LLM context state is inconsistent: 4 repositories have neither `GEMINI.md` nor `AGENTS.md`, 2 have only `AGENTS.md`, 5 have only `GEMINI.md`, 1 has both, and 11 of 12 lack `.agents/rules/` and `.agents/skills/`.

This RFC establishes **10 binding Agent & LLM Context standards (`CTX-01`–`CTX-10`)** and a **3-stage `Scan → Render → Verify` pipeline** designed to minimize token load per turn while giving coding agents deterministic, verified repository context.

---

## 2. Fleet Baseline Inventory (12 Repositories)

| Repository | `GEMINI.md` | `AGENTS.md` | `.agents/rules/` | `.agents/skills/` | MCP Deps |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`ed-client-core`** | No | No | `0` | `0` | `0` |
| **`ed-connector`** | No | Yes | `0` | `0` | `0` |
| **`ed-event-client`** | No | No | `0` | `0` | `0` |
| **`ed-fleet-client`** | Yes | No | `0` | `0` | `0` |
| **`ed-harness`** | No | No | `0` | `0` | `0` |
| **`ed-integration-smoke`** | Yes | No | `5` | `4` | `0` |
| **`ed-models`** | Yes | No | `0` | `0` | `0` |
| **`ed-schema`** | Yes | No | `0` | `0` | `0` |
| **`ed-state-client`** | No | No | `0` | `0` | `0` |
| **`ed-telemetry`** | Yes | No | `0` | `0` | `0` |
| **`ed-translator`** | No | Yes | `0` | `0` | `0` |
| **`ed-transport`** | Yes | Yes | `0` | `0` | `0` |

---

## 3. 3-Stage Pipeline (`Scan → Render → Verify`)

1. **Stage 1 — Scan (`inspect_agent_context.py`):**
   Extracts `pyproject.toml` tooling/scripts, `.venv` commands, `src/` directory topology + AST symbol summaries, facade `__all__` / `create_*()` names, CLI entrypoint + subcommands, Diataxis `docs/` & `architecture/` path indexes (paths only, never full text), MCP server availability, and existing context files into `.local/agent_context_<pkg>.json`.
2. **Stage 2 — Render (`render_agent_context.py`):**
   Synthesizes standardized `GEMINI.md`, `AGENTS.md`, `.agents/skills/verify-all/SKILL.md`, and scoped `.agents/rules/` drafts from the JSON dossier using deterministic templates (~80% boilerplate), leaving ~20% repo-specific domain quirks for targeted review.
3. **Stage 3 — Verify (`audit_agent_context.py --strict`):**
   Validates all 12 repositories against `CTX-01`–`CTX-10` in CI and local pre-commit checks.

---

## 4. Enumerated Fleet Agent & LLM Context Standards (`CTX-01`–`CTX-10`)

### 4.1 Root Context Files (`CTX-01`–`CTX-04`)

1. **`CTX-01` — Concise `GEMINI.md` Token Budget (<= 120 Lines):**
   Every `ed-*` repository MUST provide a root `GEMINI.md` capped at **<= 120 lines** (~1,000 tokens). Never inline large schemas, full file dumps, or long prose into `GEMINI.md`; link to `docs/` or `architecture/` paths instead.

2. **`CTX-02` — Universal `AGENTS.md` Interoperability:**
   Every `ed-*` repository MUST either provide a concise `AGENTS.md` (<= 100 lines) or have `GEMINI.md` serve as the single root file with an `AGENTS.md` pointer (`@GEMINI.md` or shared sections) so non-Gemini tools work identically without duplicating instructions.

3. **`CTX-03` — Exact `.venv` Tooling & Verification Commands:**
   `GEMINI.md` MUST list the exact local interpreter and verification commands (`.venv/bin/ruff check .`, `.venv/bin/mypy ...`, `.venv/bin/lint-imports`, `.venv/bin/pytest ...`), eliminating trial-and-error tool discovery.

4. **`CTX-04` — Lightweight Surface & Path Index (Facade, CLI, Docs, MCP):**
   `GEMINI.md` MUST summarize only:
   * Public facade root (`src/<pkg>/__init__.py` + `create_*()` factories).
   * CLI entrypoint + subcommands (or `CLI: none`).
   * Key `docs/` & `architecture/` path pointers (paths only).
   * MCP server availability (`MCP: none` or entrypoint + transport).

### 4.2 `.agents/` Skills & Scoped Rules (`CTX-05`–`CTX-08`)

5. **`CTX-05` — Mandatory `verify-all` Skill (`.agents/skills/verify-all/SKILL.md`):**
   Every `ed-*` repository MUST include `.agents/skills/verify-all/SKILL.md` defining the exact local verification pipeline (`ruff`, `mypy`, `lint-imports`, `pytest`).

6. **`CTX-06` — `agentskills.io` `SKILL.md` Frontmatter & Size Cap:**
   Every `SKILL.md` under `.agents/skills/<name>/SKILL.md` MUST start with valid YAML frontmatter containing `name` (lowercase alphanumeric + hyphens, matching directory `<name>`) and `description` (1–2 sentences), and stay under **<= 200 lines** (moving bulky examples to `references/`).

7. **`CTX-07` — Path-Scoped `.agents/rules/`:**
   Repository-specific invariants (e.g., `INV-HAR-WHEEL-01`, `ADR 0024` zero-CLI-framework rule, `pyproject.toml` pin rules) MUST live in scoped `.agents/rules/*.md` files with `paths`/`globs` metadata rather than bloating always-loaded `GEMINI.md`.

8. **`CTX-08` — No Stale Paths or Dead Symbols:**
   Every file path, script path, and module name referenced in `GEMINI.md`, `AGENTS.md`, `.agents/rules/`, or `.agents/skills/` MUST resolve to an existing path in the repository.

### 4.3 Formatting, Packaging & CI Enforcement (`CTX-09`–`CTX-11`)

9. **`CTX-09` — Markdown Hygiene & Secret-Free Context:**
   All `GEMINI.md`, `AGENTS.md`, `.agents/rules/*.md`, and `SKILL.md` files MUST use explicit fenced code block language identifiers (`bash`, `yaml`, `text`), zero raw secrets/tokens, and pass pre-commit whitespace/EOF/YAML checks.

10. **`CTX-10` — Git-Tracked Repo Context, Excluded from Wheels:**
    `GEMINI.md`, `AGENTS.md`, `.agents/rules/`, and `.agents/skills/` MUST be tracked in git (never ignored in `.gitignore`), while machine-local overrides (`GEMINI.local.md`, `.local/`, `.gemini/`) MUST be `.gitignore`d. Built Python wheels MUST NOT ship `.agents/`, `GEMINI.md`, or `AGENTS.md` inside `site-packages` (enforced via `src/`-only packaging in `pyproject.toml`, `git check-ignore`, and wheel-contents verification in `audit_agent_context.py`).

11. **`CTX-11` — Centralized CI Gate (`audit_agent_context.py --strict`):**
    `ed-integration-smoke` MUST enforce `CTX-01`–`CTX-10` across all 12 `ed-*` repositories via `scripts/audit_agent_context.py` (warning mode initially, `--strict` once all 12 repos align), optionally integrating `skill-validator` (`agentskills.io`) when available.

---

## 5. Next Steps

1. Author `scripts/inspect_agent_context.py` (Stage 1 Scanner) and `scripts/audit_agent_context.py` (Stage 3 Gate) in `ed-integration-smoke`.
2. Author `scripts/render_agent_context.py` (Stage 2 Renderer) and roll out standardized `GEMINI.md`, `AGENTS.md`, `.agents/rules/`, and `.agents/skills/verify-all/SKILL.md` across all 12 `ed-*` repositories.
