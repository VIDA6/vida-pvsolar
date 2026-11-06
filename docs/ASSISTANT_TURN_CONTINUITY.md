# Stage 2: contextual replies without forced calculation routing

Website scope: vida-ai.solarsanj.ir. Base main:
`15a694dda4c14bf5f158fdc74e72e118dd8d5c42` (includes the earlier OCR work).
This change does not alter provider settings, deploy, or modify production data.

## Evidence and changes

The latest clarification used to become the default tool for every subsequent
message. `_prior_collection` supplied it to both routing paths, including when
the model returned an ordinary answer with no tool call. Thus a thank-you or
cancel message could be replaced by another request for the same input.
The per-turn continuation gate now uses the current message and server-owned
pending inputs; an unrelated turn does not get a forced `continue_tool` message.
The normal model prompt still receives recent conversation text.

The yield heuristic also treated the first arbitrary number as installed kWp.
The single-missing binder accepted any sentence containing one number, ignoring
its unit. The model input filter checked numerical presence but could place the
same supplied number in a different field. The arbitrary yield fallback is
removed. A bare scalar binds only a single required numeric field in an active
clarification. Recognized labeled/unit inputs stay attached to their fields.
Several missing fields require clarification rather than a model-selected field.

A short explicit correction beginning with “نه،”/“no,” and containing a value
can now reuse unchanged inputs of the latest eligible same-tool execution.
Existing project/tool/stale-run boundaries still apply. The saved execution is
the source of those values; generated prose is not parsed into a previous run.

## Fixed before/after scenarios

These are observed routing/input outcomes with a mocked provider, not samples
claimed to come from a live model. Persian fluency is not scored by matching a
fixed phrase. The suite checks tool selection, required inputs, boundaries and
backend values.

| Context and reply | Before | After |
| --- | --- | --- |
| Pending installed DC capacity; “ممنون”/“سلام”/“لغو” | Another clarification for the old tool | Conversation, no analysis or forced pending tool |
| Stored annual specific yield 1600; capacity question; “۳۰” | Persisted chat path fails to produce the requested result; a wrong mocked tool call can change engines | Correct yield tool, stored yield retained, capacity 30; actual backend result 48000 kWh/year |
| Pending kWp; “۳ ساعت” | 3 can become installed kWp | No kWp value accepted from hours |
| “پروژه جدید: تولید ۳۰ کیلووات‌پیک را محاسبه کن” | Old pending specific yield reused | Old pending inputs not reused |
| Battery energy 20, DoD .6, efficiency .9; “۳ ساعت” | Mocked energy=3 can overwrite energy=20 | Hours update only; energy remains 20 |
| Completed battery run; “نه، انرژی باتری ۳۰ کیلووات‌ساعت باشد” | Unchanged DoD/efficiency lost | Both preserved from that execution; actual engine gives 30/(.6*.9) |
| Several required cable inputs missing; “۳۰” | Ambiguity remains | No numeric field chosen; clarification remains |

## Verification

Same `tests/test_assistant_turn_continuity.py` run against unchanged base source:
**17 failed, 3 passed** (3.26 seconds). After the change: **20 passed** as part
of the related suites. Those suites totaled **104 passed, 2 skipped** in
6.90 seconds. The skipped cases require an authorized live provider. Compilation
also passed. These suite timings are local test durations, not user latency or
provider cost measurements.

The provider is mocked or disabled. One new integration case uses the real
authenticated local chat API, temporary database, deterministic yield engine
and receipt replay: one analysis and one usage record after retry. Other
new cases independently execute the actual yield/battery engine to check math.
No live model comparison, live web verification or production account test was
performed. No UI layout changed, so no UI screenshot is presented as evidence
for these routing changes.

## Remaining scope

This is the first small behavior PR in stage 2, not completion of the roadmap.
The continuation gate handles recognized fields and an unambiguous bare scalar;
arbitrary elliptical replies, general conversational memory beyond the existing
window, durable task suspension/resumption across topic detours, semantic unit
coverage for all fields, and live Persian fluency/cost evaluation remain work.
An educational detour is not automatic permission to resume an old calculation.
Engineering workflow orchestration and new engine connections are separate PRs.
