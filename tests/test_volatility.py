"""Tests for volatility and Monte Carlo models."""

from __future__ import annotations

import math

import pytest

from src.data_pipeline.storage import FXStorage
from src.models.volatility import FXVolatilityModel, MonteCarloSimulator


def _seed_fx(storage: FXStorage, ccy: str, prices: list[float]) -> None:
    """Insert synthetic daily prices so tests don't depend on live CBU data."""
    records = []
    for i, price in enumerate(prices):
        day = i + 1
        records.append({
            "Ccy": ccy,
            "Rate": str(price),
            "Nominal": "1",
            "Date": f"{day:02d}.01.2025",
        })
    storage.upsert_rates(records)


def test_log_returns_length(tmp_db: FXStorage):
    _seed_fx(tmp_db, "USD", [100.0, 101.0, 102.0, 103.0, 104.0])
    model = FXVolatilityModel(tmp_db)
    rets = model.log_returns("USD")
    assert len(rets) == 4  # n prices -> n-1 returns


def test_log_return_value(tmp_db: FXStorage):
    # Price goes 100 -> 110 -> 121 -> 133.1 (10% per day)
    _seed_fx(tmp_db, "USD", [100.0, 110.0, 121.0, 133.1])
    model = FXVolatilityModel(tmp_db)
    rets = model.log_returns("USD")
    expected = math.log(1.10)
    assert all(abs(r - expected) < 1e-6 for r in rets)


def test_summary_structure(tmp_db: FXStorage):
    _seed_fx(tmp_db, "USD", [100.0, 101.0, 102.0, 103.0, 104.0, 105.0])
    model = FXVolatilityModel(tmp_db)
    s = model.summarize("USD")
    assert s.ccy == "USD"
    assert s.n_obs == 5
    assert s.annualized_volatility > 0


def test_monte_carlo_gbm(tmp_db: FXStorage):
    _seed_fx(tmp_db, "USD", [100.0 + i for i in range(30)])
    sim = MonteCarloSimulator(tmp_db, seed=42)
    result = sim.simulate("USD", horizon_months=12, n_paths=500, method="gbm")
    assert result.ccy == "USD"
    assert result.horizon_months == 12
    assert result.percentiles["p05"] <= result.percentiles["p50"] <= result.percentiles["p95"]
    assert result.spot_rate == pytest.approx(129.0, rel=1e-6)


def test_monte_carlo_bootstrap(tmp_db: FXStorage):
    _seed_fx(tmp_db, "USD", [100.0 + i * 0.5 for i in range(40)])
    sim = MonteCarloSimulator(tmp_db, seed=42)
    result = sim.simulate("USD", horizon_months=6, n_paths=500, method="bootstrap")
    assert result.percentiles["p05"] <= result.percentiles["p95"]


def test_monte_carlo_bad_horizon(tmp_db: FXStorage):
    _seed_fx(tmp_db, "USD", [100.0 + i for i in range(20)])
    sim = MonteCarloSimulator(tmp_db, seed=42)
    with pytest.raises(ValueError, match="horizon_months"):
        sim.simulate("USD", horizon_months=15, n_paths=200)


def test_fan_chart_data(tmp_db: FXStorage):
    _seed_fx(tmp_db, "USD", [100.0 + i for i in range(30)])
    sim = MonteCarloSimulator(tmp_db, seed=42)
    df = sim.fan_chart_data("USD", horizon_months=6, n_paths=500)
    assert "p50" in df.columns
    assert len(df) > 10
    # Percentiles must be monotonic per row
    for _, row in df.iterrows():
        assert row["p05"] <= row["p25"] <= row["p50"] <= row["p75"] <= row["p95"]