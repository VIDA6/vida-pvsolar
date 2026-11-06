# Evidence-aware conversational replies

This PR is stacked on the calculation-revision PR. It preserves main's
equipment fallback and does not alter provider or production configuration.

| Fixed scenario | Before | After | Evidence |
| --- | --- | --- | --- |
| «کیلووات چیست؟», provider replies «هر کیلووات برابر با ۱۰۰۰ وات است.» | Correct conversion removed by numeric whitelist | Complete equality checked with `app.platform.units.convert` and kept | Real local conversion engine; provider mocked |
| «مقررات جدید اتصال نیروگاه در کیش چیست؟», hosted search configured, no local match | Fixed no-source reply before any search | Existing hosted-search adapter invoked; only returned citation links retained | Adapter invocation/citation contract mocked; no claim about actual Kish regulations |
| Same regulation request with search disabled | No verified source | Still no invented source, regulation or numeric claim | Deterministic disabled path |
| Provider asks for battery and finance in one response while claiming execution | Could show the model's claim although no tool ran | Server-owned clarification explicitly states no calculation has run | Mocked multi-call boundary |

The numeric exception is intentionally narrow: an entire unit-equivalence
sentence must be dimensionally and numerically correct. A correct conversion
does not whitelist the same number in another sentence, an equipment spec,
project yield, price, recommendation or appended model claim. Existing numeric
and report-link checks remain in place. This is not a general arithmetic or
engineering workflow implementation.

`tests/test_assistant_evidence_routing.py` checks behavior, dimensions, wrong
conversions, unsupported units, citation routing and false execution claims.
Together with the existing assistant and revision suites: 130 passed, 5 live
provider tests skipped in the local environment. No live model comparison,
token cost comparison or OCR completion is claimed.
