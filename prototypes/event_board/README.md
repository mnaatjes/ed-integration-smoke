---
title: "Event Board Prototype"
tags: ["prototype", "tui", "textual", "ed-harness", "ed-event-client"]
created_at: "2027-01-01"
last_updated_at: "2027-01-01"
---

# Event Board Prototype

Tabbed terminal dashboard displaying the last-known value, update timestamp, and source model/event for `ed-event-client` properties normalized through `ed-harness` (`HarnessEnvelope`).

## Usage

Run directly from the repository root `.venv`:

```bash
# Replay an existing HarnessEnvelope capture (.jsonl or .jsonl.gz) at 1x, 2x, or MAX
PYTHONPATH=prototypes/event_board/src .venv/bin/python -m event_board --replay .local/captures/<file>.jsonl --rate 2x
PYTHONPATH=prototypes/event_board/src .venv/bin/python -m event_board --replay .local/captures/<file>.jsonl --realtime
PYTHONPATH=prototypes/event_board/src .venv/bin/python -m event_board --replay .local/captures/<file>.jsonl --replay-delay 50

# Connect to a live ed-telemetry SSE stream via ed-event-client
PYTHONPATH=prototypes/event_board/src .venv/bin/python -m event_board --live --url http://localhost:8080

# Non-interactive plain or JSON output for pipes/scripts
PYTHONPATH=prototypes/event_board/src .venv/bin/python -m event_board --replay <file>.jsonl --plain
PYTHONPATH=prototypes/event_board/src .venv/bin/python -m event_board --replay <file>.jsonl --json
```

## Keybindings (Interactive TUI)

* `1`–`7` / `Tab`: Switch concept group tabs (`All`, `Location & Travel`, `Ship & Loadout`, `Commander`, `Station & Market`, `Combat & Target`, `Other`)
* `p`: Pause or resume incoming stream updates
* `r`: Cycle replay speed (`1x (realtime)` -> `2x` -> `4x` -> `8x` -> `MAX`)
* `/`: Focus or clear the substring filter
* `q`: Quit
