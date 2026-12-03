"""Make and restore consistent EchoSim SQLite snapshots without replacing an existing file."""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from .db import database_path

SIDECARS = ("-wal", "-shm", "-journal")


def require_new_target(target: Path):
    for path in [target, *(Path(str(target) + suffix) for suffix in SIDECARS)]:
        if os.path.lexists(path):
            raise FileExistsError(
                f"目标文件或 SQLite 伴随文件已存在，请使用新路径：{path.name}"
            )


def check_snapshot(db: sqlite3.Connection):
    tables = {
        row[0]
        for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")
    }
    if not {"runtime_meta", "documents", "runs", "events", "artifacts"} <= tables:
        raise ValueError("源文件缺少 EchoSim 业务表。")
    if not db.execute("SELECT 1 FROM runtime_meta WHERE name='schema'").fetchone():
        raise ValueError("源文件缺少 EchoSim 数据库版本标记。")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite 完整性校验失败。")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("SQLite 外键校验失败。")


def copy_verified(source: Path, target: Path):
    source = source.expanduser().resolve(strict=True)
    target = target.expanduser().absolute()
    require_new_target(target)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=".echosim-copy-", dir=target.parent)
    os.close(descriptor)
    temporary = Path(name)
    try:
        with (
            closing(
                sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=15)
            ) as origin,
            closing(sqlite3.connect(temporary)) as destination,
        ):
            origin.execute("PRAGMA query_only=ON")
            # The SQLite backup API incorporates committed WAL data while writers stay online.
            origin.backup(destination, pages=256, sleep=0.05)
            destination.execute("PRAGMA journal_mode=DELETE")
            check_snapshot(destination)
        with temporary.open("rb") as file:
            os.fsync(file.fileno())
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        size = temporary.stat().st_size
        require_new_target(target)
        # Hard-link publication is atomic and never replaces a path created concurrently.
        os.link(temporary, target)
        directory = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return {
            "output": str(target),
            "bytes": size,
            "sha256": digest,
            "integrity_check": "ok",
            "foreign_key_violations": 0,
        }
    finally:
        temporary.unlink(missing_ok=True)
        for suffix in SIDECARS:
            Path(str(temporary) + suffix).unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="EchoSim 在线快照与隔离恢复")
    commands = parser.add_subparsers(dest="operation", required=True)
    backup = commands.add_parser("backup", help="备份在线数据库及其材料")
    backup.add_argument(
        "--source",
        type=Path,
        default=database_path(),
        help="源库，默认使用 ECHOSIM_DB_PATH",
    )
    restore = commands.add_parser("restore", help="从备份恢复到新数据库")
    restore.add_argument(
        "--source", type=Path, required=True, help="已备份的 SQLite 文件"
    )
    for command in (backup, restore):
        command.add_argument(
            "--output", type=Path, required=True, help="新 SQLite 文件的位置"
        )
    args = parser.parse_args(argv)
    try:
        result = copy_verified(args.source, args.output)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(
            json.dumps(
                {"operation": args.operation, "status": "failed", "reason": str(exc)},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1
    print(
        json.dumps(
            {"operation": args.operation, "status": "ok", **result}, ensure_ascii=False
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
