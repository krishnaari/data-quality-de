"""Connections to the source system and the target cloud database (SQLite stands in for both)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .config import SOURCE_DB, SQL_DIR, TARGET_DB


def _connect(path: Path, ddl: list[str] | None = None, create: bool = False) -> sqlite3.Connection:
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.unlink()
    elif not path.exists():
        raise FileNotFoundError(f"{path} not found. Run `dqde init` first.")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    for f in ddl or []:
        con.executescript((SQL_DIR / f).read_text())
    return con


def source(create: bool = False) -> sqlite3.Connection:
    return _connect(SOURCE_DB, ["source_system.sql"] if create else None, create)


def target(create: bool = False) -> sqlite3.Connection:
    return _connect(TARGET_DB, ["target_warehouse.sql", "validation_model.sql"] if create else None, create)


def rows(con: sqlite3.Connection, sql: str, params=()) -> list[dict]:
    return [dict(r) for r in con.execute(sql, params)]
