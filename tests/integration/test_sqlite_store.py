from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from morning_digest.adapters.csv_source import CsvMetricsSource
from morning_digest.adapters.sqlite_store import SqliteDigestStore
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
