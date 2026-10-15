# VIDA Enterprise OS — Wave 2 Engineering Intelligence Plan

Date: 2026-10-06  
Status: **PLAN_ONLY / NOT_STARTED**  
Prerequisite: Enterprise Wave 1 final validation GREEN

## 1. Purpose

Wave 2 must make Vida able to answer, with evidence:

- Where did this value come from?
- Why is this value what it is?
- What validated it?
- What evidence supports it?
- What changes if the input changes?
- What changed between revision A and revision B?
- Why was this engineering decision made?
- Can this study be reproduced?

Wave 2 must build on the existing canonical Wave 1 foundations rather than create parallel semantic universes.

## 2. Non-negotiable architecture

Reuse:

- Project truth
- EngineeringPackage
- StudyManifest
- Digital Project Twin
- Asset Registry
- KnowledgeGraph
- Controlled Change / Impact
- Requirement Traceability
- Evidence / provenance
- canonical report/CAD/VisualAsset lineage

Do not create:

- a second Project model;
- a second Digital Twin;
- a second Asset Registry;
- a second dependency graph;
- a second evidence system;
- a second auth system;
- a second persistence universe.

## 3. Wave 2 capability sequence

### W2.1 Engineering Verification Engine

Goal:
Provide a deterministic verification layer over existing engineering results without becoming a competing calculation engine.

Inputs:
- canonical engineering result;
- input/result provenance;
- validation rules;
- evidence references;
- tolerance profile;
- maturity/state.

Outputs:
- verification record;
- VERIFIED / FAILED / BLOCKED / NOT_CHECKED state;
- rule-level findings;
- evidence references;
- source result hash/revision;
- verifier version.

Rules:
- solver must never self-validate;
- NOT_CHECKED is never PASS;
- missing evidence cannot become VERIFIED;
- verifier must not rewrite the source result.

Initial test gates:
- result hash/revision binding;
- tolerance-bound deterministic verification;
- stale source rejection;
- missing evidence fail-closed;
- independent verifier identity;
- tenant/project scope.

### W2.2 Explainable Engineering

Goal:
Generate structured explanations from already-existing engineering truth and provenance.

Core explanation object should answer:
- source inputs;
- calculation/engine;
- assumptions;
- evidence;
- validation outcome;
- dependencies;
- selected alternative/rationale when explicit.

Do not:
- invent engineering rationale;
- infer human approval;
- treat LLM prose as evidence;
- mutate source calculation.

Outputs should distinguish:
- FACT
- ASSUMPTION
- DERIVED
- VALIDATED
- NOT_CHECKED
- HUMAN_DECISION

Initial test gates:
- every explanation claim traceable to canonical source;
- unknown rationale stays UNKNOWN;
- no provider/network requirement;
- deterministic structured payload before prose rendering.

### W2.3 Semantic Engineering Diff

Goal:
Compare two canonical revisions semantically rather than textually.

Compare:
- inputs;
- assumptions;
- equipment identity/revision;
- topology;
- simulation results;
- financial results;
- requirements/compliance;
- CAD/report references;
- validation states.

Output:
- ADDED / REMOVED / CHANGED / UNCHANGED;
- semantic field path;
- old/new canonical value;
- source revision/hash;
- downstream impact references from KnowledgeGraph.

Do not:
- use display text as identity;
- mark formatting changes as engineering changes;
- collapse NULL, zero, UNKNOWN or NOT_CHECKED.

Initial test gates:
- module change;
- inverter change;
- requirement change;
- report-only formatting change;
- stable identity preservation;
- selective impact propagation.

### W2.4 Project Memory

Goal:
Create a queryable, immutable historical memory of project decisions and engineering events from existing audit/revision/evidence data.

Memory is an index over canonical history, not a new truth store.

Event sources:
- project lifecycle;
- study revisions;
- controlled changes;
- evidence;
- review decisions;
- requirement/compliance revisions;
- issued artifacts;
- commissioning/handover;
- support references where relevant.

Required properties:
- timestamped;
- actor/source identified where available;
- tenant/project scoped;
- immutable event identity;
- canonical object references;
- revision/hash references.

Do not:
- synthesize missing historical events;
- infer who approved something;
- copy secrets/raw private payloads into memory.

Initial test gates:
- chronological reconstruction;
- tenant isolation;
- immutable history;
- exact canonical-reference back-links;
- no duplicate events on idempotent replay.

### W2.5 Reproduce Study

Goal:
Execute an explicit reproducibility workflow from the existing StudyManifest contract.

Phases:
1. resolve manifest and revision;
2. validate required datasets/artifacts;
3. validate hashes;
4. resolve allowed engine/dependency versions;
5. construct isolated replay request;
6. execute supported deterministic engines;
7. compare result hashes/tolerances;
8. emit ReproductionRecord.

States:
- READY
- BLOCKED_MISSING_INPUT
- BLOCKED_HASH_MISMATCH
- BLOCKED_ENGINE_UNAVAILABLE
- REPRODUCED
- REPRODUCED_WITH_TOLERANCE
- MISMATCH
- NOT_SUPPORTED

Do not:
- silently download untrusted dependencies;
- use production credentials;
- mutate the original study;
- claim reproduction for unsupported external/desktop engines.

Initial test gates:
- deterministic local study exact replay;
- missing dataset fail-closed;
- tampered dataset hash rejection;
- unavailable engine explicit block;
- tolerance-based numeric comparison;
- no secret material copied into reproduction records.

## 4. Shared Wave 2 contracts

Prefer a small shared namespace rather than five disconnected implementations.

Candidate provider-neutral records:

- EngineeringVerificationRecord
- EngineeringExplanation
- SemanticDiffRecord
- ProjectMemoryEvent / ProjectMemoryIndex
- ReproductionRecord

All records must include where applicable:

- tenant_id
- project_id
- study_id
- canonical source ID
- source revision
- source hash
- created_at
- producing engine/service version
- evidence references
- maturity/state

## 5. Persistence strategy

Reuse existing persistence infrastructure where semantically appropriate.

Preferred direction:
- revision/audit records in existing project-delivery persistence;
- no new standalone database;
- immutable revision behavior;
- tenant/project scoped reads below API level.

Do not add public mutation REST/MCP surfaces until:
- model/service tests are green;
- security tests are green;
- capability maturity is evidence-backed;
- explicit user approval is given for surface promotion.

## 6. Security

Every Wave 2 service must preserve:

- tenant isolation;
- project ownership;
- revision ownership;
- resource authorization;
- deny-by-default public/MCP exposure;
- secret-shaped metadata rejection where relevant.

LLM-generated explanation text, if later added, is presentation only and may never become engineering evidence by itself.

## 7. Capability maturity policy

Each Wave 2 capability begins as:

**FOUNDATION_ONLY**

Promotion to IMPLEMENTED requires:
- real runtime path;
- deterministic/provider-neutral core;
- focused tests green;
- security regression green;
- integration regression green;
- full suite green;
- registry/release synchronization.

No static maturity promotion based only on a design document.

## 8. Implementation order

Recommended controlled batches:

### Batch A
Engineering Verification Engine

### Batch B
Explainable Engineering over verified results

### Batch C
Semantic Engineering Diff + KnowledgeGraph impact linkage

### Batch D
Project Memory index over existing audit/revision history

### Batch E
Reproduce Study for deterministic Vida-native studies

Each batch:
1. TDD RED;
2. minimal implementation;
3. focused regression;
4. cross-feature regression;
5. security gate;
6. registry sync only after evidence;
7. continuation checkpoint.

## 9. Explicit exclusions from Wave 2 core

Do not mix into Wave 2 Engineering Intelligence:

- Stripe billing;
- subscriptions/plans;
- entitlement provider implementation;
- private provider integrations;
- native DWG implementation;
- Adobe backend API;
- production deployment;
- customer-specific data.

Billing architecture remains separate:

Vida Public
→ Identity / Account
→ Billing & Entitlement Contract
→ Payment Provider Adapter
→ Stripe

Engineering Core must not depend directly on Stripe.

## 10. Wave 2 entry gate

Wave 2 implementation may begin only after explicit user instruction.

Current state:

**PLAN PREPARED / IMPLEMENTATION STOPPED**

Exact next action after this checkpoint:
Wait for an explicit instruction selecting Wave 2 Batch A or another authorized workstream.
