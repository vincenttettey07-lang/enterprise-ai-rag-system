const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '');

export async function apiRequest(path, { token, ...options } = {}) {
  const headers = new Headers(options.headers || {});
  const requestUrl = new URL(`${API_BASE_URL}${path}`, window.location.origin);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (typeof options.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let response;
  try {
    response = await fetch(requestUrl, {
      ...options,
      headers,
    });
  } catch {
    throw new Error(
      `Cannot reach the API at ${requestUrl.origin}. Check that it is running and reachable, that CORS_ORIGINS allows this frontend, and that both sites use HTTPS.`,
    );
  }

  const payload = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload?.detail;
    if (response.status === 401 && (/\/auth\/(login|invitations)/.test(path))) {
      throw new Error(detail || 'Incorrect email or password.');
    }
    if (response.status === 401) throw new Error(detail || 'Your session expired. Please sign in again.');
    if (response.status === 403) throw new Error(detail || 'You are not authorized to access this resource.');
    if (response.status === 404 && !detail) {
      throw new Error(
        'The API returned a non-JSON 404. For a deployed frontend, set VITE_API_BASE_URL to the backend API origin or configure the host to proxy /api to the backend.',
      );
    }
    throw new Error(detail || `The request failed (${response.status}).`);
  }

  return payload;
}