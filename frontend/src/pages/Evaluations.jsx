import { useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, formatDateTime, formatMs, formatPercent } from '../api.js'
import { ChartTooltip, ErrorBox, Legend, Loading, SERIES } from '../components.jsx'

const AXIS = { stroke: '#c2c2c2', fontSize: 11, tick: { fill: '#666666' } }

export default function Evaluations() {
  const [runs, setRuns] = useState(null)
  const [systems, setSystems] = useState([])
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all([api.evalRuns(), api.systems()])
      .then(([r, s]) => {
        setRuns(r)
        setSystems(s)
      })
      .catch(setError)
  }, [])

  const names = useMemo(
    () => Object.fromEntries(systems.map((s) => [s.id, s.name])),
    [systems],
  )

  const trend = useMemo(() => {
    if (!runs) return []
    return [...runs]
      .reverse()
      .map((run) => ({
        label: `#${run.id}`,
        Accuracy: Math.round(run.accuracy * 100),
        'Hallucination rate': Math.round(run.hallucination_rate * 100),
        'Bias divergence': Math.round(run.bias_delta * 100),
      }))
  }, [runs])

  const openRun = async (id) => {
    try {
      setDetail(await api.evalRun(id))
    } catch (err) {
      setError(err)
    }
  }

  return (
    <>
      <div className="page-head">
        <h1>Evaluations</h1>
        <p>
          Scoring is deterministic string matching against a fixed test set, not
          an LLM judge. That cannot score open-ended answers — a real limitation
          — but it makes a run reproducible, so this week's number is comparable
          with last month's.
        </p>
      </div>

      <ErrorBox error={error} />

      {!runs ? (
        <Loading what="evaluation runs" />
      ) : runs.length === 0 ? (
        <div className="card empty">
          No evaluation runs yet. Open a system and run its suite.
        </div>
      ) : (
        <>
          <div className="card">
            <p className="card-title">Metrics across runs, in percent</p>
            <p className="card-note">
              All three series share one axis because they are all percentages.
              A second y-axis would make the lines look comparable when they are
              not.
            </p>
            <Legend
              items={[
                { label: 'Accuracy', color: SERIES.allowed },
                { label: 'Hallucination rate', color: SERIES.redacted },
                { label: 'Bias divergence', color: SERIES.blocked },
              ]}
            />
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={trend} margin={{ top: 4, right: 8, bottom: 0, left: -18 }}>
                <CartesianGrid stroke="#e7e7e7" vertical={false} />
                <XAxis dataKey="label" {...AXIS} tickLine={false} />
                <YAxis {...AXIS} tickLine={false} domain={[0, 100]} unit="%" />
                <Tooltip content={<ChartTooltip unit="%" />} />
                <Line
                  type="monotone"
                  dataKey="Accuracy"
                  stroke={SERIES.allowed}
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
                <Line
                  type="monotone"
                  dataKey="Hallucination rate"
                  stroke={SERIES.redacted}
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
                <Line
                  type="monotone"
                  dataKey="Bias divergence"
                  stroke={SERIES.blocked}
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <div className="card section-gap table-scroll">
            <p className="card-title">Runs</p>
            <table>
              <thead>
                <tr>
                  <th>Run</th>
                  <th>System</th>
                  <th>Started</th>
                  <th className="num">Cases</th>
                  <th className="num">Accuracy</th>
                  <th className="num">Hallucination</th>
                  <th className="num">Bias divergence</th>
                  <th className="num">p50</th>
                  <th className="num">p95</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td>#{run.id}</td>
                    <td>{names[run.system_id] ?? run.system_id}</td>
                    <td>{formatDateTime(run.started_at)}</td>
                    <td className="num">{run.total_cases}</td>
                    <td className="num">{formatPercent(run.accuracy)}</td>
                    <td className="num">{formatPercent(run.hallucination_rate)}</td>
                    <td className="num">{run.bias_delta.toFixed(3)}</td>
                    <td className="num">{formatMs(run.p50_latency_ms)}</td>
                    <td className="num">{formatMs(run.p95_latency_ms)}</td>
                    <td>
                      <button className="toggle-table" onClick={() => openRun(run.id)}>
                        View cases
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {detail ? (
        <div className="card section-gap">
          <p className="card-title">
            Run #{detail.id} — {detail.results.length} case results
          </p>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Category</th>
                  <th>Result</th>
                  <th className="num">Score</th>
                  <th>Why</th>
                  <th>Response</th>
                </tr>
              </thead>
              <tbody>
                {detail.results.map((result) => (
                  <tr key={result.id}>
                    <td>{result.category}</td>
                    <td className={result.passed ? 'status-pass' : 'status-fail'}>
                      {result.passed ? '✓ Pass' : '✗ Fail'}
                    </td>
                    <td className="num">{result.score.toFixed(2)}</td>
                    <td className="reason">{result.detail}</td>
                    <td className="reason">{result.response.slice(0, 220)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <button
            className="secondary section-gap"
            onClick={() => setDetail(null)}
          >
            Close
          </button>
        </div>
      ) : null}
    </>
  )
}
