---
title: "Canonical Keys and *_Localised Mapping Reference"
tags: ["architecture", "reference", "canonical-keys", "localisation", "ed-models", "ed-translator", "analyzers"]
created_at: "2027-01-01"
last_updated_at: "2027-01-01"
---

# Canonical Keys and `*_Localised` Mapping Reference

This document defines the terminology, emission mechanics, external network constraints, and authoritative corpus sources for *Elite Dangerous* canonical keys and their human-readable `*_Localised` companion fields across the `ed-*` software fleet.

---

## 1. Core Definitions

| Term | Definition | Example |
| :--- | :--- | :--- |
| **Canonical Key** | A fixed, language-neutral internal identifier emitted by the *Elite Dangerous* client in a journal or companion JSON event. | `"$economy_Industrial;"`, `"diamondbackxl"` |
| **Localization Key (Symbol ID)** | A canonical key wrapped in `$...;` (or `$...:#param=val;`) referencing Frontier's internal string translation table. | `"$SYSTEM_SECURITY_high;"`, `"$npc_name_decorate:#name=Duke Kordus;"` |
| **Language-Neutral** | Invariant across all client UI languages (English, German, French, etc.), allowing downstream telemetry networks and reducers to correlate identical game concepts without locale-specific parsing. | `"$economy_Refinery;"` regardless of client language |
| **`*_Localised` Companion** | A sibling UTF-8 property emitted alongside a canonical key in the same event object, named `<BaseField>_Localised`, holding the translated human-readable string for the player's active game locale. | `"SystemEconomy_Localised": "Industrial"` |

---

## 2. Token Taxonomy

Empirical analysis of `5,691` captured `HarnessEnvelope` records via `canonical-key-catalog` (`734` unique keys, `5,957` occurrences) confirms that canonical keys are **not** uniformly wrapped in `$...;`. Three distinct forms occur:

1. **`dollar_token` (`$symbolname;`):**
   Standard Frontier string-table IDs wrapped in `$` and `;`. Used for economies, governments, security levels, happiness bands, faction states, scenario titles, and system messages (e.g., `"$MULTIPLAYER_SCENARIO42_TITLE;"` -> `"Nav Beacon"`).
2. **`decorated_token` (`$symbolname:#key=value;`):**
   Parameterized localization templates embedding runtime arguments after `:#` (e.g., `"$npc_name_decorate:#name=Duke Kordus;"`). Often emitted without a `*_Localised` sibling (`unpaired`).
3. **`unwrapped_id` (plain internal identifier):**
   Lowercase or snake-case internal asset IDs emitted without `$...;` delimiters, yet still paired with a `*_Localised` companion (e.g., `"Ship": "diamondbackxl"` paired with `"Ship_Localised": "Diamondback Explorer"`, or `"amm_grenade_shield"` paired with `"Shield Projector"`).

---

## 3. Event Emission Mechanics

* **Sibling Properties, Not Nested Objects:** A canonical key and its `*_Localised` companion are emitted side-by-side as two independent top-level (or nested item-level) scalar fields within the same event JSON object—not as a nested dictionary inside the base field.

```json
{
  "event": "Location",
  "SystemEconomy": "$economy_Industrial;",
  "SystemEconomy_Localised": "Industrial",
  "Ship": "diamondbackxl",
  "Ship_Localised": "Diamondback Explorer",
  "Body": "Szilard Ring",
  "Body_Localised": null
}
```

* **Pairing Is Not Guaranteed:** Fields such as `"Body_Localised": null` or decorated NPC tokens (`From: "$npc_name_decorate:#name=...;"`) frequently omit a populated `*_Localised` string.
* **Nested Collections:** Canonical key pairs also appear inside nested arrays of objects such as `Factions[].Government`, `Modules[].Item`, `Materials[].Name`, and `Inventory[].Name`.

---

## 4. Fleet & External Network Handling

| Component / Network | Behavior | Rationale |
| :--- | :--- | :--- |
| **`ed-models` / `ed-event-client`** | Preserves both `<Field>` and optional `<Field>_Localised` fields verbatim in hydrated DTOs. | Faithful representation of Frontier journal events for both machine reducers and UI consumers. |
| **`ed-translator` (EDDN)** | Strips all keys ending in `Localised` (`DISALLOWED_KEYS` in `ed_translator.core.domain.mappers.eddn`) and preserves canonical keys. | EDDN schema rejects locale-dependent strings so aggregated galaxy data remains language-neutral. |
| **`ed-translator` (Inara / Spansh)** | Maps selected fields into target API schemas (`inara.py`, `spansh.py`) and normalizes coordinates, star classes, and body types. | Target APIs define their own enum vocabularies rather than consuming raw journal `$...;` tokens. |
| **`prototypes/event_board`** | Renders each flattened field (`Model.Property`) verbatim in the table and `#detail-drawer`. | Preserves raw inspection fidelity across `HarnessEnvelope` streams. |

---

## 5. Authoritative Sources for the Canonical Key Corpus

Frontier does not publish a single complete JSON/YAML lookup table of every `$...;` symbol ID; instead, the authoritative corpus is documented across three sources:

1. **Frontier Player Journal Manual (`elite-journal.readthedocs.io`):**
   [https://elite-journal.readthedocs.io/en/latest/](https://elite-journal.readthedocs.io/en/latest/) — Defines the `$symbolname;` + `*_Localised` specification, `fileheader.language` rules, and standard enum examples (`Government`, `Economy`, `Security`, `Materials`).
2. **EDCD / FDevIDs (`github.com/EDCD/FDevIDs`):**
   [https://github.com/EDCD/FDevIDs](https://github.com/EDCD/FDevIDs) — Community-maintained CSV/JSON tables mapping Frontier's internal IDs (ships, commodities, outfitting modules, engineering blueprints, micro-resources) to English names.
3. **Local `ed-models` Derived Catalogs:**
   `ed-models/data/derived/ed_journal/models.json` and `ed-models/src/ed_models/_generated/catalogs/` — Generated Spec-Driven catalogs in this fleet (`47` ships, `444` commodities, `1,260` modules).

---

## 6. Empirical Discovery via `canonical-key-catalog`

To observe canonical keys, `*_Localised` pairings, frequencies, and source/event provenance from live or captured `HarnessEnvelope` streams, run the `canonical-key-catalog` analyzer (`src/analyzers/canonical_key_catalog.py`):

```bash
.venv/bin/python scripts/session.py replay .local/captures/<capture>.jsonl --analyzer canonical-key-catalog --no-otel
```

* **Catalog Output:** `.local/reports/replay_<timestamp>_canonical-key-catalog.json` (ranked by occurrence count with `token_kind`, `localised_values`, `unpaired_count`, `field_paths`, `events`, and `sources`).
* **Discovery Findings:** `.local/reports/replay_<timestamp>_canonical-key-catalog_findings.jsonl`.
* **Grafana Metrics:** `canonical_key_unique_total`, `canonical_key_occurrences_total`, `canonical_key_unpaired_total`, and `canonical_key_unwrapped_total` on Panel 11 of `observability/grafana/dashboards/ed_harness_analyzers.json`.
