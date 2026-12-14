"""Read-only HTTP preflight gate verifying target ed-telemetry health and version parity."""

from __future__ import annotations

import json
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class PreflightResult:
    """Outcome of a read-only HTTP preflight check against a target ed-telemetry host."""

    ok: bool
    base_url: str
    expected_version: str
    observed_version: str | None
    db_ok: bool
    journal_dir_configured: bool
    errors: tuple[str, ...]


def resolve_expected_telemetry_version(pyproject_path: Path) -> str:
    """Resolve expected ed-telemetry version from pyproject.toml [tool.uv.sources.ed-telemetry]."""
    with pyproject_path.open("rb") as fh:
        data = tomllib.load(fh)

    sources = data.get("tool", {}).get("uv", {}).get("sources", {})
    telemetry_src = sources.get("ed-telemetry")
    if not isinstance(telemetry_src, dict):
        raise ValueError(f"Missing [tool.uv.sources.ed-telemetry] in {pyproject_path}")

    raw_ref = telemetry_src.get("rev") or telemetry_src.get("tag")
    if not isinstance(raw_ref, str) or not raw_ref.strip():
        raise ValueError(f"Missing 'rev' or 'tag' for ed-telemetry in {pyproject_path}")

    return raw_ref.strip().lstrip("v")


def run_preflight(
    base_url: str,
    expected_version: str,
    timeout_s: float = 3.0,
) -> PreflightResult:
    """Execute a strictly read-only HTTP GET /api/v1/health preflight check."""
    normalized_url = base_url.rstrip("/")
    health_url = f"{normalized_url}/api/v1/health"
    errors: list[str] = []

    try:
        req = urllib.request.Request(health_url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status_code = getattr(resp, "status", 200)
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return PreflightResult(
            ok=False,
            base_url=normalized_url,
            expected_version=expected_version,
            observed_version=None,
            db_ok=False,
            journal_dir_configured=False,
            errors=(f"HTTP {exc.code} from {health_url}: {exc.reason}",),
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return PreflightResult(
            ok=False,
            base_url=normalized_url,
            expected_version=expected_version,
            observed_version=None,
            db_ok=False,
            journal_dir_configured=False,
            errors=(f"Unreachable target {health_url}: {exc}",),
        )

    if status_code != 200:
        errors.append(f"Unexpected HTTP status {status_code} from {health_url}")

    try:
        payload: Any = json.loads(body)
    except json.JSONDecodeError as exc:
        return PreflightResult(
            ok=False,
            base_url=normalized_url,
            expected_version=expected_version,
            observed_version=None,
            db_ok=False,
            journal_dir_configured=False,
            errors=(f"Invalid JSON from {health_url}: {exc}",),
        )

    if not isinstance(payload, dict):
        return PreflightResult(
            ok=False,
            base_url=normalized_url,
            expected_version=expected_version,
            observed_version=None,
            db_ok=False,
            journal_dir_configured=False,
            errors=(f"Expected JSON object from {health_url}, got {type(payload).__name__}",),
        )

    status = payload.get("status")
    observed_version = payload.get("version")
    db_section = payload.get("db")
    journal_section = payload.get("journal_dir")

    db_ok = isinstance(db_section, dict) and db_section.get("ok") is True
    journal_dir_configured = (
        isinstance(journal_section, dict) and journal_section.get("configured") is True
    )

    if status != "ok":
        errors.append(f"Unhealthy service status: {status!r} (expected 'ok')")
    if not db_ok:
        errors.append("Remote SQLite database is not ready (db.ok != True)")
    if not journal_dir_configured:
        errors.append("Remote journal_dir is not configured (journal_dir.configured != True)")
    if not isinstance(observed_version, str) or observed_version != expected_version:
        errors.append(
            f"Version mismatch: target running {observed_version!r}, expected {expected_version!r}"
        )

    return PreflightResult(
        ok=len(errors) == 0,
        base_url=normalized_url,
        expected_version=expected_version,
        observed_version=observed_version if isinstance(observed_version, str) else None,
        db_ok=db_ok,
        journal_dir_configured=journal_dir_configured,
        errors=tuple(errors),
    )
