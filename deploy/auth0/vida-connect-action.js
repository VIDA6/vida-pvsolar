/* Auth0 Login / Post Login Action. No npm dependency required.
 * Secrets: VIDA_CHATGPT_CLIENT_ID, VIDA_CONNECT_ACTION_SECRET (>=32 random chars).
 * Use the same secret ONLY in this Action and the VIDA backend environment.
 */
const ORIGIN = 'https://vida-pvsolar.onrender.com';

exports.onExecutePostLogin = async (event, api) => {
  if (!event.secrets.VIDA_CHATGPT_CLIENT_ID) {
    api.access.deny('VIDA Connect client is not configured');
    return;
  }
  if (event.client.client_id !== event.secrets.VIDA_CHATGPT_CLIENT_ID) return;
  // Refresh is noninteractive; the MCP premium gate still checks every operation.
  if (event.transaction?.protocol === 'oauth2-refresh-token') return;
  if (!api.redirect.canRedirect()) {
    api.access.deny('Interactive VIDA connection required');
    return;
  }
  if (!event.secrets.VIDA_CONNECT_ACTION_SECRET || event.secrets.VIDA_CONNECT_ACTION_SECRET.length < 32) {
    api.access.deny('VIDA Connect is not configured');
    return;
  }
  const token = api.redirect.encodeToken({
    secret: event.secrets.VIDA_CONNECT_ACTION_SECRET,
    expiresInSeconds: 60,
    payload: { aud: 'vida-connect-start', purpose: 'vida-connect-start',
      email: event.user.email, email_verified: event.user.email_verified === true }
  });
  api.redirect.sendUserTo(ORIGIN + '/connect/start', { query: { session_token: token } });
};

exports.onContinuePostLogin = async (event, api) => {
  try {
    const proof = api.redirect.validateToken({
      secret: event.secrets.VIDA_CONNECT_ACTION_SECRET,
      tokenParameterName: 'session_token'
    });
    // validateToken also enforces signature, expiry, and original Auth0 state.
    const ownerLogin = proof.owner_login === true &&
      event.user.email_verified === true &&
      ['hira.surena@gmail.com', 'vida.moshfegh@gmail.com'].includes(
        (event.user.email || '').trim().toLowerCase());
    if (event.client.client_id !== event.secrets.VIDA_CHATGPT_CLIENT_ID ||
        proof.sub !== event.user.user_id || proof.iss !== ORIGIN ||
        proof.purpose !== 'vida-connect-complete' ||
        (proof.access_verified !== true && !ownerLogin)) {
      api.access.deny('VIDA subscription confirmation failed');
    }
  } catch (_) {
    api.access.deny('Invalid or expired VIDA subscription confirmation');
  }
};
