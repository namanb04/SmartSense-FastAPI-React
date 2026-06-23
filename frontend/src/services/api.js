/**
 * api.js — All calls to the FastAPI backend.
 *
 * Every function here:
 *  1. Gets a fresh JWT from Supabase (handles auto-refresh)
 *  2. Makes the fetch call
 *  3. Throws an ApiError on non-2xx so callers can catch and show toasts
 *
 * Usage:
 *   import { analyzeText, fetchHistory } from '../lib/api'
 *   const result = await analyzeText({ text, mode, wavBlob })
 */

import { supabase } from './supabase'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

// ── Error type ──────────────────────────────────────────────────────────────

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name    = 'ApiError'
    this.status  = status
  }
}

async function getJwt() {
  try {
    const { data: { session } } = await supabase.auth.getSession()
    return session?.access_token ?? null
  } catch {
    return null
  }
}

// ── Core fetch wrapper ──────────────────────────────────────────────────────

async function apiFetch(path, options = {}) {
  const jwt = await getJwt()

  if (!jwt) {
    throw new ApiError('Not authenticated', 401)
  }

  const headers = {
    Authorization: `Bearer ${jwt}`,
    ...options.headers,
  }

  let res
  try {
    res = await fetch(`${API_BASE}${path}`, { ...options, headers })
  } catch {
    throw new ApiError('Cannot reach server. Is the backend running?', 0)
  }

  if (res.status === 204) return null

  if (res.status === 401) {
    throw new ApiError('Session expired. Please log in again.', 401)
  }

  if (res.status === 429) {
    const retryAfter = res.headers.get('Retry-After') || '60'
    throw new ApiError(
      `Too many analyses. Try again in ${retryAfter} second${retryAfter === '1' ? '' : 's'}.`,
      429
    )
  }

  if (res.status === 503) {
    throw new ApiError('Models are still loading. Please wait a moment.', 503)
  }

  if (!res.ok) {
    let detail = `Server error (${res.status})`
    try {
      detail = (await res.json()).detail ?? detail
    } catch {}
    throw new ApiError(detail, res.status)
  }

  return res.json()
}

async function openFetch(path, options = {}, retried = false) {
  // const jwt = await getJwt()
  const jwt = retried ? null : await getJwt()

  const headers = {
    ...(jwt ? { Authorization: `Bearer ${jwt}` } : {}),
    ...options.headers,
  }

  let res

  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    })
  } catch {
    throw new ApiError('Cannot reach server. Is the backend running?', 0)
  }

  if (res.status === 401 && !retried) {
    return openFetch(path, options, true)
  }


  if (res.status === 204) return null

  if (res.status === 429) {
    const retryAfter = res.headers.get('Retry-After') || '60'
    throw new ApiError(
      `Too many analyses. Try again in ${retryAfter} second${retryAfter === '1' ? '' : 's'}.`,
      429
    )
  }

  if (res.status === 503) {
    throw new ApiError('Models are still loading. Please wait a moment.', 503)
  }

  if (!res.ok) {
    let detail = `Server error (${res.status})`

    try {
      detail = (await res.json()).detail ?? detail
    } catch {}

    throw new ApiError(detail, res.status)
  }

  return res.json()
}

// ── Health ──────────────────────────────────────────────────────────────────

/**
 * GET /health — no auth required.
 * Returns { status, models: { bert, tokenizer, voice_model } }
 */
export async function fetchHealth() {
  const res = await fetch(`${API_BASE}/health`)
  if (!res.ok) throw new ApiError('Health check failed', res.status)
  return res.json()
}

// ── Auth ────────────────────────────────────────────────────────────────────

/**
 * GET /auth/me — validates the stored JWT against the backend.
 * Returns { user_id, email }
 */
export async function fetchMe() {
  return apiFetch('/auth/me')
}

// ── Analyze ─────────────────────────────────────────────────────────────────

/**
 * POST /analyze — runs ML inference.
 *
 * @param {object} params
 * @param {string}    params.text     — transcript or typed text (required)
 * @param {string}    params.mode     — 'text' | 'voice'
 * @param {Blob|null} params.wavBlob  — WAV blob from mic pipeline, or null
 * @returns {Promise<AnalyzeResponse>}
 */
export async function analyzeStress({ text, mode, wavBlob = null }) {
  const fd = new FormData()
  fd.append('text', text)
  fd.append('mode', mode)
  if (mode === 'voice' && wavBlob) {
    fd.append('audio', wavBlob, 'recording.wav')
  }
  // Do NOT set Content-Type — browser sets it with the correct multipart boundary
  return openFetch('/analyze', { method: 'POST', body: fd })
}

// ── Suggestions ─────────────────────────────────────────────────────────────

/**
 * POST /suggestions — re-fetch Gemini coping suggestions.
 *
 * @param {string} text   — the analysed text
 * @param {string} level  — 'Low' | 'Moderate' | 'High'
 * @returns {Promise<{ suggestions: string[], used_ai: boolean }>}
 */
export async function refreshSuggestions(text, level) {
  return openFetch('/suggestions', {
    method:  'POST',
    headers: { 'Content-Type': 'application/json' },
    body:    JSON.stringify({ text, level }),
  })
}

// ── History ─────────────────────────────────────────────────────────────────

/**
 * GET /history — returns HistoryEntry[] newest first.
 *
 * @param {{ startDate?: string, endDate?: string, limit?: number }} filters
 */
export async function fetchHistory({ startDate, endDate, limit = 100 } = {}) {
  const params = new URLSearchParams()
  if (startDate) params.set('start_date', startDate)
  if (endDate)   params.set('end_date',   endDate)
  params.set('limit', String(limit))
  return apiFetch(`/history?${params}`)
}

/**
 * GET /history/stats — returns HistoryStats aggregate.
 */
export async function fetchHistoryStats() {
  return apiFetch('/history/stats')
}

/**
 * DELETE /history — deletes all history for current user.
 * Returns { deleted_count: number }
 */
export async function deleteAllHistory() {
  return apiFetch('/history', { method: 'DELETE' })
}

/**
 * DELETE /history/{id} — deletes a single entry.
 * Returns null (204 No Content).
 *
 * @param {string} entryId — UUID from HistoryEntry.id
 */
export async function deleteHistoryEntry(entryId) {
  return apiFetch(`/history/${entryId}`, { method: 'DELETE' })
}
