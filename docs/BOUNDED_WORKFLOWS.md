# Bounded local engineering workflows for website chat

Base main: 565c09905244a67141fd27c26dc19c65b6016617. No merge, deployment or
production configuration/data change is performed by this implementation.

## Implemented execution path

The existing authenticated `/panel/api/chat` now accepts a `workflow` plan,
with the same CSRF, ownership and turn receipt checks. A narrow Persian route
also builds the capacity → yield → financial graph from a direct first-line
calculation request and explicit labeled inputs. A quoted/reference command is
not treated as authorization. Free-form model plans are not executable graphs.
Unsupported workflow-execution requests are stopped before a paid model call.

The runner validates the entire graph's shape, allowed fields, links, missing
required inputs and budget; checks the whole plan's subscription/quota under a
savepoint; then validates and executes each step using actual previous results.
Only the existing reviewed local engines are admitted by shared registry policy:
system sizing, annual yield, financial model, battery sizing and cable math.
String sizing remains a single-tool path until its full workflow input contract
is exposed. Lookups, web search, file OCR and model calls are not workflow steps.

Supported typed transfers are only:

| Source | Destination | Required source check |
| --- | --- | --- |
| system_sizing.nominal_dc_kwp | yield_estimate.installed_dc_kwp | module_count_dc_capacity PASS |
| yield_estimate.annual_energy_kwh | financial_model.annual_generation_kwh | yield_data_availability PASS |

Links must point backward to an already declared step; cycles, arbitrary output
paths, foreign ownership fields, duplicate step IDs and repeated normalized
tool/input fingerprints are rejected. Incomplete source quantities are not
invented. Relevant checks must pass before data is transferred. A failed
engineering check stops downstream execution and retains the actual failed
analysis. Other unchecked controls remain explicitly preliminary.

## Actual caps and cost scope

| Limit | Default | Server maximum |
| --- | --- | --- |
| Engine steps | 3 | 3 |
| Execution seconds | 15 | 20 |
| Potential quota units | 3 | 3 |
| External model/web/service fees | 0 USD actual | Paid external steps denied |

Caller limits can be lower. `max_external_cost_usd` is a ceiling, not an
instruction to enable paid tools: even a positive ceiling does not admit them.
No provider credentials or panel secret are passed to the engine worker.
Each engine runs in a separate fixed-command process; the remaining deadline
includes startup and calculation. A timed-out child is killed and reaped.
No automatic retry is added. The execution clock starts after acquiring the
database transaction; authentication, lock waiting, HTTP transport and hosting
costs are outside these limits. This is not a hard end-to-end HTTP latency or
infrastructure-bill guarantee. Writes are serialized during the bounded run;
deployment load testing remains necessary.

There are zero paid provider/web calls in this executor, so its actual external
service fee is zero. This does **not** claim ordinary language-model chat or
hosting is free, estimate an unknown provider price, or offer a general paid
agent budget. A paid model/web planner would need its own priced admission
contract before it could join this executor.

Each actually executed engine consumes one ordinary tool quota unit for a paid
subscriber; administrator exemptions remain. Insufficient quota for the entire
plan stops before any engine. Runtime/validation/timeout failure rolls back all
analyses and usage from that attempt. A valid engineering FAIL is retained and
only its executed steps are charged. Retrying the same turn returns the stored
receipt; changed requests require a fresh client_turn_id.

## Reproduce through the real chat surface

With an existing authorized test session, submit this ordinary chat text:

```text
ظرفیت سامانه و تولید سالانه را محاسبه کن
بار پیک: 10
توان ماژول: 500
بازده ویژه سالانه: 1600
```

The registered units are kW, W and kWh/kWp/year respectively. Available owned
project inputs are reused and labeled as stored project inputs. An ambiguous
unlabeled kW is not silently converted into peak load. A separately supplied
capacity for the dependent yield stage or energy for the dependent financial
stage is rejected rather than silently overwritten. Contradictory repeated
values require clarification before execution.

A structured request adds the plan below to the normal content/language/turn ID
payload; it does not select a single tool or attachment simultaneously:

```json
{
  "content": "گردش‌کار ظرفیت و تولید را اجرا کن",
  "language": "fa",
  "client_turn_id": "example-workflow-0001",
  "workflow": {
    "limits": {"max_steps": 2, "max_seconds": 15, "max_quota_units": 2, "max_external_cost_usd": 0},
    "steps": [
      {"id": "sizing", "tool": "system_sizing", "inputs": {"peak_load_kw": 10, "module_power_w": 500}},
      {"id": "yield", "tool": "yield_estimate", "inputs": {"installed_dc_kwp": {"from_step": "sizing", "field": "nominal_dc_kwp"}, "annual_specific_yield_kwh_per_kwp": 1600}}
    ]
  }
}
```

`preview: true` inside workflow returns an actual reviewed plan with its inputs,
links and limits, without executing or charging. Natural-language limits are
not parsed; custom caps require the structured request. Financial continuation
uses the yield result and explicit currency, CAPEX/OPEX, energy value, escalation,
degradation, discount and lifetime fields. No equipment price is fetched/guessed.

## Artifacts, provenance and changing inputs

Each completed stage has an ordinary owned analysis/report. Its input source
points to the upstream analysis ID and field, or explicit/stored project input.
Dependency IDs are also stored in analysis basis metadata. Changing a project
fact marks downstream dependent analyses stale through a bounded, owner-scoped
dependency walk; no prior result is erased. Response/history metadata carries
actual steps, status, elapsed time, quota and external-fee counters. SSE emits
step-start progress for real work, and result only after the transaction commits.
Failure emits error, not a successful result. The UI enhancement is a separate
small change using these real artifacts, not placeholder controls.

## Evidence and limits

The workflow suite runs actual subprocess engines, authenticated local API,
temporary database, report reads and a paid test subscription. The tested
three-step fixture gives 10 kWp, 16000 kWh/year and NPV 15900 with a synthetic
100 USD CAPEX, zero OPEX/discount and 1 USD/kWh for one year. These are test
assumptions, not current prices or a real project's financial recommendation.

Tests cover limits before computation, process timeout, later failure rollback,
concurrent/sequential retry, genuine failed engineering checks, duplicate work,
preview, source links, owner isolation, quota exhaustion, stale propagation,
stored project reuse and untrusted/ambiguous natural-language input. Faults
and timeouts are separated from real successful engine execution. Provider is
disabled; this does not verify live model planning or Persian quality.

Local verification: **26 workflow tests passed**; the broader related suite has
**201 passed, 2 live-provider cases skipped**. Compile and JS syntax checks pass.
No live model/provider call is counted as a workflow success. Input revision
requires a new turn and an explicit updated plan or current labeled/project
inputs; arbitrary old conversational numbers are not automatically reused.

The full reference suite, visual/mobile UI review, additional typed links,
geometry/layout/report delivery workflows, off-grid/hybrid design and paid
tool admission are not certified by this initial bounded runner. Browser
installation failed in this environment, so screenshots/visual QA are not
claimed. See PR test results for the exact executed local subset and CI status.
