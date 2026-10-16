-- Provision vida_billing_runtime LOGIN with a generated password through
-- secret management first. Never commit or retain the password in migrations.
GRANT CONNECT ON DATABASE postgres TO vida_billing_runtime;
GRANT USAGE ON SCHEMA vida_billing TO vida_billing_runtime;
GRANT SELECT,INSERT,UPDATE ON vida_billing.whop_events,vida_billing.whop_memberships TO vida_billing_runtime;
GRANT SELECT,INSERT ON vida_billing.whop_identity_links TO vida_billing_runtime;
GRANT SELECT,INSERT,DELETE ON vida_billing.whop_oauth_flows,vida_billing.whop_oauth_handoffs TO vida_billing_runtime;
ALTER TABLE vida_billing.whop_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE vida_billing.whop_memberships ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA vida_billing FROM PUBLIC, anon, authenticated;
-- Install once on a new environment after creating the tables.
CREATE POLICY vida_runtime_identity ON vida_billing.whop_identity_links TO vida_billing_runtime USING (true) WITH CHECK (true);
CREATE POLICY vida_runtime_flows ON vida_billing.whop_oauth_flows TO vida_billing_runtime USING (true) WITH CHECK (true);
CREATE POLICY vida_runtime_handoffs ON vida_billing.whop_oauth_handoffs TO vida_billing_runtime USING (true) WITH CHECK (true);
CREATE POLICY vida_runtime_events ON vida_billing.whop_events TO vida_billing_runtime USING (true) WITH CHECK (true);
CREATE POLICY vida_runtime_memberships ON vida_billing.whop_memberships TO vida_billing_runtime USING (true) WITH CHECK (true);
