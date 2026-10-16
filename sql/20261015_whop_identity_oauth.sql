-- Identity and one-time OAuth state share the durable billing database.
CREATE SCHEMA IF NOT EXISTS vida_billing;
CREATE TABLE IF NOT EXISTS vida_billing.whop_identity_links (
    issuer text NOT NULL,
    subject text NOT NULL,
    whop_user_id text NOT NULL UNIQUE CHECK (whop_user_id LIKE 'user\_%'),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (issuer, subject)
);
CREATE TABLE IF NOT EXISTS vida_billing.whop_oauth_flows (
    state_digest text PRIMARY KEY,
    browser_digest text NOT NULL,
    issuer text NOT NULL,
    subject text NOT NULL,
    code_verifier text NOT NULL,
    nonce text NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS whop_oauth_flows_expiry_idx
    ON vida_billing.whop_oauth_flows (expires_at);
ALTER TABLE vida_billing.whop_identity_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE vida_billing.whop_oauth_flows ENABLE ROW LEVEL SECURITY;
CREATE TABLE IF NOT EXISTS vida_billing.whop_oauth_handoffs (
    ticket_digest text PRIMARY KEY,
    issuer text NOT NULL,
    subject text NOT NULL,
    expires_at timestamptz NOT NULL
);
ALTER TABLE vida_billing.whop_oauth_handoffs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON vida_billing.whop_oauth_handoffs FROM PUBLIC, anon, authenticated;
REVOKE ALL ON vida_billing.whop_identity_links FROM PUBLIC, anon, authenticated;
REVOKE ALL ON vida_billing.whop_oauth_flows FROM PUBLIC, anon, authenticated;
