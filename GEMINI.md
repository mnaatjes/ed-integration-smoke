# Context & Developer Environment Guide: `ed-integration-smoke`

## 1. Project Overview & Architecture
`ed-integration-smoke` is an integration sandbox for executing combined workflows across the *Elite Dangerous* software fleet libraries (`ed-schema`, `ed-transport`, `ed-telemetry`).

It verifies contract compliance, request dispatch, and DTO hydration across boundary layers.

---

## 2. Python Virtual Environment & Tooling Paths

The project uses a local virtual environment located at `.venv/` in the repository root:

* **Python Interpreter:** `.venv/bin/python`
* **Pytest:** `.venv/bin/pytest`
* **Ruff (Linter & Formatter):** `.venv/bin/ruff`
* **Type Checker:** `.venv/bin/mypy`

---

## 3. Standard Verification Commands

```bash
# 1. Run all smoke tests:
.venv/bin/pytest

# 2. Run Ruff linter:
.venv/bin/ruff check .

# 3. Run MyPy type checker:
.venv/bin/mypy src/ scripts/ tests/

# 4. Run Import Linter boundary checks:
.venv/bin/lint-imports
```

---

## 4. Conversation Directives

* **Explain Concepts Simply:** Present ideas in accessible, plain language before introducing technical data or implementation details.
* **Eliminate Jargon:** Avoid dense technical jargon where simpler phrasing communicates the concept clearly.
* **Define Terms Upfront:** When technical terms, abbreviations, or domain-specific names are used, define them clearly within the explanation.

---

## 5. Public Surfaces & Availability

* **Facade:** None (integration workbench, not a library)
* **CLI:** `scripts/session.py` (`live`, `replay`, `export`, `down`, `status`, `tail`, `help`)
* **MCP:** None
* **Docs:** `docs/reference/session_cli_and_config.md`, `architecture/rfcs/0030_fleet_facade_standards_and_invariants.md`, `architecture/rfcs/0031_fleet_cli_standards_and_conventions.md`

