# DXF Runtime Validation

Date: 2026-10-05
Status: RUNTIME_DEPENDENCY_INSTALLATION_PENDING

## Dependency decision

DXF support remains an optional adapter capability.

Core backend requirements.txt is unchanged.

Optional dependency file:
- requirements-cad.txt

Pinned runtime dependency:
- ezdxf==1.4.4

Reason:
- stable release
- Python >=3.10
- Python 3.12 supported
- R2018 DXF read/write supported
- no native DWG conversion claim

The current beta 1.4.5b1 is intentionally not selected.

## Runtime gate

tests/test_cad_dxf_runtime.py requires the optional dependency to be installed.

It validates:
1. ezdxf is actually importable in the project runtime.
2. Vida CAD exports a real R2018 DXF.
3. DXF import preserves VIDA stable entity IDs through XDATA.
4. engineering_reference_id survives for canonical Vida entities.
5. generic third-party DXF geometry remains GENERIC_CAD_ENTITY.
6. generic imported geometry receives no canonical Vida entity ID.
7. generic imported geometry receives no engineering reference.
8. external references are not silently resolved.
9. native_dwg_support remains false.

## Capability maturity rules

Before runtime gate:
- CANONICAL_CAD_MODEL = IMPLEMENTED
- SVG_PREVIEW = IMPLEMENTED
- DXF_EZDXF_ADAPTER = FOUNDATION_ONLY
- NATIVE_DWG = NOT_IMPLEMENTED
- AUTOCAD_DESKTOP = HOST_REQUIRED

If runtime gate passes:
- DXF_EZDXF_ADAPTER may advance to IMPLEMENTED for canonical DXF import/export.
- NATIVE_DWG remains NOT_IMPLEMENTED.
- AUTOCAD_DESKTOP remains HOST_REQUIRED.

## Explicit non-capabilities

ezdxf is not treated as:
- a DWG converter
- a CAD kernel
- an AutoCAD Desktop automation host
- an authority for engineering validation

## Next exact step

Install the optional CAD requirement into .venv-pc06 and run:
- tests/test_cad_dxf_runtime.py
- tests/test_cad_foundation.py

Required:
0 failed / 0 errors

Then run the consolidated CAD regression.


## Runtime result

Status: GREEN_COMPLETE

Result:
- 22 passed
- 0 failed
- 0 errors
- 0 skipped
- 3.88 s

Verified runtime:
- .venv-pc06
- ezdxf==1.4.4
- real R2018 DXF export/import
- VIDA stable entity ID round-trip
- engineering_reference_id round-trip
- generic third-party DXF remains GENERIC_CAD_ENTITY
- no silent canonical engineering promotion
- native_dwg_support remains false

Capability maturity after runtime validation:
- CANONICAL_CAD_MODEL = IMPLEMENTED
- SVG_PREVIEW = IMPLEMENTED
- DXF_EZDXF_ADAPTER = IMPLEMENTED
- NATIVE_DWG = NOT_IMPLEMENTED
- AUTOCAD_DESKTOP = HOST_REQUIRED

Next exact step:
Run the consolidated CAD regression.
