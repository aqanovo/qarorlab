"""Tests for CBU record validation."""

from __future__ import annotations

from src.data_pipeline.validators import (
    filter_target_currencies,
    validate_cbu_record,
)


def test_valid_record_passes(sample_cbu_records):
    for rec in sample_cbu_records:
        assert validate_cbu_record(rec) == []


def test_missing_required_key_fails():
    rec = {"Ccy": "USD", "Rate": "12750.33", "Nominal": "1"}
    errors = validate_cbu_record(rec)
    assert any("Missing required keys" in e for e in errors)


def test_non_numeric_rate_fails():
    rec = {
        "Ccy": "USD",
        "Rate": "not-a-number",
        "Nominal": "1",
        "Date": "25.07.2025",
    }
    errors = validate_cbu_record(rec)
    assert any("Rate" in e for e in errors)


def test_negative_rate_fails():
    rec = {
        "Ccy": "USD",
        "Rate": "-5.0",
        "Nominal": "1",
        "Date": "25.07.2025",
    }
    errors = validate_cbu_record(rec)
    assert any("positive" in e for e in errors)


def test_filter_target_currencies(sample_cbu_records):
    extra = {
        "Ccy": "GBP",
        "Rate": "16000.0",
        "Nominal": "1",
        "Date": "25.07.2025",
    }
    all_recs = sample_cbu_records + [extra]
    filtered = filter_target_currencies(all_recs)
    ccys = {r["Ccy"] for r in filtered}
    assert ccys == {"USD", "EUR", "RUB"}