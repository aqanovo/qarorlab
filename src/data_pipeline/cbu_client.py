"""Client for the Central Bank of Uzbekistan open FX JSON API.

API docs: https://cbu.uz/en/arkhiv-kursov-valyut/json/
Endpoint without parameters returns the past week's rates.
Endpoint with date: .../json/all/YYYY-MM-DD/ returns all currencies for that date.
"""

from __future__ import annotations

import logging
import time
from datetime import date
from typing import Any

import requests

from src.config import (
    CBU_BASE_URL,
    CBU_MAX_RETRIES,
    CBU_TIMEOUT_SECONDS,
    TARGET_CURRENCIES,
)
from src.data_pipeline.validators import (
    filter_target_currencies,
    validate_cbu_record,
)

logger = logging.getLogger(__name__)


class CBUClientError(Exception):
    """Raised when the CBU API cannot be reached or returns unusable data."""


class CBUClient:
    """Fetches FX rates from CBU with retries and validation."""

    def __init__(
        self,
        base_url: str = CBU_BASE_URL,
        timeout: int = CBU_TIMEOUT_SECONDS,
        max_retries: int = CBU_MAX_RETRIES,
    ) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "QarorLab/1.0 (open-source economics project)",
            "Accept": "application/json",
        })

    def fetch_rates(self, target_date: date | None = None) -> list[dict[str, Any]]:
        """Fetch and validate FX records.

        If target_date is None, fetches the default endpoint (past week).
        Otherwise fetches .../all/YYYY-MM-DD/.
        Returns only records for TARGET_CURRENCIES that pass validation.
        """
        url = self._build_url(target_date)
        raw_records = self._request_with_retry(url)

        if not isinstance(raw_records, list):
            raise CBUClientError(
                f"Expected JSON list from CBU, got {type(raw_records).__name__}"
            )

        valid: list[dict[str, Any]] = []
        for rec in raw_records:
            if not isinstance(rec, dict):
                continue
            errors = validate_cbu_record(rec)
            if errors:
                logger.warning("Skipping invalid CBU record: %s", errors)
                continue
            valid.append(rec)

        filtered = filter_target_currencies(valid, TARGET_CURRENCIES)
        if not filtered:
            raise CBUClientError(
                f"No valid records for {sorted(TARGET_CURRENCIES)} "
                f"from {url}"
            )
        return filtered

    def _build_url(self, target_date: date | None) -> str:
        if target_date is None:
            return self.base_url
        return f"{self.base_url}all/{target_date.isoformat()}/"

    def _request_with_retry(self, url: str) -> Any:
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(url, timeout=self.timeout)
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as exc:
                last_exc = exc
                logger.warning(
                    "CBU request attempt %d/%d failed: %s",
                    attempt, self.max_retries, exc,
                )
                if attempt < self.max_retries:
                    time.sleep(2 ** attempt)  # exponential backoff
        raise CBUClientError(
            f"CBU request failed after {self.max_retries} attempts: {last_exc}"
        ) from last_exc