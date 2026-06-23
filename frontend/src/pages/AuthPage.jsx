import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import styles from './AuthPage.module.css'

export function AuthPage({ onLogin, onSignup }) {
  const [searchParams]  = useSearchParams()
  const navigate        = useNavigate()

  // ?tab=signup from the landing page "Get started" button opens signup directly
  const [tab,      setTab]      = useState(searchParams.get('tab') === 'signup' ? 'signup' : 'login')
  const [email,    setEmail]    = useState('')
  const [password, setPassword] = useState('')
  const [loading,  setLoading]  = useState(false)
  const [error,    setError]    = useState('')
  const [success,  setSuccess]  = useState('')

  async function handleSubmit(e) {
    e.preventDefault()
    setError(''); setSuccess('')
    setLoading(true)
    try {
      if (tab === 'login') {
        await onLogin(email.trim(), password)
        // onAuthStateChange fires → App.jsx redirects to /analyze
      } else {
        await onSignup(email.trim(), password)
        setSuccess('Check your email to confirm your account, then sign in.')
        setEmail(''); setPassword('')
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  function switchTab(t) {
    setTab(t); setError(''); setSuccess('')
  }

  return (
    <div className={styles.wrap}>
      {/* Back to landing page */}
      <button
        className={styles.backBtn}
        onClick={() => navigate('/')}
      >
        ← Back
      </button>

      <div className={styles.card}>
        <div className={styles.logo}>Smart<span>Sense</span></div>
        <p className={styles.tagline}>Mental stress awareness · Not a medical tool</p>

        {/* Tab switcher */}
        <div className={styles.tabs}>
          <button
            className={`${styles.tabBtn} ${tab === 'login'  ? styles.active : ''}`}
            onClick={() => switchTab('login')}
            type="button"
          >
            Sign In
          </button>
          <button
            className={`${styles.tabBtn} ${tab === 'signup' ? styles.active : ''}`}
            onClick={() => switchTab('signup')}
            type="button"
          >
            Sign Up
          </button>
        </div>

        <form onSubmit={handleSubmit} className={styles.form}>
          <div className={styles.field}>
            <label htmlFor="auth-email">Email</label>
            <input
              id="auth-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
              autoComplete="email"
            />
          </div>

          <div className={styles.field}>
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={tab === 'signup' ? 'At least 6 characters' : '••••••••'}
              required
              minLength={6}
              autoComplete={tab === 'login' ? 'current-password' : 'new-password'}
            />
          </div>

          {error   && <div className={styles.error}>{error}</div>}
          {success && <div className={styles.success}>{success}</div>}

          <button type="submit" className={styles.submit} disabled={loading}>
            {loading
              ? (tab === 'login' ? 'Signing in…' : 'Creating account…')
              : (tab === 'login' ? 'Sign In'     : 'Create Account')
            }
          </button>
        </form>

        <p className={styles.switchHint}>
          {tab === 'login' ? "Don't have an account? " : "Already have an account? "}
          <button
            className={styles.switchLink}
            onClick={() => switchTab(tab === 'login' ? 'signup' : 'login')}
            type="button"
          >
            {tab === 'login' ? 'Sign up' : 'Sign in'}
          </button>
        </p>
      </div>
    </div>
  )
}
