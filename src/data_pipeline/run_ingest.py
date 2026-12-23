"""CLI entry point for daily FX ingest. Called by GitHub Actions and manually."""

from __future__ import annotations

import logging
import sys

from src.config import DB_PATH, EXPORTS_DIR
from src.data_pipeline.cbu_client import CBUClient, CBUClientError
from src.data_pipeline.storage import FXStorage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("qarorlab.ingest")


def main() -> int:
    client = CBUClient()
    storage = FXStorage(db_path=DB_PATH)

    try:
        records = client.fetch_rates()
    except CBUClientError as exc:
        logger.error("Fetch failed: %s", exc)
        return 1

    inserted = storage.upsert_rates(records)
    logger.info("Inserted %d new rows", inserted)

    storage.export_snapshots(exports_dir=EXPORTS_DIR)
    logger.info("Ingest complete. DB: %s", DB_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())