# Vida-native Support / Ticket Core v1

Date: 2026-10-05

## Source/reference decision

Chatwoot OSS is architecture/communication reference only.

Curated source:
- upstream: https://github.com/chatwoot/chatwoot.git
- commit: 351c96a213d6015d69efc306ad86422aee41e176
- branch: develop
- license: MIT outside enterprise/
- enterprise/ content: EXCLUDED
- Vida role: TICKETING_REFERENCE / COMMUNICATION_REFERENCE
- runtime integration: NONE
- code copied into Vida: NO

## Runtime

Primary files:
- app/platform/crm.py (canonical Ticket)
- app/platform/support.py
- app/services/support_storage.py
- app/services/support_service.py
- app/sql/support.sql
- app/config.py

Default local store:
- VIDA_SUPPORT_DB_PATH
- data/support.sqlite3

## Implemented support records

- canonical CRM-linked Ticket
- SupportMessage
- SupportInbox
- SupportTemplate
- SupportAuditEvent
- SupportSLAStatus

Ticket supports:
- customer/company/project subject links
- OPEN / IN_PROGRESS / WAITING_CUSTOMER / RESOLVED / CLOSED
- LOW / NORMAL / HIGH / URGENT priority
- WEB / EMAIL / PHONE / API / INTERNAL channel metadata
- assignment
- caller-supplied first-response and resolution deadlines

## Conversation model

SupportMessage preserves:
- ticket ID
- INBOUND / OUTBOUND / INTERNAL_NOTE direction
- channel metadata
- sender ID
- body
- timestamp

Message IDs are idempotent:
- same ID + same payload -> replay
- same ID + different payload -> conflict

OUTBOUND is only a stored conversation direction.

Vida does NOT claim:
- actual email delivery
- WhatsApp/SMS delivery
- live chat socket delivery
- Chatwoot API synchronization

## SLA evaluation

SLA evaluation is deterministic and only uses explicit caller-supplied deadlines.

States:
- NOT_CHECKED
- PENDING
- MET
- BREACHED

Vida does not invent:
- first-response target
- resolution target
- business-hours calendar
- escalation policy
- customer-tier SLA

Resolution time is the ticket update timestamp associated with an explicit RESOLVED/CLOSED transition.

## Assignment / workflow

Implemented:
- explicit assignee ID
- assignment audit
- explicit status transition
- status audit

Not implemented:
- automatic routing
- load balancing
- escalation engine
- notification engine
- queue workers

## Inbox / template

Inbox records preserve:
- name
- supported channel metadata
- active flag

Templates preserve:
- name
- body
- active flag

They are persistence/configuration records only. No connector/delivery behavior is implied.

## Audit

Ticket creation/update/assignment/status and message addition produce append-only support audit events
with actor/timestamp and before/after hashes where applicable.

## Public API boundary

Support Core v1 is internal backend runtime only.

No new public REST/MCP mutation surface is exposed in this subphase.

Existing Vida global authorization remains authoritative for any future public exposure.

## Validation

Primary tests:
- tests/test_support_core.py
- tests/test_crm_core.py

Initial focused result:
- 14 passed
- 0 failed

## Remaining boundaries

- public support REST/MCP
- channel connectors
- outbound delivery
- notification/escalation workers
- inferred SLA policy
- business-hours calendar
- record-level ACL enforcement
- external Chatwoot synchronization
