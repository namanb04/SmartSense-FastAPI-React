/**
 * useModels.js — Polls GET /health until ML models are ready.
 *
 * Returns:
 *   bertReady:   boolean  — BERT + tokenizer loaded, /analyze is available
 *   voiceReady:  boolean  — VoiceStressCNN loaded, voice mode is available
 *   checking:    boolean  — currently polling
 *
 * Polling stops once both models are confirmed ready.
 * The hook starts polling as soon as it mounts.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchHealth } from '../services/api'

const POLL_INTERVAL_MS = 4000

export function useModels() {
  const [bertReady,  setBertReady]  = useState(false)
  const [voiceReady, setVoiceReady] = useState(false)
  const [checking,   setChecking]   = useState(true)
  const timerRef = useRef(null)

  const check = useCallback(async () => {
    try {
      const { models } = await fetchHealth()
      const bert  = models.bert && models.tokenizer
      const voice = models.voice_model

      setBertReady(bert)
      setVoiceReady(voice)
      setChecking(false)

      // Keep polling until BERT is ready; once ready, stop
      if (!bert) {
        timerRef.current = setTimeout(check, POLL_INTERVAL_MS)
      }
    } catch {
      // Backend not reachable yet — keep trying
      timerRef.current = setTimeout(check, POLL_INTERVAL_MS)
    }
  }, [])

  useEffect(() => {
    check()
    return () => clearTimeout(timerRef.current)
  }, [check])

  return { bertReady, voiceReady, checking }
}
