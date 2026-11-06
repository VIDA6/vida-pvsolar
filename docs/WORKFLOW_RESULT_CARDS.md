# Workflow result cards

This UI patch consumes the real `workflow_result` and `workflow_plan` metadata
from the bounded runner. It renders at most the server's three steps, with each
actual engine status, scalar results, assumptions/limits and the existing owned
report URL. A preview has no analysis ID and is labeled not executed; no report
link or execution button is invented.

Execution limits, effective inputs, source analysis IDs, elapsed time, charged
quota and zero external-service fee scope remain in a collapsible technical
section. All displayed data and links pass through the existing escaping
helper. Existing RTL cards are reused; long field names/numbers wrap and the
JSON block scrolls rather than forcing the chat wider.

Validation: JS syntax passed. Backend API tests verify the saved metadata,
actual report endpoints and live step-start SSE events with local engines.
These are not screenshots or visual/mobile browser QA. Chromium download
failed in this environment, so visual review remains pending before rollout.
No production deployment, merge, data or configuration change is performed.
