"""FX volatility and Monte Carlo simulation for UZS exchange rates."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import numpy as np
import pandas as pd

from src.data_pipeline.storage import FXStorage

logger = logging.getLogger(__name__)

TRADING_DAYS_PER_YEAR = 252


@dataclass
class VolatilityResult:
    """Rolling volatility summary for one currency."""

    ccy: str
    n_obs: int
    start_date: str
    end_date: str
    daily_mean_log_return: float
    daily_std_log_return: float
    annualized_volatility: float
    annualized_drift: float


@dataclass
class MonteCarloResult:
    """Monte Carlo projection for one currency."""

    ccy: str
    horizon_months: int
    n_paths: int
    method: Literal["gbm", "bootstrap"]
    spot_rate: float
    percentiles: dict[str, float]  # e.g. {"p05": ..., "p50": ..., "p95": ...}
    expected_depreciation_pct: float
    prob_depreciation_gt_10pct: float
    prob_depreciation_gt_20pct: float


class FXVolatilityModel:
    """Computes log-returns, rolling volatility, and drift from FX history."""

    def __init__(self, storage: FXStorage) -> None:
        self.storage = storage

    def _load_series(self, ccy: str) -> pd.Series:
        """Load one currency's history sorted ascending, with parsed dates."""
        df = self.storage.read_rates(ccy=ccy)
        if df.empty:
            raise ValueError(f"No FX data found for {ccy}")

        # CBU returns dates as DD.MM.YYYY — parse and sort ascending
        df = df.copy()
        df["parsed_date"] = pd.to_datetime(df["rate_date"], format="%d.%m.%Y", errors="coerce")
        df = df.dropna(subset=["parsed_date"]).sort_values("parsed_date")

        # Adjust rate by Nominal: CBU reports rates per `Nominal` units
        df["effective_rate"] = df["rate"] / df["nominal"]
        return df.set_index("parsed_date")["effective_rate"]

    def log_returns(self, ccy: str) -> pd.Series:
        """Daily log returns: log(P_t / P_{t-1})."""
        prices = self._load_series(ccy)
        if len(prices) < 2:
            return pd.Series(dtype=float)
        return np.log(prices / prices.shift(1)).dropna()

    def rolling_volatility(self, ccy: str, window: int = 30) -> pd.Series:
        """Annualized rolling standard deviation of daily log returns."""
        returns = self.log_returns(ccy)
        return returns.rolling(window).std() * np.sqrt(TRADING_DAYS_PER_YEAR)

    def summarize(self, ccy: str) -> VolatilityResult:
        """Full statistics for one currency."""
        prices = self._load_series(ccy)
        returns = self.log_returns(ccy)

        if returns.empty:
            raise ValueError(f"Not enough data to compute volatility for {ccy}")

        daily_mean = float(returns.mean())
        daily_std = float(returns.std())
        ann_vol = daily_std * np.sqrt(TRADING_DAYS_PER_YEAR)
        ann_drift = daily_mean * TRADING_DAYS_PER_YEAR

        return VolatilityResult(
            ccy=ccy,
            n_obs=len(returns),
            start_date=prices.index[0].strftime("%Y-%m-%d"),
            end_date=prices.index[-1].strftime("%Y-%m-%d"),
            daily_mean_log_return=daily_mean,
            daily_std_log_return=daily_std,
            annualized_volatility=float(ann_vol),
            annualized_drift=float(ann_drift),
        )


class MonteCarloSimulator:
    """Monte Carlo projections using GBM or bootstrap from historical returns."""

    def __init__(self, storage: FXStorage, seed: int = 42) -> None:
        self.storage = storage
        self.seed = seed
        self._vol_model = FXVolatilityModel(storage)

    def simulate(
        self,
        ccy: str,
        horizon_months: int = 12,
        n_paths: int = 10_000,
        method: Literal["gbm", "bootstrap"] = "bootstrap",
    ) -> MonteCarloResult:
        if horizon_months not in (6, 12, 36):
            raise ValueError("horizon_months must be one of 6, 12, 36")
        if n_paths < 100:
            raise ValueError("n_paths must be >= 100 for meaningful percentiles")

        prices = self._vol_model._load_series(ccy)
        returns = self._vol_model.log_returns(ccy)
        if len(returns) < 10:
            raise ValueError(f"Not enough history for {ccy}: {len(returns)} returns")

        spot = float(prices.iloc[-1])
        horizon_days = int(round(horizon_months * TRADING_DAYS_PER_YEAR / 12))

        rng = np.random.default_rng(self.seed)

        if method == "gbm":
            mu = float(returns.mean())
            sigma = float(returns.std())
            shocks = rng.normal(
                loc=mu - 0.5 * sigma ** 2,
                scale=sigma,
                size=(n_paths, horizon_days),
            )
            terminal = spot * np.exp(shocks.sum(axis=1))
        elif method == "bootstrap":
            hist = returns.to_numpy()
            sampled = rng.choice(hist, size=(n_paths, horizon_days), replace=True)
            terminal = spot * np.exp(sampled.sum(axis=1))
        else:
            raise ValueError(f"Unknown method: {method}")

        pct_change = (terminal - spot) / spot

        percentiles = {
            "p05": float(np.percentile(terminal, 5)),
            "p25": float(np.percentile(terminal, 25)),
            "p50": float(np.percentile(terminal, 50)),
            "p75": float(np.percentile(terminal, 75)),
            "p95": float(np.percentile(terminal, 95)),
        }

        return MonteCarloResult(
            ccy=ccy,
            horizon_months=horizon_months,
            n_paths=n_paths,
            method=method,
            spot_rate=spot,
            percentiles=percentiles,
            expected_depreciation_pct=float(pct_change.mean() * 100),
            prob_depreciation_gt_10pct=float((pct_change > 0.10).mean()),
            prob_depreciation_gt_20pct=float((pct_change > 0.20).mean()),
        )

    def fan_chart_data(
        self,
        ccy: str,
        horizon_months: int = 12,
        n_paths: int = 5_000,
        method: Literal["gbm", "bootstrap"] = "bootstrap",
    ) -> pd.DataFrame:
        """Return a DataFrame of percentiles over time for a Plotly fan chart."""
        prices = self._vol_model._load_series(ccy)
        returns = self._vol_model.log_returns(ccy)
        spot = float(prices.iloc[-1])
        horizon_days = int(round(horizon_months * TRADING_DAYS_PER_YEAR / 12))

        rng = np.random.default_rng(self.seed)
        if method == "gbm":
            mu = float(returns.mean())
            sigma = float(returns.std())
            shocks = rng.normal(mu - 0.5 * sigma ** 2, sigma, size=(n_paths, horizon_days))
        else:
            hist = returns.to_numpy()
            shocks = rng.choice(hist, size=(n_paths, horizon_days), replace=True)

        cum_log = np.cumsum(shocks, axis=1)
        paths = spot * np.exp(cum_log)

        rows = []
        for day in range(0, horizon_days, max(1, horizon_days // 60)):
            day_vals = paths[:, day]
            rows.append({
                "day": day,
                "p05": float(np.percentile(day_vals, 5)),
                "p25": float(np.percentile(day_vals, 25)),
                "p50": float(np.percentile(day_vals, 50)),
                "p75": float(np.percentile(day_vals, 75)),
                "p95": float(np.percentile(day_vals, 95)),
            })
        # Always include the final day
        final = paths[:, -1]
        rows.append({
            "day": horizon_days,
            "p05": float(np.percentile(final, 5)),
            "p25": float(np.percentile(final, 25)),
            "p50": float(np.percentile(final, 50)),
            "p75": float(np.percentile(final, 75)),
            "p95": float(np.percentile(final, 95)),
        })
        return pd.DataFrame(rows)