"""Headless worker tailing .local/metrics.jsonl for live ed-monitor/ed-rules display."""

from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from collections.abc import Sequence
from pathlib import Path


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-smoke-monitor-worker",
        description="Tail .local/metrics.jsonl and display ed-monitor/ed-rules records.",
    )
    parser.add_argument("--metrics-path", default=".local/metrics.jsonl")
    parser.add_argument("--poll-seconds", type=float, default=0.5)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    metrics_path = Path(args.metrics_path)
    running = True

    def _stop(_signum: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    offset = 0
    if metrics_path.exists():
        offset = metrics_path.stat().st_size

    print(f"[ed-monitor] Tailing {metrics_path}...", flush=True)
    while running:
        if metrics_path.exists():
            with metrics_path.open("r", encoding="utf-8") as fh:
                fh.seek(offset)
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    detail = f" ({rec['detail']})" if rec.get("detail") else ""
                    print(
                        f"[{rec['kind']}] {rec['source']} {rec['name']}={rec['value']}{detail}",
                        flush=True,
                    )
                offset = fh.tell()
        time.sleep(args.poll_seconds)

    return 0


if __name__ == "__main__":
    sys.exit(main())
