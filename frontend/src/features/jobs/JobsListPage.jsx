import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../lib/api'
import { EMPLOYMENT_TYPES, STATUSES, labelOf } from './constants'
import JobStatusBadge from './JobStatusBadge'
import './jobs.css'

export default function JobsListPage() {
  const [status, setStatus] = useState('')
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
    api.jobs
      .list({ status, q })
      .then((d) => {
        if (ignore) return
        setError('')
        setData(d)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [status, q])

  return (
    <main className="jobs-page">
      <div className="jobs-header">
        <div>
          <div className="jobs-nav">
            <Link to="/">← Dashboard</Link>
          </div>
          <h1>Jobs</h1>
        </div>
        <Link to="/jobs/new" className="btn btn-primary">
          + New job
        </Link>
      </div>

      <div className="jobs-filters">
        <input
          type="search"
          placeholder="Search by title…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
          <option value="">All (excl. archived)</option>
          {STATUSES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </div>

      {error && <p role="alert" className="jobs-error">{error}</p>}
      {!data && !error && <p>Loading…</p>}
      {data && data.items.length === 0 && <p>No jobs found.</p>}
      {data?.items.map((job) => (
        <Link key={job.id} to={`/jobs/${job.id}`} className="job-card">
          <h2>{job.title}</h2>
          <div className="job-meta">
            <JobStatusBadge status={job.status} />{' '}
            {[job.department, job.location, job.employment_type && labelOf(EMPLOYMENT_TYPES, job.employment_type)]
              .filter(Boolean)
              .join(' · ')}
          </div>
        </Link>
      ))}
      {data && <p className="job-meta">{data.total} job(s)</p>}
    </main>
  )
}
