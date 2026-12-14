"""Integration tests for raw_corpus_harvester against a mock /api/v1/events/query server."""

from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from ed_smoke_harness.corpus_store import CorpusStore
from ed_smoke_harness.store import DiagnosticsStore
from ed_smoke_harness.workers.raw_corpus_harvester import SOURCE_ENDPOINT
from ed_smoke_harness.workers.raw_corpus_harvester import main as harvester_main


def _start_mock_events_server(
    all_rows: list[dict[str, Any]],
    *,
    fail_status: int | None = None,
) -> tuple[HTTPServer, str, list[str]]:
    seen_queries: list[str] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            seen_queries.append(self.path)
            if fail_status is not None:
                self.send_response(fail_status)
                self.end_headers()
                return

            qs = urllib.parse.parse_qs(parsed.query)
            since_id = int(qs.get("since_id", ["0"])[0])
            limit = int(qs.get("limit", ["500"])[0])
            prod_ver = qs.get("producer_version", [None])[0]

            filtered = [
                r
                for r in all_rows
                if int(r["id"]) > since_id
                and (prod_ver is None or r.get("producer_version") == prod_ver)
            ][:limit]
            body = json.dumps(filtered).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", seen_queries


def test_raw_corpus_harvester_paginates_resumes_and_stamps_provenance(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rows = [
        {
            "id": i,
            "event_id": f"ev_{i}",
            "topic": "telemetry.journal" if i % 2 == 1 else "telemetry.status",
            "timestamp": f"2026-12-14T05:00:0{i}+00:00",
            "created_at": f"2026-12-14T05:00:0{i}+00:00",
            "raw_hash": f"h{i}",
            "producer_version": "1.1.0",
            "payload_json": json.dumps({"event": "Docked" if i % 2 == 1 else "Status", "n": i}),
        }
        for i in range(1, 6)
    ]

    server, base_url, queries = _start_mock_events_server(rows)
    diag_db = tmp_path / "diagnostics.db"
    corpus_db = tmp_path / "corpus_cache.db"
    try:
        # First run: batch_limit=2 drains 5 rows across 3 batches
        rc = harvester_main(
            [
                "--base-url",
                base_url,
                "--db-path",
                str(diag_db),
                "--corpus-db-path",
                str(corpus_db),
                "--telemetry-version",
                "1.1.0",
                "--batch-limit",
                "2",
                "--poll-interval",
                "0.05",
                "--max-batches",
                "3",
            ]
        )
        assert rc == 0
        out = capsys.readouterr().out
        assert "INFO [raw_corpus_harvester] started" in out
        assert "INFO [raw_corpus_harvester] synced" in out
        assert "INFO [raw_corpus_harvester] stopped" in out
        assert any("producer_version=1.1.0" in q for q in queries)

        with CorpusStore(corpus_db) as cstore:
            assert cstore.get_summary()["total_events"] == 5
            assert cstore.get_last_source_id(base_url, SOURCE_ENDPOINT) == 5

        with DiagnosticsStore(diag_db) as dstore:
            assert dstore.get_last_cursor(base_url, "raw_corpus_harvester") == 5
            assert dstore.get_summary()["total_event_counts"] == 5

        # Second run resumes from since_id=5 (0 new rows inserted)
        queries.clear()
        rc2 = harvester_main(
            [
                "--base-url",
                base_url,
                "--db-path",
                str(diag_db),
                "--corpus-db-path",
                str(corpus_db),
                "--telemetry-version",
                "1.1.0",
                "--poll-interval",
                "0.05",
                "--max-batches",
                "1",
            ]
        )
        assert rc2 == 0
        assert any("since_id=5" in q for q in queries)
    finally:
        server.shutdown()


def test_raw_corpus_harvester_records_poll_error_anomaly(tmp_path: Path) -> None:
    server, base_url, _ = _start_mock_events_server([], fail_status=503)
    diag_db = tmp_path / "diagnostics.db"
    corpus_db = tmp_path / "corpus_cache.db"
    try:
        rc = harvester_main(
            [
                "--base-url",
                base_url,
                "--db-path",
                str(diag_db),
                "--corpus-db-path",
                str(corpus_db),
                "--telemetry-version",
                "1.1.0",
                "--poll-interval",
                "0.05",
                "--max-batches",
                "1",
            ]
        )
        assert rc == 0
        with DiagnosticsStore(diag_db) as dstore:
            anomalies = dstore.query_anomalies(category="harvest_poll_error")
            assert len(anomalies) == 1
            assert "503" in anomalies[0]["detail"]
    finally:
        server.shutdown()
