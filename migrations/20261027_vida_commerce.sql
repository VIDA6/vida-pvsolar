-- Additive only. Apply once through a controlled migration connection.
BEGIN;
CREATE SCHEMA IF NOT EXISTS vida_commerce;
CREATE TABLE IF NOT EXISTS vida_commerce.orders (
 id text PRIMARY KEY, issuer text NOT NULL, subject text NOT NULL,
 plan_key text NOT NULL CHECK(plan_key IN ('one_time','monthly','annual')),
 product_id text NOT NULL, checkout_id text UNIQUE, checkout_url text,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS commerce_order_identity ON vida_commerce.orders(issuer,subject);
CREATE TABLE IF NOT EXISTS vida_commerce.identities (
 issuer text NOT NULL, subject text NOT NULL, whop_user text NOT NULL UNIQUE,
 PRIMARY KEY(issuer,subject)
);
CREATE TABLE IF NOT EXISTS vida_commerce.entitlements (
 provider_id text PRIMARY KEY, order_id text NOT NULL UNIQUE REFERENCES vida_commerce.orders(id),
 whop_user text NOT NULL, revoked boolean NOT NULL DEFAULT false,
 checked_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS vida_commerce.deliveries (
 id text PRIMARY KEY, body_hash text NOT NULL, processed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS vida_commerce.reports (
 id text PRIMARY KEY, provider_id text NOT NULL UNIQUE REFERENCES vida_commerce.entitlements(provider_id),
 project_id text NOT NULL, input_hash text NOT NULL, result jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
COMMIT;
-- Browser handoffs authorize billing only; never Auth0/MCP access.
BEGIN;
CREATE TABLE IF NOT EXISTS vida_commerce.sessions (
 token_hash text PRIMARY KEY, issuer text NOT NULL, subject text NOT NULL,
 phase text NOT NULL CHECK(phase IN ('ticket','session')),
 expires_at timestamptz NOT NULL
);
COMMIT;

BEGIN;
REVOKE ALL ON SCHEMA vida_commerce FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA vida_commerce FROM PUBLIC;
COMMIT;
