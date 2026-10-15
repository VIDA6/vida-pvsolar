# Stage M — Main Sync and PR Preparation — 2026-10-03

## Goal

Synchronize the release-candidate hardening branch with the current remote `main`, preserve both the Stage A-L engineering work and newer main-line integrations, validate the merged tree, and prepare a pull request without merging to main or deploying production.

## Starting state

- repository: `D:\vida-pvsolar`
- branch: `vida-v1.1.0-rc2-hardening`
- Stage L commit: `0898a1b`
- the branch was pushed successfully to `origin/vida-v1.1.0-rc2-hardening`
- initial GitHub compare against `main`: branch ahead 1, behind 7, status diverged
- merge base: `47587a9edb3685d2fdfeb1530b1ccde636fd9c18`
- remote main at sync start: `99ac22e6f668159787efc2f51677ecb0eb3dfb03`

Main-only commits included:
- signed Pars-Tida intake webhook
- NREL SAM 2026.7.3 host-assisted desktop metadata
- SketchUp 2026 host-assisted desktop metadata
- PVsyst 8.1.4 host-assisted desktop metadata
- 3D PV Layout Engine research material
- repository download helper fixes

## Merge resolution

Files with content conflicts:
- `.env.example`
- `app/config.py`
- `app/main.py`
- `app/security.py`

Resolution strategy:
- retain the hardening branch versions as the base because they already contain the broader Integration Core, catalog, bill, market and security configuration
- preserve the main-line desktop metadata through the clean auto-merge in `app/mcp_server.py`
- preserve the Pars-Tida legacy contract through `app/pars_tida_api.py`
- avoid mounting two routers on the same Pars endpoint
- extend `app/integration_api.py` so the single endpoint `POST /v1/integrations/pars-energy/requests` accepts both:
  - the current persisted Integration Core contract
  - the legacy stateless Pars-Tida screening contract
- preserve HMAC bypass only for the exact SolarSanj and Pars Energy POST webhook paths
- deduplicate HMAC signing by reusing `services.integration_security.sign_payload`

A route audit confirmed exactly one registered Pars Energy POST route.

## Desktop capability preservation

The merged MCP backend retains host-assisted metadata for:
- PVsyst 8.1.4
- SketchUp 2026
- NREL SAM 2026.7.3

These remain host-assisted capabilities and do not claim native execution in the cloud backend.

## Targeted merge regression

Merge-sensitive targeted suite:
- 153 passed
- 0 failed
- 1 known Starlette/AnyIO deprecation warning

After HMAC deduplication:
- Pars-Tida + Pars Energy targeted tests: 10 passed
- final audit: PASS

## Final local acceptance after main sync

- full pytest: 470 passed, 0 failed, 1 known warning
- release_assets: PASS
- runtime_environment: PASS
- compileall: PASS
- pip_check: PASS
- git_diff_check: PASS
- MCP static contract: PASS
- local HTTP MCP smoke: PASS
- representative MCP calls: 14/14 PASS
- version_sync: PASS
- render_readiness: PASS
- professional_audit: PASS
- final_release_audit: PASS
- local_release_gate: PASS

Docker/container gates remain NOT_EXECUTED because the Docker Desktop Linux daemon is unavailable on this workstation. No deployment validation is claimed.

## Git hygiene

- all merge conflicts resolved
- no duplicate Pars route
- no exact duplicate HMAC implementation
- `git diff --cached --check`: PASS
- trailing whitespace inherited from main research/download files was normalized without semantic changes

## Production boundary

No merge to main.
No push to main.
No Render deployment.
No Render environment mutation.
No production database mutation.
No public plugin publication.
No website write.

The next action after this validated sync is to push the synchronized hardening branch and prepare a draft pull request against main.
