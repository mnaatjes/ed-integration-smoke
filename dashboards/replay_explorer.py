"""Offline DuckDB explorer for ed-harness JSONL corpora and exported bundles (ADR 0036)."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class TopicCount:
    """Topic frequency row returned by DuckDB corpus inspection."""

    topic: str
    count: int


def query_jsonl_topic_counts(jsonl_path: Path) -> list[TopicCount]:
    """Query topic frequencies from a HarnessEnvelope JSONL file using DuckDB."""
    if not jsonl_path.exists():
        raise FileNotFoundError(f"JSONL corpus not found: {jsonl_path}")

    with duckdb.connect(":memory:") as conn:
        rows = conn.execute(
            """
            SELECT topic, COUNT(*) AS cnt
            FROM read_json_auto(?, format = 'newline_delimited')
            GROUP BY topic
            ORDER BY cnt DESC, topic ASC
            """,
            [str(jsonl_path)],
        ).fetchall()
    return [TopicCount(topic=str(topic), count=int(cnt)) for topic, cnt in rows]


def load_bundle_summary(bundle_path: Path) -> dict[str, Any]:
    """Load an exported CorpusBundle JSON artifact for offline inspection."""
    if not bundle_path.exists():
        raise FileNotFoundError(f"Bundle not found: {bundle_path}")
    data = json.loads(bundle_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in bundle: {bundle_path}")
    return data


def render_topic_counts_table(rows: list[TopicCount], *, title: str = "Corpus Topics") -> Table:
    """Render topic frequency rows as a Rich table."""
    table = Table(title=title)
    table.add_column("Topic", style="bold cyan")
    table.add_column("Count", justify="right", style="green")
    for row in rows:
        table.add_row(row.topic, str(row.count))
    return table


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="replay-explorer",
        description="Inspect ed-harness JSONL corpora or exported bundles with DuckDB.",
    )
    parser.add_argument("--jsonl", type=Path, default=None, help="Path to HarnessEnvelope JSONL")
    parser.add_argument("--bundle", type=Path, default=None, help="Path to exported bundle JSON")
    args = parser.parse_args()

    console = Console()
    if args.jsonl is not None:
        rows = query_jsonl_topic_counts(args.jsonl)
        console.print(render_topic_counts_table(rows, title=f"Corpus: {args.jsonl.name}"))
    if args.bundle is not None:
        summary = load_bundle_summary(args.bundle)
        console.print_json(data=summary)
    if args.jsonl is None and args.bundle is None:
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
