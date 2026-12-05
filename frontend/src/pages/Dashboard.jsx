import { useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, formatCost, formatMs, formatPercent } from '../api.js'
import {
  ChartTooltip,
  ErrorBox,
  Legend,
  Loading,
  Meter,
  SERIES,
  Tile,
  TierBadge,
} from '../components.jsx'

const AXIS = { stroke: '#c2c2c2', fontSize: 11, tick: { fill: '#666666' } }

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [compliance, setCompliance] = useState(null)
  const [chain, setChain] = useState(null)
  const [error, setError] = useState(null)
  const [showTable, setShowTable] = useState(false)

  useEffect(() => {
    Promise.all([api.overview(), api.compliance(), api.verifyChain()])
      .then(([overview, comp, verification]) => {
        setData(overview)
        setCompliance(comp)
        setChain(verification)
      })
      .catch(setError)
  }, [])

  const daily = useMemo(() => {
    if (!data) return []
    return data.daily.map((point) => ({
      date: point.date.slice(5),
      Allowed: point.requests - point.blocked - point.redacted,
      Redacted: point.redacted,
      Blocked: point.blocked,
      cost: point.cost_usd,
    }))
  }, [data])

  if (error) return <ErrorBox error={error} />
  if (!data) return <Loading what="governance metrics" />

  const blockRate = data.requests_total
    ? data.requests_blocked / data.requests_total
    : 0

  return (
    <>
      <div className="page-head">
        <h1>Overview</h1>
        <p>
          Every AI request in the organisation, screened at one checkpoint and
          recorded. Latency is reported as p50 and p95 rather than as a mean,
          because the slow tail is what users notice.
        </p>
      </div>

      {chain ? (
        <div className={`banner ${chain.ok ? '' : 'banner-warn'}`}>
          <strong>Audit chain:</strong> {chain.message}
        </div>
      ) : null}

      <div className="tiles">
        <Tile
          label="AI systems registered"
          value={data.systems_total}
          sub={`${data.systems_deployed} deployed`}
        />
        <Tile
          label="Requests screened"
          value={data.requests_total.toLocaleString()}
          sub="last 14 days of seeded traffic"
        />
        <Tile
          label="Blocked"
          value={data.requests_blocked}
          sub={`${formatPercent(blockRate)} of all requests`}
        />
        <Tile
          label="Personal-data items masked"
          value={data.pii_findings_total}
          sub={`across ${data.requests_redacted} redacted requests`}
        />
        <Tile
          label="Gateway overhead"
          value={formatMs(data.p50_gateway_overhead_ms)}
          sub={`p95 ${formatMs(data.p95_gateway_overhead_ms)} — measured`}
        />
        <Tile
          label="Model latency"
          value={formatMs(data.p50_latency_ms)}
          sub={`p95 ${formatMs(data.p95_latency_ms)}`}
        />
        <Tile
          label="Spend"
          value={formatCost(data.cost_usd_total)}
          sub="metered per request"
        />
        <Tile
          label="Open incidents"
          value={data.open_incidents}
          sub="awaiting human review"
        />
      </div>

      <div className="grid-3">
        <div className="card">
          <p className="card-title">Request outcomes by day</p>
          <p className="card-note">
            Three outcomes, each directly labelled in the legend and available
            as a table below.
          </p>
          <Legend
            items={[
              { label: 'Allowed', color: SERIES.allowed },
              { label: 'Redacted', color: SERIES.redacted },
              { label: 'Blocked', color: SERIES.blocked },
            ]}
          />
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={daily} margin={{ top: 4, right: 8, bottom: 0, left: -18 }}>
              <CartesianGrid stroke="#e7e7e7" vertical={false} />
              <XAxis dataKey="date" {...AXIS} tickLine={false} />
              <YAxis {...AXIS} tickLine={false} allowDecimals={false} />
              <Tooltip content={<ChartTooltip />} />
              <Line
                type="monotone"
                dataKey="Allowed"
                stroke={SERIES.allowed}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: '#ffffff' }}
              />
              <Line
                type="monotone"
                dataKey="Redacted"
                stroke={SERIES.redacted}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: '#ffffff' }}
              />
              <Line
                type="monotone"
                dataKey="Blocked"
                stroke={SERIES.blocked}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: '#ffffff' }}
              />
            </LineChart>
          </ResponsiveContainer>
          <button className="toggle-table" onClick={() => setShowTable((v) => !v)}>
            {showTable ? 'Hide table view' : 'Show table view'}
          </button>
          {showTable ? (
            <div className="table-scroll section-gap">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th className="num">Allowed</th>
                    <th className="num">Redacted</th>
                    <th className="num">Blocked</th>
                    <th className="num">Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {daily.map((row) => (
                    <tr key={row.date}>
                      <td>{row.date}</td>
                      <td className="num">{row.Allowed}</td>
                      <td className="num">{row.Redacted}</td>
                      <td className="num">{row.Blocked}</td>
                      <td className="num">{formatCost(row.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </div>

        <div className="card">
          <p className="card-title">Inventory by risk tier</p>
          <p className="card-note">
            Obligations scale with the tier, so this is the first number a
            reviewer asks for.
          </p>
          <table>
            <tbody>
              {data.systems_by_tier.map((row) => (
                <tr key={row.tier}>
                  <td>
                    <TierBadge tier={row.tier} />
                  </td>
                  <td className="num">{row.count}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {compliance ? (
            <>
              <p className="card-title" style={{ marginTop: 20 }}>
                Control coverage
              </p>
              <p className="card-note">
                Share of applicable controls with live evidence behind them.
              </p>
              {Object.entries(compliance.by_framework).map(([name, score]) => (
                <div className="fw-row" key={name}>
                  <span className="fw-name">{name}</span>
                  <Meter value={score} />
                  <span className="fw-score">{formatPercent(score)}</span>
                </div>
              ))}
            </>
          ) : null}
        </div>
      </div>

      <div className="card">
        <p className="card-title">Spend by team</p>
        <p className="card-note">
          Metered from the audit log, so cost is attributable without asking
          each team to self-report.
        </p>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart
            data={data.spend_by_team}
            margin={{ top: 4, right: 8, bottom: 0, left: -10 }}
          >
            <CartesianGrid stroke="#e7e7e7" vertical={false} />
            <XAxis dataKey="team" {...AXIS} tickLine={false} />
            <YAxis
              {...AXIS}
              tickLine={false}
              width={72}
              // One consistent precision across ticks; formatCost switches
              // precision by magnitude, which makes an axis look ragged.
              tickFormatter={(value) => `$${Number(value).toFixed(3)}`}
            />
            <Tooltip content={<ChartTooltip />} />
            <Bar
              dataKey="cost_usd"
              name="Cost (USD)"
              fill={SERIES.allowed}
              radius={[4, 4, 0, 0]}
              maxBarSize={56}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </>
  )
}
