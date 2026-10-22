# VIDA SQLite to PostgreSQL: safe cutover checklist

Status: PREPARATION ONLY. Do not deploy this branch or set VIDA_PERSISTENCE_BACKEND=postgres yet.

## Current architecture
- app/config.py defaults VIDA_PERSISTENCE_BACKEND to sqlite; VIDA_DATABASE_URL is the core Postgres DSN.
- app/persistence.py explicitly marks the PostgreSQL provider pending and fail-closed.
- Some Whop flows independently use DATABASE_URL. Do not conflate the two DSNs.
- Existing Supabase schemas vida_core and vida_billing contain data; never reset them.

## Gate A: capture source SQLite safely
- Identify all SQLite file paths from runtime configuration and the corresponding mounted disks or local machines.
- Take an application-consistent backup using Python sqlite3.Connection.backup to a separate secure location, never by copying a live WAL database file alone.
- Store backups outside Git, with restricted access; log only filename, size, checksum, schema versions and per-table counts.
- Verify integrity_check on each backup; preserve source unchanged. Do not claim completion until actual backups are retrieved and verified.

## Gate B: parity matrix
- Enumerate every SQLite domain, table, PK/FK, unique index, default, nullable field and serialization format.
- Map each source table to a target vida_core table and record explicit transformations.
- Identify PostgreSQL providers and missing repository methods for equipment, loads, bills, integrations and market.
- Treat missing mappings and unsupported operations as blockers, not silent skips.

## Gate C: isolated trial
- Use an isolated PostgreSQL test database/schema, never production billing tables.
- Run deterministic migration with idempotent upserts and transaction boundaries.
- Compare exact row counts, PK sets, foreign keys, sampled content hashes, timestamps and JSON payloads.
- Run application tests for login, Whop subscription/webhook, project creation/retrieval and engineering records.
- Test rollback to SQLite with the original backup; do not run a dual-write cutover without reconciliation.

## Gate D: production approval
- Confirm verified backups, parity report, integration tests and rollback plan.
- Schedule a write-freeze and a final incremental copy if source writes continue.
- Only then change Render variables in a separately approved production deployment.
- Never put database credentials, tokens, user records or backup contents in GitHub.
