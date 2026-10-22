# VIDA greenfield engineering PostgreSQL cutover

Decision (2026-10-22): No legacy engineering projects to migrate. Start engineering records from zero. Preserve ALL existing billing, Whop, OAuth and Supabase data.

## Existing verified facts
- Supabase project vida-energysystems-production already contains vida_core tables and private vida_billing tables.
- app/config.py defaults VIDA_PERSISTENCE_BACKEND=sqlite and reads VIDA_DATABASE_URL for core.
- Whop uses DATABASE_URL separately. Do not change that variable or billing tables.
- app/persistence.py currently reports POSTGRES_PROVIDER_PENDING_PHASE_D and blocks SQLite store use if backend is switched. Never flip Render environment until implementation and tests pass.

## Engineering implementation order
1. Implement PostgreSQL repository adapters for equipment, loads, bills, integrations and market using existing vida_core schema. Preserve the public API contracts and authorization.
2. Add isolated tests: create/read/update/list, transactions/rollback, constraints, concurrent writes, and no SQLite fallback on PostgreSQL failure.
3. Verify project engineering flows: technical intake, integration_project_draft, digital_project_twin_revision, engineering_report_revision and their audit records.
4. Test authentication and Whop entitlement in staging, using the existing production billing integration read-only or mocked; do not write synthetic subscription events to production.
5. Run migrations/checks in an isolated staging database, compare expected schema, confirm role grants, and verify empty engineering business tables before seed.
6. Test rollback and record passing CI results. Require separate approval for Render production cutover.

## Strict safety constraints
- Do not drop, truncate, recreate, or reset vida_billing or vida_core production tables.
- Do not move or import legacy SQLite records; none are required by user.
- Do not deploy this branch automatically to production or modify production DATABASE_URL, VIDA_DATABASE_URL, VIDA_PERSISTENCE_BACKEND, or OAuth secrets.
- Do not claim production-ready before PostgreSQL provider and full integration tests pass.
