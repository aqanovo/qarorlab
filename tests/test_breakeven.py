"""Tests for small-business stress tester."""

from __future__ import annotations

import pytest

from src.models.breakeven import BusinessInputs, BusinessStressTester


def _sample_inputs() -> BusinessInputs:
    return BusinessInputs(
        monthly_rent_uzs=5_000_000,
        monthly_utilities_uzs=1_000_000,
        monthly_staff_uzs=6_000_000,
        monthly_other_fixed_uzs=1_000_000,
        avg_sale_price_uzs=50_000,
        cogs_per_unit_uzs=25_000,
        imported_share_pct=50.0,
        monthly_units_sold=500.0,
    )


def test_baseline_scenario():
    tester = BusinessStressTester()
    s = tester.scenario(_sample_inputs())
    # Fixed = 13,000,000; contribution/unit = 25,000 -> break-even = 520 units
    assert s.monthly_fixed == pytest.approx(13_000_000, rel=1e-6)
    assert s.break_even_units == pytest.approx(520, rel=1e-6)
    # Revenue = 500*50k = 25M, COGS = 500*25k = 12.5M, Fixed = 13M -> profit = -0.5M
    assert s.monthly_profit == pytest.approx(-500_000, rel=1e-6)


def test_fx_shock_raises_cogs():
    tester = BusinessStressTester()
    base = tester.scenario(_sample_inputs(), 0, 0)
    shocked = tester.scenario(_sample_inputs(), 20, 0)
    # Imported half of 25k = 12.5k goes up 20% = +2.5k per unit
    assert shocked.adjusted_cogs == pytest.approx(27_500, rel=1e-6)
    assert shocked.monthly_profit < base.monthly_profit


def test_demand_shock_halves_volume():
    tester = BusinessStressTester()
    s = tester.scenario(_sample_inputs(), 0, -20)
    assert s.adjusted_units == pytest.approx(400, rel=1e-6)


def test_run_all_scenarios():
    tester = BusinessStressTester()
    results = tester.run_scenarios(_sample_inputs())
    assert len(results) == 8
    names = {r.name for r in results}
    assert "Baseline" in names
    assert "FX +20%, Demand -20%" in names


def test_margin_of_safety():
    tester = BusinessStressTester()
    s = tester.scenario(_sample_inputs())
    # Units 500 vs break-even 520 -> negative margin of safety (loss-making)
    assert s.margin_of_safety_pct < 0