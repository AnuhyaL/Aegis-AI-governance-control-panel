import { TIER_LABELS } from './api.js'

export const SERIES = {
  allowed: '#257de0', // categorical slot 1
  redacted: '#f47230', // slot 2
  blocked: '#00b894', // slot 3
}

export function DecisionBadge({ decision }) {
  const map = {
    allow: ['badge-allow', 'Allowed'],
    redact: ['badge-redact', 'Redacted'],
    block: ['badge-block', 'Blocked'],
  }
  const [cls, label] = map[decision] ?? ['badge-neutral', decision]
  return (
    <span className={`badge ${cls}`}>
      <span className="dot" />
      {label}
    </span>
  )
}

export function TierBadge({ tier }) {
  return (
    <span className={`badge tier-${tier}`}>{TIER_LABELS[tier] ?? tier}</span>
  )
}

export function StatusCell({ status }) {
  if (status === 'pass') return <span className="status-pass">✓ Pass</span>
  if (status === 'fail') return <span className="status-fail">✗ Fail</span>
  return <span className="status-na">— N/A</span>
}

export function Tile({ label, value, sub }) {
  return (
    <div className="card">
      <p className="card-title">{label}</p>
      <div className="tile-value">{value}</div>
      {sub ? <div className="tile-sub">{sub}</div> : null}
    </div>
  )
}

export function Legend({ items }) {
  return (
    <div className="legend">
      {items.map((item) => (
        <span className="legend-item" key={item.label}>
          <span
            className="legend-swatch"
            style={{ background: item.color }}
            aria-hidden="true"
          />
          {item.label}
        </span>
      ))}
    </div>
  )
}

export function Meter({ value }) {
  const pct = Math.max(0, Math.min(1, value ?? 0))
  return (
    <div className="meter" role="img" aria-label={`${Math.round(pct * 100)}%`}>
      <div className="meter-fill" style={{ width: `${pct * 100}%` }} />
    </div>
  )
}

export function ChartTooltip({ active, payload, label, unit = '' }) {
  if (!active || !payload?.length) return null
  return (
    <div className="tooltip">
      <div className="tooltip-title">{label}</div>
      {payload.map((entry) => (
        <div className="tooltip-row" key={entry.name}>
          <span style={{ color: 'var(--text-secondary)' }}>{entry.name}</span>
          <strong>
            {typeof entry.value === 'number'
              ? entry.value.toLocaleString(undefined, {
                  maximumFractionDigits: 4,
                })
              : entry.value}
            {unit}
          </strong>
        </div>
      ))}
    </div>
  )
}

export function Loading({ what = 'data' }) {
  return <div className="empty">Loading {what}…</div>
}

export function ErrorBox({ error }) {
  if (!error) return null
  return (
    <div className="error">
      <strong>Could not reach the API.</strong> {String(error.message ?? error)}
      <div style={{ marginTop: 6, fontSize: 12 }}>
        Start the backend with <span className="mono">uvicorn app.main:app --reload</span>{' '}
        in the <span className="mono">backend</span> folder.
      </div>
    </div>
  )
}
