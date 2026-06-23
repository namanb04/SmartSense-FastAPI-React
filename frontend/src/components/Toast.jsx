import styles from './Toast.module.css'

export function ToastContainer({ toasts, onDismiss }) {
  return (
    <div className={styles.container} aria-live="polite">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`${styles.toast} ${styles[t.type]}`}
          onClick={() => onDismiss(t.id)}
          role="alert"
        >
          <span className={styles.icon}>
            {t.type === 'error' ? '✗' : t.type === 'success' ? '✓' : 'ℹ'}
          </span>
          {t.message}
        </div>
      ))}
    </div>
  )
}
