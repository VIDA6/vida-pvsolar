# CI recovery, 2026-10-16

Run 38890371421 failed with 17 failures and 23 setup errors; 1993 tests passed.
The failures identify missing CAD installation, four ignored source/evidence
files, stale generated feature metadata, and a literal trailing `\\n` outside
the JSON object in `release/manifest.json`.

The source register and E-G6, S-G2 and RTS-GMLC reports were recovered verbatim
from the user's original `D:\vida-pvsolar` checkout through the authorized VIDA
Windows connection. These are historical evidence files, not newly calculated
results. No standards text or external source dataset is added. Existing
reference-only/approval limitations and test assertions remain unchanged.

Narrow gitignore exceptions retain only these required JSON files. Development
dependencies now include the existing pinned `requirements-cad.txt` dependency.
The manifest's invalid trailing escape was removed; capability metadata was
regenerated from this branch's authoritative registry with the existing script.
CI also runs the new Auth0 Action tests.

Local recovery verification: 41 existing standards/adapter/structural tests
passed. Full-suite and electrical-engine cross-check results are delegated to
GitHub CI with the complete dependency set. This recovery does not grant
engineering approval, alter OAuth credentials, or activate Connect in production.
