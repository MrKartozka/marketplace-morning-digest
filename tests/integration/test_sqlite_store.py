from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from morning_digest.adapters.csv_source import CsvMetricsSource
from morning_digest.adapters.sqlite_store import SCHEMA_SQL, SqliteDigestStore
from morning_digest.application.formatter import build_deterministic_digest
from morning_digest.domain.models import Thresholds
from morning_digest.domain.rules import analyze_store

SAMPLE_CSV = Path(__file__).resolve().parents[2] / "data" / "marketplace_metrics.csv"


def test_sqlite_store_persists_run_and_signals(tmp_path: Path) -> None:
    db_path = tmp_path / "digests.db"
    rows, _ = CsvMetricsSource(SAMPLE_CSV).load()
    report = analyze_store(rows, Thresholds())
    digest = build_deterministic_digest(report)

    store = SqliteDigestStore(db_path)
    run_id = store.save_run(report, "deterministic", "dry_run", digest)
    assert run_id == 1

    with closing(sqlite3.connect(db_path)) as conn:
        runs_count = conn.execute("SELECT COUNT(*) FROM digest_runs").fetchone()[0]
        sig_count = conn.execute(
            "SELECT COUNT(*) FROM run_signals WHERE run_id = ?", (run_id,)
        ).fetchone()[0]
    assert runs_count == 1
    assert sig_count == len(report.signals)


def test_zero_revenue_in_new_and_legacy_databases(tmp_path: Path) -> None:
    rows, _ = CsvMetricsSource(SAMPLE_CSV).load()
    report = analyze_store([replace(rows[0], revenue_rub=0)], Thresholds())
    assert report.store_drr_pct is None
    for db_name, expected in (("current", None), ("legacy", 0.0)):
        db_path = tmp_path / db_name
        if db_name == "legacy":
            with closing(sqlite3.connect(db_path)) as conn:
                conn.executescript(
                    SCHEMA_SQL.replace("store_drr_pct REAL,", "store_drr_pct REAL NOT NULL,")
                )
        SqliteDigestStore(db_path).save_run(
            report, "deterministic", "dry_run", build_deterministic_digest(report)
        )
        with closing(sqlite3.connect(db_path)) as conn:
            assert conn.execute("SELECT store_drr_pct FROM digest_runs").fetchone()[0] == expected
