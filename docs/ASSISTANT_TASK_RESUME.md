# Stage 2 follow-up: bounded explicit task resumption

Base: main `cf337ac52989f5606d28bde5c39abb5abea866b7`, after PR 63.
Scope: website chat at vida-ai.solarsanj.ir; no production rollout or settings
change.

## Reproduced problem

After a pending calculation question, an educational turn became the most recent
assistant message. `_prior_collection` inspected only that message, so a later
“ادامه بده،۳۰” lost the pending input set. Reusing arbitrary old history would
also risk resuming a canceled task or another project's incomplete calculation.

## Implemented behavior

An explicit resume prefix (for example “ادامه بده”، “ادامه محاسبه”، “resume” or
“continue”) can recover a pending registered tool across conversation-only
detours. The search is limited to 24 history items. Only server metadata with
a known project scope is eligible; assistant prose never becomes numeric input.
Normal history still reaches the model.

New assistant metadata stores the server-selected project ID. The owned history
loader replaces metadata for another selected project with a project boundary.
The resumption scan stops at that boundary, an execution/reference result,
failure, unknown legacy scope, or an explicit cancellation/reset/new-topic
marker. Completed-run revision lookup now also stops at a project boundary.
No migration, new table or endpoint is required.

A scalar after a resume prefix binds only the single required missing numeric
field, using the same ambiguity rule as PR 63. An explicit recognized unit stays
with its field. A bare number after a detour does not automatically resume an
older task. Neither does a model's suggestion to call a different engine change
the meaning of an unambiguous reply to the suspended question.

## Before/after example

The following is a controlled local API scenario, not a live-model transcript:

1. User supplies `annual_specific_yield_kwh_per_kwp: 1600`; the yield tool needs
   installed DC capacity.
2. User asks “بازده ویژه چیست؟”. This stays conversational and runs no engine.
3. User says “ادامه بده،۳۰”. Previously the pending values were lost. Now the
   stored yield is retained and capacity is 30 kWp; the actual backend computes
   48000 kWh/year.
4. Replaying the same client turn returns the receipt: one analysis and one
   usage record in the temporary database.

If step 2 switches the conversation to another project, step 3 does not run the
old calculation: zero analyses and zero usage records. The same is true after
an explicit cancellation. A previous completed calculation is not resumed as a
pending task.

## Verification and limits

Fixed new suite `tests/test_assistant_resume.py`: **24 scenarios**. Against the
unchanged base: **12 failed, 12 passed** (3.84 seconds). After the change all 24
pass; the related suites total **128 passed, 2 skipped** (7.49 seconds).
Compilation passed. Timings describe local tests, not provider latency or cost.

The new tests cover Persian/English prefixes, Persian scalar/unit replies,
mocked wrong-engine selection, cancellation/reset markers, execution/failure
boundaries, legacy scope, bounded history and two actual authenticated local
chat/database cases. The yield calculation and receipt/quota behavior are real.
The language provider is mocked or disabled; the two skipped live-provider
cases are not counted as live successes. Persian explanation fluency and live
model understanding are not verified by this test run.

This provides bounded explicit resumption, not permanent conversational memory.
Legacy messages without project scope are intentionally not searched through
for suspended tasks. Read-only reference results and completed executions end
the suspended search; longer or more complex task switching needs a separate
task-state design. There is no layout change or claimed UI visual verification
in this PR. No multi-tool engineering workflow or new engine is advertised.
