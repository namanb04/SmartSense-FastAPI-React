import { useCallback, useEffect, useState } from 'react'
import {
  deleteAllHistory,
  deleteHistoryEntry,
  fetchHistory,
  fetchHistoryStats,
} from '../services/api'
import { ApiError } from '../services/api'
import { LEVEL_COLORS, formatDateTime } from '../utils/constants'
import styles from './HistoryPage.module.css'

export function HistoryPage({ toast }) {
  const [entries,  setEntries]  = useState([])
  const [stats,    setStats]    = useState(null)
  const [loading,  setLoading]  = useState(true)
  const [startDate, setStartDate] = useState('')
  const [endDate,   setEndDate]   = useState('')

  const loadAll = useCallback(async (start, end) => {
    setLoading(true)
    try {
      const [entriesData, statsData] = await Promise.all([
        fetchHistory({ startDate: start || undefined, endDate: end || undefined }),
        fetchHistoryStats(),
      ])
      setEntries(entriesData)
      setStats(statsData)
    } catch (err) {
      if (err instanceof ApiError && err.status !== 401) {
        toast(err.message, 'error')
      }
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { loadAll('', '') }, [loadAll])

  function applyFilters() { loadAll(startDate, endDate) }

  function clearFilters() {
    setStartDate(''); setEndDate('')
    loadAll('', '')
  }

  async function handleDeleteEntry(id) {
    // Optimistic removal
    setEntries((prev) => prev.filter((e) => e.id !== id))
    try {
      await deleteHistoryEntry(id)
      toast('Entry deleted', 'success')
      // Refresh stats
      const statsData = await fetchHistoryStats()
      setStats(statsData)
    } catch (err) {
      toast(err.message, 'error')
      // Revert optimistic removal
      loadAll(startDate, endDate)
    }
  }

  async function handleDeleteAll() {
    if (!window.confirm('Delete ALL your history? This cannot be undone.')) return
    try {
      const { deleted_count } = await deleteAllHistory()
      setEntries([])
      setStats({ total_analyses: 0, avg_stress_pct: 0, most_common_level: '—', voice_pct: 0 })
      toast(`Deleted ${deleted_count} ${deleted_count === 1 ? 'entry' : 'entries'}`, 'success')
    } catch (err) {
      toast(err.message, 'error')
    }
  }

  return (
    <div className={styles.page}>
      <div className={styles.content}>

        {/* ── Stats cards ─────────────────────────────────────────────── */}
        <div className={styles.statsGrid}>
          <StatCard label="Total Analyses"   value={stats?.total_analyses    ?? '—'} />
          <StatCard label="Avg Stress"        value={stats ? `${stats.avg_stress_pct}%`    : '—'} />
          <StatCard label="Most Common Level" value={stats?.most_common_level ?? '—'} />
          <StatCard label="Voice Analyses"    value={stats ? `${stats.voice_pct}%`          : '—'} />
        </div>

        {/* ── Date filters ─────────────────────────────────────────────── */}
        <div className={styles.filters}>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className={styles.dateInput}
          />
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className={styles.dateInput}
          />
          <button className={styles.filterBtn} onClick={applyFilters}>Apply</button>
          <button className={styles.filterBtn} onClick={clearFilters}>Clear</button>
        </div>

        {/* ── Table ────────────────────────────────────────────────────── */}
        {loading ? (
          <div className={styles.loadingState}>
            <div className={styles.skeleton} />
            <div className={styles.skeleton} />
            <div className={styles.skeleton} />
          </div>
        ) : entries.length === 0 ? (
          <div className={styles.emptyState}>
            <div className={styles.emptyIcon}>📭</div>
            <div>No analyses yet.</div>
            <div className={styles.emptyHint}>Go to Analyze to get started.</div>
          </div>
        ) : (
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Date / Time</th>
                  <th>Input</th>
                  <th>Level</th>
                  <th>Stress %</th>
                  <th>Mode</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <HistoryRow
                    key={entry.id}
                    entry={entry}
                    onDelete={handleDeleteEntry}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* ── Danger zone ──────────────────────────────────────────────── */}
        <div className={styles.dangerZone}>
          <div>
            <div className={styles.dangerTitle}>Delete all history</div>
            <div className={styles.dangerDesc}>
              Permanently removes all your analysis data
            </div>
          </div>
          <button className={styles.dangerBtn} onClick={handleDeleteAll}>
            Delete All
          </button>
        </div>

      </div>
    </div>
  )
}

function StatCard({ label, value }) {
  return (
    <div className={styles.statCard}>
      <div className={styles.statVal}>{value}</div>
      <div className={styles.statLabel}>{label}</div>
    </div>
  )
}

function HistoryRow({ entry, onDelete }) {
  const colors = LEVEL_COLORS[entry.level] ?? LEVEL_COLORS.High
  const modeLabel = entry.fusion_mode === 'multimodal' ? ' Multimodal' : ' Text'
  const modeIcon  = entry.mode === 'voice' ? '' : ''

  return (
    <tr className={styles.row}>
      <td className={styles.dateCell}>{formatDateTime(entry.created_at)}</td>
      <td>
        <div className={styles.inputText} title={entry.input_text}>
          {entry.input_text}
        </div>
      </td>
      <td>
        <span
          className={styles.levelPill}
          style={{ background: colors.dim, color: colors.main, borderColor: colors.border }}
        >
          {entry.level}
        </span>
      </td>
      <td className={styles.stressCell}>{entry.stress_prob}%</td>
      <td className={styles.modeCell}>{modeIcon} {modeLabel}</td>
      <td>
        <button
          className={styles.deleteBtn}
          onClick={() => onDelete(entry.id)}
          title="Delete entry"
          aria-label="Delete entry"
        >
          🗑
        </button>
      </td>
    </tr>
  )
}
