"""Paths and settings. Everything can be overridden with environment variables."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"
MAPPINGS_DIR = ROOT / "mappings"
DATA_DIR = Path(os.getenv("DQDE_DATA_DIR", ROOT / "data"))
REPORTS_DIR = Path(os.getenv("DQDE_REPORTS_DIR", ROOT / "reports"))

# Two separate databases, as in production: the source system and the cloud database (warehouse).
# The engine never joins across them; it runs each side's aggregate where the data lives and compares results.
SOURCE_DB = Path(os.getenv("DQDE_SOURCE_DB", DATA_DIR / "source_billing.db"))
TARGET_DB = Path(os.getenv("DQDE_TARGET_DB", DATA_DIR / "warehouse.db"))

BUSINESS_DATES = [f"2026-11-{d:02d}" for d in range(10, 17)]   # one week of synthetic loads

BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "")             # your Bedrock model or inference profile id
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

KEY_SAMPLE_LIMIT = 1000        # max key exceptions stored per check and partition
LOW_CARDINALITY = 25           # attributes with at most this many values are used to localize mismatches


def llm_backend() -> str:
    """'bedrock' when explicitly enabled, otherwise the deterministic offline planner."""
    return os.getenv("DQDE_LLM_BACKEND", "offline")
