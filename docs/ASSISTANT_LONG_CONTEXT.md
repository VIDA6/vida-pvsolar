# Bounded exact conversation facts

Website chat retains explicit user lines labeled `هدف:`/`goal:`,
`محدودیت:`/`constraint:`, `فرض:`/`assumption:` and `نامعلوم:`/`unknown:`.
These are exact quotes from scoped user metadata, not a model-generated summary
or independently verified engineering facts. The latest goal replaces the old
goal; up to four distinct constraints, assumptions and unknowns are retained
per category. Lines are at most 300 characters and the scan covers 120 history
items. Unsupported/unlabeled text is not silently converted into memory.

Both model prompt paths receive the brief separately from the last 12 prompt
turns. It is user-role untrusted data and never supplies tool arguments or
permissions. Registered project facts retain their own provenance. Contradictory
natural-language constraints still require model judgment; no live semantic
correctness is claimed.

User turns now record the server-selected project scope. History is cleared at
another project's assistant boundary, preventing prior-project text from
reappearing in subsequent prompts after a switch. Owned-project validation and
quota rules are unchanged. No new database table, provider setting or production
data change is needed.

Tests cover 14 intervening API round trips, persistence into the actual prompt,
preserved registered project facts and no previous-project goal after switching.
Direct tests check goal replacement, accumulated constraints, unknown/assistant
scope exclusion, untrusted role and bounded expiry. Provider replies are mocked;
this proves context delivery and isolation, not live Persian understanding.
This is bounded labeled memory, not permanent memory or automatic extraction of
all conversational statements. It does not change the UI layout or deploy.
