# SolarSanj stages 1–3 → VIDA project transfer

The user clicks either VIDA logo or CTA in calculator3.html. Both use the same explicit transfer handler. This tab's `solar_calc_step1`, `solar_calc_step2`, current stage-3 items and freshly computed summary are sent. The source's stage-3 output/hourly profile are retained as unverified browser-derived data. Catalog caches, other projects, credentials and billing files are not sent. Step 2 stores only the bill filename; the actual bill must be attached separately in VIDA.

The calculator opens `https://vida-ai.solarsanj.ir/chat` with only a random 128-bit handshake nonce in the fragment. No project data is in a URL, query string or cross-site HTTP request. VIDA and the source exchange `postMessage` messages with exact HTTPS origins, window-source checks and the same nonce. Allowed source origins are `https://solarsanj.ir` and `https://www.solarsanj.ir`. The opener exists only during the bounded handshake and is severed immediately after receipt. The calculator reports receipt by the VIDA tab, not successful backend import.

VIDA keeps the pending payload in this tab's sessionStorage for at most ten minutes across email/Google login. An authenticated user goes directly to chat. A new user signs in to VIDA; SolarSanj registration is not needed. The pending request is bound to the fresh VIDA session user; account switching is rejected, and explicit logout clears it. Private pending data is retained after network failures for retry, then removed after a complete backend response. The server verifies the account binding again with the session, CSRF and existing panel authorization.

`POST /panel/api/solarsanj/project-transfer` accepts schema `solarsanj.project.v1`, account_id, a 32-hex transfer_id and step1/step2/step3 objects. The server bounds and validates fields/bytes, stores all three stages in a private snapshot and creates a new project, conversation and initial versioned facts atomically. It never attaches to a previously open conversation. The additive `solarsanj_project_transfers` table deduplicates by account plus transfer ID/content hash. Retries/double clicks/concurrent requests cannot create duplicate projects; reuse of an ID with changed content is rejected. Archived/deleted destinations are not resurrected. No calculation, quota charge or provider call is performed.

Daily load energy is converted from Wh to kWh and peak load from W to kW. Bill-period kWh is retained with its period explicitly unknown, never treated as daily energy. No autonomy, battery energy, equipment specification or engineering approval is inferred. All imported facts retain SolarSanj provenance. The private project panel includes a collapsible view of the received stages.

## Delivery and validation

- Deploy the VIDA PR and replace the actual SolarSanj calculator3.html with the delivered file; keep images/Vida-ai.png in place. The `integrations/solarsanj/website` copy is a reference/source delivery, not an automatic deployment to solarsanj.ir.
- Source and destination must be HTTPS and the source calculator tab must stay open until the receipt message. Popup blocking, missing stages, nonce/source/origin mismatch, timeout and storage errors have explicit failure states.
- This change does not deploy either site or change production settings/data. If hosting injects a cross-origin opener isolation policy, the handshake cannot work; verify headers in staging before production deployment.
- Python tests use the real local HTTP, SQLite and project-record paths. Browser transport, popup and login/network failure cases use simulated window/API boundaries in Node; no live two-site/browser or production login verification is claimed.

Run `python -m pytest tests/test_solarsanj_project_transfer.py tests/test_solarsanj_stage3.py -q` and `node --test tests/stage3-bridge.test.mjs tests/solarsanj-sender.test.mjs`.
