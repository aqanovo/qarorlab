"""SQLite storage and Parquet/CSV export for QarorLab FX data."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import DB_PATH, EXPORTS_DIR, SCHEMA_VERSION

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS fx_rates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ccy TEXT NOT NULL,
    rate REAL NOT NULL,
    nominal REAL NOT NULL,
    rate_date TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'cbu',
    UNIQUE(ccy, rate_date)
);
"""

CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_fx_ccy_date
ON fx_rates (ccy, rate_date);
"""

CREATE_META_SQL = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""
CREATE_MACRO_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS macro_indicators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_key TEXT NOT NULL,
    period TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    source_id TEXT,
    fetched_at TEXT NOT NULL,
    UNIQUE(indicator_key, period)
);
"""

class FXStorage:
    """Idempotent SQLite storage for FX observations."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(CREATE_TABLE_SQL)
            conn.execute(CREATE_INDEX_SQL)
            conn.execute(CREATE_META_SQL)
            conn.execute(
                "INSERT OR IGNORE INTO schema_meta (key, value) VALUES (?, ?)",
                ("schema_version", str(SCHEMA_VERSION)),
            )
            conn.commit()

    def upsert_rates(self, records: list[dict[str, Any]]) -> int:
        """Insert records idempotently. Returns number of new rows inserted."""
        now = datetime.utcnow().isoformat()
        inserted = 0
        with self._connect() as conn:
            for rec in records:
                try:
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO fx_rates
                            (ccy, rate, nominal, rate_date, fetched_at, source)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rec["Ccy"],
                            float(rec["Rate"]),
                            float(rec["Nominal"]),
                            rec["Date"],
                            now,
                            "cbu",
                        ),
                    )
                    if cur.rowcount > 0:
                        inserted += 1
                except (KeyError, ValueError, sqlite3.Error) as exc:
                    logger.warning("Skipping record %s: %s", rec, exc)
            conn.commit()
        logger.info("Upserted %d new FX rows (out of %d records)", inserted, len(records))
        return inserted

    def read_rates(
        self,
        ccy: str | None = None,
        start_date: str | None = None,
    ) -> pd.DataFrame:
        """Read rates as a DataFrame. Date strings are DD.MM.YYYY as returned by CBU."""
        query = "SELECT ccy, rate, nominal, rate_date, fetched_at, source FROM fx_rates"
        params: list[str] = []
        conditions: list[str] = []
        if ccy:
            conditions.append("ccy = ?")
            params.append(ccy)
        if start_date:
            conditions.append("rate_date >= ?")
            params.append(start_date)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY rate_date, ccy"

        with self._connect() as conn:
            return pd.read_sql_query(query, conn, params=params)

    def export_snapshots(self, exports_dir: Path = EXPORTS_DIR) -> dict[str, Path]:
        """Export full FX table to Parquet and CSV. Returns paths written."""
        exports_dir = Path(exports_dir)
        exports_dir.mkdir(parents=True, exist_ok=True)
        df = self.read_rates()
        if df.empty:
            logger.warning("No data to export")
            return {}
        parquet_path = exports_dir / "fx_rates.parquet"
        csv_path = exports_dir / "fx_rates.csv"
        df.to_parquet(parquet_path, index=False)
        df.to_csv(csv_path, index=False)
        logger.info("Exported %d rows to %s and %s", len(df), parquet_path, csv_path)
        return {"parquet": parquet_path, "csv": csv_path}
    def upsert_macro(self, observations: list[Any]) -> int:
        if not observations:
            return 0
        with self._connect() as conn:
            conn.execute(CREATE_MACRO_TABLE_SQL)
            inserted = 0
            for obs in observations:
                try:
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO macro_indicators
                            (indicator_key, period, value, unit, source_id, fetched_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            obs.indicator_key,
                            obs.period,
                            obs.value,
                            obs.unit,
                            obs.source_id,
                            obs.fetched_at,
                        ),
                    )
                    if cur.rowcount > 0:
                        inserted += 1
                except Exception as exc:
                    logger.warning("Skipping macro obs %s: %s", obs, exc)
            conn.commit()
        logger.info("Upserted %d new macro rows", inserted)
        return inserted

    def read_macro(self, indicator_key: str | None = None) -> pd.DataFrame:
        """Read macro indicators as a DataFrame."""
        query = "SELECT indicator_key, period, value, unit, source_id, fetched_at FROM macro_indicators"
        params: list[str] = []
        if indicator_key:
            query += " WHERE indicator_key = ?"
            params.append(indicator_key)
        query += " ORDER BY indicator_key, period"
        with self._connect() as conn:
            # Create table if it doesn't exist yet
            conn.execute(CREATE_MACRO_TABLE_SQL)
            return pd.read_sql_query(query, conn, params=params)   
    def export_snapshots(self, exports_dir: Path = EXPORTS_DIR) -> dict[str, Path]:
        """Export full FX table to Parquet and CSV. Returns paths written."""
        exports_dir = Path(exports_dir)
        exports_dir.mkdir(parents=True, exist_ok=True)
        df = self.read_rates()
        if df.empty:
            logger.warning("No data to export")
            return {}
        parquet_path = exports_dir / "fx_rates.parquet"
        csv_path = exports_dir / "fx_rates.csv"
        df.to_parquet(parquet_path, index=False)
        df.to_csv(csv_path, index=False)
        logger.info("Exported %d rows to %s and %s", len(df), parquet_path, csv_path)
        return {"parquet": parquet_path, "csv": csv_path}

    def upsert_macro(self, observations: list[Any]) -> int:
        """Insert macro observations idempotently. Returns new rows inserted."""
        if not observations:
            return 0
        with self._connect() as conn:
            conn.execute(CREATE_MACRO_TABLE_SQL)
            inserted = 0
            for obs in observations:
                try:
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO macro_indicators
                            (indicator_key, period, value, unit, source_id, fetched_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            obs.indicator_key,
                            obs.period,
                            obs.value,
                            obs.unit,
                            obs.source_id,
                            obs.fetched_at,
                        ),
                    )
                    if cur.rowcount > 0:
                        inserted += 1
                except Exception as exc:
                    logger.warning("Skipping macro obs %s: %s", obs, exc)
            conn.commit()
        logger.info("Upserted %d new macro rows", inserted)
        return inserted

    def read_macro(self, indicator_key: str | None = None) -> pd.DataFrame:
        """Read macro indicators as a DataFrame."""
        query = "SELECT indicator_key, period, value, unit, source_id, fetched_at FROM macro_indicators"
        params: list[str] = []
        if indicator_key:
            query += " WHERE indicator_key = ?"
            params.append(indicator_key)
        query += " ORDER BY indicator_key, period"
        with self._connect() as conn:
            conn.execute(CREATE_MACRO_TABLE_SQL)
            return pd.read_sql_query(query, conn, params=params)