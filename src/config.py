"""Central configuration for QarorLab."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Project root: two levels up from src/config.py
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = Path(os.getenv("QARORLAB_DATA_DIR", PROJECT_ROOT / "data"))
EXPORTS_DIR = PROJECT_ROOT / "exports"

DB_PATH = DATA_DIR / "qarorlab.db"

# CBU API
CBU_BASE_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/"
CBU_TIMEOUT_SECONDS = 15
CBU_MAX_RETRIES = 3

# Currencies we track
TARGET_CURRENCIES = ("USD", "EUR", "RUB", "CNY", "KZT")

# Schema version for future migrations
SCHEMA_VERSION = 1