"""Orchestrator for pluggable exobiology frequency calculators and standard outputs."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pprint
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.live import Live
from rich.table import Table

from exobio_scout.analytics.calculators import get_calculators
from exobio_scout.analytics.ports import CalculationResult
from exobio_scout.normalizers.spansh import (
    normalize_atmosphere_type,
    normalize_planet_class,
    normalize_star_type,
)

DEFAULT_DB = Path("data/spansh/exobio_priors.db")
DEFAULT_SUMMARY = Path("data/spansh/exobio_frequency_summary.json")
DEFAULT_MD_DIR = Path("architecture/research/exobio")
DEFAULT_JSON_DIR = Path("data/spansh/analytics")
DEFAULT_PY_DIR = Path("scripts/prototypes/exobio_scout/src/exobio_scout/priors")


def _write_markdown(res: CalculationResult, out_path: Path) -> None:
    today = dt.date.today().isoformat()
    lines = [
        "---",
        f'title: "{res.title}"',
        'tags: ["research", "exobiology", "spansh", "frequencies"]',
        f'created_at: "{today}"',
        f'last_updated_at: "{today}"',
        "---",
        "",
        f"# {res.title}",
        "",
    ]
    if res.notes:
        lines.append(res.notes)
        lines.append("")
    header = "| " + " | ".join(res.columns) + " |"
    sep = "| " + " | ".join("---" for _ in res.columns) + " |"
    lines.append(header)
    lines.append(sep)
    for row in res.rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def _write_json(res: CalculationResult, out_path: Path) -> None:
    payload: dict[str, Any] = {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "name": res.name,
        "title": res.title,
        "columns": list(res.columns),
        "rows": [list(r) for r in res.rows],
        "constants": res.constants,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _norm_dict(
    raw: dict[str, Any],
    fn: Any,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in raw.items():
        nk = fn(k)
        if nk is not None and nk not in out:
            out[nk] = v
    return out


def _normalize_constants(constants: dict[str, Any]) -> dict[str, Any]:
    normed: dict[str, Any] = {}
    for cname, val in constants.items():
        if not isinstance(val, dict):
            normed[cname] = val
        elif cname in ("EMPIRICAL_STAR_BIO_PRIOR", "AVG_BODY_COUNT_BY_STAR"):
            normed[cname] = _norm_dict(val, normalize_star_type)
        elif cname == "STAR_PLANET_DISTRIBUTION":
            out_sp: dict[str, dict[str, Any]] = {}
            for st, pmap in val.items():
                nst = normalize_star_type(st)
                if nst is not None and isinstance(pmap, dict) and nst not in out_sp:
                    out_sp[nst] = _norm_dict(pmap, normalize_planet_class)
            normed[cname] = out_sp
        elif cname in ("PLANET_BIO_RATE", "PLANET_ATMO_PROBABILITY"):
            normed[cname] = _norm_dict(val, normalize_planet_class)
        elif cname in ("ATMO_BIO_RATE", "ATMO_GENUS_COUNTS"):
            normed[cname] = _norm_dict(val, normalize_atmosphere_type)
        else:
            normed[cname] = val
    return normed


def _write_python_constants(res: CalculationResult, out_path: Path) -> None:
    lines = [
        f'"""Auto-generated normalized ed-models priors for {res.name}."""',
        "",
        "from __future__ import annotations",
        "",
    ]
    for const_name, value in _normalize_constants(res.constants).items():
        formatted = pprint.pformat(value, width=96, sort_dicts=True)
        lines.append(f"{const_name} = {formatted}")
        lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def _fmt_size(path: Path) -> str:
    if not path.exists():
        return "-"
    b = path.stat().st_size
    if b < 1024:
        return f"{b} B"
    if b < 1024 * 1024:
        return f"{b / 1024.0:.1f} KB"
    if b < 1024 * 1024 * 1024:
        return f"{b / (1024.0 * 1024.0):.2f} MB"
    return f"{b / (1024.0 * 1024.0 * 1024.0):.2f} GB"


def _render_progress(
    statuses: list[tuple[str, str, float, int, int, int]],
    *,
    db_path: Path,
    md_dir: Path,
    json_dir: Path,
    py_dir: Path,
) -> Table:
    total_calcs = len(statuses)
    frac_sum = 0.0
    for _, state, _, proc, tot, _ in statuses:
        if state == "done":
            frac_sum += 1.0
        elif state == "running" and tot > 0:
            frac_sum += min(1.0, proc / tot)
    overall_pct = (frac_sum / total_calcs * 100.0) if total_calcs else 100.0
    done = sum(1 for _, state, _, _, _, _ in statuses if state == "done")

    table = Table(
        title=(
            f"Exobio Analytics Harness — {overall_pct:.1f}% ({done}/{total_calcs}) "
            f"| DB: {_fmt_size(db_path)}"
        ),
        caption=f"Dirs: md={md_dir} | json={json_dir} | py={py_dir}",
        expand=False,
    )
    table.add_column("Calculator", style="bold cyan", no_wrap=True)
    table.add_column("Status", style="bold yellow")
    table.add_column("Progress", style="white")
    table.add_column("Records", style="magenta")
    table.add_column("Elapsed", style="white")
    table.add_column("Out Rows", style="bold green")
    for name, state, elapsed, proc, tot, out_rows in statuses:
        if state == "done":
            pct_str = "100.0%"
        elif tot > 0:
            pct_str = f"{min(100.0, proc / tot * 100.0):.1f}%"
        else:
            pct_str = "0.0%"
        rec_str = f"{proc:,} / {tot:,}" if tot > 0 else "-"
        out_str = f"{out_rows:,}" if state == "done" else "-"
        table.add_row(name, state, pct_str, rec_str, f"{elapsed:.2f}s", out_str)
    return table


def run_analytics(
    *,
    db_path: Path = DEFAULT_DB,
    summary_path: Path = DEFAULT_SUMMARY,
    md_dir: Path = DEFAULT_MD_DIR,
    json_dir: Path = DEFAULT_JSON_DIR,
    py_dir: Path = DEFAULT_PY_DIR,
    only: list[str] | None = None,
    skip: list[str] | None = None,
    show_live: bool = True,
) -> list[CalculationResult]:
    """Execute registered calculators and write per-calculator Markdown, JSON, and Python files."""
    summary: dict[str, Any] = (
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else {}
    )
    calculators = get_calculators(only=only, skip=skip)
    results: list[CalculationResult] = []
    statuses: list[tuple[str, str, float, int, int, int]] = [
        (c.name, "pending", 0.0, 0, 0, 0) for c in calculators
    ]

    console = Console()

    def _refresh() -> None:
        if live_ctx is not None:
            live_ctx.update(
                _render_progress(
                    statuses,
                    db_path=db_path,
                    md_dir=md_dir,
                    json_dir=json_dir,
                    py_dir=py_dir,
                )
            )

    live_ctx = (
        Live(
            _render_progress(
                statuses,
                db_path=db_path,
                md_dir=md_dir,
                json_dir=json_dir,
                py_dir=py_dir,
            ),
            console=console,
            refresh_per_second=4,
        )
        if show_live
        else None
    )

    try:
        if live_ctx is not None:
            live_ctx.__enter__()
        for idx, calc in enumerate(calculators):
            t0 = time.monotonic()
            statuses[idx] = (calc.name, "running", 0.0, 0, 0, 0)
            _refresh()

            result_holder: list[CalculationResult] = []
            err_holder: list[BaseException] = []
            active_conn: list[sqlite3.Connection] = []
            prog_state = [0, 0]

            def _on_progress(proc: int, tot: int, ps: list[int] = prog_state) -> None:
                ps[0] = proc
                ps[1] = tot

            def _worker(
                c: Any = calc,
                rh: list[CalculationResult] = result_holder,
                eh: list[BaseException] = err_holder,
                ac: list[sqlite3.Connection] = active_conn,
            ) -> None:
                try:
                    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
                        ac.append(conn)
                        rh.append(c.compute(conn, summary, on_progress=_on_progress))
                except BaseException as exc:
                    eh.append(exc)

            thread = threading.Thread(target=_worker, daemon=True)
            thread.start()
            try:
                while thread.is_alive():
                    thread.join(timeout=0.25)
                    if live_ctx is not None:
                        statuses[idx] = (
                            calc.name,
                            "running",
                            time.monotonic() - t0,
                            prog_state[0],
                            prog_state[1],
                            0,
                        )
                        _refresh()
            except KeyboardInterrupt:
                if active_conn:
                    active_conn[0].interrupt()
                raise

            if err_holder:
                raise err_holder[0]
            res = result_holder[0]
            elapsed = time.monotonic() - t0
            results.append(res)
            _write_markdown(res, md_dir / f"{res.name}.md")
            _write_json(res, json_dir / f"{res.name}.json")
            _write_python_constants(res, py_dir / f"{res.name}.py")
            statuses[idx] = (
                calc.name,
                "done",
                elapsed,
                prog_state[0],
                prog_state[1],
                len(res.rows),
            )
            _refresh()
    finally:
        if live_ctx is not None:
            live_ctx.__exit__(None, None, None)

    return results


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="exobio_analytics",
        description="Run pluggable frequency calculators and emit Markdown/JSON/Python outputs.",
    )
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB)
    parser.add_argument("--summary-path", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--md-dir", type=Path, default=DEFAULT_MD_DIR)
    parser.add_argument("--json-dir", type=Path, default=DEFAULT_JSON_DIR)
    parser.add_argument("--py-dir", type=Path, default=DEFAULT_PY_DIR)
    parser.add_argument("--only", nargs="*", default=None, help="Run only named calculators")
    parser.add_argument("--skip", nargs="*", default=None, help="Skip named calculators")
    args = parser.parse_args()

    results = run_analytics(
        db_path=args.db_path,
        summary_path=args.summary_path,
        md_dir=args.md_dir,
        json_dir=args.json_dir,
        py_dir=args.py_dir,
        only=args.only,
        skip=args.skip,
    )
    print(
        f"Completed {len(results)} calculators -> {args.md_dir}, {args.json_dir}, {args.py_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
