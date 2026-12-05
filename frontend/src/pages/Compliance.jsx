import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, formatPercent } from '../api.js'
import {
  ErrorBox,
  Loading,
  Meter,
  StatusCell,
  TierBadge,
} from '../components.jsx'

export default function Compliance() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [expanded, setExpanded] = useState(null)
  const [framework, setFramework] = useState('')

  useEffect(() => {
    api.compliance().then(setData).catch(setError)
  }, [])

  if (error) return <ErrorBox error={error} />
  if (!data) return <Loading what="compliance evidence" />

  return (
    <>
      <div className="page-head">
        <h1>Compliance</h1>
        <p>
          Each control is a question answered from live data rather than from a
          stored answer, so a passing row has evidence behind it right now. A
          green score is engineering evidence, not a compliance certificate, and
          none of this is legal advice.
        </p>
      </div>

      <div className="banner">
        <strong>Where the deadlines stand.</strong> Prohibited practices have
        applied since 2 February 2025, general-purpose model rules since 2
        August 2025, and Article 50 transparency since 2 August 2026. Standalone
        high-risk obligations apply from 2 December 2027, and high-risk systems
        embedded in regulated products from 2 August 2028.
      </div>

      <div className="grid-2">
        <div className="card">
          <p className="card-title">Coverage by framework</p>
          <p className="card-note">
            Share of applicable controls passing, across every registered
            system.
          </p>
          {Object.entries(data.by_framework).map(([name, score]) => (
            <div className="fw-row" key={name}>
              <span className="fw-name">{name}</span>
              <Meter value={score} />
              <span className="fw-score">{formatPercent(score)}</span>
            </div>
          ))}
          <div className="fw-row" style={{ fontWeight: 650 }}>
            <span className="fw-name">All frameworks</span>
            <Meter value={data.overall_score} />
            <span className="fw-score">{formatPercent(data.overall_score)}</span>
          </div>
        </div>

        <div className="card">
          <p className="card-title">What the three frameworks do</p>
          <dl className="detail-grid section-gap">
            <dt>EU AI Act</dt>
            <dd>
              Binding law where it applies. Sorts systems by risk and attaches
              duties to each tier.
            </dd>
            <dt>NIST AI RMF</dt>
            <dd>
              Voluntary US framework, organised into Govern, Map, Measure and
              Manage. Widely used as a checklist and increasingly expected in
              procurement.
            </dd>
            <dt>ISO/IEC 42001</dt>
            <dd>
              Certifiable management-system standard. Turns up as a contractual
              requirement rather than a legal one.
            </dd>
          </dl>
        </div>
      </div>

      <div className="filters">
        <select value={framework} onChange={(e) => setFramework(e.target.value)}>
          <option value="">All frameworks</option>
          {Object.keys(data.by_framework).map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>

      {data.systems.map((system) => {
        const controls = framework
          ? system.controls.filter((c) => c.framework === framework)
          : system.controls
        const open = expanded === system.system_id

        return (
          <div className="card section-gap" key={system.system_id}>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 14,
                flexWrap: 'wrap',
              }}
            >
              <Link to={`/systems/${system.system_id}`}>
                <strong>{system.system_name}</strong>
              </Link>
              <TierBadge tier={system.risk_tier} />
              <div style={{ width: 160 }}>
                <Meter value={system.score} />
              </div>
              <span className="fw-score">{formatPercent(system.score)}</span>
              <span className="muted" style={{ fontSize: 12 }}>
                {system.passed} passing · {system.failed} failing ·{' '}
                {system.not_applicable} not applicable
              </span>
              <button
                className="toggle-table"
                style={{ marginLeft: 'auto' }}
                onClick={() => setExpanded(open ? null : system.system_id)}
              >
                {open ? 'Hide controls' : 'Show controls'}
              </button>
            </div>

            {open ? (
              <div className="table-scroll section-gap">
                <table>
                  <thead>
                    <tr>
                      <th>Control</th>
                      <th>Framework</th>
                      <th>Reference</th>
                      <th>Status</th>
                      <th>Evidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {controls.map((control) => (
                      <tr key={control.control_id}>
                        <td>
                          {control.title}
                          <div className="reason">{control.description}</div>
                        </td>
                        <td>{control.framework}</td>
                        <td className="mono">{control.reference}</td>
                        <td>
                          <StatusCell status={control.status} />
                        </td>
                        <td className="reason">{control.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>
        )
      })}
    </>
  )
}
