import { supabase } from './supabase'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

// Identical GET requests made while one is already in flight share one network call.
// (React StrictMode runs effects twice in dev, which otherwise doubles every fetch.)
const inFlight = new Map()

export function apiFetch(path, options = {}) {
  const method = (options.method ?? 'GET').toUpperCase()
  if (method !== 'GET') return doFetch(path, options)
  if (!inFlight.has(path)) {
    const p = doFetch(path, options).finally(() => inFlight.delete(path))
    inFlight.set(path, p)
  }
  return inFlight.get(path)
}

/** fetch wrapper that attaches the current Supabase access token. */
async function doFetch(path, options = {}) {
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token

  const headers = { ...(options.headers ?? {}) }
  if (token) headers.Authorization = `Bearer ${token}`
  // FormData (file uploads) must NOT get a JSON type: the browser adds the multipart boundary.
  if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch(`${API_URL}${path}`, { ...options, headers })

  if (response.status === 401) {
    // Token missing/expired/rejected: end the session so the UI returns to /login.
    await supabase.auth.signOut()
  }
  if (!response.ok) {
    let detail = response.statusText
    try {
      detail = (await response.json()).detail ?? detail
      // FastAPI validation errors (422) arrive as a list of {loc, msg}.
      if (Array.isArray(detail)) {
        detail = detail.map((d) => `${d.loc?.slice(1).join('.') ?? ''}: ${d.msg}`).join('; ')
      }
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(response.status, detail)
  }
  return response.status === 204 ? null : response.json()
}

const json = (method, body) => ({ method, body: JSON.stringify(body) })

export const api = {
  me: () => apiFetch('/me'),
  jobs: {
    list: ({ status, q, limit = 50, offset = 0 } = {}) => {
      const params = new URLSearchParams({ limit, offset })
      if (status) params.set('status', status)
      if (q) params.set('q', q)
      return apiFetch(`/jobs?${params}`)
    },
    get: (id) => apiFetch(`/jobs/${id}`),
    create: (data) => apiFetch('/jobs', json('POST', data)),
    update: (id, data) => apiFetch(`/jobs/${id}`, json('PATCH', data)),
    setStatus: (id, status) => apiFetch(`/jobs/${id}/status`, json('POST', { status })),
    archive: (id) => apiFetch(`/jobs/${id}`, { method: 'DELETE' }),
  },
  candidates: {
    list: ({ q, limit = 50, offset = 0 } = {}) => {
      const params = new URLSearchParams({ limit, offset })
      if (q) params.set('q', q)
      return apiFetch(`/candidates?${params}`)
    },
    get: (id) => apiFetch(`/candidates/${id}`),
    create: (data) => apiFetch('/candidates', json('POST', data)),
    update: (id, data) => apiFetch(`/candidates/${id}`, json('PATCH', data)),
    remove: (id) => apiFetch(`/candidates/${id}`, { method: 'DELETE' }),
    uploadResume: (id, file) => {
      const body = new FormData()
      body.append('file', file)
      return apiFetch(`/candidates/${id}/resumes`, { method: 'POST', body })
    },
    getResume: (id, resumeId) => apiFetch(`/candidates/${id}/resumes/${resumeId}`),
    downloadUrl: (id, resumeId) => apiFetch(`/candidates/${id}/resumes/${resumeId}/download`),
  },
}
