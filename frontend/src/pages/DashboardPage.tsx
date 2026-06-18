import { useEffect, useRef, useState } from 'react'
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, ApiClientError } from '../api/client'
import { useAuth } from '../hooks/useAuth'
import { useSnapshot } from '../hooks/useSnapshot'
import type { HistoryEntry, HistoryPage, StatsResponse } from '../types/api'
import { toPngDataUrl } from '../utils/image'
import './DashboardPage.css'

export function DashboardPage() {
  const { username, logout, withAuth } = useAuth()
  const { snapshot, isPolling, error, refresh } = useSnapshot()

  const [showProcessed, setShowProcessed] = useState(false)
  const [processedSrc, setProcessedSrc] = useState<string | null>(null)
  const [processedLoading, setProcessedLoading] = useState(false)
  const [processedError, setProcessedError] = useState<string | null>(null)

  const [historyOpen, setHistoryOpen] = useState(false)
  const [historyPage, setHistoryPage] = useState<HistoryPage | null>(null)
  const [selectedEntry, setSelectedEntry] = useState<HistoryEntry | null>(null)

  const [stats, setStats] = useState<StatsResponse | null>(null)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [statsError, setStatsError] = useState<string | null>(null)
  const [historyImageSrc, setHistoryImageSrc] = useState<string | null>(null)
  const [historyImageLoading, setHistoryImageLoading] = useState(false)
  const [historyImageError, setHistoryImageError] = useState<string | null>(null)
  const [imageFlash, setImageFlash] = useState(false)
  const prevImageId = useRef<string | null>(null)

  const image = selectedEntry
    ? { image_id: selectedEntry.image_id, timestamp: selectedEntry.timestamp, image_data_base64: '' }
    : snapshot?.image

  const results = selectedEntry
    ? {
        image_id: selectedEntry.image_id,
        intensity_average: selectedEntry.intensity_average,
        focus_score: selectedEntry.focus_score,
        classification_label: selectedEntry.classification_label,
        histogram: selectedEntry.histogram,
      }
    : snapshot?.results

  // Flash animation when a genuinely new image arrives from the live stream
  useEffect(() => {
    const newId = snapshot?.image.image_id
    if (newId && newId !== prevImageId.current) {
      prevImageId.current = newId
      if (!selectedEntry) {
        setImageFlash(true)
        const t = setTimeout(() => setImageFlash(false), 600)
        return () => clearTimeout(t)
      }
    }
  }, [snapshot?.image.image_id, selectedEntry])

  // Load original image when a history entry is selected
  useEffect(() => {
    if (!selectedEntry) {
      setHistoryImageSrc(null)
      setHistoryImageError(null)
      return
    }
    setHistoryImageLoading(true)
    setHistoryImageError(null)
    withAuth((token) => api.historyImage(token, selectedEntry.image_id))
      .then((res) => {
        const src = toPngDataUrl(res.image_data_base64)
        if (!src) {
          setHistoryImageSrc(null)
          setHistoryImageError('Image data is corrupt or unavailable')
          return
        }
        setHistoryImageSrc(src)
      })
      .catch((err) => {
        setHistoryImageSrc(null)
        setHistoryImageError(err instanceof Error ? err.message : 'Failed to load history image')
      })
      .finally(() => setHistoryImageLoading(false))
  }, [selectedEntry, withAuth])

  // Fetch CLAHE-processed image when toggle is on
  useEffect(() => {
    if (!image?.image_id || !showProcessed) {
      setProcessedSrc(null)
      return
    }
    setProcessedLoading(true)
    setProcessedError(null)
    withAuth((token) => api.processImage(token, image.image_id))
      .then((res) => {
        const src = toPngDataUrl(res.processed_image_base64)
        if (!src) {
          setProcessedSrc(null)
          setProcessedError('Processed image data is corrupt or unavailable')
          return
        }
        setProcessedSrc(src)
      })
      .catch((err) => {
        setProcessedSrc(null)
        if (err instanceof ApiClientError && err.status === 422) {
          setProcessedError('CLAHE unavailable — upstream image data is corrupt')
        } else {
          setProcessedError(err instanceof Error ? err.message : 'Failed to process image')
        }
      })
      .finally(() => setProcessedLoading(false))
  }, [image?.image_id, showProcessed, withAuth])

  // Refresh history + stats only when a genuinely new image arrives.
  // withAuth is intentionally excluded from deps — it changes on every token
  // refresh (every ~45 s), which would cause spurious refetches.
  const withAuthRef = useRef(withAuth)
  useEffect(() => { withAuthRef.current = withAuth })

  useEffect(() => {
    const auth = withAuthRef.current
    auth((token) => api.history(token))
      .then((page) => { setHistoryPage(page); setHistoryError(null) })
      .catch((err) => { setHistoryPage(null); setHistoryError(err instanceof Error ? err.message : 'Failed to load history') })
    auth((token) => api.stats(token))
      .then((data) => { setStats(data); setStatsError(null) })
      .catch((err) => { setStats(null); setStatsError(err instanceof Error ? err.message : 'Failed to load stats') })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot?.image.image_id])

  const isLiveView = !selectedEntry
  const liveImage = snapshot?.image
  const liveImageSrc = isLiveView ? toPngDataUrl(liveImage?.image_data_base64) : null
  const displaySrc = showProcessed && processedSrc
    ? processedSrc
    : selectedEntry && historyImageSrc
      ? historyImageSrc
      : liveImageSrc

  const histogramData = results?.histogram.map((count, index) => ({ bin: index, count })) ?? []

  const history = historyPage?.items ?? []

  function handleHistoryClick(entry: HistoryEntry) {
    setSelectedEntry(entry)
    setShowProcessed(false)
    setProcessedSrc(null)
    setProcessedError(null)
    setHistoryImageSrc(null)
  }

  function handleBackToLive() {
    setSelectedEntry(null)
    setShowProcessed(false)
    setProcessedSrc(null)
    setProcessedError(null)
    setHistoryImageSrc(null)
    setHistoryImageError(null)
  }

  return (
    <div className="dashboard">
      {/* ── Header ── */}
      <header className="dashboard-header">
        <div className="header-brand">
          <span className="header-logo">🧬</span>
          <div>
            <h1>TeraCyte Dashboard</h1>
            <p className="header-sub">Signed in as <strong>{username}</strong></p>
          </div>
        </div>

        <div className="header-actions">
          <LiveIndicator active={isPolling} hasError={!!error} />
          <button type="button" onClick={() => refresh()} disabled={isPolling} className="btn-secondary">
            ↻ Refresh
          </button>
          <button
            type="button"
            className={`btn-secondary${historyOpen ? ' active' : ''}`}
            onClick={() => setHistoryOpen((v) => !v)}
          >
            History
          </button>
          <button type="button" className="btn-ghost" onClick={logout}>
            Log out
          </button>
        </div>
      </header>

      {/* ── Error banner ── */}
      {error && !selectedEntry && (
        <div className="banner error" role="alert">
          ⚠ {error} — retrying…
        </div>
      )}

      {/* ── Viewing history banner ── */}
      {selectedEntry && (
        <div className="banner info" role="status">
          Viewing history snapshot <strong>{selectedEntry.image_id}</strong>
          <button type="button" className="btn-inline" onClick={handleBackToLive}>
            ← Back to live
          </button>
        </div>
      )}

      {/* ── Main grid ── */}
      <main className="dashboard-grid">

        {/* Image panel */}
        <section className="panel image-panel">
          <div className="panel-header">
            <h2>Microscope Image</h2>
            {image && (
              <span className="meta">
                {image.image_id} &middot; {new Date(image.timestamp).toLocaleString()}
              </span>
            )}
          </div>

          {image?.image_id && (
            <div className="image-toolbar">
              <button
                type="button"
                className={!showProcessed ? 'active' : ''}
                onClick={() => setShowProcessed(false)}
              >
                Original
              </button>
              <button
                type="button"
                className={showProcessed ? 'active' : ''}
                onClick={() => setShowProcessed(true)}
              >
                {processedLoading ? 'Processing…' : 'Processed (CLAHE)'}
              </button>
            </div>
          )}

          <div className={`image-frame${imageFlash ? ' flash' : ''}`}>
            {displaySrc ? (
              <img src={displaySrc} alt={`Microscopy ${image?.image_id ?? ''}`} />
            ) : (
              <div className="placeholder">
                {historyImageLoading || (isLiveView && isPolling && !processedError && !historyImageError)
                  ? 'Loading image…'
                  : processedError
                    ? processedError
                    : historyImageError
                      ? historyImageError
                      : isLiveView && liveImage?.image_data_base64 && !liveImageSrc
                        ? 'Image data is corrupt or unavailable'
                        : 'No image yet'}
              </div>
            )}
          </div>
        </section>

        {/* Metrics panel */}
        <section className="panel metrics-panel">
          <h2>Metrics</h2>
          <div className="metrics-grid">
            <MetricCard
              label="Intensity Average"
              value={results?.intensity_average}
              unit="/ 255"
            />
            <MetricCard
              label="Focus Score"
              value={results?.focus_score}
              format="decimal"
              unit="/ 1.0"
            />
            <ClassificationCard label={results?.classification_label} />
          </div>

          {statsError && (
            <div className="banner error stats-error" role="alert">{statsError}</div>
          )}

          {stats && (
            <div className="stats-block">
              <h3>Session Stats</h3>
              <div className="stats-grid">
                <StatItem label="Images captured" value={String(stats.total_images)} />
                <StatItem label="Avg intensity" value={stats.average_intensity.toFixed(1)} />
                <StatItem label="Avg focus" value={stats.average_focus_score.toFixed(2)} />
                {Object.entries(stats.classification_counts).map(([label, count]) => (
                  <StatItem key={label} label={label} value={String(count)} />
                ))}
              </div>
            </div>
          )}
        </section>

        {/* Histogram panel */}
        <section className="panel chart-panel">
          <h2>256-bin Pixel Histogram</h2>
          <div className="chart-wrap">
            {histogramData.length > 0 ? (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={histogramData} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
                  <XAxis dataKey="bin" tick={false} axisLine={false} tickLine={false} />
                  <YAxis width={38} tick={{ fill: '#6a9ec4', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{ background: '#0c1c30', border: '1px solid rgba(100,180,255,0.2)', borderRadius: 8, fontSize: 12 }}
                    labelFormatter={(v) => `Bin ${v}`}
                    formatter={(v) => [Number(v).toLocaleString(), 'Count']}
                  />
                  <Bar dataKey="count" fill="#3d9eff" maxBarSize={4} radius={[1, 1, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="placeholder chart-placeholder">Waiting for histogram data…</div>
            )}
          </div>
        </section>
      </main>

      {/* ── History drawer ── */}
      {historyOpen && (
        <>
          <div className="drawer-overlay" onClick={() => setHistoryOpen(false)} />
          <aside className="history-drawer" aria-label="History panel">
            <div className="drawer-header">
              <h2>Image History {historyPage && <span className="drawer-count">({historyPage.total})</span>}</h2>
              <button
                type="button"
                className="drawer-close"
                onClick={() => setHistoryOpen(false)}
                aria-label="Close history"
              >
                ✕
              </button>
            </div>
            <ul className="history-list">
              {historyError && (
                <li className="history-empty history-error">{historyError}</li>
              )}
              {history.map((entry) => (
                <li
                  key={entry.id}
                  className={`history-item${selectedEntry?.id === entry.id ? ' selected' : ''}`}
                  onClick={() => { handleHistoryClick(entry); setHistoryOpen(false) }}
                >
                  <div className="history-item-top">
                    <span className="history-id">{entry.image_id}</span>
                    <ClassLabel label={entry.classification_label} small />
                  </div>
                  <div className="history-item-bottom">
                    <span>Int: {entry.intensity_average.toFixed(1)}</span>
                    <span>Focus: {entry.focus_score.toFixed(2)}</span>
                    <span className="history-time">{new Date(entry.timestamp).toLocaleTimeString()}</span>
                  </div>
                </li>
              ))}
              {history.length === 0 && (
                <li className="history-empty">No history yet — waiting for new images</li>
              )}
            </ul>
          </aside>
        </>
      )}
    </div>
  )
}

// ── Sub-components ─────────────────────────────────────────────

function LiveIndicator({ active, hasError }: { active: boolean; hasError: boolean }) {
  return (
    <div className={`live-indicator${hasError ? ' error' : active ? ' pulsing' : ''}`}>
      <span className="live-dot" />
      <span>{hasError ? 'Error' : active ? 'Polling…' : 'Live'}</span>
    </div>
  )
}

function MetricCard({
  label,
  value,
  format,
  unit,
}: {
  label: string
  value?: number
  format?: 'decimal'
  unit?: string
}) {
  const display =
    value !== undefined && value !== null
      ? format === 'decimal'
        ? value.toFixed(2)
        : value.toFixed(1)
      : '—'

  return (
    <div className="metric-card">
      <span className="metric-label">{label}</span>
      <span className="metric-value">
        {display}
        {unit && value !== undefined && <span className="metric-unit">{unit}</span>}
      </span>
    </div>
  )
}

function ClassificationCard({ label }: { label?: string }) {
  return (
    <div className="metric-card classification-card">
      <span className="metric-label">Classification</span>
      {label ? <ClassLabel label={label} /> : <span className="metric-value">—</span>}
    </div>
  )
}

function ClassLabel({ label, small }: { label: string; small?: boolean }) {
  const color =
    label === 'Healthy' ? 'green' :
    label === 'Unhealthy' ? 'red' :
    'yellow'

  return (
    <span className={`class-badge ${color}${small ? ' small' : ''}`}>
      {label}
    </span>
  )
}

function StatItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat-item">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
    </div>
  )
}
