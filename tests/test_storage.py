"""Tests for SQLite FX storage."""

from __future__ import annotations

from src.data_pipeline.storage import FXStorage


def test_upsert_inserts_new_records(tmp_db: FXStorage, sample_cbu_records):
    inserted = tmp_db.upsert_rates(sample_cbu_records)
    assert inserted == 3
    df = tmp_db.read_rates()
    assert len(df) == 3
    assert set(df["ccy"]) == {"USD", "EUR", "RUB"}


def test_upsert_is_idempotent(tmp_db: FXStorage, sample_cbu_records):
    first = tmp_db.upsert_rates(sample_cbu_records)
    second = tmp_db.upsert_rates(sample_cbu_records)
    assert first == 3
    assert second == 0
    df = tmp_db.read_rates()
    assert len(df) == 3


def test_read_rates_filters_by_ccy(tmp_db: FXStorage, sample_cbu_records):
    tmp_db.upsert_rates(sample_cbu_records)
    usd = tmp_db.read_rates(ccy="USD")
    assert len(usd) == 1
    assert usd.iloc[0]["rate"] == 12750.33


def test_export_snapshots(tmp_db: FXStorage, sample_cbu_records, tmp_path):
    tmp_db.upsert_rates(sample_cbu_records)
    paths = tmp_db.export_snapshots(exports_dir=tmp_path / "exports")
    assert "parquet" in paths
    assert "csv" in paths
    assert paths["parquet"].exists()
    assert paths["csv"].exists()