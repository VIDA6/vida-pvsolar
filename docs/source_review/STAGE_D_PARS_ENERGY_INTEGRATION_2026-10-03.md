# Stage D — Pars Energy Integration

Date: 2026-10-03
Repository: `D:\vida-pvsolar`
Branch: `vida-v1.1.0-rc2-hardening`

## Role Separation

```text
pars-energy.com
= Corporate Website / Lead Intake

SolarSanj
= Technical Intake / Calculator

Vida
= Engineering System of Record
```

Pars Energy reuses the Stage C Integration Core. No second webhook-security, inbox, idempotency or project-conversion implementation was created.

## Endpoint

`POST /v1/integrations/pars-energy/requests`

Source is route-pinned as:

`PARS_ENERGY`

The endpoint uses the same canonical `IncomingRequestPayload` and HMAC verification pipeline as SolarSanj, with a distinct environment secret:

`VIDA_PARS_ENERGY_WEBHOOK_SECRET`
## Cross-System Correlation

`correlation_id` is preserved through the canonical request and ProjectIntakeDraft.

Supported chain:

```text
Pars Energy Lead
↓ correlation_id
SolarSanj Technical Intake
↓ correlation_id
Vida Incoming Request
↓
Vida ProjectIntakeDraft
```

Idempotency remains scoped by:

`(source, source_request_id)`

Therefore the same source_request_id may legally exist once for PARS_ENERGY and once for SOLARSANJ without collision.

## Engineering Readiness

A corporate lead may legitimately arrive before technical data is complete.

Such a request is stored as:

`NEEDS_INFORMATION`

with explicit blockers such as:

- LOADS_OR_BILL_REQUIRED
- REQUIREMENTS_MISSING

It is not rejected merely for being an early-stage corporate lead.

When explicit load and requirements data are supplied, the shared conversion path can produce a READY_FOR_ENGINEERING ProjectIntakeDraft.
## CRM Foundation

Typed contracts exist for:

- Lead
- Customer
- Company
- Opportunity
- ProjectReference
- FollowUp
- Ticket

Capability status remains:

`FOUNDATION_ONLY`

because there is currently no operational:

- CRM persistence
- pipeline automation
- assignment workflow
- follow-up scheduler
- ticket workflow engine
- outbound notification service
- third-party CRM synchronization

The contracts provide a shared future vocabulary without falsely claiming an operational CRM.

## Security

Pars Energy inherits the same Stage C controls:

- HMAC-SHA256 over timestamp + raw body
- replay skew limit
- constant-time compare
- body-size limit
- webhook secret from environment only
- webhook bypasses global Bearer only on the exact POST route
- all other integration APIs remain Bearer-protected when configured

No secret is stored in SQLite or source control.

## Focused Tests

Coverage:

- HMAC-authenticated PARS_ENERGY webhook
- source badge and correlation preservation
- idempotent replay
- inbox source filter
- same source_request_id across different sources
- READY_FOR_ENGINEERING custom-load conversion
- explicit bad-signature rejection
- CRM foundation contract validation

Focused result:

**5 passed, 0 failed, 1 known warning**
