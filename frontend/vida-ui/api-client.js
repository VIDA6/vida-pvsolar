// Browser client for the existing VIDA AI panel APIs. Auth proof is the HttpOnly cookie.
const PANEL_HEADER = {'X-VIDA-Panel': '1'};

export function csrfToken() {
  return sessionStorage.getItem('vidaCsrfToken') || '';
}

export function setCsrfToken(token) {
  if (token) sessionStorage.setItem('vidaCsrfToken', token);
  else sessionStorage.removeItem('vidaCsrfToken');
}

export function isSignedIn() {
  return sessionStorage.getItem('vidaSignedIn') === 'yes';
}

export function setSignedIn(value) {
  if (value) sessionStorage.setItem('vidaSignedIn', 'yes');
  else sessionStorage.removeItem('vidaSignedIn');
}

export function selectedPlan() {
  return sessionStorage.getItem('vidaSelectedPlan') || '';
}

export function selectPlan(id) {
  sessionStorage.setItem('vidaSelectedPlan', id);
}

function headers(mutate = false) {
  const result = {...PANEL_HEADER};
  if (mutate) {
    const csrf = csrfToken();
    if (csrf) result['X-CSRF-Token'] = csrf;
  }
  return result;
}

export async function api(path, {method = 'GET', body, mutate = false} = {}) {
  const response = await fetch(path, {
    method,
    credentials: 'include',
    headers: {
      ...headers(mutate || method !== 'GET'),
      ...(body !== undefined ? {'Content-Type': 'application/json'} : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data = null;
  const text = await response.text();
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = {message: text};
  }
  if (!response.ok) {
    const error = new Error((data && (data.message || data.detail)) || `HTTP ${response.status}`);
    error.status = response.status;
    error.code = data && data.code;
    error.payload = data;
    throw error;
  }
  return data;
}

export async function loadStatus() {
  return api('/panel/api/status');
}

export async function loadSession() {
  try {
    const data = await api('/panel/api/session');
    if (data.csrf_token) setCsrfToken(data.csrf_token);
    setSignedIn(true);
    return data;
  } catch (error) {
    if (error.status === 401) {
      setSignedIn(false);
      setCsrfToken('');
      return null;
    }
    throw error;
  }
}

export async function loadPublicPlans() {
  return api('/panel/api/plans/public');
}
