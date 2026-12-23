"""Tests for Nasiya IRR calculator."""

from __future__ import annotations

import pytest

from src.models.nasiya import NasiyaCalculator


def test_zero_interest_installment():
    # 12 x 1,000,000 = 12,000,000 exactly = price, no down payment
    calc = NasiyaCalculator()
    r = calc.compute(
        item_price=12_000_000,
        down_payment=0,
        monthly_payment=1_000_000,
        n_months=12,
    )
    assert r.monthly_irr == pytest.approx(0.0, abs=1e-6)
    assert r.annual_apr_pct == pytest.approx(0.0, abs=1e-4)
    assert r.verdict == "FAIR"


def test_high_interest_installment():
    # Price 10M, 12 x 1M = 12M paid -> obvious markup
    calc = NasiyaCalculator()
    r = calc.compute(
        item_price=10_000_000,
        down_payment=0,
        monthly_payment=1_000_000,
        n_months=12,
    )
    assert r.annual_apr_pct > 20
    assert r.total_interest_paid == pytest.approx(2_000_000, rel=1e-6)


def test_down_payment_reduces_financing():
    calc = NasiyaCalculator()
    r = calc.compute(
        item_price=12_000_000,
        down_payment=3_000_000,
        monthly_payment=750_000,
        n_months=12,
    )
    assert r.financing_amount == pytest.approx(9_000_000, rel=1e-6)
    assert r.monthly_irr == pytest.approx(0.0, abs=1e-6)


def test_verdicts_thresholds():
    calc = NasiyaCalculator()
    # Fair: near zero
    fair = calc.compute(12_000_000, 0, 1_000_000, 12)
    assert fair.verdict == "FAIR"

    # Extreme: 50% markup over 12 months
    extreme = calc.compute(10_000_000, 0, 1_250_000, 12)
    assert extreme.verdict in ("EXPENSIVE", "EXTREME")


def test_bad_inputs():
    calc = NasiyaCalculator()
    with pytest.raises(ValueError):
        calc.compute(-1, 0, 1, 12)
    with pytest.raises(ValueError):
        calc.compute(1000, 0, 1, 0)
    with pytest.raises(ValueError):
        calc.compute(1000, 1000, 1, 12)  # down payment >= price