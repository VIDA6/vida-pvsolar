# Energy Intelligence Implementation Baseline

Date: 2026-10-04

## Repository truth

- Canonical backend: `D:\vida-pvsolar`
- Branch: `vida-v1.1.0-rc2-hardening`
- HEAD: `2e24c479a37716cb4de8f7fa9e942bf28c1948aa`
- VERSION: `1.1.0-rc2`
- Working tree: DIRTY. Existing modified/untracked RC2 hardening, PostgreSQL, auth and Phase H 3D/shading work is preserved.
- No reset, clean, merge, deployment, production migration or donor-source deletion was performed.

## Runtime

- Host `python`: 3.14.7, not the project baseline.
- `.venv`: stale/broken on PC-06 because it points to a former `C:\Users\PAVILION PLUS\...Python312` interpreter.
- `.venv-pc06`: Python 3.12.10 and used for validation.
- `.venv-pc06\Scripts\python.exe -m pip check`: PASS, no broken requirements.

## Full regression before Energy Intelligence edits

Command:

```powershell
.\.venv-pc06\Scripts\python.exe -m pytest -q --basetemp D:\vida-pvsolar\.pytest_tmp_ei_baseline\run
```

Result:

- PASS
- 580 passed
- 1 Starlette/AnyIO deprecation warning
- 136.19 s pytest runtime

## Existing capability truth relevant to Energy Intelligence

- Demand/load: IMPLEMENTED beyond the historical plan. Existing engine already supports 15-minute/hourly/daily/monthly profiles, 8760/8784 calendars, DST-safe axes, measured input, bill calibration, critical/noncritical split and project summaries.
- PV physics: IMPLEMENTED screening chain plus pvlib adapter.
- BESS: sizing/compatibility and deterministic AC-coupled dispatch exist; advanced degradation/LCOS and multiple-bank/DC-coupled behavior remain missing.
- 3D/shading/tracker/bifacial: active WIP modules and tests exist in the current dirty tree and must not be overwritten.
- Grid studies: typed foundation only; no validated network solver is operational yet.
- SCADA: architecture/read-only telemetry normalization exists; no live SunSpec/Modbus driver is operational.
- PostgreSQL/auth/release provenance: active RC2-hardening WIP exists and is not part of this Energy Intelligence increment.

## Source boundaries

Primary source/reference library:

`D:\vida-pvsolar\downloads\_sources\new\VIDA_PVSOLAR_MASTER_CURATED_LIBRARY_2026-10-04`

Historical/audit working area:

`D:\Vida_PVSolar_AI_Files`

Current WIP snapshot for comparison:

`D:\Vida_PVSolar_AI_Files\VIDA_PVSOLAR_ROOT_USEFUL_DELTA_2026-10-04`

## Baseline gate

Status: **PASS**

Implementation may proceed using small validated increments. The current dirty working tree is treated as valuable WIP and is not cleaned or reset.
