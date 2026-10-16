# Stage C — SolarSanj Integration

Date: 2026-10-03
Repository: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`

## Architecture

```text
SolarSanj
↓
HMAC-secured webhook
↓
Vida Incoming Requests
↓
Validation + readiness assessment
↓
Idempotent inbox
↓
ProjectIntakeDraft
↓
Future Engineering Project / DesignRequirements
```

Vida does not force incomplete intake data into a fully-engineered `DesignRequirements` object.

## Canonical IncomingRequest

Stored fields include:

- source
- source_request_id
- correlation_id
- customer
- site
- loads
- bill
- requirements
- equipment_preferences
- attachments
- status
- engineering_readiness
- blockers
- received_at
- raw_payload_hash
- canonical payload hash
- optional project_id

Source is pinned by the route as `SOLARSANJ`; callers cannot spoof it in the JSON body.
## Webhook Security

Endpoint:

`POST /v1/integrations/solarsanj/requests`

Headers:

- `X-Vida-Timestamp`
- `X-Vida-Signature`

Signature:

`HMAC-SHA256(secret, timestamp + "." + raw_body)`

Accepted signature forms:

- raw 64-character hex
- `sha256=<hex>`

Security behavior:

- secret only from `VIDA_SOLARSANJ_WEBHOOK_SECRET`
- configurable replay window via `VIDA_WEBHOOK_MAX_SKEW_SECONDS`
- constant-time signature comparison
- explicit 401 on bad/missing/stale signature
- explicit 503 when webhook secret is not configured
- request body size bounded by `VIDA_INTEGRATION_MAX_BODY_BYTES`
- exact webhook POST path bypasses global Bearer middleware because it has its own HMAC authentication
- inbox/detail/convert APIs remain protected by the ordinary VIDA bearer policy when configured

Webhook secrets are never stored in SQLite.
## Idempotency

Unique key:

`(source, source_request_id)`

Behavior:

- same canonical payload -> existing request returned with `idempotent_replay=true`
- same source_request_id with different canonical payload -> `IDEMPOTENCY_CONFLICT`
- JSON whitespace/key order changes do not create a second request
- raw body SHA-256 is stored for audit
- semantic canonical payload SHA-256 is used for retry identity

## Engineering Readiness

Statuses:

- READY_FOR_ENGINEERING
- NEEDS_INFORMATION
- INVALID

Current intake blockers include:

- LOADS_OR_BILL_REQUIRED
- REQUIREMENTS_MISSING

Conversion adds exact blockers for unresolved:

- load quantity
- load name
- load power
- load catalog revision
- missing catalog records
- equipment preference revision/catalog resolution
- non-canonical bill payloads

Missing information is not silently defaulted.
## Project Mapping

Conversion endpoint:

`POST /v1/integrations/requests/{request_id}/convert`

Output:

`ProjectIntakeDraft`

Mapped data:

- customer
- site
- ProjectLoadInstance records
- optional canonical BillRecord snapshot
- raw requirements
- revision-pinned equipment preferences
- unresolved equipment preferences
- blockers
- engineering readiness
- stable project_id

Catalog-backed load/equipment selections require explicit revision pinning.

Custom loads require explicit count/name/power.

Repeated conversion returns the already persisted project draft.

The draft is a pre-engineering intake record. It intentionally does not invent module/inverter/evidence data required by `DesignRequirements`.

## Inbox API

- GET `/v1/integrations/requests`
- GET `/v1/integrations/requests/{request_id}`
- POST `/v1/integrations/requests/{request_id}/convert`
- GET `/v1/integrations/requests/{request_id}/project-draft`

Inbox filters include source/status/pagination.

SolarSanj records carry the explicit source badge `SOLARSANJ`.
## Storage

Separate local SQLite store:

`data/integrations.sqlite3`

Tables:

- integration_schema_version
- integration_request
- integration_project_draft

No Production DB mutation was performed.

## Focused Tests

Coverage:

- valid HMAC
- invalid HMAC
- stale timestamp
- explicit readiness blockers
- semantic idempotent retry
- idempotency conflict
- revision-pinned load/equipment conversion
- repeat project conversion
- webhook HMAC bypass with global bearer enabled
- inbox remains bearer-protected
- missing webhook secret -> 503

Focused result:

**8 passed, 0 failed, 1 known warning**

## Known Limitations

- no SolarSanj production credential is configured in source control
- no automatic attachment download/storage
- no automatic bill-file parsing from attachment references yet
- no full Project/CRM database beyond ProjectIntakeDraft
- no outbound callback to SolarSanj
- no queue/retry worker
- no distributed idempotency store; current implementation is local SQLite
