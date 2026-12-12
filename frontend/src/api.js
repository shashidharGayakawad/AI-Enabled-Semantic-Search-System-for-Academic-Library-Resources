// Thin client for the FastAPI backend. All requests carry the JWT; a 401 logs the user out.
export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const TOKEN_KEY = 'library_token'

// localStorage can throw (private windows, blocked storage), so every access is guarded.
export const tokenStore = {
  get() { try { return localStorage.getItem(TOKEN_KEY) } catch { return null } },
  set(token) { try { localStorage.setItem(TOKEN_KEY, token) } catch { /* ignore */ } },
  clear() { try { localStorage.removeItem(TOKEN_KEY) } catch { /* ignore */ } },
}

let onUnauthorized = () => {}
export function setUnauthorizedHandler(fn) { onUnauthorized = fn }

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// FastAPI returns {detail: "text"} or, for validation errors, {detail: [{loc, msg}, ...]}.
export function errorMessage(body, status) {
  const detail = body && body.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => {
      const field = Array.isArray(d.loc) ? d.loc.filter((p) => p !== 'body' && p !== 'query').join('.') : ''
      return field ? `${field}: ${d.msg}` : d.msg
    }).join('; ')
  }
  return `Request failed (${status})`
}

function buildUrl(path, params) {
  const url = new URL(API_URL + path)
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v)
  })
  return url.toString()
}

async function request(path, { method = 'GET', params, json, body, headers = {}, signal, auth = true, raw = false } = {}) {
  const h = { ...headers }
  const token = tokenStore.get()
  if (auth && token) h.Authorization = `Bearer ${token}`
  if (json !== undefined) h['Content-Type'] = 'application/json'

  let res
  try {
    res = await fetch(buildUrl(path, params), {
      method, headers: h, signal,
      body: json !== undefined ? JSON.stringify(json) : body,
    })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new ApiError(0, 'Cannot reach the server. Check that the backend is running.')
  }

  if (!res.ok) {
    let data = null
    try { data = await res.json() } catch { /* not JSON */ }
    if (res.status === 401 && auth && token) {
      tokenStore.clear()
      onUnauthorized()
    }
    throw new ApiError(res.status, errorMessage(data, res.status))
  }
  if (raw) return res
  if (res.status === 204) return null
  return res.json()
}

export const api = {
  // auth
  login: (email, password) => request('/auth/login', {
    method: 'POST', auth: false,
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ username: email, password }).toString(),
  }),
  register: (data) => request('/auth/register', { method: 'POST', json: data, auth: false }),
  me: () => request('/auth/me'),

  // search & discovery
  search: (params, signal) => request('/search', { params, signal }),
  getResource: (id) => request(`/resources/${id}`),
  similar: (id, limit = 5) => request(`/resources/${id}/similar`, { params: { limit } }),
  bookmarks: (params) => request('/bookmarks', { params }),
  addBookmark: (id) => request(`/bookmarks/${id}`, { method: 'PUT' }),
  removeBookmark: (id) => request(`/bookmarks/${id}`, { method: 'DELETE' }),
  history: (limit = 20) => request('/history', { params: { limit } }),
  deleteHistory: (id) => request(`/history/${id}`, { method: 'DELETE' }),
  clearHistory: () => request('/history', { method: 'DELETE' }),

  // AI
  ask: (question, top_k = 5) => request('/ai/ask', { method: 'POST', json: { question, top_k } }),
  summary: (id) => request(`/ai/summary/${id}`),
  summarizeResults: (query, top_k = 5) => request('/ai/summarize-results', { method: 'POST', json: { query, top_k } }),
  suggestions: (q) => request('/ai/suggestions', { params: { q } }),

  // borrowing
  requestLoan: (resource_id) => request('/loans', { method: 'POST', json: { resource_id } }),
  myLoans: () => request('/loans/mine'),
  cancelLoan: (id) => request(`/loans/${id}/cancel`, { method: 'POST' }),
  loans: (view, params) => request('/loans', { params: { view, ...params } }),
  loanCounts: () => request('/loans/counts'),
  assignLoan: (id) => request(`/loans/${id}/assign`, { method: 'POST' }),
  rejectLoan: (id, note) => request(`/loans/${id}/reject`, { method: 'POST', json: { note: note || null } }),
  collectLoan: (id) => request(`/loans/${id}/collect`, { method: 'POST' }),
  returnLoan: (id) => request(`/loans/${id}/return`, { method: 'POST' }),

  // notifications
  notifications: (limit = 20) => request('/notifications', { params: { limit } }),
  readNotification: (id) => request(`/notifications/${id}/read`, { method: 'POST' }),
  readAllNotifications: () => request('/notifications/read-all', { method: 'POST' }),

  // librarian / admin
  listResources: (params) => request('/resources', { params }),
  createResource: (data) => request('/resources', { method: 'POST', json: data }),
  updateResource: (id, data) => request(`/resources/${id}`, { method: 'PATCH', json: data }),
  deleteResource: (id) => request(`/resources/${id}`, { method: 'DELETE' }),
  uploadFile: (id, file) => {
    const form = new FormData()
    form.append('file', file)
    return request(`/resources/${id}/file`, { method: 'POST', body: form })
  },
  users: () => request('/users'),
  setRole: (id, role) => request(`/users/${id}/role`, { method: 'PATCH', json: { role } }),
  deleteUser: (id) => request(`/users/${id}`, { method: 'DELETE' }),
}

// The file endpoint needs the Authorization header, so it is fetched and saved as a blob.
export async function downloadFile(resource) {
  const res = await request(`/resources/${resource.id}/file`, { raw: true })
  const blob = await res.blob()
  const ext = blob.type.includes('pdf') ? '.pdf' : '.txt'
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${resource.title.replace(/[^\w]+/g, '_').slice(0, 60)}${ext}`
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
