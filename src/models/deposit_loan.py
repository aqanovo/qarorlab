"""UZS vs USD deposit & loan comparator.

Key question: if a UZS deposit pays r_uzs and a USD deposit pays r_usd,
how much must UZS depreciate for the UZS deposit to win?
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DepositComparison:
    """Result of comparing a UZS deposit vs a USD deposit."""

    principal_uzs: float
    uzs_rate_pct: float
    usd_rate_pct: float
    horizon_months: int
    expected_uzs_depreciation_pct: float
    breakeven_depreciation_pct: float
    uzs_final_uzs: float
    usd_final_uzs_at_expected: float
    usd_final_uzs_at_breakeven: float
    winner_at_expected: str  # "UZS" or "USD"


@dataclass
class LoanComparison:
    """Effective annual cost of a UZS loan vs a USD loan."""

    principal_uzs: float
    uzs_nominal_rate_pct: float
    usd_nominal_rate_pct: float
    horizon_months: int
    expected_uzs_depreciation_pct: float
    uzs_effective_cost_pct: float
    usd_effective_cost_pct: float
    cheaper_option: str  # "UZS" or "USD"


def _compound(principal: float, annual_rate_pct: float, months: int) -> float:
    """Compound interest: P * (1 + r)^(months/12)."""
    r = annual_rate_pct / 100.0
    return principal * (1 + r) ** (months / 12.0)


class DepositComparator:
    """Compares a UZS deposit against a USD deposit."""

    def compare(
        self,
        principal_uzs: float,
        uzs_rate_pct: float,
        usd_rate_pct: float,
        horizon_months: int,
        expected_uzs_depreciation_pct: float,
    ) -> DepositComparison:
        if principal_uzs <= 0:
            raise ValueError("principal_uzs must be positive")
        if horizon_months <= 0:
            raise ValueError("horizon_months must be positive")

        uzs_final = _compound(principal_uzs, uzs_rate_pct, horizon_months)

        # USD deposit: convert to USD at t=0, compound, convert back at t=T
        # Assume spot = 1 UZS per UZS (units cancel); depreciation d means
        # 1 USD will cost (1 + d) times more UZS at maturity.
        usd_growth = (1 + usd_rate_pct / 100.0) ** (horizon_months / 12.0)
        uzs_growth = (1 + uzs_rate_pct / 100.0) ** (horizon_months / 12.0)

        # Breakeven depreciation: UZS growth = USD growth * (1 + d)
        breakeven_dep = (uzs_growth / usd_growth) - 1.0

        d_expected = expected_uzs_depreciation_pct / 100.0
        usd_final_at_expected = principal_uzs * usd_growth * (1 + d_expected)
        usd_final_at_breakeven = principal_uzs * usd_growth * (1 + breakeven_dep)

        winner = "UZS" if uzs_final >= usd_final_at_expected else "USD"

        return DepositComparison(
            principal_uzs=principal_uzs,
            uzs_rate_pct=uzs_rate_pct,
            usd_rate_pct=usd_rate_pct,
            horizon_months=horizon_months,
            expected_uzs_depreciation_pct=expected_uzs_depreciation_pct,
            breakeven_depreciation_pct=breakeven_dep * 100,
            uzs_final_uzs=uzs_final,
            usd_final_uzs_at_expected=usd_final_at_expected,
            usd_final_uzs_at_breakeven=usd_final_at_breakeven,
            winner_at_expected=winner,
        )


class LoanComparator:
    """Compares a UZS loan against a USD loan from a UZS borrower's perspective."""

    def compare(
        self,
        principal_uzs: float,
        uzs_nominal_rate_pct: float,
        usd_nominal_rate_pct: float,
        horizon_months: int,
        expected_uzs_depreciation_pct: float,
    ) -> LoanComparison:
        if principal_uzs <= 0:
            raise ValueError("principal_uzs must be positive")

        # Effective UZS cost = nominal rate
        uzs_cost = uzs_nominal_rate_pct

        # Effective UZS cost of a USD loan = (1 + r_usd) * (1 + d) - 1
        r_usd = usd_nominal_rate_pct / 100.0
        d = expected_uzs_depreciation_pct / 100.0
        usd_cost = ((1 + r_usd) * (1 + d) - 1) * 100.0

        cheaper = "UZS" if uzs_cost <= usd_cost else "USD"

        return LoanComparison(
            principal_uzs=principal_uzs,
            uzs_nominal_rate_pct=uzs_nominal_rate_pct,
            usd_nominal_rate_pct=usd_nominal_rate_pct,
            horizon_months=horizon_months,
            expected_uzs_depreciation_pct=expected_uzs_depreciation_pct,
            uzs_effective_cost_pct=uzs_cost,
            usd_effective_cost_pct=usd_cost,
            cheaper_option=cheaper,
        )