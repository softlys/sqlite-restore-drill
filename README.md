# SQLite Restore Drill

[![Restore](https://github.com/softlys/sqlite-restore-drill/actions/workflows/check.yml/badge.svg)](https://github.com/softlys/sqlite-restore-drill/actions/workflows/check.yml)

A Python CLI for small services that keep state in SQLite. Capture committed data from a running database, then check whether the saved file can be opened in an isolated directory without access to the original database or its write-ahead log.

## Five-minute recovery rehearsal

Use Python 3.10 or later. No third-party dependencies.

```sh
python examples/demo.py
python drill.py snapshot demo.db backups --table jobs --table attempts
python drill.py verify backups
```

The example creates a synthetic job queue. The last two commands both return:

```json
{"ok": true, "rows": {"attempts": 3, "jobs": 2}}
```

Both the demo and the snapshot require a fresh destination. Choose a timestamped directory for each run. You can run `verify` repeatedly. It reports JSON on stdout and exits 0 on success. A failed check writes an error on stderr and exits 1. Invalid command syntax exits 2.

## What happens during a run

1. Open a single source database in read-only mode. Use the SQLite backup API in 128-page steps with a 60-second progress deadline. The source may have an open writer.
2. Check database integrity and foreign keys. Count the requested tables in the snapshot so that later commits in the live application cannot skew the result.
3. Save a SHA-256 digest and expected row counts in `manifest.json`, alongside `snapshot.sqlite3`.
4. Copy only the snapshot file to a temporary directory, verify its digest and repeat the database checks there. The copy is discarded at the end. Verification never replaces a live database.

## Boundaries

Keep the output directory private. It contains a complete, unencrypted copy of the database. A local checksum can identify accidental changes but does not authenticate a manifest. Use only your own trusted snapshots. The operation needs free space for both the snapshot and the temporary copy. Table selection uses simple identifiers and is case-sensitive. Full integrity checks and row counts can take time on large databases.

To practice a longer recovery, transfer a copy of the entire snapshot directory to a test host, run the verifier there, and run application-specific tests against an isolated copy. The CLI does not implement retention or failover.

## Tests

`python -m unittest -v` covers an open WAL writer with both committed and pending changes, a missing source after snapshot, later changes to the source, truncated data, altered counts, a broken foreign key, refusal to overwrite, invalid table names and timeout cleanup. The GitHub workflow also runs the CLI example on Windows and Ubuntu.

