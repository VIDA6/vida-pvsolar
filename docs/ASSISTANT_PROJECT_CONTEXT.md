# Project facts in the website assistant

The numeric mapping used for engine arguments is not a complete project brief.
The website chat now also reads the signed-in user's active project record and
passes its registered goal, mounting type, installation note, constraints,
assumptions and load facts to both model prompt paths. Units, source, source
reference, lock flag and record revision are preserved. No provider or production
setting is changed.

These facts are a separate untrusted-data message, not system instructions or
new tool arguments. This does not let a note approve equipment, grant tools,
change settings, access another project or supply an inferred calculation input.
The record is re-read on every turn and is independent of the recent-turn text
window. Archived, absent or foreign project records provide no context.

Before: a stored fact such as “only the east roof wing” could be missing from
the model prompt even while visible in the project panel. After: the registered
installation fact, its source and the accompanying constraints are sent on every
turn of the bound conversation. A fake model in the tests inspects those actual
messages; no live model comprehension is claimed.

Tests: `tests/test_assistant_project_context.py` uses the real authenticated chat
API and temporary project database with a mocked provider. It covers both the
educational and tool-capable prompt paths and foreign-owner isolation. The
calculation input filter and all existing permission/quota checks remain active.

Follow-up review fixes: selected-project ownership is validated before model
calls; first attachment/switch uses the selected project's facts and numeric
mapping, and prior-project calculation metadata is not reused. Stored fact
values may be quoted in responses but do not authorize new tool arguments.
The post-calculation interpreter receives the same untrusted owned context.
