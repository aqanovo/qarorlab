"""Nasiya (installment plan) true-cost calculator.

Given: item price, down payment, monthly payment, number of months.
Find: the hidden monthly IRR and the equivalent APR.
"""

from __future__ import annotations

from dataclasses import dataclass

from scipy.optimize import brentq


@dataclass
class NasiyaResult:
    """Reverse-engineered cost of an installment plan."""

    item_price: float
    down_payment: float
    monthly_payment: float
    n_months: int
    total_paid: float
    financing_amount: float
    monthly_irr: float
    annual_apr_pct: float
    total_interest_paid: float
    interest_as_pct_of_price: float
    verdict: str  # "FAIR", "EXPENSIVE", "EXTREME"


class NasiyaCalculator:
    """Reverse-engineers the hidden APR of an installment plan."""

    # Rough Uzbek market benchmark: annualized APR (in UZS) of typical bank loans
    FAIR_APR_THRESHOLD = 25.0
    EXPENSIVE_APR_THRESHOLD = 45.0

    def compute(
        self,
        item_price: float,
        down_payment: float,
        monthly_payment: float,
        n_months: int,
    ) -> NasiyaResult:
        if item_price <= 0:
            raise ValueError("item_price must be positive")
        if n_months <= 0:
            raise ValueError("n_months must be positive")
        if down_payment < 0 or down_payment >= item_price:
            raise ValueError("down_payment must be in [0, item_price)")
        if monthly_payment <= 0:
            raise ValueError("monthly_payment must be positive")

        financing = item_price - down_payment
        total_paid = down_payment + monthly_payment * n_months
        total_interest = total_paid - item_price

        # IRR: solve for r such that
        #   financing = sum_{t=1..n} monthly_payment / (1 + r)^t
        # Use brentq over a wide bracket.
        def npv(r: float) -> float:
            total = 0.0
            for t in range(1, n_months + 1):
                total += monthly_payment / ((1 + r) ** t)
            return total - financing

        try:
            monthly_irr = brentq(npv, -0.99, 10.0, xtol=1e-10, maxiter=200)
        except (ValueError, RuntimeError):
            # Edge case: total payments <= financing (zero or negative interest)
            monthly_irr = 0.0

        annual_apr = ((1 + monthly_irr) ** 12 - 1) * 100.0

        if annual_apr <= self.FAIR_APR_THRESHOLD:
            verdict = "FAIR"
        elif annual_apr <= self.EXPENSIVE_APR_THRESHOLD:
            verdict = "EXPENSIVE"
        else:
            verdict = "EXTREME"

        return NasiyaResult(
            item_price=item_price,
            down_payment=down_payment,
            monthly_payment=monthly_payment,
            n_months=n_months,
            total_paid=total_paid,
            financing_amount=financing,
            monthly_irr=monthly_irr,
            annual_apr_pct=annual_apr,
            total_interest_paid=total_interest,
            interest_as_pct_of_price=(total_interest / item_price) * 100.0,
            verdict=verdict,
        )

    def compare_to_cash_investment(
        self,
        result: NasiyaResult,
        uzs_deposit_rate_pct: float,
    ) -> dict:
        """If you paid cash and invested the price in a UZS deposit instead,
        would you end up better off than taking nasiya?

        Roughly: the 'opportunity cost' of nasiya = interest paid.
        The 'opportunity benefit' of keeping cash invested = deposit interest
        on the down-payment + financing amount over the loan term.
        """
        # Simplified comparison: annualized cost vs deposit rate
        deposit_apr = uzs_deposit_rate_pct
        diff = result.annual_apr_pct - deposit_apr
        better = "CASH" if diff > 0 else "NASIYA"
        return {
            "nasiya_apr_pct": result.annual_apr_pct,
            "deposit_apr_pct": deposit_apr,
            "apr_difference": diff,
            "recommendation": better,
        }