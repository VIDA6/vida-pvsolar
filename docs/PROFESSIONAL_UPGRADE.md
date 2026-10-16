# Professional Maturity Upgrade — v1.1.0-rc1

This release candidate is built on the locked prior RC2 engineering baseline.
It does not replace the deterministic PV/PV+BESS core and does not add fake
physical solvers. It adds controlled professional engineering workflows around
that core.

## Added operational workflow controls

- engineering authority and design-responsibility matrices;
- design-basis freeze/revision, requirements compliance, interfaces, RFI/TQ,
  NCR, decisions, technical debt and contract-scope controls;
- independent numerical verification for selected critical identities and
  string-voltage boundary verification independent of the production path;
- calculation/model validation registry and migration-safety records;
- configuration staleness and controlled Design → As-Built → Commissioning →
  Operational baseline transitions;
- project/WBS and engineering-deliverable dependency tracking without claiming
  CPM/Primavera equivalence;
- ITP/FAT/SAT/QCP, construction QA, punch-list and handover evidence gates;
- controlled document, vendor-deviation, technical-bid, asset, warranty,
  lessons-learned, engineering-rule, checklist, VE/change and lifecycle-feedback
  records;
- lifecycle TCO with explicit replacements, decommissioning and salvage;
- energy metering hierarchy and reconciliation;
- traceable project KPI datasets and real-project-only benchmarking;
- correlated-normal uncertainty budget with explicit correlations and
  P50/P75/P90 exceedance values.

## Foundation-only boundaries

The following intentionally remain architecture/foundation only until validated
external or internal solvers/drivers exist:

- load flow, voltage rise, short circuit, protection coordination, harmonics,
  reactive power, PF and grid-code studies;
- live SCADA/Modbus/RS485/Ethernet drivers and plant write/control paths;
- OT cybersecurity assessment/certification;
- probabilistic RAM/MTBF/MTTR/availability solver;
- contractual LD/legal interpretation;
- advanced structural/civil/mechanical studies, 3D shading, tracker and bifacial
  solvers.

## Burden of proof

Every `IMPLEMENTED` domain feature must declare a module, method, test evidence
and explicit limitation. `release/implementation-proof.json` and
`docs/IMPLEMENTATION_PROOF.md` enforce and expose this requirement.

## Requirement coverage

- Master Engineering program: 145/145 items catalogued.
- Professional Maturity program: 256/256 items catalogued.
- Every item is exactly `IMPLEMENTED`, `FOUNDATION_ONLY`, or `NOT_IMPLEMENTED`.

The matrices are generated from `app/platform/maturity_catalog.py` and are
available under `release/` and `docs/`.
