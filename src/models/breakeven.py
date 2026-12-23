"""Small business break-even stress tester for Uzbekistan SMEs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class BusinessInputs:
    """Monthly cost structure for a small retail / pharmacy / service business."""

    monthly_rent_uzs: float
    monthly_utilities_uzs: float
    monthly_staff_uzs: float
    monthly_other_fixed_uzs: float
    avg_sale_price_uzs: float
    cogs_per_unit_uzs: float
    imported_share_pct: float  # 0-100, fraction of COGS that is imported
    monthly_units_sold: float


@dataclass
class StressScenario:
    """One stress scenario result."""

    name: str
    fx_shock_pct: float
    demand_shock_pct: float
    adjusted_cogs: float
    adjusted_units: float
    monthly_revenue: float
    monthly_cogs: float
    monthly_fixed: float
    monthly_profit: float
    break_even_units: float
    margin_of_safety_pct: float


class BusinessStressTester:
    """Runs break-even analysis under FX and demand shocks."""

    def _fixed_costs(self, b: BusinessInputs) -> float:
        return b.monthly_rent_uzs + b.monthly_utilities_uzs + b.monthly_staff_uzs + b.monthly_other_fixed_uzs

    def _break_even_units(self, b: BusinessInputs, cogs: float) -> float:
        contribution = b.avg_sale_price_uzs - cogs
        if contribution <= 0:
            return float("inf")
        return self._fixed_costs(b) / contribution

    def scenario(
        self,
        inputs: BusinessInputs,
        fx_shock_pct: float = 0.0,
        demand_shock_pct: float = 0.0,
        name: str = "Baseline",
    ) -> StressScenario:
        """Apply FX shock (raises imported COGS) and demand shock (moves volume)."""
        imported_cogs = inputs.cogs_per_unit_uzs * (inputs.imported_share_pct / 100.0)
        domestic_cogs = inputs.cogs_per_unit_uzs - imported_cogs
        adjusted_cogs = domestic_cogs + imported_cogs * (1 + fx_shock_pct / 100.0)

        adjusted_units = inputs.monthly_units_sold * (1 + demand_shock_pct / 100.0)
        revenue = adjusted_units * inputs.avg_sale_price_uzs
        cogs_total = adjusted_units * adjusted_cogs
        fixed = self._fixed_costs(inputs)
        profit = revenue - cogs_total - fixed

        be_units = self._break_even_units(inputs, adjusted_cogs)
        if adjusted_units > 0:
            mos = ((adjusted_units - be_units) / adjusted_units) * 100.0
        else:
            mos = float("-inf")

        return StressScenario(
            name=name,
            fx_shock_pct=fx_shock_pct,
            demand_shock_pct=demand_shock_pct,
            adjusted_cogs=adjusted_cogs,
            adjusted_units=adjusted_units,
            monthly_revenue=revenue,
            monthly_cogs=cogs_total,
            monthly_fixed=fixed,
            monthly_profit=profit,
            break_even_units=be_units,
            margin_of_safety_pct=mos,
        )

    def run_scenarios(self, inputs: BusinessInputs) -> list[StressScenario]:
        """Run a standard suite of scenarios."""
        return [
            self.scenario(inputs, 0, 0, "Baseline"),
            self.scenario(inputs, 10, 0, "FX +10%"),
            self.scenario(inputs, 20, 0, "FX +20%"),
            self.scenario(inputs, 30, 0, "FX +30%"),
            self.scenario(inputs, 20, -10, "FX +20%, Demand -10%"),
            self.scenario(inputs, 20, -20, "FX +20%, Demand -20%"),
            self.scenario(inputs, 30, -20, "FX +30%, Demand -20%"),
            self.scenario(inputs, 0, -10, "Demand -10%"),
        ]