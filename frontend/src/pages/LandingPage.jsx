import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import styles from './LandingPage.module.css'
import {Activity,Mic,ScanSearch,Sparkles,LineChart,ShieldCheck,PenSquare,BrainCircuit,Lightbulb} from "lucide-react";

// ── Inline demo — calls /analyze without auth ──────────────────────────────
const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

async function demoAnalyze(text) {
  const fd = new FormData()
  fd.append('text', text)
  fd.append('mode', 'text')
  // Demo endpoint — no JWT required (added to backend below)
  const res = await fetch(`${API_BASE}/analyze`, { method: 'POST', body: fd })
  if (!res.ok) throw new Error('Analysis failed')
  return res.json()
}

// ── Level colours ──────────────────────────────────────────────────────────
const LEVEL = {
  Low:      { color: '#00e5c3', label: 'Low Stress',      bg: 'rgba(0,229,195,0.08)' },
  Moderate: { color: '#f5a623', label: 'Moderate Stress', bg: 'rgba(245,166,35,0.08)' },
  High:     { color: '#ff4757', label: 'High Stress',     bg: 'rgba(255,71,87,0.08)' },
}

const DEMO_PROMPTS = [
  "I can't stop thinking about my deadlines and I haven't slept properly in days.",
  "Just finished a long walk. Feeling refreshed and present.",
  "The presentation went badly and now my manager wants a meeting. I'm spiraling.",
  "Had a great weekend with family. Everything feels manageable right now.",
  "I'm overwhelmed with everything on my plate and don't know where to start.",
]

// ── Animated gauge ─────────────────────────────────────────────────────────
function Gauge({ value, color }) {
  const [displayed, setDisplayed] = useState(0)
  useEffect(() => {
    let start = null
    const duration = 900
    const from = 0
    const to = value
    function step(ts) {
      if (!start) start = ts
      const progress = Math.min((ts - start) / duration, 1)
      const ease = 1 - Math.pow(1 - progress, 3)
      setDisplayed(Math.round(from + (to - from) * ease))
      if (progress < 1) requestAnimationFrame(step)
    }
    requestAnimationFrame(step)
  }, [value])

  const circumference = 2 * Math.PI * 54
  const offset = circumference - (displayed / 100) * circumference

  return (
    <div className={styles.gaugeWrap}>
      <svg viewBox="0 0 120 120" className={styles.gaugeSvg}>
        <circle cx="60" cy="60" r="54" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="10"/>
        <circle
          cx="60" cy="60" r="54"
          fill="none"
          stroke={color}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          transform="rotate(-90 60 60)"
          style={{ transition: 'stroke-dashoffset 0.05s linear', filter: `drop-shadow(0 0 8px ${color})` }}
        />
        <text x="60" y="56" textAnchor="middle" fill="white" fontSize="22" fontWeight="700" fontFamily="'Syne', sans-serif">{displayed}</text>
        <text x="60" y="72" textAnchor="middle" fill="rgba(255,255,255,0.4)" fontSize="10" fontFamily="'DM Mono', monospace">STRESS %</text>
      </svg>
    </div>
  )
}

// ── Animated word bars ─────────────────────────────────────────────────────
function WordBars({ tokens }) {
  if (!tokens?.length) return null
  const max = Math.max(...tokens.map(t => Math.abs(t.score)))
  return (
    <div className={styles.wordBars}>
      {tokens.slice(0, 6).map((t, i) => {
        const pct = max > 0 ? (Math.abs(t.score) / max) * 100 : 0
        return (
          <div key={i} className={styles.wordBarRow}>
            <span className={styles.wordBarLabel}>{t.token}</span>
            <div className={styles.wordBarTrack}>
              <div
                className={styles.wordBarFill}
                style={{ width: `${pct}%`, background: t.color, animationDelay: `${i * 0.07}s` }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}

// ── Floating stat cards (background decoration) ────────────────────────────
function FloatingCards() {
  return (
    <div className={styles.floatingCards} aria-hidden="true">
      
    </div>
  )
}

// ── Main component ─────────────────────────────────────────────────────────
export function LandingPage() {
  const navigate = useNavigate()
  const demoRef  = useRef(null)

  // Demo state
  const [demoText,    setDemoText]    = useState('')
  const [demoLoading, setDemoLoading] = useState(false)
  const [demoResult,  setDemoResult]  = useState(null)
  const [demoError,   setDemoError]   = useState('')

  async function handleDemo(e) {
    e.preventDefault()
    if (!demoText.trim()) return
    setDemoLoading(true)
    setDemoResult(null)
    setDemoError('')
    try {
      const data = await demoAnalyze(demoText.trim())
      setDemoResult(data)
    } catch {
      setDemoError('Could not reach the analysis server. Make sure the backend is running.')
    } finally {
      setDemoLoading(false)
    }
  }

  function fillPrompt(prompt) {
    setDemoText(prompt)
    setDemoResult(null)
    setDemoError('')
    demoRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  const levelInfo = demoResult ? LEVEL[demoResult.level] : null

  return (
    <div className={styles.page}>

      {/* ── Nav ──────────────────────────────────────────────────── */}
      <header className={styles.nav}>
        <div className={styles.navLogo}>Smart<span>Sense</span></div>
        <nav className={styles.navLinks}>
          <a href="#how-it-works">How it works</a>
          <a href="#features">What you get</a>
        </nav>
        <div className={styles.navActions}>
          <button className={styles.btnGhost} onClick={() => navigate('/auth')}>
            Sign in
          </button>
          <button className={styles.btnPrimary} onClick={() => navigate('/auth?tab=signup')}>
            Get started
          </button>
        </div>
      </header>

      {/* ── Hero ─────────────────────────────────────────────────── */}
      <section className={styles.hero}>
        <FloatingCards />

        <div className={styles.heroContent}>
          <div className={styles.heroBadge}>
            <span className={styles.badgeDot} />
            AI-Powered · Not a medical tool
          </div>

          <h1 className={styles.heroTitle}>
            Your mind speaks.<br />
            <em><i>We decode it</i></em><br />
          </h1>

          <p className={styles.heroSub}>
            SmartSense analyzes your text and voice to provide
            real-time stress insights, explain contributing factors,
            and help you track emotional patterns over time.
          </p>

          <div className={styles.heroCtas}>
            <button
              className={styles.btnHero}
              onClick={() => navigate('/auth?tab=signup')}
            >
              Create free account
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                <path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
            </button>
            {/* <button
              className={styles.btnOutline}
              onClick={() => navigate('/analyze')}
            >
              Try without signing up
            </button> */}
          </div>


          <div className={styles.heroMeta}>
            <span>Text & Voice Analysis</span>
            <span className={styles.dot}>·</span>
            <span>Private History Tracking</span>
            <span className={styles.dot}>·</span>
            <span>AI-Powered Insights</span>
          </div>
        </div>

        <div className={styles.heroVisual}>
            <img
              src="/img.png"
              alt="SmartSense Visualization"
              className={styles.heroSphere}
            />
        </div>

      </section>

      {/* ── How it works ─────────────────────────────────────────── */}
      <section className={styles.how} id="how-it-works">
        <div className={styles.sectionInner}>
          <div className={styles.sectionTag}>How it works</div>
          <h2 className={styles.sectionTitle}>Three steps to clarity</h2>

          <div className={styles.steps}>
            <div className={styles.step}>
              <div className={styles.stepNum}>01</div>
              <div className={styles.stepIcon}><PenSquare size={20}/></div>
              <h3>Type or speak</h3>
              <p>Write how you're feeling, or use voice mode. SmartSense transcribes and analyses both simultaneously.</p>
            </div>
            <div className={styles.stepArrow}>→</div>
            <div className={styles.step}>
              <div className={styles.stepNum}>02</div>
              <div className={styles.stepIcon}><BrainCircuit size={20}/></div>
              <h3>AI analyses</h3>
              <p>BERT reads your text for stress patterns. VoiceStressCNN reads your audio. Both results are fused into one verdict.</p>
            </div>
            <div className={styles.stepArrow}>→</div>
            <div className={styles.step}>
              <div className={styles.stepNum}>03</div>
              <div className={styles.stepIcon}><Lightbulb size={20}/></div>
              <h3>Get insight</h3>
              <p>See which words drove the prediction, your stress percentage, and personalised coping suggestions from Gemini AI.</p>
            </div>
          </div>
        </div>
      </section>

      {/* ── Features ─────────────────────────────────────────────── */}
      <section className={styles.features} id="features">
        <div className={styles.sectionInner}>
          <div className={styles.sectionTag}>What you get</div>
          <h2 className={styles.sectionTitle}>Built for awareness,<br/>not diagnosis</h2>

          <div className={styles.featureGrid}>
            <div className={styles.featureCard}>
              <div className={styles.featureIcon}><Activity size={22} strokeWidth={2}/></div>
              <h3>Stress gauge</h3>
              <p>Visual 0–100% stress probability with Low / Moderate / High classification and colour coding.</p>
            </div>
            <div className={styles.featureCard}>
              <div className={styles.featureIcon}> <Mic size={22} strokeWidth={2} /></div>
              <h3>Voice + text fusion</h3>
              <p>Speak and the app captures both your words and your voice tone. Two models, one fused result.</p>
            </div>
            <div className={styles.featureCard}>
              <div className={styles.featureIcon}><ScanSearch size={22} strokeWidth={2}/></div>
              <h3>Word contributions</h3>
              <p>Attention-based chart shows exactly which words in your message pushed the prediction toward stress or calm.</p>
            </div>
            <div className={styles.featureCard}>
              <div className={styles.featureIcon}><Sparkles size={22} strokeWidth={2} /></div>
              <h3>Gemini suggestions</h3>
              <p>Personalised coping strategies written by Gemini 2.5 Flash based on what you actually said — not generic advice.</p>
            </div>
            <div className={styles.featureCard}>
              <div className={styles.featureIcon}><LineChart size={22} strokeWidth={2} /></div>
              <h3>History dashboard</h3>
              <p>Track your stress over time. Filter by date, see trends, and understand your patterns.</p>
            </div>
            <div className={styles.featureCard}>
              <div className={styles.featureIcon}><ShieldCheck size={22} strokeWidth={2} /></div>
              <h3>Private by design</h3>
              <p>Your data belongs to you. Row-level security means only you can ever see your history.</p>
            </div>
          </div>
        </div>
      </section>

      {/* ── Demo ─────────────────────────────────────────────────── */}
      {/* <section className={styles.demoSection} id="demo" ref={demoRef}>
        <div className={styles.sectionInner}>
          <div className={styles.sectionTag}>Try it now</div>
          <h2 className={styles.sectionTitle}>No account needed</h2>
          <p className={styles.demoIntro}>
            Try the full app — text and voice mode — right now. No account needed.
            Sign up to save your results and track your stress history over time.
          </p>

         
          <div className={styles.promptChips}>
            {DEMO_PROMPTS.map((p, i) => (
              <button
                key={i}
                className={styles.chip}
                onClick={() => fillPrompt(p)}
              >
                {p.length > 55 ? p.slice(0, 55) + '…' : p}
              </button>
            ))}
          </div>

          
          <form onSubmit={handleDemo} className={styles.demoForm}>
            <textarea
              className={styles.demoInput}
              value={demoText}
              onChange={(e) => setDemoText(e.target.value)}
              placeholder="Type how you're feeling right now…"
              rows={4}
              maxLength={1000}
            />
            <div className={styles.demoFormRow}>
              <span className={styles.charCount}>{demoText.length}/1000</span>
              <button
                type="submit"
                className={styles.btnAnalyze}
                disabled={demoLoading || !demoText.trim()}
              >
                {demoLoading
                  ? <><span className={styles.spin} /> Analyzing…</>
                  : '🔍 Analyze stress'
                }
              </button>
            </div>
          </form>

         
          {demoError && (
            <div className={styles.demoError}>{demoError}</div>
          )}


          {demoResult && levelInfo && (
            <div
              className={styles.demoResult}
              style={{ background: levelInfo.bg, borderColor: `${levelInfo.color}33` }}
            >
              <div className={styles.demoResultLeft}>
                <Gauge value={demoResult.stress_prob} color={levelInfo.color} />
              </div>

              <div className={styles.demoResultRight}>
                <div
                  className={styles.demoLevel}
                  style={{ color: levelInfo.color }}
                >
                  {levelInfo.label}
                </div>

                <div className={styles.demoConfRow}>
                  <span>Stress</span>
                  <div className={styles.demoConfTrack}>
                    <div
                      className={styles.demoConfFill}
                      style={{ width: `${demoResult.stress_prob}%`, background: levelInfo.color }}
                    />
                  </div>
                  <span style={{ color: levelInfo.color }}>{demoResult.stress_prob}%</span>
                </div>
                <div className={styles.demoConfRow}>
                  <span>Calm</span>
                  <div className={styles.demoConfTrack}>
                    <div
                      className={styles.demoConfFill}
                      style={{ width: `${demoResult.no_stress_prob}%`, background: '#00e5c3' }}
                    />
                  </div>
                  <span style={{ color: '#00e5c3' }}>{demoResult.no_stress_prob}%</span>
                </div>

                {demoResult.word_contributions?.length > 0 && (
                  <>
                    <div className={styles.demoSubtitle}>Word contributions</div>
                    <WordBars tokens={demoResult.word_contributions} />
                  </>
                )}

                {demoResult.coping_suggestions?.length > 0 && (
                  <>
                    <div className={styles.demoSubtitle}>Quick tips</div>
                    <div className={styles.demoTips}>
                      {demoResult.coping_suggestions.slice(0, 2).map((tip, i) => (
                        <div key={i} className={styles.demoTip}>{tip}</div>
                      ))}
                    </div>
                  </>
                )}
              </div>

              <div className={styles.demoUpsell}>
                <span>Want voice analysis, full history, and all suggestions?</span>
                <button
                  className={styles.btnPrimary}
                  onClick={() => navigate('/auth?tab=signup')}
                >
                  Create free account →
                </button>
              </div>
            </div>
          )}
        </div>
      </section> */}

      {/* ── CTA ──────────────────────────────────────────────────── */}
      <section className={styles.cta}>
        <div className={styles.ctaInner}>
          <h2 className={styles.ctaTitle}>Start understanding<br/>your stress today.</h2>
          <p className={styles.ctaSub}>Free to use. No credit card. Your data stays yours.</p>
          <button
            className={styles.btnHero}
            onClick={() => navigate('/auth?tab=signup')}
          >
            Get started for free
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </button>
        </div>
      </section>

      {/* ── Footer ───────────────────────────────────────────────── */}
      <footer className={styles.footer}>
        <div className={styles.footerLogo}>Smart<span>Sense</span></div>
        <p className={styles.footerDisclaimer}>
          SmartSense is an awareness tool only. It is not a medical device,
          does not provide clinical diagnosis, and should not replace
          professional mental health support.
        </p>
      </footer>

    </div>
  )
}
