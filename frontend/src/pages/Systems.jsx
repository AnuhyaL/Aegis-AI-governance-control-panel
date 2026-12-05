import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { ErrorBox, Loading, TierBadge } from '../components.jsx'

const BLANK = {
  name: '',
  purpose: '',
  owner_name: '',
  owner_email: '',
  team: '',
  model: '',
  risk_tier: 'minimal',
  risk_justification: '',
  may_process_pii: false,
  human_oversight: false,
  user_disclosure: false,
  deployed: false,
}

export default function Systems() {
  const [systems, setSystems] = useState(null)
  const [error, setError] = useState(null)
  const [tier, setTier] = useState('')
  const [form, setForm] = useState(BLANK)
  const [suggestion, setSuggestion] = useState(null)
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = () => {
    const query = tier ? `?risk_tier=${tier}` : ''
    api.systems(query).then(setSystems).catch(setError)
  }

  useEffect(load, [tier])

  const classify = async () => {
    if (!form.purpose.trim()) return
    try {
      const result = await api.classify(form.purpose)
      setSuggestion(result)
      setForm((f) => ({
        ...f,
        risk_tier: result.suggested_tier,
        risk_justification: result.rationale,
      }))
    } catch (err) {
      setError(err)
    }
  }

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    try {
      await api.createSystem(form)
      setForm(BLANK)
      setSuggestion(null)
      setAdding(false)
      load()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const field = (key) => ({
    value: form[key],
    onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.value })),
  })

  const check = (key) => ({
    type: 'checkbox',
    checked: form[key],
    onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.checked })),
  })

  return (
    <>
      <div className="page-head">
        <h1>AI inventory</h1>
        <p>
          Every AI feature in the organisation, with an accountable owner and a
          risk tier. A caller that is not registered here is screened as
          high-risk rather than waved through.
        </p>
      </div>

      <ErrorBox error={error} />

      <div className="filters">
        <select value={tier} onChange={(e) => setTier(e.target.value)}>
          <option value="">All risk tiers</option>
          <option value="prohibited">Prohibited</option>
          <option value="high">High risk</option>
          <option value="limited">Limited risk</option>
          <option value="minimal">Minimal risk</option>
        </select>
        <button onClick={() => setAdding((v) => !v)}>
          {adding ? 'Cancel' : 'Register a system'}
        </button>
      </div>

      {adding ? (
        <form className="card section-gap" onSubmit={submit} style={{ marginBottom: 18 }}>
          <p className="card-title">Register an AI system</p>
          <p className="card-note">
            Describe the purpose, then let the classifier suggest a tier from
            the EU AI Act's own categories. A human confirms it.
          </p>

          <div style={{ display: 'grid', gap: 10 }}>
            <input type="text" placeholder="Name" required {...field('name')} />
            <textarea
              placeholder="Purpose — what the system is used for, in plain words"
              required
              {...field('purpose')}
            />
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <button type="button" className="secondary" onClick={classify}>
                Suggest risk tier
              </button>
              {suggestion ? (
                <span className="muted" style={{ fontSize: 12, maxWidth: '60ch' }}>
                  {suggestion.rationale}
                </span>
              ) : null}
            </div>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <input type="text" placeholder="Owner name" {...field('owner_name')} />
              <input type="text" placeholder="Owner email" {...field('owner_email')} />
              <input type="text" placeholder="Team" {...field('team')} />
              <input type="text" placeholder="Model" {...field('model')} />
              <select {...field('risk_tier')}>
                <option value="minimal">Minimal risk</option>
                <option value="limited">Limited risk</option>
                <option value="high">High risk</option>
                <option value="prohibited">Prohibited</option>
              </select>
            </div>
            <textarea
              placeholder="Why this tier — recorded so the classification is traceable"
              {...field('risk_justification')}
            />
            <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap', fontSize: 13 }}>
              <label>
                <input {...check('may_process_pii')} /> May process personal data
              </label>
              <label>
                <input {...check('human_oversight')} /> Human oversight in place
              </label>
              <label>
                <input {...check('user_disclosure')} /> Users told it is an AI
              </label>
              <label>
                <input {...check('deployed')} /> Deployed
              </label>
            </div>
            <div>
              <button type="submit" disabled={busy}>
                {busy ? 'Saving…' : 'Register system'}
              </button>
            </div>
          </div>
        </form>
      ) : null}

      {!systems ? (
        <Loading what="the inventory" />
      ) : systems.length === 0 ? (
        <div className="card empty">No systems registered yet.</div>
      ) : (
        <div className="card table-scroll">
          <table>
            <thead>
              <tr>
                <th>System</th>
                <th>Risk tier</th>
                <th>Owner</th>
                <th>Team</th>
                <th>Personal data</th>
                <th>Oversight</th>
                <th>Disclosed</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {systems.map((system) => (
                <tr key={system.id}>
                  <td>
                    <Link to={`/systems/${system.id}`}>
                      <strong>{system.name}</strong>
                    </Link>
                    <div className="reason">{system.purpose}</div>
                  </td>
                  <td>
                    <TierBadge tier={system.risk_tier} />
                  </td>
                  <td>
                    {system.owner_name || <span className="muted">—</span>}
                    <div className="reason">{system.owner_email}</div>
                  </td>
                  <td>{system.team || <span className="muted">—</span>}</td>
                  <td>{system.may_process_pii ? 'Approved' : 'Not approved'}</td>
                  <td>{system.human_oversight ? 'Yes' : 'No'}</td>
                  <td>{system.user_disclosure ? 'Yes' : 'No'}</td>
                  <td>{system.deployed ? 'Deployed' : 'Not deployed'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
