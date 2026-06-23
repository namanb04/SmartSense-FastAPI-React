import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Navbar }         from './components/Navbar'
import { ToastContainer } from './components/Toast'
import { useAuth }        from './hooks/useAuth'
import { useModels }      from './hooks/useModels'
import { useToast }       from './hooks/useToast'
import { LandingPage }    from './pages/LandingPage'
import { AuthPage }       from './pages/AuthPage'
import { AnalyzePage }    from './pages/AnalyzePage'
import { HistoryPage }    from './pages/HistoryPage'

// Navbar is hidden on '/' (landing) and '/auth' pages
function AppShell({ user, logout, bertReady, voiceReady, toast, login, signup }) {
  const { pathname } = useLocation()
  const showNav = pathname !== '/' && pathname !== '/auth'

  return (
    <>
      {showNav && <Navbar user={user} onLogout={logout} />}

      <Routes>
        {/* Landing — always public */}
        <Route path="/" element={<LandingPage />} />

        {/* Auth — redirect to /analyze if already logged in */}
        <Route path="/auth" element={
          user
            ? <Navigate to="/analyze" replace />
            : <AuthPage onLogin={login} onSignup={signup} />
        } />

        {/* Analyze — public for everyone, no login required */}
        <Route path="/analyze" element={
          <AnalyzePage
            bertReady={bertReady}
            voiceReady={voiceReady}
            user={user}
            toast={toast}
          />
        } />

        {/* History — requires login */}
        <Route path="/history" element={
          user
            ? <HistoryPage toast={toast} />
            : <Navigate to="/auth?tab=login" replace />
        } />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  )
}

export default function App() {
  const { user, loading, login, signup, logout } = useAuth()
  const { bertReady, voiceReady } = useModels()
  const { toasts, toast, dismiss } = useToast()

  if (loading) {
    return (
      <div style={{
        flex: 1, display: 'flex', alignItems: 'center',
        justifyContent: 'center', height: '100vh',
        color: 'var(--text-3)', fontSize: '13px',
      }}>
        Loading…
      </div>
    )
  }

  return (
    <>
      <AppShell
        user={user}
        logout={logout}
        login={login}
        signup={signup}
        bertReady={bertReady}
        voiceReady={voiceReady}
        toast={toast}
      />
      <ToastContainer toasts={toasts} onDismiss={dismiss} />
    </>
  )
}
