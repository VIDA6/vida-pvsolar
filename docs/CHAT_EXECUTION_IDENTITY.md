# Stage 3: retry identity and project isolation

Base main: 9e30205091431f936ede6f46b2089cd7890c9b2e.

An initial chat request without conversation_id previously created a fresh
conversation before the receipt check. Retrying the same client_turn_id could
therefore execute/charge again. The initial conversation ID now derives from
a domain-separated hash of the authenticated user ID and validated turn ID.
Atomic INSERT ... ON CONFLICT reuses it; the existing receipt/claim then handles
sequential or concurrent retries. Requests without a turn ID retain the previous
new-conversation behavior. Use a fresh turn ID for a changed request.

This is owner-scoped idempotency, not public access through a predictable URL.
Conversation ownership and project ownership are still checked. The hash has
no API credentials, prompt, file bytes or project data. No migration is needed.
Existing in-progress receipt expiry remains 120 seconds; no new unbounded retry
or blanket exactly-once guarantee across deletions/expired work is claimed.

Form-driven calculations now persist scope on both messages and bind an omitted
project ID to the owned conversation's project before saving the analysis. For
legacy untagged form messages, history resolves every owned analysis's project
using one lightweight query; numeric execution inputs remain bounded to the
latest 24 items. Prior-project legacy text is dropped at its analysis boundary.

Real local API tests cover sequential/concurrent first-turn retry (one
conversation, one analysis, one usage record), the same turn ID for two owners,
and 14 legacy form turns followed by a project switch and another model turn.
The legacy test clears message metadata in a temporary database to reproduce
the old persisted form path. Provider replies are mocked or disabled. No
production data/configuration change, deployment or assistant merge is made.
