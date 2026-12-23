"""Backfill historical CBU FX rates for the last N days."""

from __future__ import annotations

import logging
import sys
import time
from datetime import date, timedelta

from src.config import DB_PATH
from src.data_pipeline.cbu_client import CBUClient, CBUClientError
from src.data_pipeline.storage import FXStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("qarorlab.backfill")


def main(days: int = 90) -> int:
    client = CBUClient()
    storage = FXStorage(db_path=DB_PATH)
    today = date.today()
    inserted_total = 0
    skipped = 0

    for i in range(days):
        d = today - timedelta(days=i)
        try:
            records = client.fetch_rates(target_date=d)
        except CBUClientError as exc:
            logger.warning("Skip %s: %s", d.isoformat(), exc)
            skipped += 1
            continue
        inserted = storage.upsert_rates(records)
        inserted_total += inserted

        # Be polite to CBU: small sleep between requests
        time.sleep(0.2)

    logger.info(
        "Backfill done. Inserted %d new rows, skipped %d dates",
        inserted_total, skipped,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(days=90))