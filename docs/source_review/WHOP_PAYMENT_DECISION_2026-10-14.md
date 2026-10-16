# VIDA payment decision — 2026-10-14

Status: APPROVED ARCHITECTURE, IMPLEMENTATION INCOMPLETE; NO RELEASE.

- Payment provider: Whop external hosted checkout.
- Public storefront: https://vida-energy-expert.whop.site/
- User-supplied checkout plan identifier: plan_KZXSlLkt2x9xq (verify against authenticated Whop account before live use).
- Users interact with VIDA through the ChatGPT plugin; checkout occurs externally.
- Only authenticated canonical platform owner (verified OIDC issuer + subject, from protected server configuration) is exempt from payment. No role, email, tenant ownership, or claimed flag grants this exemption.
- Other users need a server-verified, active, non-expired subscription bound to their authenticated VIDA identity and the correct Whop plan/product.
- Never accept client-provided 'paid' claims, redirect URLs, email matches, or unsigned webhook payloads as proof of entitlement.
- Verify Whop event signatures using current official provider guidance, ensure replay resistance, event idempotency, durable membership storage, revocation/expiry, periodic reconciliation, and account-linking with verified ownership of both accounts.
- Never store Whop API keys, webhook secrets, or identity provider credentials in Git or logs.
- Existing app/services/whop_entitlements.py is a DEVELOPMENT-ONLY policy layer; 17 unit tests passed on user's Windows host. It is NOT wired into all premium tool execution paths.
- Existing Stripe endpoint is not a Whop adapter; do not treat it as one.
- Before GitHub release: validate Whop plan, implement trusted server adapter, complete premium enforcement, owner bootstrap, test end-to-end, security review, confirm marketplace policy compatibility, clean source tree, and release gates.
- No operational migration, checkout activation, or GitHub push is authorized by this document alone.
