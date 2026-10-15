from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import postgres
from scripts.apply_postgres_schema import inspect_schema


EXPECTED_TYPES = {
    ("market_daily_snapshot", "trading_date"): "date",
    ("market_daily_snapshot", "retrieved_at"): "timestamp with time zone",
    ("market_daily_snapshot", "close"): "numeric",
    ("market_daily_snapshot", "snapshot_json"): "jsonb",
    ("integration_request", "canonical_payload_json"): "jsonb",
    ("pv_module_spec", "bifacial"): "boolean",
    ("inverter_spec", "can_supported"): "boolean",
    ("bill_field_provenance", "needs_review"): "boolean",
}


def verify() -> dict[str, object]:
    expected = inspect_schema()
    with postgres.connect_postgres() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT count(*) AS n
                FROM information_schema.tables
                WHERE table_schema = 'vida_core'
                  AND table_type = 'BASE TABLE'
                """
            )
            core_tables = int(cursor.fetchone()["n"])

            cursor.execute(
                """
                SELECT count(*) AS n
                FROM information_schema.tables
                WHERE table_schema = 'vida_api'
                  AND table_type = 'BASE TABLE'
                """
            )
            api_tables = int(cursor.fetchone()["n"])

            cursor.execute(
                """
                SELECT count(*) AS n
                FROM pg_indexes
                WHERE schemaname = 'vida_core'
                  AND indexname NOT LIKE '%_pkey'
                  AND indexname NOT LIKE '%_key'
                """
            )
            declared_indexes = int(cursor.fetchone()["n"])

            cursor.execute(
                """
                SELECT table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'vida_core'
                """
            )
            types = {
                (row["table_name"], row["column_name"]): row["data_type"]
                for row in cursor.fetchall()
            }

            cursor.execute(
                """
                SELECT migration_name, sha256
                FROM vida_core.vida_schema_migration
                WHERE migration_name = %s
                """,
                ("001_vida_core_generated.sql",),
            )
            migration = cursor.fetchone()

            cursor.execute(
                """
                SELECT
                  EXISTS (
                    SELECT 1
                    FROM pg_namespace n
                    CROSS JOIN LATERAL aclexplode(n.nspacl) acl
                    WHERE n.nspname = 'vida_core'
                      AND acl.grantee = 0
                      AND acl.privilege_type = 'USAGE'
                  ) AS public_core_usage,
                  EXISTS (
                    SELECT 1
                    FROM pg_namespace n
                    CROSS JOIN LATERAL aclexplode(n.nspacl) acl
                    WHERE n.nspname = 'vida_api'
                      AND acl.grantee = 0
                      AND acl.privilege_type = 'USAGE'
                  ) AS public_api_usage
                """
            )
            privilege = cursor.fetchone()

    if core_tables != expected["core_table_count"]:
        raise RuntimeError(
            f"POSTGRES_CORE_TABLE_COUNT_MISMATCH:{core_tables}:"
            f"{expected['core_table_count']}"
        )
    if api_tables != expected["api_table_count"]:
        raise RuntimeError(
            f"POSTGRES_API_TABLE_COUNT_MISMATCH:{api_tables}:"
            f"{expected['api_table_count']}"
        )
    if declared_indexes != expected["index_count"]:
        raise RuntimeError(
            f"POSTGRES_INDEX_COUNT_MISMATCH:{declared_indexes}:"
            f"{expected['index_count']}"
        )
    for key, expected_type in EXPECTED_TYPES.items():
        actual = types.get(key)
        if actual != expected_type:
            raise RuntimeError(
                f"POSTGRES_TYPE_MISMATCH:{key[0]}.{key[1]}:"
                f"{actual}:{expected_type}"
            )
    if migration is None:
        raise RuntimeError("POSTGRES_MIGRATION_RECORD_MISSING")
    if migration["sha256"] != expected["file_sha256"]:
        raise RuntimeError(
            "POSTGRES_MIGRATION_FILE_HASH_MISMATCH:"
            f"{migration['sha256']}:{expected['file_sha256']}"
        )
    if privilege["public_core_usage"] or privilege["public_api_usage"]:
        raise RuntimeError("POSTGRES_SCHEMA_PUBLIC_USAGE_NOT_REVOKED")

    return {
        "status": "PASS",
        "core_table_count": core_tables,
        "api_table_count": api_tables,
        "declared_index_count": declared_indexes,
        "migration_name": migration["migration_name"],
        "migration_sha256": migration["sha256"],
        "public_core_usage": bool(privilege["public_core_usage"]),
        "public_api_usage": bool(privilege["public_api_usage"]),
        "checked_types": {
            f"{table}.{column}": types[(table, column)]
            for table, column in EXPECTED_TYPES
        },
    }


def main() -> int:
    try:
        result = verify()
    except Exception as exc:
        print(json.dumps({"status": "FAIL", "reason": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
