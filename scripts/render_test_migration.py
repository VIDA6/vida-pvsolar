"""Explicit, isolated PostgreSQL schema migration for VIDA test database only.

Dry run by default. Never runs on web requests or during service startup.
Run inside Render test service shell only after explicit approval.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import psycopg

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "app" / "sql" / "postgres"
EXPECTED_DB = "vida_postgres_test"

def schema_files():
    return sorted(MIGRATIONS.glob("*.sql"))

def validate_target(dsn: str):
    if not dsn:
        raise ValueError("TEST_DATABASE_URL missing")
    parsed = urlsplit(dsn)
    if parsed.scheme not in ("postgres", "postgresql") or parsed.path.lstrip("/") != EXPECTED_DB:
        raise ValueError("Refusing migration: target must be vida_postgres_test")
    return True

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply-schema", action="store_true")
    args = parser.parse_args()
    dsn = os.getenv("TEST_DATABASE_URL", "")
    validate_target(dsn)
    files = schema_files()
    if not files:
        raise RuntimeError("No SQL migration files")
    manifest = [{"file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
    if not args.apply_schema:
        print(json.dumps({"mode": "dry_run", "target": EXPECTED_DB, "migrations": manifest}))
        return
    # Extra safety: only the explicitly named test database is permitted.
    with psycopg.connect(dsn, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            if cur.fetchone()[0] != EXPECTED_DB:
                raise ValueError("Connected database does not match test target")
            cur.execute("CREATE SCHEMA IF NOT EXISTS vida_core")
            cur.execute("REVOKE ALL ON SCHEMA vida_core FROM PUBLIC")
            cur.execute("""CREATE TABLE IF NOT EXISTS vida_core.vida_schema_migration (
                migration_name text PRIMARY KEY, sha256 text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now())""")
            applied = []
            skipped = []
            for entry, path in zip(manifest, files):
                cur.execute("SELECT sha256 FROM vida_core.vida_schema_migration WHERE migration_name=%s", (entry["file"],))
                old = cur.fetchone()
                if old:
                    if old[0] != entry["sha256"]:
                        raise RuntimeError("Migration checksum drift: " + entry["file"])
                    skipped.append(entry["file"])
                    continue
                cur.execute(path.read_text(encoding="utf-8"), prepare=False)
                cur.execute("INSERT INTO vida_core.vida_schema_migration(migration_name,sha256) VALUES (%s,%s)", (entry["file"], entry["sha256"]))
                applied.append(entry["file"])
        conn.commit()
    print(json.dumps({"mode": "applied", "target": EXPECTED_DB, "applied": applied, "skipped": skipped}))

if __name__ == "__main__":
    main()
