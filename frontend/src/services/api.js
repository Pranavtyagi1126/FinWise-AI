/**
 * FinWise AI — Centralized API Service
 * All backend calls go through this module.
 */

const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function getToken() {
  return localStorage.getItem('finwise_token')
}

async function request(method, path, body = null, requiresAuth = true) {
  const headers = {}

  if (body && !(body instanceof FormData)) headers['Content-Type'] = 'application/json'
  if (requiresAuth) {
    const token = getToken()
    if (!token) throw new Error('Not authenticated. Please login.')
    headers['Authorization'] = `Bearer ${token}`
  }

  const options = { method, headers }
  if (body) options.body = body instanceof FormData ? body : JSON.stringify(body)

  const response = await fetch(`${BASE_URL}${path}`, options)

  if (response.status === 401) {
    localStorage.removeItem('finwise_token')
    localStorage.removeItem('finwise_user')
    window.location.href = '/login'
    throw new Error('Session expired. Please login again.')
  }

  let data
  try {
    data = await response.json()
  } catch {
    if (!response.ok) throw new Error(`Server error: ${response.status}`)
    return null
  }

  if (!response.ok) {
    const message = data?.detail || data?.message || `Request failed: ${response.status}`
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message))
  }
  return data
}

// ── Auth ────────────────────────────────────────────────────────────────────

export const authAPI = {
  register: (name, email, password) =>
    request('POST', '/api/v1/auth/register', { name, email, password }, false),

  login: (email, password) =>
    request('POST', '/api/v1/auth/login', { email, password }, false),

  me: () => request('GET', '/api/v1/auth/me'),
}

// ── Baseline / Profile ─────────────────────────────────────────────────────

export const baselineAPI = {
  get: () => request('GET', '/api/v1/baseline'),
  save: (data) => request('POST', '/api/v1/baseline', data),
}

// ── Decisions / Purchase Simulator ─────────────────────────────────────────

export const decisionsAPI = {
  simulate: (data) => request('POST', '/api/v1/decisions/simulate', data),
  logDecision: (data) => request('POST', '/api/v1/decisions/log', data),
  getHistory: () => request('GET', '/api/v1/decisions/log'),
}

// ── Intelligence: summary, health, risk, recommendations, analytics ────────

export const insightsAPI = {
  summary: () => request('GET', '/api/v1/insights/summary'),
  healthScore: () => request('GET', '/api/v1/insights/health-score'),
  risk: () => request('GET', '/api/v1/insights/risk'),
  recommendations: () => request('GET', '/api/v1/insights/recommendations'),
  analytics: () => request('GET', '/api/v1/insights/analytics'),
  healthHistory: () => request('GET', '/api/v1/insights/health-history'),
}

// ── Financial Digital Twin ─────────────────────────────────────────────────

export const twinAPI = {
  simulate: (data) => request('POST', '/api/v1/twin/simulate', data),
  saveScenario: (data) => request('POST', '/api/v1/twin/scenarios', data),
  listScenarios: () => request('GET', '/api/v1/twin/scenarios'),
  deleteScenario: (id) => request('DELETE', `/api/v1/twin/scenarios/${id}`),
}

// ── Transaction Intelligence ───────────────────────────────────────────────

export const transactionsAPI = {
  upload: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return request('POST', '/api/v1/transactions/upload', fd)
  },
  list: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
    ).toString()
    return request('GET', `/api/v1/transactions${qs ? `?${qs}` : ''}`)
  },
  summary: () => request('GET', '/api/v1/transactions/summary'),
  loadSample: () => request('POST', '/api/v1/transactions/sample'),
  clearAll: () => request('DELETE', '/api/v1/transactions/all'),
}

// ── AI Copilot ──────────────────────────────────────────────────────────────

export const copilotAPI = {
  chat: (message) => request('POST', '/api/v1/copilot/chat', { message }),
  history: () => request('GET', '/api/v1/copilot/history'),
  clearHistory: () => request('DELETE', '/api/v1/copilot/history'),
  suggestions: () => request('GET', '/api/v1/copilot/suggestions'),
}

// ── Savings Goals & Emergency Fund ─────────────────────────────────────────

export const goalsAPI = {
  list: () => request('GET', '/api/v1/goals'),
  create: (data) => request('POST', '/api/v1/goals', data),
  update: (id, data) => request('PATCH', `/api/v1/goals/${id}`, data),
  remove: (id) => request('DELETE', `/api/v1/goals/${id}`),
  contribute: (id, amount, note) =>
    request('POST', `/api/v1/goals/${id}/contributions`, { amount, note }),
  contributions: (id) => request('GET', `/api/v1/goals/${id}/contributions`),
  emergencyFund: () => request('GET', '/api/v1/goals/emergency-fund'),
}

// ── Alerts ──────────────────────────────────────────────────────────────────

export const alertsAPI = {
  list: (unreadOnly = false, unresolvedOnly = false) => {
    const params = []
    if (unreadOnly) params.push('unread_only=true')
    if (unresolvedOnly) params.push('unresolved_only=true')
    return request('GET', `/api/v1/alerts${params.length ? `?${params.join('&')}` : ''}`)
  },
  refresh: () => request('POST', '/api/v1/alerts/refresh'),
  markRead: (id) => request('POST', `/api/v1/alerts/${id}/read`),
  resolve: (id) => request('POST', `/api/v1/alerts/${id}/resolve`),
  markAllRead: () => request('POST', '/api/v1/alerts/read-all'),
}

// ── Automation Engine ───────────────────────────────────────────────────────

export const automationAPI = {
  overview: () => request('GET', '/api/v1/automation/overview'),
  catalog: () => request('GET', '/api/v1/automation/catalog'),
  templates: () => request('GET', '/api/v1/automation/templates'),
  createFromTemplate: (code) => request('POST', '/api/v1/automation/templates/create', { code }),
  rules: () => request('GET', '/api/v1/automation/rules'),
  createRule: (data) => request('POST', '/api/v1/automation/rules', data),
  updateRule: (id, data) => request('PATCH', `/api/v1/automation/rules/${id}`, data),
  deleteRule: (id) => request('DELETE', `/api/v1/automation/rules/${id}`),
  runRule: (id) => request('POST', `/api/v1/automation/rules/${id}/run`),
  simulateRule: (payload) => request('POST', '/api/v1/automation/rules/simulate', payload),
  ruleExecutions: (id) => request('GET', `/api/v1/automation/rules/${id}/executions`),
  executions: (limit = 50) => request('GET', `/api/v1/automation/executions?limit=${limit}`),
  subscriptions: () => request('GET', '/api/v1/automation/subscriptions'),
  syncSubscriptions: () => request('POST', '/api/v1/automation/subscriptions/sync'),
  reviewSubscription: (id, confirm) =>
    request('POST', `/api/v1/automation/subscriptions/${id}/review`, { confirm }),
  reports: () => request('GET', '/api/v1/automation/reports'),
  reportDetail: (id) => request('GET', `/api/v1/automation/reports/${id}`),
  generateReport: (periodType, force = false) =>
    request('POST', '/api/v1/automation/reports/generate', { period_type: periodType, force }),
  evaluate: () => request('POST', '/api/v1/automation/evaluate'),
  schedulerStatus: () => request('GET', '/api/v1/automation/scheduler'),
}

// ── Reports ──────────────────────────────────────────────────────────────────

export const reportsAPI = {
  overview: (month) =>
    request('GET', `/api/v1/reports/overview${month ? `?month=${month}` : ''}`),
  exportUrl: (kind) => `${BASE_URL}/api/v1/reports/export/csv?kind=${kind}`,
}

// ── Security Center ─────────────────────────────────────────────────────────

export const securityAPI = {
  overview: () => request('GET', '/api/v1/security/overview'),
  changePassword: (current_password, new_password) =>
    request('POST', '/api/v1/security/change-password', { current_password, new_password }),
}

export default {
  authAPI, baselineAPI, decisionsAPI, insightsAPI, twinAPI,
  transactionsAPI, copilotAPI, goalsAPI, alertsAPI, reportsAPI, securityAPI,
  automationAPI,
}
