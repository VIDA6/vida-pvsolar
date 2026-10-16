# D1 A01-A04 Decision Worksheet — 2026-10-12

Status: decisions required; documentation only.
Related record: VIDA-W2-BD-ADR-APPROVAL-2026-10-09.

## A01 — Canonical project ownership
Current source proves tenant/project grants, not canonical ownership. No canonical owner resolver was verified.

Choices:
- A: Identify an existing authoritative project repository/service and its owner lookup contract. Preferred first step.
- B: If a documented search proves none exists, separately approve an additive owner relation in the existing Project Delivery store, with globally unique project identity, insert-once behavior, a named accountable writer, and a read-only collision scan before any migration.
- C: Defer; owner-dependent discovery remains UNAVAILABLE: OWNERSHIP_UNVERIFIED.

Recommended: investigate A first; consider B only after evidence and explicit approval.

## A02 — Single owner, sharing and transfer
Recorded v1 direction is one owner, no sharing, no transfer. Handling of pre-existing relationships is not defined.

Choices:
- A: Deny sharing/transfers in v1; manually review legacy conflicts. Recommended.
- B: Approve a separate policy and event-history contract before supporting sharing or transfers.
- C: Defer and keep affected records unavailable.

Decision needed: select a choice and identify who adjudicates legacy conflicts.

## A03 — Historical access
Current grant checks do not prove ownership at the historical record's effective time.

Choices:
- A: Require authentic ownership attestation effective at record time plus existing permission gates. Unknown, conflicting, revoked or unverifiable history fails closed. Recommended.
- B: Define a separate, explicit historical-eligibility policy and its evidence, revocation and audit semantics.
- C: Defer historical retrieval; unattested records remain unavailable.

No inferred proof, backdating or guessed legacy backfill.

## A04 — Trusted attestation writer
The named writer, trust/issuer governance and audit contract are not established.

Choices:
- A: Designate one accountable policy owner and a single authorized service writer; define signer/issuer, roles, audit fields, append-only behavior and conflict handling before implementation. Recommended.
- B: Defer attestations and keep ownership-dependent discovery unavailable.
- C: Propose a separate governance model with equivalent provenance controls.

Do not put credentials or private keys in this document.

## Invariants
1. Grants are authorization checks, not ownership proof.
2. Never infer ownership from names, grants or neighboring domain rows.
3. Unknown/conflicting ownership must not reveal foreign IDs, counts, payloads or existence.
4. No application/schema changes until the missing decisions are recorded.
5. The focused 96-pass run covers its selected test modules only; it does not prove A01-A04 are implemented.
6. D1 remains not ready for final security acceptance while these contracts are unresolved.

## Decision record template
- A01: A/B/C; canonical source or fallback decision:
- A02: A/B/C; legacy conflict adjudicator:
- A03: A/B/C:
- A04: A/B/C; accountable policy owner:
- Explicit authorization for implementation after decisions: yes/no

This worksheet does not authorize production changes, migrations, D2, deployment, push, merge or publication.
