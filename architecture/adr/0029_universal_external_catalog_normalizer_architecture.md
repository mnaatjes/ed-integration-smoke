---
title: "ADR 0029: Universal External Catalog Normalizer Architecture"
tags: ["adr", "normalization", "ed-models", "hexagonal", "exobio-scout"]
created_at: "2026-12-19"
last_updated_at: "2026-12-19"
---

# ADR 0029: Universal External Catalog Normalizer Architecture

- **Status:** Proposed
- **Date:** 2026-12-19
- **Context:** `exobio_scout` (`normalizers/`), RFC 0007

## 1. Context and Problem Statement

External *Elite Dangerous* data sources (Spansh, EDSM, EDAstro) use divergent property names, display-prose categorical values, packed identifiers, and sentinel conventions compared to `ed-models` journal events. We need a decoupled, pure-functional normalization architecture that:

1. Consumes evaluated, HiTL-approved mapping artifacts (`normalization_hitl_review.md`).
2. Translates any external source into canonical `ed-models`-compatible dictionaries without I/O, HTTP, or SQLite dependencies.
3. Supports independent source adapters (`spansh`, `edsm`, `edastro`) behind a single port.

## 2. Decision

We adopt a **Hexagonal Pure-Functional Normalizer** under `exobio_scout/normalizers/` (promotable to a standalone package when shared across repos):

1. **Driven Port (`PropertyNormalizerPort`):**
   - `source_name: str`
   - `normalize_system(raw: dict[str, Any]) -> dict[str, Any]`
   - `normalize_body(raw: dict[str, Any]) -> dict[str, Any]`
   - `normalize_station(raw: dict[str, Any]) -> dict[str, Any]`
2. **Two-Layer Translation:**
   - **Schema Alignment (Keys):** Rename external keys to canonical `ed-models` field names.
   - **Value Alignment (Enums/Values):** Translate external display strings to canonical `ed-models` values while preserving raw localization tokens (`$Codex_Ent_*`) for hydration.
3. **Deterministic Sentinel Policy:**
   - Inspect target `ed-models` field nullability (`T | None = None` vs `str = ""`).
   - Map external sentinels (`None`, `"None"`, `"Unknown"`, `""`) to `None` on nullable fields and `""` on non-nullable `str` fields.
4. **Entity Decomposition:**
   - Nested entity arrays (`bodies[]`, `stations[]`) are decomposed into individual normalized entity dicts rather than flattened onto the parent system.

## 3. Consequences

- **Positive:** Zero-I/O pure functions; trivially unit-tested; new external sources only require a new adapter implementing `PropertyNormalizerPort`.
- **Negative / Trade-offs:** Requires HiTL approval of divergent mappings before promoting them into adapter lookup tables.
