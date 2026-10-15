from __future__ import annotations

import argparse
import json

from app.postgres import apply_migrations, migration_plan, postgres_health


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Vida PVSolar explicit PostgreSQL migration utility."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", action="store_true", help="Print immutable migration plan only.")
    group.add_argument("--health", action="store_true", help="Probe configured PostgreSQL backend.")
    group.add_argument("--apply", action="store_true", help="Apply pending migrations transactionally.")
    args = parser.parse_args()

    if args.plan:
        print(json.dumps({"migrations": migration_plan()}, indent=2))
        return 0
    if args.health:
        payload = postgres_health()
        print(json.dumps(payload, indent=2))
        return 0 if payload.get("state") in {"READY", "NOT_SELECTED"} else 1

    result = apply_migrations()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
