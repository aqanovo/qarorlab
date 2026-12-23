"""Shared pytest fixtures."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure project root is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.data_pipeline.storage import FXStorage


@pytest.fixture
def tmp_db(tmp_path: Path) -> FXStorage:
    """An isolated FXStorage backed by a temporary SQLite file."""
    return FXStorage(db_path=tmp_path / "test_qarorlab.db")


@pytest.fixture
def sample_cbu_records() -> list[dict]:
    """Minimal valid CBU-shaped records for tests."""
    return [
        {
            "id": "1",
            "Code": "840",
            "Ccy": "USD",
            "CcyNm_RU": "Доллар США",
            "CcyNm_UZ": "AQSH dollari",
            "CcyNm_UZC": "АҚШ доллари",
            "CcyNm_EN": "US Dollar",
            "Nominal": "1",
            "Rate": "12750.33",
            "Diff": "12.50",
            "Date": "25.07.2025",
        },
        {
            "id": "2",
            "Code": "978",
            "Ccy": "EUR",
            "CcyNm_RU": "Евро",
            "CcyNm_UZ": "Yevro",
            "CcyNm_UZC": "Евро",
            "CcyNm_EN": "Euro",
            "Nominal": "1",
            "Rate": "13920.15",
            "Diff": "-5.00",
            "Date": "25.07.2025",
        },
        {
            "id": "3",
            "Code": "643",
            "Ccy": "RUB",
            "CcyNm_RU": "Российский рубль",
            "CcyNm_UZ": "Rossiya rubli",
            "CcyNm_UZC": "Россия рубли",
            "CcyNm_EN": "Russian Ruble",
            "Nominal": "1",
            "Rate": "145.20",
            "Diff": "0.80",
            "Date": "25.07.2025",
        },
    ]