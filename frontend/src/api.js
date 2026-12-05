// Thin API client. In development Vite proxies /api to the backend
// (see vite.config.js); in production set VITE_API_BASE to the backend URL.
const BASE = import.meta.env.VITE_API_BASE ?? '/api'

async function request(path, options = {}) {
  const response = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = body.detail ?? detail
    } catch {
      // response had no JSON body
    }
    throw new Error(`${response.status}: ${detail}`)
  }
  if (response.status === 204) return null
  return response.json()
}

export const api = {
  health: () => request('/health'),
  gatewayStatus: () => request('/gateway/status'),

  overview: () => request('/metrics/overview'),

  systems: (params = '') => request(`/systems${params}`),
  system: (id) => request(`/systems/${id}`),
  createSystem: (body) =>
    request('/systems', { method: 'POST', body: JSON.stringify(body) }),
  updateSystem: (id, body) =>
    request(`/systems/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  classify: (purpose) =>
    request(`/systems/classify?purpose=${encodeURIComponent(purpose)}`, {
      method: 'POST',
    }),

  audit: (params = '?limit=200') => request(`/audit${params}`),
  verifyChain: () => request('/audit/verify'),

  incidents: (params = '') => request(`/incidents${params}`),
  updateIncident: (id, status) =>
    request(`/incidents/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  evalCases: (systemId) => request(`/systems/${systemId}/eval-cases`),
  runEvaluation: (systemId) =>
    request(`/systems/${systemId}/evaluate`, { method: 'POST' }),
  evalRuns: (params = '') => request(`/eval-runs${params}`),
  evalRun: (id) => request(`/eval-runs/${id}`),

  compliance: () => request('/compliance'),
  systemCompliance: (id) => request(`/compliance/systems/${id}`),

  screen: (text, system) =>
    request('/screen', {
      method: 'POST',
      body: JSON.stringify({ text, system }),
    }),
  chat: (system, content) =>
    request('/v1/chat/completions', {
      method: 'POST',
      body: JSON.stringify({ system, messages: [{ role: 'user', content }] }),
    }),
}

export const TIER_LABELS = {
  prohibited: 'Prohibited',
  high: 'High risk',
  limited: 'Limited risk',
  minimal: 'Minimal risk',
}

export function formatCost(value) {
  if (value == null) return '$0.00'
  if (value < 0.01 && value > 0) return `$${value.toFixed(4)}`
  return `$${value.toFixed(2)}`
}

export function formatPercent(value) {
  if (value == null) return '—'
  return `${Math.round(value * 100)}%`
}

export function formatMs(value) {
  if (value == null) return '—'
  if (value < 1) return `${value.toFixed(2)} ms`
  if (value < 1000) return `${Math.round(value)} ms`
  return `${(value / 1000).toFixed(2)} s`
}

export function formatDateTime(value) {
  if (!value) return '—'
  return new Date(value).toLocaleString()
}
