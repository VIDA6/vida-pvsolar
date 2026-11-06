# Stage 3: evaluation failures cannot become passes

PR 68 review found three concrete accounting gaps. CSV upload failure now
counts as a contract failure (and therefore nonzero CLI exit); all turns in a
multi-turn fixture must have successful HTTP responses, not just the final
one; and reports record/compare the provider-call and time budgets. Comparison
rejects missing or different budgets. Exhausted-case budgets mark the run
incomplete with nonzero exit rather than successful completion.

The historical before/after/live-blocked reports gain budget metadata of 16
calls/180 seconds from their recorded default CLI invocations. Their answers,
timings, original modes and results are not regenerated, relabeled live or
rescored. The historical comparison still measures offline contracts only.

New tests inject upload failure and an earlier failed HTTP turn into an actual
isolated local website evaluation, and confirm failure accounting. Provider
remains disabled. Test-only lifespan handling avoids restarting the unrelated
MCP session manager in repeated in-process evaluations. Production application
lifespan is unchanged.

These fixes do not supply live credentials, make web available, judge Persian
fluency, change provider settings, deploy, merge or touch production data.
