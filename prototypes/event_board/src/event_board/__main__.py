"""Module execution entrypoint for `python -m event_board`."""

from __future__ import annotations

import sys

from event_board.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
