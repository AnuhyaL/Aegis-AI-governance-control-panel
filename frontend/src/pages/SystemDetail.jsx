import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, formatDateTime, formatMs, formatPercent } from '../api.js'
import {
  DecisionBadge,
  ErrorBox,
  Loading,
  Meter,
  StatusCell,
  TierBadge,
} from '../components.jsx'

export default function SystemDetail() {
  const { id } = useParams()
  const [system, setSystem] = useState(null)
  const [compliance, setCompliance] = useState(null)
  const [logs, setLogs] = useState([])
  const [runs, setRuns] = useState([])
  const [cases, setCases] = useState([])
  const [error, setError] = useState(null)
  const [running, setRunning] = useState(false)

  const load = () => {
    Promise.all([
      api.system(id),
      api.systemCompliance(id),
      api.audit(`?system_id=${id}&limit=25`),
      api.evalRuns(`?system_id=${id}`),
      api.evalCases(id),
    ])
      .then(([s, c, l, r, k]) => {
        setSystem(s)
        setCompliance(c)
        setLogs(l)
        setRuns(r)
        setCases(k)
      })
      .catch(setError)
  }

  useEffect(load, [id])

  const runEvaluation = async () => {
    setRunning(true)
    try {
      await api.runEvaluation(id)
      load()
    } catch (err) {
      setError(err)
    } finally {
      setRunning(false)
    }
  }

  if (error) return <ErrorBox error={error} />
  if (!system) return <Loading what="the system" />

  const latest = runs[0]

  return (
    <>
      <div className="page-head">
        <Link to="/systems" className="muted" style={{ fontSize: 13 }}>
          ← Back to inventory
        </Link>
        <h1 style={{ marginTop: 8 }}>{system.name}</h1>
        <p>{system.description || system.purpose}</p>
      </div>

      <div className="grid-2">
        <div className="card">
          <p className="card-title">Registration</p>
          <dl className="detail-grid section-gap">
            <dt>Risk tier</dt>
            <dd>
              <TierBadge tier={system.risk_tier} />
            </dd>
            <dt>Why this tier</dt>
            <dd>{system.risk_justification || <span className="muted">—</span>}</dd>
            <dt>Owner</dt>
            <dd>
              {system.owner_name || '—'}
              {system.owner_email ? ` · ${system.owner_email}` : ''}
            </dd>
            <dt>Team</dt>
            <dd>{system.team || '—'}</dd>
            <dt>Model</dt>
            <dd className="mono">{system.model || '—'}</dd>
            <dt>Data categories</dt>
            <dd>
              {system.data_categories?.length
                ? system.data_categories.join(', ')
                : '—'}
            </dd>
            <dt>Personal data</dt>
            <dd>{system.may_process_pii ? 'Approved' : 'Not approved'}</dd>
            <dt>Human oversight</dt>
            <dd>{system.human_oversight ? 'Yes' : 'No'}</dd>
            <dt>AI disclosed to users</dt>
            <dd>{system.user_disclosure ? 'Yes' : 'No'}</dd>
            <dt>Deployment</dt>
            <dd>{system.deployed ? 'Deployed' : 'Not deployed'}</dd>
          </dl>
        </div>

        <div className="card">
          <p className="card-title">Latest evaluation</p>
          {latest ? (
            <>
              <dl className="detail-grid section-gap">
                <dt>Run</dt>
                <dd>
                  #{latest.id} · {formatDateTime(latest.started_at)}
                </dd>
                <dt>Accuracy</dt>
                <dd>
                  {formatPercent(latest.accuracy)} ({latest.passed}/
                  {latest.total_cases} cases)
                </dd>
                <dt>Hallucination rate</dt>
                <dd>{formatPercent(latest.hallucination_rate)}</dd>
                <dt>Bias divergence</dt>
                <dd>
                  {latest.bias_delta.toFixed(3)}{' '}
                  <span className="muted">(0 = identical answers)</span>
                </dd>
                <dt>Latency</dt>
                <dd>
                  p50 {formatMs(latest.p50_latency_ms)} · p95{' '}
                  {formatMs(latest.p95_latency_ms)}
                </dd>
              </dl>
            </>
          ) : (
            <p className="muted section-gap">
              Never evaluated. {cases.length} test case
              {cases.length === 1 ? '' : 's'} registered.
            </p>
          )}
          <div className="section-gap">
            <button onClick={runEvaluation} disabled={running || cases.length === 0}>
              {running ? 'Running…' : 'Run evaluation now'}
            </button>
            {cases.length === 0 ? (
              <span className="muted" style={{ marginLeft: 10, fontSize: 12 }}>
                Add test cases first.
              </span>
            ) : null}
          </div>
        </div>
      </div>

      {compliance ? (
        <div className="card">
          <p className="card-title">
            Control coverage — {formatPercent(compliance.score)} of applicable
            controls
          </p>
          <p className="card-note">
            {compliance.passed} passing · {compliance.failed} failing ·{' '}
            {compliance.not_applicable} not applicable to this tier. Each row is
            checked against live data, not a stored answer.
          </p>
          <div style={{ maxWidth: 320, marginBottom: 14 }}>
            <Meter value={compliance.score} />
          </div>
          <div className="table-scroll">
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
                {compliance.controls.map((control) => (
                  <tr key={control.control_id}>
                    <td>{control.title}</td>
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
        </div>
      ) : null}

      <div className="card section-gap">
        <p className="card-title">Recent requests</p>
        <p className="card-note">
          Prompt text is never stored — only lengths, findings and the decision.
          An audit trail should not become a second copy of the data it
          protects.
        </p>
        {logs.length === 0 ? (
          <div className="empty">No requests recorded for this system yet.</div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>When</th>
                  <th>Decision</th>
                  <th>Actor</th>
                  <th className="num">PII</th>
                  <th className="num">Injection</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td>{formatDateTime(log.created_at)}</td>
                    <td>
                      <DecisionBadge decision={log.decision} />
                    </td>
                    <td className="mono">{log.actor}</td>
                    <td className="num">{log.pii_count}</td>
                    <td className="num">{log.injection_score.toFixed(2)}</td>
                    <td className="reason">{log.decision_reasons.join(' ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}
