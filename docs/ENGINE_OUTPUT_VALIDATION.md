# Stage 3: validate before save, quota commit and result text

The panel's shared `engineering.run_tool` boundary previously accepted any
dictionary. Chat, explicit forms and engineering/run now all validate actual
output before a transaction can commit the analysis or quota entry.

Validation covers a finite JSON result (2 MB limit), nonempty known-status
checks, consistent overall severity, expected per-engine keys, assumptions and
limitations, and an input echo matching the validated model. The legacy flat
cable result gets overall severity from its actual checks, never invented PASS.
Null fields are allowed where the existing engine reports incomplete work;
NOT_CHECKED is preserved. A valid failed engineering check is an executed
calculation, not a transport error. It is retained with its failed status.

Independent identities check yield monthly/yearly totals and capacity factor,
integer module count versus DC power, battery nominal versus usable energy,
string interval bounds, financial years/NPV versus discounted cash flows and
currency, and cable drop fraction. Estimated/simulated production cannot be
relabeled measured. This is a guard on current contracts, not independent
reimplementation or certification of all engineering physics, standards,
sources, financial assumptions or tool-specific numerical cases.

Malformed/inconsistent output raises a natural ENGINE_OUTPUT_INVALID error.
The transaction rolls back analysis and usage; streaming sends error without
result. Retrying the same turn after the engine recovers succeeds once, and
receipt replay does not charge again. Tests use corrupted engine outputs for
failure injection, real local authenticated API/SQLite and the actual yield
engine for recovery. Provider is disabled, not a live-model evaluation.

Reference tests verify 48000 kWh/year yield, 55.5555555556 kWh nominal battery,
20 modules/40 m2 with a legitimately failed area check, -50 financial NPV, and
0.875 V cable drop with .00875 fraction. Corruptions include wrong/missing
fields, nonfinite/boolean numbers, fake statuses, wrong source type/input echo,
monthly totals/count, capacity factor and NPV. The 18 output-contract tests
pass; broader related suite results are recorded in the PR.

User-facing summaries now distinguish failed, warning and unchecked states,
including the explicit-form path. Passing implemented checks still does not
mean construction approval; engine limitations remain.

No workflow scheduler, automatic tool retry or unbounded multi-tool loop is
added. Bounded multi-stage planning, more independent reference cases, live
model/web evaluation and full engineering workflows remain work. No production
configuration/data change, deployment or assistant merge is performed.
