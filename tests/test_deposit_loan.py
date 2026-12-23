"""Tests for deposit & loan comparators."""

from __future__ import annotations

import pytest

from src.models.deposit_loan import DepositComparator, LoanComparator


def test_breakeven_math():
    # If UZS pays 20%, USD pays 5%, breakeven depreciation = 1.20/1.05 - 1 ≈ 14.29%
    dc = DepositComparator()
    r = dc.compare(
        principal_uzs=10_000_000,
        uzs_rate_pct=20.0,
        usd_rate_pct=5.0,
        horizon_months=12,
        expected_uzs_depreciation_pct=10.0,
    )
    assert r.breakeven_depreciation_pct == pytest.approx(14.2857, rel=1e-3)
    assert r.winner_at_expected == "UZS"


def test_usd_wins_when_depreciation_high():
    dc = DepositComparator()
    r = dc.compare(
        principal_uzs=10_000_000,
        uzs_rate_pct=20.0,
        usd_rate_pct=5.0,
        horizon_months=12,
        expected_uzs_depreciation_pct=25.0,
    )
    assert r.winner_at_expected == "USD"


def test_uzs_deposit_doubles_in_about_4_years_at_18pct():
    dc = DepositComparator()
    # 18% annual -> doubling in ~4 years; 48 months = 4 years
    r = dc.compare(
        principal_uzs=1_000_000,
        uzs_rate_pct=18.0,
        usd_rate_pct=0.0,
        horizon_months=48,
        expected_uzs_depreciation_pct=0.0,
    )
    assert r.uzs_final_uzs == pytest.approx(1_000_000 * (1.18 ** 4), rel=1e-6)


def test_loan_usd_effective_cost_with_depreciation():
    lc = LoanComparator()
    r = lc.compare(
        principal_uzs=50_000_000,
        uzs_nominal_rate_pct=22.0,
        usd_nominal_rate_pct=10.0,
        horizon_months=24,
        expected_uzs_depreciation_pct=15.0,
    )
    # Effective USD cost = 1.10 * 1.15 - 1 = 26.5%
    assert r.usd_effective_cost_pct == pytest.approx(26.5, rel=1e-6)
    assert r.cheaper_option == "UZS"


def test_loan_usd_cheaper_when_depreciation_low():
    lc = LoanComparator()
    r = lc.compare(
        principal_uzs=50_000_000,
        uzs_nominal_rate_pct=22.0,
        usd_nominal_rate_pct=10.0,
        horizon_months=24,
        expected_uzs_depreciation_pct=5.0,
    )
    # Effective USD cost = 1.10 * 1.05 - 1 = 15.5%
    assert r.cheaper_option == "USD"