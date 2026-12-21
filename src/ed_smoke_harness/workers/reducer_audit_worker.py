"""Audit worker comparing raw corpus_cache.db events against ed-state-client reducers."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ed_models import parse_journal_event
from ed_state_client import create_state_client

from ed_smoke_harness.corpus_store import CorpusStore
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore

DEFAULT_DIAG_DB = Path(".local/db/diagnostics.db")
DEFAULT_CORPUS_DB = Path(".local/db/corpus_cache.db")


def _state_client_version() -> str:
    try:
        return importlib.metadata.version("ed-state-client")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ed_smoke_harness.workers.reducer_audit_worker",
        description="Audit ed-state-client reducers against corpus_cache.db raw events.",
    )
    parser.add_argument("--db-path", default=str(DEFAULT_DIAG_DB), help="Path to diagnostics.db")
    parser.add_argument("--corpus-db", default=str(DEFAULT_CORPUS_DB), help="Path to corpus_cache.db")
    parser.add_argument("--limit", type=int, default=2000, help="Max recent events to replay")
    return parser


def run_reducer_audit(
    *,
    diag_db: Path = DEFAULT_DIAG_DB,
    corpus_db: Path = DEFAULT_CORPUS_DB,
    limit: int = 2000,
) -> tuple[int, int]:
    """Replay raw events through ed-state-client reducers and record variances."""
    reporter = WorkerReporter("reducer_audit_worker")
    version = _state_client_version()
    reporter.info("worker_started", ed_state_client_version=version, corpus_db=str(corpus_db))

    if not corpus_db.exists():
        reporter.warn("corpus_db_missing", path=str(corpus_db))
        return 0, 0

    with CorpusStore(corpus_db) as cstore:
        rows = cstore.fetch_events_by_name(("Location", "FSDJump", "CarrierJump"), limit=limit)

    client = create_state_client()
    recorded_at = datetime.now(UTC).isoformat()
    records: list[tuple[Any, ...]] = []
    variances = 0
    hydration_errors = 0

    for ts, ev_name, pj in rows:
        payload = json.loads(pj)
        candidate_sys = payload.get("StarSystem")
        try:
            hydrated = parse_journal_event(payload)
            client.apply(hydrated)
        except Exception as exc:
            hydration_errors += 1
            reporter.warn("hydration_failed", event_name=ev_name, error=str(exc))
            continue
        reducer_sys = client.location.star_system
        has_var = 1 if (candidate_sys and candidate_sys != reducer_sys) else 0
        if has_var:
            variances += 1
        guard_ctx = {
            k: payload.get(k)
            for k in ("Docked", "OnFoot", "Taxi", "Multicrew", "MarketID")
            if k in payload
        }
        records.append(
            (
                version,
                ts,
                ev_name,
                "LocationState",
                "star_system",
                str(candidate_sys) if candidate_sys is not None else None,
                str(reducer_sys) if reducer_sys is not None else None,
                has_var,
                "missed_update" if has_var else None,
                json.dumps(guard_ctx),
                recorded_at,
            )
        )

    with DiagnosticsStore(diag_db) as dstore:
        dstore.record_reducer_variances(records)

    reporter.info(
        "audit_complete",
        scanned=len(records),
        variances=variances,
        hydration_errors=hydration_errors,
        ed_state_client_version=version,
    )
    return len(records), variances


def main() -> int:
    """CLI entrypoint for reducer_audit_worker."""
    args = _build_parser().parse_args()
    run_reducer_audit(
        diag_db=Path(args.db_path),
        corpus_db=Path(args.corpus_db),
        limit=args.limit,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
