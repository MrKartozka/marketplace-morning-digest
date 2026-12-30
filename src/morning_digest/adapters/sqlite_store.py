from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from morning_digest.domain.models import AnalysisReport

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS digest_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    total_skus INTEGER NOT NULL,
    signals_count INTEGER NOT NULL,
    store_revenue_rub REAL NOT NULL,
    store_drr_pct REAL,
    summary_mode TEXT NOT NULL,
    delivery_status TEXT NOT NULL,
    digest_text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    sku TEXT NOT NULL,
    severity TEXT NOT NULL,
    signal_type TEXT NOT NULL,
    metrics_note TEXT NOT NULL,
    action TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES digest_runs(id)
);
"""


class SqliteDigestStore:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def init_schema(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._db_path)) as conn, conn:
            conn.executescript(SCHEMA_SQL)

    def save_run(
        self,
        report: AnalysisReport,
        summary_mode: str,
        delivery_status: str,
        digest_text: str,
    ) -> int:
        self.init_schema()
        now = datetime.now(timezone.utc).isoformat()
        with closing(sqlite3.connect(self._db_path)) as conn, conn:
            drr = report.store_drr_pct
            if drr is None:
                # Legacy databases stored zero when revenue was zero (NOT NULL).
                columns = conn.execute("PRAGMA table_info(digest_runs)")
                if any(col[1] == "store_drr_pct" and col[3] for col in columns):
                    drr = 0.0
            cur = conn.execute(
                """
                INSERT INTO digest_runs (
                    created_at, period_start, period_end, total_skus, signals_count,
                    store_revenue_rub, store_drr_pct, summary_mode, delivery_status, digest_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    report.period_start,
                    report.period_end,
                    report.total_skus,
                    len(report.signals),
                    report.total_revenue_rub,
                    drr,
                    summary_mode,
                    delivery_status,
                    digest_text,
                ),
            )
            if cur.lastrowid is None:
                raise RuntimeError("SQLite did not return an inserted run id.")
            run_id = int(cur.lastrowid)
            conn.executemany(
                """
                INSERT INTO run_signals (run_id, sku, severity, signal_type, metrics_note, action)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (run_id, s.sku, s.severity, s.signal_type, s.metrics_note, s.action)
                    for s in report.signals
                ],
            )
            return run_id
