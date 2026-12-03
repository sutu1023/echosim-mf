import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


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
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE IF NOT EXISTS runtime_meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.executescript(Path(__file__).with_name("schema.sql").read_text())
        conn.execute("INSERT OR IGNORE INTO runtime_meta VALUES ('schema', '1')")


def health_failure_reason(error: sqlite3.Error) -> str:
    # SQLite uses SQLITE_ERROR for both a missing table and a missing column.
    # The rest of its message can contain schema names or filesystem paths.
    message = str(error).casefold()
    if message.startswith("no such table:"):
        return "missing_schema_table"
    if message.startswith("no such column:"):
        return "missing_schema_column"
    return "database_query_failed"
