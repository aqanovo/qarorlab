"""Schema validation for CBU FX records."""

from __future__ import annotations

from typing import Any

# Required keys in each CBU JSON object (per official docs)
REQUIRED_CBU_KEYS = frozenset({
    "Ccy",
    "Rate",
    "Nominal",
    "Date",
})

# Currencies we care about
TARGET_CURRENCIES = frozenset({"USD", "EUR", "RUB", "CNY", "KZT"})


def validate_cbu_record(record: dict[str, Any]) -> list[str]:
    """Return a list of validation error messages. Empty list means valid."""
    errors: list[str] = []

    missing = REQUIRED_CBU_KEYS - record.keys()
    if missing:
        errors.append(f"Missing required keys: {sorted(missing)}")
        return errors  # Cannot proceed further

    ccy = record.get("Ccy")
    if not isinstance(ccy, str) or not ccy.strip():
        errors.append(f"Invalid Ccy: {ccy!r}")

    # Rate and Nominal come as strings from CBU; must parse as positive floats
    for field in ("Rate", "Nominal"):
        raw = record.get(field)
        try:
            val = float(raw)
            if val <= 0:
                errors.append(f"{field} must be positive, got {val}")
        except (TypeError, ValueError):
            errors.append(f"{field} is not numeric: {raw!r}")

    date_str = record.get("Date")
    if not isinstance(date_str, str) or not date_str.strip():
        errors.append(f"Invalid Date: {date_str!r}")

    return errors


def filter_target_currencies(
    records: list[dict[str, Any]],
    targets: frozenset[str] = TARGET_CURRENCIES,
) -> list[dict[str, Any]]:
    """Keep only records whose Ccy is in targets."""
    return [r for r in records if r.get("Ccy") in targets]