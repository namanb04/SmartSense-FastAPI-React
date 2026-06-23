/**
 * useAuth.js — Authentication state and actions.
 *
 * Provides current session/user state and login/logout/signup functions.
 * Used at the app root to gate access to protected pages.
 *
 * Usage:
 *   const { user, loading, backendOk, login, signup, logout } = useAuth()
 */

import { useEffect, useState } from 'react'
import { supabase } from '../services/supabase'
import { fetchMe } from '../services/api'

export function useAuth() {
  const [user,      setUser]      = useState(null)
  const [loading,   setLoading]   = useState(true)   // true until session checked
  const [backendOk, setBackendOk] = useState(null)   // null=unchecked, true/false

  useEffect(() => {
    // Check for existing session on mount (restores from localStorage)
    supabase.auth.getSession().then(({ data: { session } }) => {
      setUser(session?.user ?? null)
      setLoading(false)

      // If there's a session, also verify the backend accepts the JWT.
      // This catches a misconfigured SUPABASE_JWT_SECRET on the server.
      if (session) {
        fetchMe()
          .then(() => setBackendOk(true))
          .catch(() => setBackendOk(false))
      }
    })

    // Listen for auth state changes (login, logout, token refresh, other tabs)
    const { data: { subscription } } = supabase.auth.onAuthStateChange(
      (_event, session) => {
        setUser(session?.user ?? null)
        if (!session) setBackendOk(null)
      }
    )

    return () => subscription.unsubscribe()
  }, [])

  async function login(email, password) {
    const { data, error } = await supabase.auth.signInWithPassword({ email, password })
    if (error) throw new Error(error.message)

    // Verify the FastAPI backend also accepts this JWT.
    // If this throws, the backend .env has a wrong SUPABASE_JWT_SECRET.
    try {
      await fetchMe()
      setBackendOk(true)
    } catch {
      setBackendOk(false)
      // Don't block login — the user is authenticated with Supabase.
      // The backend issue will surface as 401s on /analyze calls.
    }

    return data.user
  }

  async function signup(email, password) {
    const { error } = await supabase.auth.signUp({ email, password })
    if (error) throw new Error(error.message)
    // Returns without setting user — user must confirm email first
  }

  async function logout() {
    await supabase.auth.signOut()
    setBackendOk(null)
    // onAuthStateChange fires → setUser(null) → app redirects to login
  }

  return { user, loading, backendOk, login, signup, logout }
}