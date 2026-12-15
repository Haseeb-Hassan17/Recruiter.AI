import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../lib/api'
import '../jobs/jobs.css'

export default function CandidatesListPage() {
  const [search, setSearch] = useState('')
  const [q, setQ] = useState('')
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  // Debounce the search box so we don't call the API on every keystroke.
  useEffect(() => {
    const t = setTimeout(() => setQ(search.trim()), 300)
    return () => clearTimeout(t)
  }, [search])

  useEffect(() => {
    let ignore = false
    api.candidates
      .list({ q })
      .then((d) => {
        if (ignore) return
        setError('')
        setData(d)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [q])

  return (
    <main className="jobs-page">
      <div className="jobs-header">
        <div>
          <div className="jobs-nav">
            <Link to="/">← Dashboard</Link>
          </div>
          <h1>Candidates</h1>
        </div>
        <Link to="/candidates/new" className="btn btn-primary">
          + New candidate
        </Link>
      </div>

      <div className="jobs-filters">
        <input
          type="search"
          placeholder="Search by name or email…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {error && <p role="alert" className="jobs-error">{error}</p>}
      {!data && !error && <p>Loading…</p>}
      {data && data.items.length === 0 && <p>No candidates found.</p>}
      {data?.items.map((c) => (
        <Link key={c.id} to={`/candidates/${c.id}`} className="job-card">
          <h2>{c.full_name}</h2>
          <div className="job-meta">
            {[c.email, c.phone, c.location].filter(Boolean).join(' · ') || 'No contact details'}
          </div>
        </Link>
      ))}
      {data && <p className="job-meta">{data.total} candidate(s)</p>}
    </main>
  )
}
