import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .demo_quota import settle_expired


def database_path() -> Path:
    return Path(os.environ.get("ECHOSIM_DB_PATH", "data/echosim.sqlite3"))


@contextmanager
def connect(path: Path):
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        # SQLite can report BUSY immediately while a second startup also switches to WAL.
        deadline = time.monotonic() + 15
        while True:
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                break
            except sqlite3.OperationalError as exc:
                if (exc.sqlite_errorcode & 255) != sqlite3.SQLITE_BUSY or time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)
        conn.execute("CREATE TABLE IF NOT EXISTS runtime_meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.executescript(Path(__file__).with_name("schema.sql").read_text())
        conn.execute("BEGIN IMMEDIATE")
        if not any(row["name"] == "error_code" for row in conn.execute("PRAGMA table_info(runs)")):
            conn.execute("ALTER TABLE runs ADD COLUMN error_code TEXT")
        settle_expired(conn)
        conn.execute(
            """INSERT INTO runtime_meta VALUES ('schema', '2')
               ON CONFLICT(name) DO UPDATE SET value=excluded.value WHERE runtime_meta.value='1'"""
        )


def health_failure_reason(error: sqlite3.Error) -> str:
    # SQLite uses SQLITE_ERROR for both a missing table and a missing column.
    # The rest of its message can contain schema names or filesystem paths.
    message = str(error).casefold()
    if message.startswith("no such table:"):
        return "missing_schema_table"
    if message.startswith("no such column:"):
        return "missing_schema_column"
    return "database_query_failed"
