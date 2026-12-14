"""Module entrypoint allowing `python -m ed_smoke_harness`."""

from __future__ import annotations

import sys

from ed_smoke_harness.cli import main

if __name__ == "__main__":
    sys.exit(main())
