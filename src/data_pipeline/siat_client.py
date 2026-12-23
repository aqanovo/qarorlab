"""Client for Uzbekistan Statistics Agency (SIAT) SDMX JSON API.

Correct endpoint pattern (verified):
    GET https://api.siat.stat.uz/sdmx/{id}/table/download/?download_format=json
    -> returns {"id": ..., "file": "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_{id}.json", ...}
    -> then GET the `file` URL to get the actual data JSON.

Actual data JSON shape (verified with table 522):
    [
      {
        "metadata": [ ... list of {name_*, value_*} ... ],
        "data": [
          {
            "Code": "1700",
            "Klassifikator": "O'zbekiston Respublikasi",
            "Klassifikator_ru": "Республика Узбекистан",
            "Klassifikator_en": "Republic of Uzbekistan",
            "Klassifikator_uzc": "Ўзбекистон Республикаси",
            "2017-Q1": 1288929.4,
            "2017-Q2": 1325856.9,
            ...
          },
          ...
        ]
      }
    ]

Strategy: fetch raw JSON, cache it (UTF-8), take data[0]["data"], keep
the national aggregate row (Code == "1700"), melt period columns into
normalized observations.

Known quirks:
- Quarterly/monthly FLOW indicators are cumulative within the year (Q4 = annual).
- ~0.03% of cells have unparseable period labels (Excel artefacts).
- Some names mix Cyrillic look-alike letters into Latin words.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

from src.config import DATA_DIR

logger = logging.getLogger(__name__)

SIAT_BASE = "https://api.siat.stat.uz"
SIAT_TIMEOUT = 25
SIAT_MAX_RETRIES = 3

# Verified table IDs.
# 522 = "O'rtacha hisoblangan oylik ish haqi (choraklik)" — average monthly wage, quarterly.
# Add more IDs here as you discover them.
CURATED_INDICATORS: dict[str, dict[str, Any]] = {
    "avg_wage": {
        "id": "522",
        "label": "Average monthly nominal wage",
        "unit": "UZS",
        "is_cumulative": False,
    },
}


@dataclass
class MacroObservation:
    """One normalized macro data point."""

    indicator_key: str
    period: str
    value: float
    unit: str
    source_id: str
    fetched_at: str


class SIATClient:
    """Fetches SIAT SDMX tables with retry, caching, and defensive parsing."""

    def __init__(
        self,
        base_url: str = SIAT_BASE,
        timeout: int = SIAT_TIMEOUT,
        max_retries: int = SIAT_MAX_RETRIES,
        cache_dir: Path | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.cache_dir = Path(cache_dir) if cache_dir else DATA_DIR / "siat_raw"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "QarorLab/1.0 (open-source economics project)",
            "Accept": "application/json",
        })

    def fetch_table(self, table_id: str) -> Any:
        """Fetch one SDMX table.

        Step 1: GET /sdmx/{id}/table/download/?download_format=json
                -> JSON with a "file" URL.
        Step 2: GET the "file" URL -> actual data JSON.
        """
        meta_url = (
            f"{self.base_url}/sdmx/{table_id}/table/download/"
            f"?download_format=json"
        )
        cache_path = self.cache_dir / f"table_{table_id}.json"

        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.get(meta_url, timeout=self.timeout)
                resp.raise_for_status()
                meta = resp.json()

                file_url = meta.get("file")
                if not file_url:
                    logger.error(
                        "No 'file' URL in response for table %s: %s",
                        table_id, meta,
                    )
                    return None

                data_resp = self.session.get(file_url, timeout=self.timeout)
                data_resp.raise_for_status()
                data = data_resp.json()

                cache_path.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                logger.info(
                    "Fetched SIAT table %s (%d bytes)",
                    table_id, len(data_resp.content),
                )
                return data

            except requests.RequestException as exc:
                logger.warning(
                    "SIAT table %s attempt %d/%d failed: %s",
                    table_id, attempt, self.max_retries, exc,
                )
                if attempt < self.max_retries:
                    time.sleep(2 ** attempt)

        if cache_path.exists():
            logger.warning("Using cached SIAT table %s", table_id)
            return json.loads(cache_path.read_text(encoding="utf-8"))

        logger.error("SIAT table %s unavailable and no cache", table_id)
        return None

    def parse_table(
        self,
        table_id: str,
        indicator_key: str,
        unit: str,
        is_cumulative: bool = False,
        national_code: str = "1700",
    ) -> list[MacroObservation]:
        """Parse a SIAT SDMX JSON response into normalized observations.

        Wide format: each data row has Code, Klassifikator, and period columns.
        Keep only the national row (Code == national_code), melt periods.
        """
        raw = self.fetch_table(table_id)
        if raw is None:
            return []

        # The top-level is a list with one element; that element has "data".
        if isinstance(raw, list) and raw and isinstance(raw[0], dict):
            data_rows = raw[0].get("data")
        elif isinstance(raw, dict):
            data_rows = raw.get("data")
        else:
            data_rows = None

        if not isinstance(data_rows, list) or not data_rows:
            logger.warning(
                "SIAT table %s: no 'data' list in JSON (type=%s)",
                table_id, type(raw).__name__,
            )
            return []

        now = datetime.utcnow().isoformat()
        observations: list[MacroObservation] = []

        non_period_keys = {
            "Code", "Klassifikator", "Klassifikator_ru",
            "Klassifikator_en", "Klassifikator_uzc",
            "Hudud", "Region",
        }

        for row in data_rows:
            if not isinstance(row, dict):
                continue

            row_code = str(row.get("Code", "")).strip()
            if national_code and row_code != national_code:
                continue

            for key, val in row.items():
                if key in non_period_keys:
                    continue
                if val is None or val == "":
                    continue

                period_str = str(key).strip()
                if not any(ch.isdigit() for ch in period_str):
                    continue

                try:
                    value = float(str(val).replace(",", "").replace(" ", ""))
                except (TypeError, ValueError):
                    continue

                observations.append(MacroObservation(
                    indicator_key=indicator_key,
                    period=period_str,
                    value=value,
                    unit=unit,
                    source_id=table_id,
                    fetched_at=now,
                ))

        logger.info(
            "Parsed %d observations for %s (table %s)",
            len(observations), indicator_key, table_id,
        )
        return observations