/**
 * useToast.js — Lightweight toast notification system.
 *
 * Usage:
 *   const { toasts, toast } = useToast()
 *   toast('Analysis complete!', 'success')
 *   toast('Something failed', 'error')
 *   toast('Models loading...', 'info')
 *
 * Toasts auto-dismiss after 3.5 seconds.
 * Pass the toasts array to the <ToastContainer /> component.
 */

import { useCallback, useRef, useState } from 'react'

export function useToast() {
  const [toasts, setToasts] = useState([])
  const nextId = useRef(0)

  const toast = useCallback((message, type = 'info') => {
    const id = ++nextId.current
    setToasts((prev) => [...prev, { id, message, type }])
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
    }, 3500)
  }, [])

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  return { toasts, toast, dismiss }
}
