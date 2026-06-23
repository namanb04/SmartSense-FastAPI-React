/**
 * constants.js — Shared constants used across the frontend.
 * Colours match exactly what the Python backend returns in the `color` field.
 */

export const LEVEL_COLORS = {
  Low: {
    main:   '#00e5c3',
    dim:    'rgba(0, 229, 195, 0.1)',
    border: 'rgba(0, 229, 195, 0.3)',
  },
  Moderate: {
    main:   '#f5a623',
    dim:    'rgba(245, 166, 35, 0.1)',
    border: 'rgba(245, 166, 35, 0.3)',
  },
  High: {
    main:   '#ff4757',
    dim:    'rgba(255, 71, 87, 0.1)',
    border: 'rgba(255, 71, 87, 0.3)',
  },
}

export const WORD_COLORS = {
  stress: '#ff4757',   // '#e74c3c' from Python maps to this
  calm:   '#00e5c3',   // '#2ecc71' from Python maps to this
}

// The backend returns these exact hex values in the `color` field.
// Map them to our CSS variable names for consistency.
export const BACKEND_COLOR_MAP = {
  '#e74c3c': 'var(--high)',
  '#f39c12': 'var(--moderate)',
  '#2ecc71': 'var(--low)',
}

export const MODE_LABELS = {
  text:       { icon: '✍️',  label: 'Text' },
  voice:      { icon: '🎙️', label: 'Voice + Text' },
  text_only:  { icon: '📝',  label: 'Text-only' },
  multimodal: { icon: '🧠',  label: 'Multimodal' },
}

// Format a UTC ISO datetime string for display in the history table
export function formatDateTime(isoString) {
  const d = new Date(isoString)
  return d.toLocaleString([], {
    month:   'short',
    day:     'numeric',
    hour:    '2-digit',
    minute:  '2-digit',
  })
}
