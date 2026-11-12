import {api, isSignedIn, loadSession, loadStatus, selectPlan, selectedPlan, setCsrfToken, setSignedIn} from './api-client.js';

// Form state only. Authorization lives in the HttpOnly panel session cookie.
export const authDemo = {
  email: '',
  name: '',
  country: '',
  language: 'en',
  flow: 'login',
  expiresAt: 0,
  resendAt: 0,
  step: 'details',
};

export const isDemoSignedIn = isSignedIn;
export {selectedPlan, selectPlan};

export async function requestDemoCode() {
  await api('/panel/api/auth/email/request', {
    method: 'POST',
    mutate: true,
    body: {email: authDemo.email.trim()},
  });
  authDemo.step = 'verify';
  authDemo.expiresAt = Date.now() + 10 * 60 * 1000;
  authDemo.resendAt = Date.now() + 30_000;
}

export async function verifyDemoCode(code) {
  authDemo.lastError = '';
  if (Date.now() > authDemo.expiresAt) return 'expired';
  try {
    const data = await api('/panel/api/auth/email/verify', {
      method: 'POST',
      mutate: true,
      body: {email: authDemo.email.trim(), code},
    });
    if (data.csrf_token) setCsrfToken(data.csrf_token);
    setSignedIn(true);
    if (authDemo.name || authDemo.language) {
      try {
        await api('/panel/api/account', {
          method: 'PATCH',
          mutate: true,
          body: {
            display_name: authDemo.name || undefined,
            ui_language: authDemo.language || undefined,
          },
        });
      } catch {
        // Profile update is best-effort after a successful OTP session.
      }
    }
    return 'success';
  } catch (error) {
    authDemo.lastError = error && error.message ? String(error.message) : '';
    if (error.code === 'OTP_EXPIRED' || error.code === 'CODE_EXPIRED') return 'expired';
    if (error.code === 'CODE_REJECTED' || error.code === 'CODE_INVALID') return 'invalid';
    return 'failed';
  }
}

export async function logout() {
  try {
    await api('/panel/api/auth/logout', {method: 'POST', mutate: true, body: {}});
  } catch {
    // Still clear local markers if the cookie is already gone.
  }
  sessionStorage.removeItem('vidaStage3Transfer');
  setSignedIn(false);
  setCsrfToken('');
}

export async function googleAuthAvailable() {
  const status = await loadStatus();
  return Boolean(status.google_login);
}

export function startGoogleAuth() {
  window.location.href = '/panel/api/auth/google/start';
}

export async function refreshAuth() {
  return loadSession();
}
