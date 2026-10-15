# Vida PVSolar Implementation Phases A-H

Date: 2026-10-03

This is the authoritative implementation order after RC2 re-audit.

## PHASE A — Repository Truth Audit
Establish canonical Git branch/commit, remote divergence, PR/CI state, Render branch/deploy truth, runtime version and release boundaries.

## PHASE A2 — Full File / Source Forensic Triage
Inventory canonical tracked files and all non-canonical source/reference trees; hash and classify duplicates, binaries, nested repositories/worktrees, archives, plugin bundles, provenance, licenses and source reuse boundaries.

## PHASE B — Release Integrity Fix
Make release provenance cryptographically and operationally tied to the exact source commit/build. Embed and report Git SHA/build identity, verify artifact SHA, synchronize generated release evidence, and prevent a package/deployment from claiming a commit it does not run.

## PHASE C — Production Persistence
Introduce a repository/storage abstraction, transaction boundaries, health/readiness semantics, migration interfaces and provider-neutral persistence contracts. Remove runtime dependence on ad-hoc direct SQLite connection behavior.

## PHASE D — PostgreSQL / Storage Architecture
Implement PostgreSQL provider(s), schemas/migrations, SQLite→PostgreSQL parity tests, JSONB/numeric/timestamptz mappings, constraints/indexes, backup/restore expectations, and Supabase-compatible explicit grants/RLS boundaries.

## PHASE E — OAuth / RBAC / MCP Security
Implement deny-by-default production identity and authorization: OAuth2/OIDC token verification, JWKS/issuer/audience validation, roles/scopes, route/tool authorization, MCP policy enforcement, audit events, and negative security tests. Preserve exact HMAC service-webhook boundaries.

## PHASE F — Pars-Tida Integration Unification
Retain one canonical Pars/SolarSanj Integration Core, one HMAC implementation, one inbox/project-draft path, explicit legacy payload compatibility/versioning, deterministic idempotency, and remove stale duplicate source-of-truth paths after verified cleanup.

## PHASE G — Plugin / Backend Sync
Bind the canonical Vida plugin 1.0.4 capability language to backend runtime truth and backend commit compatibility. Preserve the verified 159-skill / 230-file baseline unless explicitly superseded.

## PHASE H — 3D / Shading / Bifacial
Implement validated 3D scene/layout/shading plus tracker/bifacial energy paths: geometry/mesh contracts, obstacle and terrain shading, tracker kinematics/backtracking, front/rear irradiance and validation against trusted references.

## Current truth after implementation checkpoints
- A: completed locally; Git/PR/CI/Render divergence explicitly recorded.
- A2: completed locally at forensic-triage level; non-canonical source trees and residues classified without destructive cleanup.
- B: IMPLEMENTED locally; build/runtime/release provenance and live-commit mismatch verification are operational. Production deployment remains separate.
- C: IMPLEMENTED provider/readiness foundation; all active SQLite domains share the persistence boundary and durability/restart tests. Durable production storage still depends on D/cutover.
- D: FOUNDATION operational tooling completed; Psycopg provider, generated private PostgreSQL schema, immutable migration runner, parity/security tests and CI service validation exist. Domain repositories/Supabase live cutover and RLS remain.
- E: IMPLEMENTED locally; OIDC/JWKS, RBAC, resource authorization, explicit 49-tool MCP policy, RFC 9728 metadata, HTTP 403 step-up and PKCE-S256 metadata verification exist. Production IdP verification remains.
- F: IMPLEMENTED locally; SolarSanj/current Pars Energy/legacy Pars-Tida share one HMAC/idempotency/inbox/project-draft path. Stale worktree cleanup is housekeeping only.
- G: IMPLEMENTED sync contract; plugin baseline identity is declared and exact ZIP verification is fail-closed. The available 230/159 candidate is not byte-identical to the declared historical SHA, and live backend deployment remains separate.
- H: FOUNDATION ONLY; implementation begins only after the B–G full regression checkpoint is green.
