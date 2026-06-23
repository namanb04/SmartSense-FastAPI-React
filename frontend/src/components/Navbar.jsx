import { NavLink, useNavigate } from 'react-router-dom'
import styles from './Navbar.module.css'

export function Navbar({ user, onLogout }) {
  const navigate = useNavigate()

  return (
    <nav className={styles.nav}>
      <div
        className={styles.logo}
        onClick={() => navigate('/')}
        style={{ cursor: 'pointer' }}
      >
        Smart<span>Sense</span>
      </div>

      <div className={styles.center}>
        <NavLink
          to="/analyze"
          className={({ isActive }) =>
            `${styles.tab} ${isActive ? styles.active : ''}`
          }
        >
          Analyze
        </NavLink>
        {/* History only shown to logged-in users */}
        {user && (
          <NavLink
            to="/history"
            className={({ isActive }) =>
              `${styles.tab} ${isActive ? styles.active : ''}`
            }
          >
            History
          </NavLink>
        )}
      </div>

      <div className={styles.right}>
        {user ? (
          <>
            <span className={styles.email}>{user.email}</span>
            <button className={styles.signOut} onClick={onLogout}>
              Sign out
            </button>
          </>
        ) : (
          <>
            <button
              className={styles.signIn}
              onClick={() => navigate('/auth?tab=login')}
            >
              Sign in
            </button>
            <button
              className={styles.signUp}
              onClick={() => navigate('/auth?tab=signup')}
            >
              Sign up
            </button>
          </>
        )}
      </div>
    </nav>
  )
}
