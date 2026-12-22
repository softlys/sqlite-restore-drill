"""SQLite snapshot and recovery rehearsal for an operator's own local database."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
import time

DB = "snapshot.sqlite3"
META = "manifest.json"

def readonly(path):
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("expected an existing, nonempty database")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def validate(db, names):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("foreign key violations")
    counts = {}
    for name in sorted(names):
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", name):
            raise ValueError("expected a simple table identifier")
        exists = db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (name,))
        if not exists.fetchone():
            raise ValueError(f"missing table: {name}")
        counts[name] = db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
    return counts

def rehearse(folder):
    spec = json.loads((folder/META).read_text(encoding="utf-8"))
    if (not isinstance(spec, dict) or spec.get("version") != 1
            or not isinstance(spec.get("rows"), dict) or not spec["rows"]
            or any(type(n) is not int or n < 0 for n in spec["rows"].values())):
        raise ValueError("invalid or unsupported manifest")
    with tempfile.TemporaryDirectory() as tmp:
        restored = Path(tmp)/"restored.sqlite3"
        shutil.copyfile(folder/DB, restored)
        if digest(restored) != spec.get("sha256"):
            raise ValueError("snapshot checksum mismatch")
        with closing(readonly(restored)) as db:
            if validate(db, spec["rows"]) != spec["rows"]:
                raise ValueError("restored row counts differ")
    return spec["rows"]

def snapshot(source, folder, tables, timeout=60):
    if not tables:
        raise ValueError("choose at least one table")
    folder.mkdir(mode=0o700)
    try:
        path = folder/DB
        deadline = time.monotonic() + timeout
        def progress(status, remaining, total):
            if time.monotonic() > deadline:
                raise TimeoutError("backup timed out")
        with closing(readonly(source)) as src, closing(sqlite3.connect(path)) as dst:
            src.backup(dst, pages=128, progress=progress, sleep=0.1)
            dst.execute("PRAGMA journal_mode=DELETE").fetchone()
            rows = validate(dst, tables)
        spec = {"version":1, "sha256":digest(path), "rows":rows}
        (folder/META).write_text(json.dumps(spec, indent=2)+"\n", encoding="utf-8")
        return rehearse(folder)
    except Exception:
        # Only clean the newly created output files. Never remove an existing backup.
        for file in (META, DB, DB+"-wal", DB+"-shm", DB+"-journal"):
            (folder/file).unlink(missing_ok=True)
        folder.rmdir()
        raise

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="action", required=True)
    save = cmd.add_parser("snapshot")
    save.add_argument("database", type=Path)
    save.add_argument("output", type=Path)
    save.add_argument("--table", action="append", required=True)
    verify = cmd.add_parser("verify")
    verify.add_argument("output", type=Path)
    args = cli.parse_args(argv)
    try:
        result = snapshot(args.database,args.output,args.table) if args.action=="snapshot" else rehearse(args.output)
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps({"ok":True,"rows":result},sort_keys=True))
    return 0

if __name__=="__main__":
    sys.exit(main())

