import { useEffect, useMemo, useState } from 'react'
import { api, formatCost, formatDateTime, formatMs } from '../api.js'
import { DecisionBadge, ErrorBox, Loading } from '../components.jsx'

export default function AuditLog() {
  const [logs, setLogs] = useState(null)
  const [systems, setSystems] = useState([])
  const [chain, setChain] = useState(null)
  const [error, setError] = useState(null)
  const [decision, setDecision] = useState('')
  const [systemId, setSystemId] = useState('')

  useEffect(() => {
    api.systems().then(setSystems).catch(setError)
    api.verifyChain().then(setChain).catch(() => setChain(null))
  }, [])

  useEffect(() => {
    const params = new URLSearchParams({ limit: '200' })
    if (decision) params.set('decision', decision)
    if (systemId) params.set('system_id', systemId)
    api.audit(`?${params.toString()}`).then(setLogs).catch(setError)
  }, [decision, systemId])

  const names = useMemo(
    () => Object.fromEntries(systems.map((s) => [s.id, s.name])),
    [systems],
  )

  return (
    <>
      <div className="page-head">
        <h1>Audit log</h1>
        <p>
          Append-only. Each entry stores the hash of the one before it, so a
          changed or deleted record breaks the chain and the verifier reports
          where. This is tamper evidence, not tamper proofing — anyone with
          database access could recompute the chain, which is why external
          anchoring is on the roadmap.
        </p>
      </div>

      <ErrorBox error={error} />

      {chain ? (
        <div className={`banner ${chain.ok ? '' : 'banner-warn'}`}>
          <strong>{chain.ok ? 'Chain intact.' : 'Chain broken.'}</strong>{' '}
          {chain.message}
        </div>
      ) : null}

      <div className="filters">
        <select value={decision} onChange={(e) => setDecision(e.target.value)}>
          <option value="">All decisions</option>
          <option value="allow">Allowed</option>
          <option value="redact">Redacted</option>
          <option value="block">Blocked</option>
        </select>
        <select value={systemId} onChange={(e) => setSystemId(e.target.value)}>
          <option value="">All systems</option>
          {systems.map((system) => (
            <option key={system.id} value={system.id}>
              {system.name}
            </option>
          ))}
        </select>
      </div>

      {!logs ? (
        <Loading what="audit records" />
      ) : logs.length === 0 ? (
        <div className="card empty">No audit records match these filters.</div>
      ) : (
        <div className="card table-scroll">
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>System</th>
                <th>Decision</th>
                <th>Actor</th>
                <th className="num">PII</th>
                <th className="num">Injection</th>
                <th className="num">Tokens</th>
                <th className="num">Cost</th>
                <th className="num">Latency</th>
                <th className="num">Overhead</th>
                <th>Reason</th>
                <th>Hash</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => (
                <tr key={log.id}>
                  <td>{formatDateTime(log.created_at)}</td>
                  <td>{names[log.system_id] ?? log.system_id}</td>
                  <td>
                    <DecisionBadge decision={log.decision} />
                  </td>
                  <td className="mono">{log.actor}</td>
                  <td className="num">{log.pii_count}</td>
                  <td className="num">{log.injection_score.toFixed(2)}</td>
                  <td className="num">
                    {log.prompt_tokens + log.completion_tokens}
                  </td>
                  <td className="num">{formatCost(log.cost_usd)}</td>
                  <td className="num">{formatMs(log.latency_ms)}</td>
                  <td className="num">{formatMs(log.gateway_overhead_ms)}</td>
                  <td className="reason">{log.decision_reasons.join(' ')}</td>
                  <td className="mono">{log.entry_hash.slice(0, 10)}…</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
