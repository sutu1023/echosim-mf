import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from echosim.backup import copy_verified
from echosim.db import initialize


def cli(command, source, target):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "echosim.backup",
            command,
            "--output",
            str(target),
            *(["--source", str(source)] if command == "restore" else []),
        ],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "backend"),
            "ECHOSIM_DB_PATH": str(source),
        },
    )


def test_online_backup_and_isolated_restore_include_wal(tmp_path):
    source = tmp_path / "live.sqlite3"
    archive = tmp_path / "private" / "backup.sqlite3"
    restored = tmp_path / "review" / "copy.sqlite3"
    initialize(source)
    raw = b"%PDF-1.7\nfixture bytes\n"
    with closing(sqlite3.connect(source)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO projects(id,name) VALUES ('wuhan','武大验证')")
        writer.execute(
            """INSERT INTO documents(id,project_id,filename,sha256,page_count,byte_count,original)
            VALUES ('pdf','wuhan','武大材料.pdf',?,1,?,?)""",
            (hashlib.sha256(raw).hexdigest(), len(raw), raw),
        )
        writer.commit()
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("INSERT INTO projects(id,name) VALUES ('later','仍在事务中')")
        assert Path(str(source) + "-wal").stat().st_size > 0
        made = cli("backup", source, archive)
        assert made.returncode == 0, made.stderr
        details = json.loads(made.stdout)
        assert details["sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
        assert (
            details["integrity_check"] == "ok"
            and details["foreign_key_violations"] == 0
        )
        writer.commit()
    result = cli("restore", archive, restored)
    assert result.returncode == 0, result.stderr
    assert restored.stat().st_mode & 0o077 == 0
    with closing(sqlite3.connect(restored)) as copy:
        assert copy.execute("SELECT id FROM projects").fetchall() == [("wuhan",)]
        assert (
            copy.execute("SELECT original FROM documents WHERE id='pdf'").fetchone()[0]
            == raw
        )
        copy.execute("UPDATE projects SET name='隔离副本' WHERE id='wuhan'")
        copy.commit()
    with closing(sqlite3.connect(source)) as original:
        assert (
            original.execute("SELECT name FROM projects WHERE id='wuhan'").fetchone()[0]
            == "武大验证"
        )
        assert original.execute("SELECT count(*) FROM projects").fetchone()[0] == 2
    before = restored.read_bytes()
    assert cli("restore", archive, restored).returncode == 1
    assert restored.read_bytes() == before


def test_snapshot_failure_and_competing_publication(tmp_path):
    source = tmp_path / "source.db"
    target = tmp_path / "output.db"
    assert cli("restore", source, target).returncode == 1
    assert not source.exists() and not target.exists()
    source.write_bytes(b"invalid SQLite")
    assert cli("restore", source, target).returncode == 1 and not target.exists()
    source.unlink()
    initialize(source)
    with closing(sqlite3.connect(source)) as conn:
        conn.execute(
            "INSERT INTO document_pages VALUES('missing',1,'broken reference')"
        )
        conn.commit()
    failed = cli("backup", source, target)
    assert failed.returncode == 1 and "外键" in failed.stderr and not target.exists()
    with closing(sqlite3.connect(source)) as conn:
        conn.execute("DELETE FROM document_pages")
        conn.commit()

    def compete(_):
        try:
            return copy_verified(source, target)["integrity_check"]
        except FileExistsError:
            return "exists"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(compete, range(2))) == ["exists", "ok"]
    assert not list(tmp_path.glob(".echosim-copy-*"))
