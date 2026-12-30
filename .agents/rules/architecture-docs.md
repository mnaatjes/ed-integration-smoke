---
description: Rules for architecture and docs markdown
trigger: glob
globs: architecture/**,docs/**
---

# Architecture and docs

- Every new `.md` starts with YAML frontmatter: `title`, `tags`, `created_at`, `last_updated_at`.
- Layout: `architecture/adr/NNNN_<slug>.md` (immutable; next number is 0029), `architecture/designs/SDD-NNN_<slug>.md` (next 009), `architecture/notes/`, `rfcs/`, `research/`, `reference/`.
- `architecture/reference/data/` is generated; see skill `regenerate-reference-data`.
- `docs/` is Diataxis only: `tutorials/`, `how-to/`, `reference/`, `explanation/`.
- One H1 per file; blank line around headings, lists, fences; fences declare a language.
- Check `architecture/README.md` before adding new document types.
