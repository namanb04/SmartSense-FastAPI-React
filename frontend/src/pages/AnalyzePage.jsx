import { useEffect, useRef, useState } from 'react'
import { analyzeStress, refreshSuggestions } from '../services/api'
import { createRecorder } from '../utils/audio'
import { ApiError } from '../services/api'
import { LEVEL_COLORS } from '../utils/constants'
import { Keyboard, Mic, Search, AlertCircle } from "lucide-react"
import styles from './AnalyzePage.module.css'

export function AnalyzePage({ voiceReady, bertReady, toast }) {
  // ── Input state ───────────────────────────────────────────────────────────
  const [mode,       setMode]       = useState('text')   // 'text' | 'voice'
  const [typedText,  setTypedText]  = useState('')
  const [transcript, setTranscript] = useState('')
  const [micState,   setMicState]   = useState('idle')   // 'idle'|'listening'|'done'
  const [audioCaptured, setAudioCaptured] = useState(false)

  // ── Analysis state ────────────────────────────────────────────────────────
  const [analyzing, setAnalyzing] = useState(false)
  const [result,    setResult]    = useState(null)

  // ── Session trend ─────────────────────────────────────────────────────────
  const [sessionHistory, setSessionHistory] = useState([])

  // ── Suggestions refresh ───────────────────────────────────────────────────
  const [refreshingSuggestions, setRefreshingSuggestions] = useState(false)
  const [suggestions,  setSuggestions]  = useState(null)
  const [suggestionsAi, setSuggestionsAi] = useState(false)

  // ── Mic recorder ─────────────────────────────────────────────────────────
  const recorderRef = useRef(null)
  const resultsRef  = useRef(null)

  useEffect(() => {
    recorderRef.current = createRecorder({
      onTranscriptUpdate: (text) => setTranscript(text),
      onStateChange: (state) => {
        setMicState(state)
        if (state === 'done') {
          const { wavBlob } = recorderRef.current.getResult()
          setAudioCaptured(!!wavBlob)
        }
      },
      onError: (msg) => toast(msg, 'error'),
    })
    return () => recorderRef.current?.reset()
  }, [toast])

  // ── Mode switch ───────────────────────────────────────────────────────────
  function switchMode(newMode) {
    if (newMode === mode) return
    recorderRef.current?.reset()
    setTranscript(''); setAudioCaptured(false); setMicState('idle')
    setMode(newMode)
  }

  // ── Mic toggle ────────────────────────────────────────────────────────────
  async function toggleMic() {
    if (micState === 'listening') {
      await recorderRef.current.stop()
    } else {
      await recorderRef.current.start()
    }
  }

  // ── Run analysis ──────────────────────────────────────────────────────────
  async function runAnalysis() {
    const text = mode === 'text' ? typedText.trim() : transcript.trim()
    if (!text) {
      toast(
        mode === 'text'
          ? 'Please type something first.'
          : 'Please speak into the mic first.',
        'error'
      )
      return
    }

    const { wavBlob } = recorderRef.current?.getResult() ?? {}
    setAnalyzing(true)

    try {
      const data = await analyzeStress({ text, mode, wavBlob: wavBlob ?? null })
      setResult(data)
      setSuggestions(data.coping_suggestions)
      setSuggestionsAi(data.suggestions_used_ai)

      setSessionHistory((prev) => [
        ...prev,
        {
          time:        new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          stress_prob: data.stress_prob,
          level:       data.level,
        },
      ])

      // Scroll to results after a short delay (allows render)
      setTimeout(() => {
        resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }, 100)
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        toast('Session expired — please sign in again.', 'error')
      } else {
        toast(err.message, 'error')
      }
    } finally {
      setAnalyzing(false)
    }
  }

  // ── Refresh suggestions ───────────────────────────────────────────────────
  async function handleRefreshSuggestions() {
    if (!result) return
    const text = mode === 'text' ? typedText.trim() : transcript.trim()
    setRefreshingSuggestions(true)
    try {
      const data = await refreshSuggestions(text, result.level)
      setSuggestions(data.suggestions)
      setSuggestionsAi(data.used_ai)
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setRefreshingSuggestions(false)
    }
  }

  // ── Mic status copy ───────────────────────────────────────────────────────
  const micStatusText = {
    idle:      'Click the mic to start speaking',
    listening: '🔴 Listening…',
    done:      audioCaptured
      ? ' Audio captured · Multimodal analysis will run'
      : ' No audio captured · Text-only analysis will run',
  }[micState]

  const levelColors = result ? LEVEL_COLORS[result.level] : null

  return (
    <div className={styles.page}>
      <div className={styles.content}>

        {/* ── Models loading banner ─────────────────────────────────────── */}
        {!bertReady && (
          <div className={styles.loadingBanner}>
            <span className={styles.spinner} />
            ML models are loading — analysis will be available in a moment…
          </div>
        )}

        {/* ── Mode toggle ──────────────────────────────────────────────── */}
        <div className={styles.sectionLabel}>Input mode</div>
        <div className={styles.modeToggle}>
          <button
            className={`${styles.modeBtn} ${mode === 'text' ? styles.active : ''}`}
            onClick={() => switchMode('text')}
          >
            <Keyboard size={18} /> Text
          </button>
          <button
            className={`${styles.modeBtn} ${mode === 'voice' ? styles.active : ''}`}
            onClick={() => switchMode('voice')}
            disabled={!voiceReady}
            title={!voiceReady ? 'Voice model not loaded — text-only mode' : undefined}
          >
            <Mic size={18} /> Voice + Text
          </button>
        </div>

        {/* ── Text input ───────────────────────────────────────────────── */}
        {mode === 'text' && (
          <textarea
            className={styles.textInput}
            value={typedText}
            onChange={(e) => setTypedText(e.target.value)}
            placeholder="Type how you're feeling…"
            maxLength={5000}
          />
        )}

        {/* ── Voice input ──────────────────────────────────────────────── */}
        {mode === 'voice' && (
          <div className={styles.voicePanel}>
            <div className={styles.micRow}>
              <button
                className={`${styles.micBtn} ${micState === 'listening' ? styles.listening : ''}`}
                onClick={toggleMic}
                aria-label={micState === 'listening' ? 'Stop recording' : 'Start recording'}
              >
                {micState === 'listening' ? '⏹' : '🎙'}
              </button>
              <span className={`${styles.micStatus} ${styles[micState]}`}>
                {micStatusText}
              </span>
            </div>

            {transcript && (
              <div className={styles.transcriptPreview}>
                <div className={styles.transcriptLabel}>Transcript</div>
                {transcript}
              </div>
            )}
          </div>
        )}

        {/* ── Analyze button ────────────────────────────────────────────── */}
        <div className={styles.analyzeRow}>
          <button
            className={styles.analyzeBtn}
            onClick={runAnalysis}
            disabled={analyzing || !bertReady}
          >
            {analyzing
              ? <><span className={styles.spinner} /> Analyzing…</>
              : '🔍 Analyze Stress'
            }
          </button>
          <span className={styles.disclaimer}>Not a medical diagnosis tool</span>
        </div>

        {/* ═══════════════════ RESULTS ════════════════════════════════════ */}
        {result && (
          <div className={styles.results} ref={resultsRef}>
            <div className={styles.divider} />

            {/* Fusion info bar */}
            <div className={`${styles.fusionBar} ${result.fusion_mode === 'multimodal' ? styles.multimodal : ''}`}>
              {result.fusion_mode === 'multimodal'
                ? ` Multimodal result — Text: ${result.text_prob}% · Voice: ${result.voice_prob}% · Fused: ${result.stress_prob}%`
                : ' Text-only analysis'
              }
            </div>

            {/* Level headline + badge */}
            <div className={styles.resultHeader}>
              <h2 className={styles.resultTitle}>{result.level} Stress</h2>
              <span
                className={styles.levelBadge}
                style={{
                  background:   levelColors.dim,
                  borderColor:  levelColors.border,
                  color:        levelColors.main,
                }}
              >
                {result.level}
              </span>
            </div>

            {/* Stress gauge */}
            <div className={styles.gaugeWrap}>
              <div className={styles.gaugeLabels}>
                <span>Stress probability</span>
                <span style={{ color: levelColors.main }}>{result.stress_prob}%</span>
              </div>
              <div className={styles.gaugeTrack}>
                <div className={styles.gaugeZone} style={{ left: '0%',   width: '35%', background: 'rgba(0,229,195,0.08)' }} />
                <div className={styles.gaugeZone} style={{ left: '35%',  width: '30%', background: 'rgba(245,166,35,0.08)' }} />
                <div className={styles.gaugeZone} style={{ left: '65%',  width: '35%', background: 'rgba(255,71,87,0.08)' }} />
                <div
                  className={styles.gaugeFill}
                  style={{
                    width:      `${result.stress_prob}%`,
                    background: levelColors.main,
                  }}
                />
              </div>
            </div>

            {/* Confidence bars */}
            <div className={styles.confBars}>
              <ConfBar label="Stress"    value={result.stress_prob}    color="var(--high)" />
              <ConfBar label="No Stress" value={result.no_stress_prob} color="var(--low)"  />
            </div>

            <div className={styles.divider} />

            {/* Word contributions */}
            <div className={styles.sectionTitle}>Word Contribution Analysis</div>
            <div className={styles.sectionCaption}>Which words drove the stress prediction (attention-based)</div>
            <WordChart tokens={result.word_contributions} />

            <div className={styles.divider} />

            {/* Coping suggestions */}
            <div className={styles.sectionTitle}>Coping Suggestions</div>
            <div className={styles.aiCaption}>
              {suggestionsAi
                ? 'Personalised suggestions powered by Gemini AI · Not medical advice'
                : 'General wellness tips · Not medical advice'
              }
            </div>
            <SuggestionsGrid suggestions={suggestions} />
            <button
              className={styles.refreshBtn}
              onClick={handleRefreshSuggestions}
              disabled={refreshingSuggestions}
            >
              {refreshingSuggestions ? 'Refreshing…' : '🔄 Refresh suggestions'}
            </button>

            {/* Session trend */}
            {sessionHistory.length >= 2 && (
              <>
                <div className={styles.divider} />
                <div className={styles.sectionTitle}>Session Trend</div>
                <SessionTrend history={sessionHistory} />
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

// ── Sub-components ─────────────────────────────────────────────────────────

function ConfBar({ label, value, color }) {
  return (
    <div className={styles.confItem}>
      <div className={styles.confLabelRow}>
        <span>{label}</span>
        <span style={{ color }}>{value}%</span>
      </div>
      <div className={styles.confTrack}>
        <div
          className={styles.confFill}
          style={{ width: `${value}%`, background: color }}
        />
      </div>
    </div>
  )
}

function WordChart({ tokens }) {
  if (!tokens || tokens.length === 0) {
    return <p className={styles.unavailable}>Word analysis unavailable</p>
  }
  const maxAbs = Math.max(...tokens.map((t) => Math.abs(t.score)))

  return (
    <div className={styles.wordChart}>
      {tokens.map((token, i) => {
        const pct      = maxAbs > 0 ? (Math.abs(token.score) / maxAbs) * 44 : 0
        const isStress = token.score >= 0

        return (
          <div key={i} className={styles.wordRow}>
            <div className={styles.wordLabel}>{token.token}</div>
            <div className={styles.wordBarWrap}>
              <div className={styles.centreLine} />
              <div
                className={styles.wordBar}
                style={{
                  width:      `${pct}%`,
                  background: token.color,
                  opacity:    0.85,
                  ...(isStress
                    ? { left: '50%' }
                    : { right: '50%' }
                  ),
                }}
              />
            </div>
            <div className={styles.wordScore}>
              {token.score > 0 ? '+' : ''}{token.score.toFixed(3)}
            </div>
          </div>
        )
      })}
      <div className={styles.wordLegend}>
        <span style={{ color: 'var(--high)' }}>■ Stress-contributing</span>
        <span style={{ color: 'var(--low)' }}>■ Calm-contributing</span>
      </div>
    </div>
  )
}

function SuggestionsGrid({ suggestions }) {
  if (!suggestions || suggestions.length === 0) {
    return <p className={styles.unavailable}>Suggestions unavailable</p>
  }
  return (
    <div className={styles.suggestionsGrid}>
      {suggestions.map((tip, i) => (
        <div key={i} className={styles.suggestionCard}>{tip}</div>
      ))}
    </div>
  )
}

function SessionTrend({ history }) {
  const MAX = 12
  const shown = history.slice(-MAX)

  return (
    <div className={styles.trendWrap}>
      {shown.map((h, i) => {
        const colors = LEVEL_COLORS[h.level]
        return (
          <div key={i} className={styles.trendCol}>
            <div
              className={styles.trendDot}
              style={{ background: colors.main, boxShadow: `0 0 6px ${colors.main}` }}
              title={`${h.time} · ${h.stress_prob}% · ${h.level}`}
            />
            <div className={styles.trendTime}>{h.time}</div>
          </div>
        )
      })}
    </div>
  )
}
