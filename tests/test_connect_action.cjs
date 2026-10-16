const test = require('node:test');
const assert = require('node:assert/strict');
const action = require('../deploy/auth0/vida-connect-action.js');

function harness() {
  const calls = {};
  const event = { secrets: { VIDA_CHATGPT_CLIENT_ID: 'chatgpt-client',
    VIDA_CONNECT_ACTION_SECRET: 'test-only-secret-32-characters-long-do-not-deploy' },
    client: { client_id: 'chatgpt-client' }, user: { user_id: 'auth0|buyer' },
    transaction: { protocol: 'oidc-basic-profile' } };
  const api = { access: { deny: msg => { calls.denied = msg; } }, redirect: {
    canRedirect: () => true,
    encodeToken: opts => { calls.encoded = opts; return 'signed-token'; },
    sendUserTo: (url, opts) => { calls.redirect = { url, opts }; },
    validateToken: () => ({ sub: 'auth0|buyer', iss: 'https://vida-pvsolar.onrender.com',
      purpose: 'vida-connect-complete', access_verified: true })
  }};
  return { calls, event, api };
}
test('interactive targeted client receives a short-lived signed redirect', async () => {
  const { calls, event, api } = harness();
  await action.onExecutePostLogin(event, api);
  assert.equal(calls.encoded.expiresInSeconds, 60);
  assert.equal(calls.encoded.payload.aud, 'vida-connect-start');
  assert.equal(calls.redirect.url, 'https://vida-pvsolar.onrender.com/connect/start');
});
test('other applications and refresh do not receive interactive redirects', async () => {
  for (const variant of ['other', 'refresh']) {
    const { calls, event, api } = harness();
    if (variant === 'other') event.client.client_id = 'another-app';
    else event.transaction.protocol = 'oauth2-refresh-token';
    await action.onExecutePostLogin(event, api);
    assert.equal(calls.redirect, undefined);
  }
});
test('noninteractive initial login is denied', async () => {
  const { calls, event, api } = harness();
  api.redirect.canRedirect = () => false;
  await action.onExecutePostLogin(event, api);
  assert.ok(calls.denied);
});
test('valid backend proof resumes login', async () => {
  const { calls, event, api } = harness();
  await action.onContinuePostLogin(event, api);
  assert.equal(calls.denied, undefined);
});
test('wrong user, forged/expired proof and absent access are rejected', async () => {
  for (const variant of ['subject', 'access', 'signature']) {
    const { calls, event, api } = harness();
    const valid = api.redirect.validateToken();
    if (variant === 'subject') valid.sub = 'auth0|attacker';
    if (variant === 'access') valid.access_verified = false;
    api.redirect.validateToken = () => { if (variant === 'signature') throw Error('bad signature'); return valid; };
    await action.onContinuePostLogin(event, api);
    assert.ok(calls.denied);
  }
});
