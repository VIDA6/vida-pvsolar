# Explicit load-duration corrections

The original SolarSanj snapshot is immutable evidence. VIDA now supports a
versioned correction of a saved row's day/night operating duration through the
existing authenticated chat, for example:

> ردیف ۴ را ۲ ساعت روز و ۲ ساعت شب ثبت کن

Only explicit, short save/change instructions are recognized. Hypotheticals,
questions and quotations do not change data. A row number disambiguates repeated
appliances; named resolution is allowed only for one matching row in a complete
preview. Other edit wording is not certified as supported. No new provider or
production settings are required.

The server validates ownership, current record revision, snapshot fingerprint,
positive source power/count and finite durations with total at most 24 hours.
The existing turn receipt prevents applying retries twice. Save and receipt are
transactional. Existing project record revision history supports restoration.
Original names, source values and interval are retained in the original snapshot.

Corrected energy is calculated locally as saved W × count × explicit hours / 1000.
For a 1,500 W pump (count 1), two day hours and two night hours mean 3 kWh day,
3 kWh night, 6 kWh/day. This is input-based energy, not measured consumption.
Duration alone does not define start/end times or simultaneous peak. Revised
rows display unknown exact times; automatic use of the old peak is disabled,
and existing analyses are marked stale. Daily energy is never automatically
copied to battery backup-energy requirements. Backed-up loads and duration still
need an explicit design scope.

Source clock intervals are checked against supplied operating hours, including
midnight crossings. Conflicts are flagged without rewriting the source or
silently recalculating its energy. Conflicting source daily energy is withheld
from automatic design inputs pending review. The panel and model context share
the corrected reader and its warnings.

Incomplete BESS sizing no longer triggers an additional model interpretation
that repeats the authoritative response. Its activity indicator states that
checks are incomplete; battery output labels carry Persian names and units.

Validation: 96 local Python tests and 5 Node tests passed, including real HTTP /
SQLite persistence, exact energy arithmetic, retry, ownership, stale revision,
restore, source-interval conflict and suppressed interpretation paths. These are
local tests with nonconfidential fixtures; live model behavior, actual customer
project updates and browser visual review are not verified. No deployment or
production data/settings changes.
