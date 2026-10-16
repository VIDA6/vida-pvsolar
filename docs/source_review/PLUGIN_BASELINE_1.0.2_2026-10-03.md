# Vida PVSystems Expert — Canonical Plugin Baseline

Date: 2026-10-03

The previous v5.10.7 baseline is superseded for all future Plugin Sync work by the user-supplied package:

`vida-pvsolar-plugin-1.0.2.zip`

## Verified package metadata

- Display name: `Vida PVSystems Expert`
- Manifest version: `1.0.2`
- Internal manifest name: `dev-6abeed03067c819186d53bd026262cac`
- App ID: `asdk_app_6abeed03067c819186d53bd026262cac`
- MCP URL: `https://vida-pvsolar.onrender.com/mcp`
- Skill directories: `156`
- ZIP SHA-256: `08402b0b2d78090411b1c4fe81b32ed60575bdb2c000e470eefed45d1dbfca73`
- ZIP size: `3289645 bytes`

## Canonical icon

Manifest fields:

- `composerIcon = ./assets/vida-pvsolar-logo-v5101.png`
- `logo = ./assets/vida-pvsolar-logo-v5101.png`

Icon SHA-256:

`34d8f5a66b0b3a31702e29dcd3c5eac88de4a193a5e4e3d82b295a8657b4a5fc`

Both packaged icon copies are byte-identical:

- `assets/vida-pvsolar-logo-v5101.png`
- `.codex-plugin/assets/vida-pvsolar-logo-v5101.png`

## Package truth

The package itself states that:

- App ID, plugin name and MCP URL are unchanged from its preceding package lineage.
- Figma and Remote Desktop Commander require separately enabled/authorized host tools.
- `pars-energy.com` and `solarsanj.ir` routing entries are workflow metadata, not verified live app-to-app connections.
- Packaged preservation scope is not a live MCP tool inventory.
- Runtime tools/capabilities must be discovered from the actual host/backend.
- GitHub, Render, /health, /mcp and live desktop software execution were not verified by this package delivery.
- No new credential/token is intentionally included.

## Plugin truth rule

For Stage G Plugin Sync, distinguish:

- PLUGIN SKILL
- BACKEND CAPABILITY
- MCP TOOL
- EXTERNAL CONNECTION
- INSTALLED SOFTWARE
- RUNTIME AVAILABILITY

A packaged skill does not make a backend/runtime capability operational.

## Versioning rule

If Stage G changes this source package, do not continue to call the modified package `1.0.2`.

Create the next version, for example `1.0.3`, and record a new SHA-256.

Do not reuse the 1.0.2 hash for changed contents.

## Superseded baseline

Historical only:

- Vida Plugin v5.10.7
- previous plugin ID/hash/148-skill baseline from earlier instructions

These must not be used as the canonical source for future plugin synchronization.
