"""CLI entry point for macro indicator ingest (SIAT)."""

from __future__ import annotations

import logging
import sys

from src.config import DB_PATH
from src.data_pipeline.siat_client import CURATED_INDICATORS, SIATClient
from src.data_pipeline.storage import FXStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("qarorlab.macro")


def main() -> int:
    client = SIATClient()
    storage = FXStorage(db_path=DB_PATH)

    total_inserted = 0
    for key, meta in CURATED_INDICATORS.items():
        logger.info("Fetching %s (table %s)...", key, meta["id"])
        observations = client.parse_table(
            table_id=meta["id"],
            indicator_key=key,
            unit=meta["unit"],
            is_cumulative=meta.get("is_cumulative", False),
        )
        inserted = storage.upsert_macro(observations)
        total_inserted += inserted

    logger.info("Macro ingest complete. Total new rows: %d", total_inserted)
    return 0


if __name__ == "__main__":
    sys.exit(main())