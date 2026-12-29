---
title: "RFC 0029: Fleet Audit — RFC 0009 Diagram Coverage, Facades, CLIs, Agent/LLM State, and MCP Readiness"
tags: ["rfc", "audit", "facades", "cli", "agents", "mcp", "ed-integration-smoke"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "draft"
---

# RFC 0029: Fleet Audit — RFC 0009 Diagram Coverage, Facades, CLIs, Agent/LLM State, and MCP Readiness

* **Status:** Draft
* **Date:** 2026-12-29
* **Author:** `@mnaatjes`
* **Machine-Readable Inventory:** `architecture/reference/data/rfc0009_fleet_audit.json`
* **References:**
  * `architecture/rfcs/0009_end_product_application_composition.md` (PR #39)
  * `architecture/rfcs/0024_session_cli_help_and_clig_compliance.md`
  * `architecture/rfcs/0025_session_cli_output_and_error_handling.md`

---

## 1. Executive Summary

This RFC records a full-fleet audit of all 12 repositories referenced in RFC 0009 (`ed-telemetry`, `ed-transport`, `ed-schema`, `ed-models`, `ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-ui`, `ed-translator`, `ed-connector`, `ed-harness`, and `ed-integration-smoke`):

1. **RFC 0009 Section 3.1 Diagram:** Covers 11 of 13 referenced packages; **`ed-schema` and `ed-models` are missing** from the Section 3.1 diagram.
2. **Facades:** Core library facades are largely complete (`ed-transport`, `ed-schema`, `ed-models`, `ed-client-core`, `ed-event-client`, `ed-translator`, `ed-connector`). Notable gaps exist in **`ed-ui-core` / `ed-ui-tk`** (`__all__ = None` stubs), **`ed-state-client`** (missing `SystemExplorationState` in `__all__`), **`ed-telemetry`** (only exports `__version__`), and **`ed-harness`** (missing `__version__` in `__all__`).
3. **Agent / LLM State:** Only `ed-integration-smoke` has a complete `.agents/rules/`, `.agents/skills/`, and `GEMINI.md` setup. Leaf repos range from minimal `.gemini/rules/hexagonal_invariants.md` only (`ed-event-client`, `ed-state-client`, `ed-harness`) to **zero** agent/LLM files (`ed-client-core`, `ed-ui`).
4. **CLIs:** Every CLI in the fleet uses `argparse` (not `typer`), with inconsistent `--json` output, inconsistent `rich` vs. plain stdout formatting, and divergent subcommand/help conventions across `ed-telemetry`, `ed-harness`, `scripts/session.py`, and `tools/*` CLIs.
5. **MCP:** **Zero** MCP servers, tools, or `mcp`/`fastmcp` dependencies exist in any `ed-*` package.

---

## 2. RFC 0009 Section 3.1 Diagram Coverage

| Package | Referenced in RFC 0009 Sec. 1? | Present in Sec. 3.1 Diagram? | Gap |
| :--- | :--- | :--- | :--- |
| `ed-telemetry`, `ed-transport`, `ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-ui-core/tk/cli`, `ed-translator`, `ed-connector`, `ed-harness` | Yes | Yes | None |
| **`ed-schema`** | Yes | **No** | Add foundational contract/schema node or annotation in Sec. 3.1 |
| **`ed-models`** | Yes | **No** | Add shared DTO layer node or annotation in Sec. 3.1 (and Sec. 3.2 `ed-models` is already listed) |

---

## 3. Facade Completeness Inventory

| Package | Version | Facade Status | Exported Entry Points / Gaps |
| :--- | :--- | :--- | :--- |
| **`ed-telemetry`** | `1.2.2` | **Incomplete** (Daemon-only) | `__all__ = ["__version__"]` — no Python client/config/health DTO exports for programmatic embedding. |
| **`ed-transport`** | `0.3.0` | **Complete** | `TransportClient`, `AsyncTransportClient`, `create_*`, configs, DTOs, errors, `__version__`. |
| **`ed-schema`** | `1.1.0` | **Complete** | `SchemaEngine`, `create_schema_engine`, contracts, parity/validation models, `__version__`. |
| **`ed-models`** | `0.2.1` | **Complete** | `EliteDomainFacade`, `create_domain_facade`, `Container`, `parse_journal_event`, domain models. |
| **`ed-client-core`** | `0.2.0` | **Complete** | `HydratedStream`, `StreamConfig`, `hydrate_*`, `unwrap_envelope`, event DTOs, `__version__`. |
| **`ed-event-client`** | `0.2.0` | **Complete** | `EliteEventClient`, `create_event_client`, `StreamConfig`, `SubscriptionHandle`, events, errors, `__version__`. |
| **`ed-state-client`** | `0.6.0` | **Minor Gap** | Exports `EdStateClient`, `create_state_client`, `GameState`, `LocationState`, `ShipState`, `GameProcessSlice`, **but omits `SystemExplorationState`** (returned by `EdStateClient.exploration`). |
| **`ed-ui-core` / `ed-ui-tk`** | `0.3.0` | **Incomplete** | Both `__init__.py` files are 5-line stubs (`__all__ = None`); no re-exported ports, domain models, or widget factories. |
| **`ed-ui-cli`** | `0.3.0` | **Complete (Theme Lib)** | Exports `UiTheme`, `DEFAULT_THEME`, `PHOSPHOR_GREEN_THEME`, `CASSETTE_FUTURISM_THEME`, `get_theme`, `list_themes`, `register_theme`. |
| **`ed-translator`** | `0.5.0` | **Complete** | `EdTranslator`, `create_translator`, `TranslationError`, `__version__`. |
| **`ed-connector`** | `0.2.0` | **Complete** | `EdConnector`, `AsyncEdConnector`, `create_*`, `ProviderPolicy`, `DEFAULT_PROVIDER_POLICIES`, errors, `__version__`. |
| **`ed-harness`** | `0.8.0` | **Minor Gap** | Complete pipeline/analyzer/replay facade; missing `__version__` in `__all__`. |

---

## 4. Agent & LLM Context State

| Repository | `.agents/` Rules & Skills | `GEMINI.md` | `AGENTS.md` | `.gemini/rules/` | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`ed-integration-smoke`** | 5 rules, 3 skills | Yes | No | No | **Complete** |
| **`ed-transport`** | None | Yes | Yes | `hexagonal_invariants.md` | **Partial** (no `.agents/` skills) |
| **`ed-telemetry`, `ed-schema`, `ed-models`** | None | Yes | No | `hexagonal_invariants.md` | **Partial** (no `.agents/` skills) |
| **`ed-translator`, `ed-connector`** | None | No | Yes | `hexagonal_invariants.md` | **Partial** (no `GEMINI.md` or skills) |
| **`ed-event-client`, `ed-state-client`, `ed-harness`** | None | No | No | `hexagonal_invariants.md` | **Minimal** |
| **`ed-client-core`, `ed-ui`** | None | No | No | None | **Missing (0 files)** |

---

## 5. CLI Inventory & Consistency Analysis

### 5.1 Package CLI State

| Repository | Should Have CLI? | Entry Point (`[project.scripts]`) | Framework | Commands / Scope | Completion & Presentation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`ed-telemetry`** | **Yes** (Daemon) | `ed-telemetry` | `argparse` | `status`, `serve`, `db (status\|prune\|vacuum)`, `auth (keygen\|show\|revoke)`, `events`, `logs`, `stream`, `tail`, `service` | **Complete**; supports `--json` on nearly all commands; plain stdout. |
| **`ed-harness`** | **Yes** (Tool) | `ed-harness` | `argparse` | `capture`, `export`, `replay` | **Partial**; plain stdout, no `--json`, no `status`, lacks analyzer/speed flags present in `session.py`. |
| **`ed-integration-smoke`** | **Yes** (Workbench) | `scripts/session.py` (not in `[project.scripts]`) | `argparse` + `rich` | `live`, `replay`, `export`, `down`, `tail`, `status`, `help` | **Complete**; rich tables/panels, no `--json` flag. |
| **`ed-state-client`** | Maintainer `tools/*` only | 8 scripts in `tools/*/pyproject.toml` | `argparse` | `ed-corpus-mine`, `ed-coverage-audit`, `ed-data-sync`, `ed-fidelity-matrix`, `ed-hydration-map`, `ed-mutex-resolve`, `ed-reducer-compile`, `ed-schema-catalog` | **Divergent**: 7 use `rich`, 1 (`ed-coverage-audit`) uses plain stdout. |
| **`ed-translator`** | Maintainer `tools/*` only | 4 scripts in `tools/*/pyproject.toml` | `argparse` | `ed-api-sync`, `ed-dto-compile`, `ed-schema-infer`, `ed-translation-compile` | **Divergent**: 1 uses `rich`, 3 use plain stdout. |
| **`ed-transport`, `ed-schema`, `ed-models`, `ed-event-client`, `ed-connector`, `ed-client-core`, `ed-ui`** | **No** (Libraries) | None | N/A | Most contain an internal 34-line `adapters/driving/cli_health.py` template stub only | **N/A** (library-only). |

### 5.2 Key CLI Divergences to Unify

1. **Framework & Presentation:** Every CLI uses `argparse`, but presentation varies randomly between plain `print()` (`ed-telemetry`, `ed-harness`, 4 `tools/*` CLIs) and `rich` (`session.py`, 8 `tools/*` CLIs).
2. **Machine Output (`--json`):** `ed-telemetry` supports `--json` consistently; `ed-harness` and `scripts/session.py` lack `--json` support.
3. **Subcommand Overlap:** `ed-harness` (`capture`, `export`, `replay`) and `scripts/session.py` (`live`, `replay`, `export`, `down`, `tail`, `status`, `help`) overlap in domain but diverge in flags (`--analyzer`, `--speed`, `--otel` live only in `session.py`).

---

## 6. MCP & Skills Readiness

* **Current MCP State:** **0 packages** implement an MCP server, expose MCP tools/resources, or declare `mcp` / `fastmcp` dependencies.
* **Best Candidates for Future MCP Exposure:**
  1. **`ed-telemetry`** (read-only live/historical journal & status query tools via existing SQLite/HTTP endpoints).
  2. **`ed-state-client`** (read-only `GameState` snapshot inspection: `location`, `ship`, `exploration`, `process`).
  3. **`ed-harness` / `ed-integration-smoke`** (replay/corpus inspection, analyzer findings query, and `verify-all` skill automation).
* **Prerequisites Before Adding MCP:**
  1. Close the facade gaps (`ed-ui-core`/`ed-ui-tk`, `ed-state-client`'s `SystemExplorationState`, `ed-telemetry` library exports if embedded).
  2. Standardize CLI/output contracts (`--json` + consistent exit codes) so MCP wrappers and human CLIs share identical use-case responses.
  3. Roll out a minimal `.agents/rules/` + `AGENTS.md` / `GEMINI.md` baseline across `ed-client-core`, `ed-ui`, `ed-event-client`, `ed-state-client`, and `ed-harness`.
