"""Offline unit tests for exobio_scout.analytics pluggable harness."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from exobio_scout.analytics import (
    CalculationResult,
    deregister_calculator,
    get_calculators,
    register_calculator,
)
from exobio_scout.analytics.runner import run_analytics
from exobio_scout.spansh_streamer import _init_db


class _DummyCalc:
    name = "dummy_calc"

    def compute(
        self,
        conn: sqlite3.Connection,
        summary: dict[str, Any],
        on_progress: Any = None,
    ) -> CalculationResult:
        return CalculationResult(
            name=self.name,
            title="Dummy",
            columns=("k", "v"),
            rows=[("a", 1)],
            constants={"DUMMY_CONST": {"a": 1}},
        )


def test_register_and_deregister_calculator() -> None:
    dummy = _DummyCalc()
    register_calculator(dummy)
    assert any(c.name == "dummy_calc" for c in get_calculators())
    assert deregister_calculator("dummy_calc") is True
    assert deregister_calculator("dummy_calc") is False
    assert all(c.name != "dummy_calc" for c in get_calculators())


def test_run_analytics_writes_all_three_outputs(tmp_path: Path) -> None:
    db_path = tmp_path / "priors.db"
    with sqlite3.connect(db_path) as conn:
        _init_db(conn)
        conn.execute(
            "INSERT INTO systems VALUES "
            "(1, 'Sys A', 2, 'G (White-Yellow) Star', 'G2', 1.0, 5778.0, 'V')"
        )
        conn.execute(
            "INSERT INTO planets VALUES "
            "(10, 1, 'Sys A 1', 'Rocky body', 1, 'CarbonDioxide', 240.0, 0.5, 500.0, 1.0, 2, '[]')"
        )
        conn.commit()

    summary_path = tmp_path / "summary.json"
    summary_path.write_text(
        json.dumps({"star_planet_counts": {"G (White-Yellow) Star": {"Rocky body": 1}}}),
        encoding="utf-8",
    )
    md_dir = tmp_path / "md"
    json_dir = tmp_path / "json"
    py_dir = tmp_path / "py"

    results = run_analytics(
        db_path=db_path,
        summary_path=summary_path,
        md_dir=md_dir,
        json_dir=json_dir,
        py_dir=py_dir,
        only=["star_bio_prior", "planet_bio_genus"],
        show_live=False,
    )

    assert len(results) == 2
    assert "# Primary Star Type to Bio-Signal Prior" in (md_dir / "star_bio_prior.md").read_text(
        encoding="utf-8"
    )
    data = json.loads((json_dir / "star_bio_prior.json").read_text(encoding="utf-8"))
    assert data["name"] == "star_bio_prior"
    assert "EMPIRICAL_STAR_BIO_PRIOR" in (py_dir / "star_bio_prior.py").read_text(encoding="utf-8")
    assert (py_dir / "planet_bio_genus.py").exists()


def test_new_correlation_calculators(tmp_path: Path) -> None:
    db_path = tmp_path / "priors.db"
    with sqlite3.connect(db_path) as conn:
        _init_db(conn)
        conn.execute(
            "INSERT INTO systems VALUES "
            "(1, 'Sys A', 5, 'G (White-Yellow) Star', 'G2', 1.0, 5778.0, 'V')"
        )
        conn.execute(
            "INSERT INTO systems VALUES "
            "(2, 'Sys B', 12, 'F (White) Star', 'F5', 1.4, 6500.0, 'V')"
        )
        conn.execute(
            "INSERT INTO planets VALUES "
            "(10, 1, 'Sys A 1', 'Rocky body', 1, 'CarbonDioxide', 240.0, 0.5, 500.0, 1.0, 2, "
            "'[\"$Codex_Ent_Stratum_Genus_Name;\"]')"
        )
        conn.commit()

    results = run_analytics(
        db_path=db_path,
        summary_path=tmp_path / "missing.json",
        md_dir=tmp_path / "md",
        json_dir=tmp_path / "json",
        py_dir=tmp_path / "py",
        only=["planet_atmosphere_corr", "atmosphere_bio_genus", "star_body_corr"],
        show_live=False,
    )
    assert len(results) == 3
    assert (tmp_path / "py" / "planet_atmosphere_corr.py").exists()
    assert (tmp_path / "py" / "atmosphere_bio_genus.py").exists()
    assert (tmp_path / "py" / "star_body_corr.py").exists()


def test_body_hierarchy_bio_calculator(tmp_path: Path) -> None:
    db_path = tmp_path / "priors.db"
    with sqlite3.connect(db_path) as conn:
        _init_db(conn)
        conn.execute(
            "INSERT INTO planets VALUES "
            "(1, 1, 'Sys A 1', 'Rocky body', 1, 'CarbonDioxide', 240.0, 0.5, 500.0, 1.0, 2, '[]')"
        )
        conn.execute(
            "INSERT INTO planets VALUES "
            "(2, 1, 'Sys A 1 a', 'Icy body', 1, 'Thin Neon', 80.0, 0.1, 500.0, 0.01, 1, '[]')"
        )
        conn.commit()

    results = run_analytics(
        db_path=db_path,
        summary_path=tmp_path / "missing.json",
        md_dir=tmp_path / "md",
        json_dir=tmp_path / "json",
        py_dir=tmp_path / "py",
        only=["body_hierarchy_bio"],
        show_live=False,
    )
    assert len(results) == 1
    assert results[0].constants["HIERARCHY_BIO_RATE"]["planet"] == 1.0
    assert results[0].constants["HIERARCHY_BIO_RATE"]["moon"] == 1.0


def test_body_count_threshold_calculator(tmp_path: Path) -> None:
    db_path = tmp_path / "priors.db"
    with sqlite3.connect(db_path) as conn:
        _init_db(conn)
        conn.execute(
            "INSERT INTO systems VALUES "
            "(1, 'Sys A', 2, 'G (White-Yellow) Star', 'G2', 1.0, 5778.0, 'V')"
        )
        conn.execute(
            "INSERT INTO planets VALUES "
            "(10, 1, 'Sys A 1', 'Rocky body', 1, 'CarbonDioxide', 240.0, 0.5, 500.0, 1.0, 3, '[]')"
        )
        conn.commit()

    results = run_analytics(
        db_path=db_path,
        summary_path=tmp_path / "missing.json",
        md_dir=tmp_path / "md",
        json_dir=tmp_path / "json",
        py_dir=tmp_path / "py",
        only=["body_count_threshold"],
        show_live=False,
    )
    assert len(results) == 1
    assert results[0].constants["BODY_COUNT_BIO_RATE"]["02-03"] == 1.0
