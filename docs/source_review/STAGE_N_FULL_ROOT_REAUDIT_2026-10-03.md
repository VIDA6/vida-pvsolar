# Stage N — Full Root Re-Audit — 2026-10-03

Scope: `D:\vida-pvsolar`

This audit re-scans the repository root, canonical tracked source, ignored research/source caches, nested repositories/worktrees, plugin material and the requested RC2→v1.3 roadmap.

## Canonical source boundary

Canonical runtime/release source is the tracked root repository on branch `vida-v1.1.0-rc2-hardening`.

Observed tracked inventory:
- 316 tracked files
- 103 under `app/`
- 42 under `tests/`
- 44 under `docs/`
- 40 under `upstream_reference/`
- 23 under `plugin_overlay/`
- 15 under `release/`
- 7 under `scripts/`

The runtime route audit reports:
- 92 HTTP route/method rows
- zero duplicate route/method registrations
- exactly one Pars Energy POST webhook route

MCP registry:
- 49 declared tools
- 49 unique tool names
- zero duplicate tool names

## Root residues / non-canonical trees

### `downloads/`
Ignored local source cache. `downloads/_sources` currently contains 13 top-level source collections, 5,171 files and 968 directories. Twelve of the original source collections had prior repository-level review; the newly added `plugin-samples-main` bundle was not part of those earlier reports and requires its own review before reuse.

### `vida-pvsolar/`
Ignored nested historical repository. It contains research repositories and a large installer artifact. It is not the current runtime source and must not be merged wholesale.

### `vida/`
Ignored research/cache tree with another nested `vida-pvsolar` snapshot and source archives. It is not canonical Core.

### `vida-pvsolar-pars-bridge/` inside the root
Currently untracked. It is a byte-identical-style residue/copy of the official Pars-Tida worktree files sampled during this audit. The official Git worktree registered by Git is `D:\vida-pvsolar-pars-bridge`, branch `pars-tida-vida-integration`, commit `99ac22e`.

The current hardening branch is five commits ahead of that legacy integration branch. The residue inside the root is not a new source of truth and should not be staged. Do not delete until explicit cleanup approval.

### `vida-pvsolar-plugin-1.0.4-websites/`
A similarly named extracted plugin directory exists at the repository root and is not currently ignored. It has 227 files by the root inventory, while the canonical verified plugin ZIP baseline contains 230 files. Therefore this extracted directory is not canonical until exact file-set/hash equality is proven.

## Runtime security audit

- no runtime `eval`, `exec`, shell execution or subprocess calls were found under `app/`;
- subprocess use is confined to local acceptance/download tooling;
- SolarSanj and Pars Energy exact POST webhook paths use HMAC boundaries;
- REST bearer protection is conditional on `VIDA_API_TOKEN` being configured;
- no operational OAuth/OIDC/RBAC dependency or middleware exists;
- MCP host/origin controls exist, but identity/scope authorization is not operational.

Conclusion: OAuth + RBAC + MCP authorization is a required RC2 hardening item.

## Persistence audit

Active persistence is SQLite:
- equipment catalog
- load catalog
- bill intelligence
- integration inbox
- market history

A PostgreSQL/Supabase architecture document exists, but:
- no PostgreSQL driver/runtime dependency is installed;
- no PostgreSQL repository implementation is present;
- no live Supabase project is configured in current project evidence.

Conclusion: production PostgreSQL/Supabase persistence remains non-operational and is a required RC2 hardening item.

## Release provenance audit

Current `/health` reports software version but not source commit.
Current Dockerfile does not embed Git SHA/build identity.
Current release manifest records local release state but not a deployed commit SHA.
Render is configured for commit-triggered deployment of the tracked service.

Conclusion: release provenance must become a hard deployment gate comparing intended commit to live reported commit.

## Engineering roadmap status

- Pars-Tida Integration Core: IMPLEMENTED, legacy contract compatibility retained.
- Plugin 1.0.4: canonical package baseline verified separately; backend deployment remains independent.
- 3D layout + physical shading: FOUNDATION ONLY.
- tracker + bifacial: FOUNDATION ONLY.
- automatic datasheet intelligence: NOT IMPLEMENTED end-to-end.
- battery degradation + LCOS: NOT IMPLEMENTED.
- DC-coupled / multiple-bank BESS: NOT IMPLEMENTED.
- microgrid EMS: NOT IMPLEMENTED.
- grid / short-circuit / protection studies: FOUNDATION ONLY, no validated solver.

Canonical roadmap:
`docs/ROADMAP_RC2_TO_V1_3.md`

## Additional technical debt observed

SQLite connection behavior is not fully centralized: `sqlite_common.py` exists, while some persistence modules still open SQLite connections directly. This is not currently a test failure, but repository abstraction should remove that divergence before PostgreSQL cutover.

Hardcoded runtime provider URLs are limited to explicit provider adapters and catalog provenance references; they should remain configurable where operational behavior depends on them.

No TODO/FIXME/HACK markers were found in canonical app/tests/scripts/docs scope during this scan.

## Cleanup boundary

No files were deleted.
No nested repositories were removed.
No production service was changed.
No main-branch merge or Render deployment was performed by this audit.


## Newly added `downloads/_sources/plugin-samples-main` bundle

This bundle was not referenced by the earlier source-review reports and was inspected separately during Stage N.

Observed top-level contents include:
- Figma MCP/plugin/code-generation repositories;
- Figma plugin samples and Tokens Studio source;
- `pvsyst_tools-master`;
- a `PVSyst-main` 50 kW study/report repository;
- a plugin/skills bundle.

Classification:
- Figma repositories: developer/UI/reference material only for future design tooling; do not copy into Vida Core.
- `pvsyst_tools-master`: same upstream family already reviewed for PAN/OND compatibility research; reference/fixtures only unless provenance/license constraints are revalidated.
- `PVSyst-main`: study/report material, not a PVsyst SDK or validated computational engine.
- bundled plugin skills: 153 `SKILL.md` files observed, therefore not the canonical 159-skill final plugin baseline.
- bundled `.app.json`, `.mcp.json` and `mcp.json` match the current extracted plugin folder in sampled SHA-256 checks, while `plugin.json` differs.
- the canonical plugin remains the separately verified 1.0.4 ZIP baseline with 159 skills and 230 package files.

Conclusion: this new bundle contributes reference patterns and historical/plugin-source context, but it does not supersede the canonical backend, canonical plugin baseline or roadmap truth.
