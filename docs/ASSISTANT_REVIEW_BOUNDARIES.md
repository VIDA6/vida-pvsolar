# Stage 2: valid fields, new designs and ambiguous numbers

Base main: 84ddfc59e83d7e5c81bf7014e4751fcce393febd (after PR 64).

PR 63 review identified two real regressions. A cross-tool unit alias could
reject valid financial annual generation or string module power. Unit vetoes
are now limited to tools with a defined semantic map. Tools without such a map
retain the existing explicit-number filter; this is not complete dimensional
validation of every engineering field.

An initial “no” plus any number also counted as a correction of a completed
battery run. It now needs an identified field. New/different setup wording in
Persian or English prevents old DoD/efficiency assumptions being reused.

Conflict detection now reads repeated labeled numeric values and repeated
recognized-unit values, rather than comparing only the first label/unit pair.
Distinct values for one field are removed and only that field is requested.
Other collected values remain. Human-readable field labels replace internal
keys in the question. Repeating the same value is not a conflict, and longest
unit precedence prevents kWh from also being interpreted as kW/hours.

Verification: related local suites 138 passed, 2 skipped, with model mocked or
disabled. New regressions cover real reviewed examples and input contracts;
no live model quality claim is made. This change does not deploy, merge or
alter production configuration/data.
