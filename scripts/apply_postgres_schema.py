from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import postgres
DEFAULT_SCHEMA = ROOT / "app" / "sql" / "postgres" / "001_vida_core_generated.sql"


def inspect_schema(path: Path = DEFAULT_SCHEMA) -> dict[str, object]:
    sql = path.read_text(encoding="utf-8")
    source_hash_match = re.search(
        r"SQLite source bundle SHA-256:\s*([0-9a-f]{64})",
        sql,
    )
    if source_hash_match is None:
        raise ValueError("POSTGRES_SCHEMA_SOURCE_HASH_MISSING")
    return {
        "path": path.relative_to(ROOT).as_posix()
        if path.is_relative_to(ROOT)
        else str(path),
        "file_sha256": hashlib.sha256(sql.encode("utf-8")).hexdigest(),
        "sqlite_source_bundle_sha256": source_hash_match.group(1),
        "core_table_count": len(
            re.findall(
                r"CREATE TABLE IF NOT EXISTS vida_core\.",
                sql,
                flags=re.IGNORECASE,
            )
        ),
        "api_table_count": len(
            re.findall(
                r"CREATE TABLE IF NOT EXISTS vida_api\.",
                sql,
                flags=re.IGNORECASE,
            )
        ),
        "index_count": len(
            re.findall(
                r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS",
                sql,
                flags=re.IGNORECASE,
            )
        ),
        "migration_drift_guard": (
            path.resolve().parent == postgres.MIGRATION_DIR.resolve()
            and any(
                item["name"] == path.name
                for item in postgres.migration_plan()
            )
        ),
        "private_core": "REVOKE ALL ON SCHEMA vida_core FROM PUBLIC;" in sql,
        "reserved_api_default_deny": (
            "REVOKE ALL ON SCHEMA vida_api FROM PUBLIC;" in sql
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Inspect or explicitly apply the generated Vida PostgreSQL schema. "
            "Default mode is offline/dry-run and never connects to a database."
        )
    )
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Apply the schema to VIDA_DATABASE_URL. Requires "
            "VIDA_PERSISTENCE_BACKEND=postgres."
        ),
    )
    args = parser.parse_args()

    summary = inspect_schema(args.schema)
    if not args.apply:
        print(json.dumps({"mode": "DRY_RUN", **summary}, indent=2))
        return 0

    canonical = postgres.MIGRATION_DIR / args.schema.name
    if args.schema.resolve() != canonical.resolve():
        raise ValueError(
            f"POSTGRES_MIGRATION_PATH_NOT_CANONICAL:{args.schema.name}"
        )
    result = postgres.apply_migrations()
    print(
        json.dumps(
            {
                "mode": "APPLIED",
                **summary,
                "database": result,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
