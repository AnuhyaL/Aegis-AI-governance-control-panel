import { useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { api } from './api.js'
import Dashboard from './pages/Dashboard.jsx'
import Systems from './pages/Systems.jsx'
import SystemDetail from './pages/SystemDetail.jsx'
import AuditLog from './pages/AuditLog.jsx'
import Evaluations from './pages/Evaluations.jsx'
import Compliance from './pages/Compliance.jsx'
import Playground from './pages/Playground.jsx'

const LINKS = [
  ['/dashboard', 'Overview'],
  ['/systems', 'AI inventory'],
  ['/audit', 'Audit log'],
  ['/evaluations', 'Evaluations'],
  ['/compliance', 'Compliance'],
  ['/playground', 'Gateway test'],
]

export default function App() {
  const [status, setStatus] = useState(null)

  useEffect(() => {
    api.gatewayStatus().then(setStatus).catch(() => setStatus(null))
  }, [])

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-name">Aegis</span>
          <span className="brand-sub">AI Governance Control Plane</span>
        </div>

        <nav className="nav">
          {LINKS.map(([to, label]) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) => (isActive ? 'active' : undefined)}
            >
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          {status ? (
            <>
              <span>
                Model mode: <strong>{status.llm_mode}</strong>
              </span>
              <span>
                PII detector: <strong>{status.pii_detector}</strong>
              </span>
            </>
          ) : (
            <span>API not reachable</span>
          )}
          <span>Not legal advice.</span>
        </div>
      </aside>

      <main className="main">
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/systems" element={<Systems />} />
          <Route path="/systems/:id" element={<SystemDetail />} />
          <Route path="/audit" element={<AuditLog />} />
          <Route path="/evaluations" element={<Evaluations />} />
          <Route path="/compliance" element={<Compliance />} />
          <Route path="/playground" element={<Playground />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </main>
    </div>
  )
}
