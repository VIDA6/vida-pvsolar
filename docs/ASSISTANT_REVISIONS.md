# Same-conversation calculation revisions

Baseline: `aea455675d37597a704f3c7472e2ee2039f553fe` (main after PR 56).
This change does not deploy or change provider configuration.

| Scenario | Before | After |
| --- | --- | --- |
| Battery: 20 kWh, DoD 0.6, discharge efficiency 0.9; change energy to 30 kWh and recalculate | Only `required_energy_kwh=30` survived; the two previously supplied efficiencies were dropped | 30 kWh, DoD 0.6 and discharge efficiency 0.9 reach the existing battery engine; nominal energy is 55.5555555556 kWh |
| New project, reset or a different calculation tool | No deliberate reuse boundary | Previous execution inputs are not reused |
| Updated SolarSanj project value | Potentially old prior-run field | A previous SolarSanj-derived field is excluded if its current project value changed |
| Repeat the same HTTP turn ID | Existing idempotent receipt | Existing receipt behavior is preserved; no extra analysis or usage event |

Only registered fields from a completed server-owned execution in this
conversation are candidates. Current explicit fields win over model arguments.
Previous numeric values authorize the same field, not a swap between fields.
Nested string/inverter inputs are flattened using the shared tool field schema.
Reused values carry `previous-execution` provenance in the existing analysis UI.

Verification is in `tests/test_assistant_revisions.py`. Model responses are
mocked. Battery computation and authenticated chat/database/replay checks use
the real local implementation and a temporary database. No live provider
quality or production rollout is claimed.
