// api.js -- Standard fetch wrapper with credential sharing and base URL routing.
// Closes the API contract requirements. Supports WebSockets real-time sync.

const API_BASE = import.meta.env.VITE_API_URL || '';

// Fetch wrapper carrying credentials: 'include' so that Starlette's signed
// session cookies are saved and passed along on every multi-tenant request.
async function request(path, options = {}) {
  const url = `${API_BASE}${path}`;
  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  };

  const config = {
    credentials: 'include', // CRITICAL for signed session middleware
    ...options,
    headers,
  };

  if (config.body && typeof config.body === 'object') {
    config.body = JSON.stringify(config.body);
  }

  const response = await fetch(url, config);

  if (response.status === 401) {
    // Return unauthorized so frontend context can clear user state
    return { error: 'UNAUTHORIZED', status: 401 };
  }

  if (response.status === 404) {
    return { error: 'NOT_FOUND', status: 404 };
  }

  if (response.status === 403) {
    return { error: 'FORBIDDEN', status: 403 };
  }

  if (!response.ok) {
    const text = await response.text();
    let message = 'An error occurred';
    try {
      const errJson = JSON.parse(text);
      message = errJson.detail || message;
    } catch {
      message = text || message;
    }
    throw new Error(message);
  }

  return response.json();
}

export const api = {
  // Auth API
  auth: {
    login: (username, password) => request('/api/auth/login', { method: 'POST', body: { username, password } }),
    logout: () => request('/api/auth/logout', { method: 'POST' }),
    me: () => request('/api/auth/me'),
  },

  // Requests API
  requests: {
    create: (data) => request('/api/requests', { method: 'POST', body: data }),
    list: (status) => request(status ? `/api/requests?status=${status}` : '/api/requests'),
    allocate: (id, equipmentId) => request(`/api/requests/${id}/allocate`, { method: 'POST', body: { equipment_id: equipmentId } }),
    dispatch: (id) => request(`/api/requests/${id}/dispatch`, { method: 'POST' }),
    validate: (data) => request('/api/requests/validate', { method: 'POST', body: data }),
  },

  // Equipment API
  equipment: {
    list: () => request('/api/equipment'),
    get: (id) => request(`/api/equipment/${id}`),
    checkin: (id, data) => request(`/api/equipment/${id}/checkin`, { method: 'POST', body: data }),
    checkout: (id, data) => request(`/api/equipment/${id}/checkout`, { method: 'POST', body: data }),
    logUsage: (id, data) => request(`/api/equipment/${id}/usage`, { method: 'POST', body: data }),
    service: (id, action) => request(`/api/equipment/${id}/service?action=${action}`, { method: 'POST' }),
    timeTravel: (isoString) => request(`/api/fleet/state?at=${encodeURIComponent(isoString)}`),
  },

  // Detection API
  detection: {
    listFlags: () => request('/api/flags'),
    dismissFlag: (id, reason) => request(`/api/flags/${id}/dismiss`, { method: 'POST', body: { reason } }),
    getExposure: () => request('/api/exposure'),
    getAlerts: () => request('/api/alerts'),
    getTrust: (id) => request(`/api/trust/${id}`),
    runDetectors: () => request('/api/detect/run', { method: 'POST' }),
    getPrecision: () => request('/api/flags/precision'),
  },

  // Decision API
  decision: {
    getDashboard: () => request('/api/dashboard'),
    getRecovery: () => request('/api/recovery'),
    getRecommendations: (requestId) => request(`/api/recommendations?request_id=${requestId}`),
    getReportsSummary: () => request('/api/reports/summary'),
    getReportsDowntime: () => request('/api/reports/downtime'),
    getForecast: () => request('/api/forecast'),
    getBenchmarks: () => request('/api/reports/benchmarks'),
  },

  // Simulator API
  sim: {
    injectLoss: (id) => request(`/api/sim/inject/loss/${id}`, { method: 'POST' }),
    injectArrival: (id) => request(`/api/sim/inject/arrival/${id}`, { method: 'POST' }),
    advanceDays: (days) => request(`/api/sim/advance?days=${days}`, { method: 'POST' }),
  },
};

// WebSocket hook config helper
export function getWebSocketUrl() {
  const loc = window.location;
  let wsUri;
  if (API_BASE) {
    const url = new URL(API_BASE);
    wsUri = `${url.protocol === 'https:' ? 'wss:' : 'ws:'}//${url.host}/ws`;
  } else {
    wsUri = `${loc.protocol === 'https:' ? 'wss:' : 'ws:'}//${loc.host}/ws`;
  }
  return wsUri;
}
