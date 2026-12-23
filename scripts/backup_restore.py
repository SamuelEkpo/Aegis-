#!/usr/bin/env python3
"""SQLite backup/restore drill with integrity + checksum verify.

Usage:
  backup_restore.py backup  --db aegis.db --out backup.json
  backup_restore.py restore --in backup.json --db restored.db
  backup_restore.py verify  --in backup.json
  backup_restore.py self-test

Export is a JSON envelope {format, created_at, sha256, tables} where
sha256 covers the canonical tables payload; restore refuses a
checksum mismatch and runs PRAGMA integrity_check on the result.
Postgres/Rizzbase migration is a runbook (docs/v2/22_...), not this
script — no Rizzbase endpoints are assumed here.
"""
import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

FORMAT = "aegis-sqlite-backup-v1"


def _checksum(tables) -> str:
    return hashlib.sha256(json.dumps(
        tables, sort_keys=True, default=str).encode()).hexdigest()


def export_db(db_path) -> dict:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        names = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        tables = {}
        for name in names:
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({name})")]
            rows = [dict(r) for r in con.execute(f"SELECT * FROM {name}")]
            tables[name] = {"columns": cols, "rows": rows}
    finally:
        con.close()
    return {"format": FORMAT,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "sha256": _checksum(tables), "tables": tables}


def verify_envelope(env) -> None:
    if env.get("format") != FORMAT:
        raise ValueError("unknown backup format")
    if _checksum(env["tables"]) != env.get("sha256"):
        raise ValueError("checksum mismatch: backup is corrupt/tampered")


def import_db(env, db_path) -> dict:
    verify_envelope(env)
    if Path(db_path).exists():
        raise ValueError(f"refusing to overwrite existing {db_path}")
    con = sqlite3.connect(db_path)
    try:
        counts = {}
        for name, spec in env["tables"].items():
            cols = spec["columns"]
            con.execute(f"CREATE TABLE {name} ({', '.join(cols)})")
            if spec["rows"]:
                ph = ", ".join("?" * len(cols))
                con.executemany(
                    f"INSERT INTO {name} ({', '.join(cols)}) VALUES ({ph})",
                    [[r.get(c) for c in cols] for r in spec["rows"]])
            counts[name] = len(spec["rows"])
        con.commit()
        ok = con.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            raise ValueError(f"integrity_check failed: {ok}")
        return counts
    finally:
        con.close()


def self_test() -> int:
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "a.db", Path(td) / "b.db"
        con = sqlite3.connect(src)
        con.execute("CREATE TABLE t (id INTEGER, v TEXT)")
        con.executemany("INSERT INTO t VALUES (?,?)",
                        [(1, "alpha"), (2, "beta")])
        con.commit(); con.close()
        env = export_db(src)
        counts = import_db(env, dst)
        con = sqlite3.connect(dst)
        rows = con.execute("SELECT id, v FROM t ORDER BY id").fetchall()
        con.close()
        assert rows == [(1, "alpha"), (2, "beta")] and counts == {"t": 2}
        env["tables"]["t"]["rows"][0]["v"] = "tampered"
        try:
            verify_envelope(env)
        except ValueError:
            pass
        else:
            raise AssertionError("tamper not detected")
    print("backup/restore self-test: OK (round-trip + tamper detection)")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, args in [("backup", ["--db", "--out"]),
                       ("restore", ["--in", "--db"]),
                       ("verify", ["--in"]), ("self-test", [])]:
        sp = sub.add_parser(name)
        for a in args:
            sp.add_argument(a, required=True, dest=a.strip("-"))
    a = p.parse_args(argv)
    if a.cmd == "self-test":
        return self_test()
    if a.cmd == "backup":
        env = export_db(a.db)
        Path(a.out).write_text(json.dumps(env, default=str))
        print(f"backed up {sum(len(t['rows']) for t in env['tables'].values())} "
              f"rows, sha256={env['sha256']}")
    elif a.cmd == "verify":
        verify_envelope(json.loads(Path(getattr(a, 'in')).read_text()))
        print("checksum OK")
    elif a.cmd == "restore":
        counts = import_db(json.loads(Path(getattr(a, 'in')).read_text()), a.db)
        print(f"restored {counts}; integrity_check ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
