"""Tests for CBUClient using mocked HTTP responses."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.data_pipeline.cbu_client import CBUClient, CBUClientError


def test_fetch_rates_returns_filtered_records(sample_cbu_records):
    mock_resp = MagicMock()
    mock_resp.json.return_value = sample_cbu_records
    mock_resp.raise_for_status.return_value = None

    with patch.object(
        CBUClient, "_request_with_retry", return_value=sample_cbu_records
    ):
        client = CBUClient()
        records = client.fetch_rates()

    assert len(records) == 3
    assert {r["Ccy"] for r in records} == {"USD", "EUR", "RUB"}


def test_fetch_rates_raises_on_non_list_response():
    with patch.object(
        CBUClient, "_request_with_retry", return_value={"error": "bad"}
    ):
        client = CBUClient()
        with pytest.raises(CBUClientError, match="Expected JSON list"):
            client.fetch_rates()


def test_fetch_rates_raises_when_no_target_currencies():
    other = [{
        "Ccy": "GBP",
        "Rate": "16000.0",
        "Nominal": "1",
        "Date": "25.07.2025",
    }]
    with patch.object(CBUClient, "_request_with_retry", return_value=other):
        client = CBUClient()
        with pytest.raises(CBUClientError, match="No valid records"):
            client.fetch_rates()