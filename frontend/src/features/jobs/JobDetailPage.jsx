import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { EMPLOYMENT_TYPES, NEXT_STATUSES, labelOf } from './constants'
import JobStatusBadge from './JobStatusBadge'
import './jobs.css'

export default function JobDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let ignore = false
    api.jobs
      .get(id)
      .then((j) => !ignore && setJob(j))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [id])

  async function run(action) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const changeStatus = (to) => run(async () => setJob(await api.jobs.setStatus(id, to)))

  const archive = () =>
    run(async () => {
      if (!window.confirm('Archive this job? It will be hidden from the default list.')) return
      await api.jobs.archive(id)
      navigate('/jobs', { replace: true })
    })

  if (error && !job) {
    return (
      <main className="jobs-page">
        <p role="alert" className="jobs-error">{error}</p>
        <Link to="/jobs">← Back to jobs</Link>
      </main>
    )
  }
  if (!job) return <main className="jobs-page"><p>Loading…</p></main>

  const archived = job.status === 'archived'
  const exp =
    job.experience_min != null || job.experience_max != null
      ? `${job.experience_min ?? 0}–${job.experience_max ?? '∞'} yrs`
      : null

  return (
    <main className="jobs-page">
      <div className="jobs-nav">
        <Link to="/jobs">← All jobs</Link>
      </div>
      <div className="jobs-header">
        <h1>{job.title}</h1>
        <JobStatusBadge status={job.status} />
      </div>
      <p className="job-meta">
        {[
          job.department,
          job.location,
          job.employment_type && labelOf(EMPLOYMENT_TYPES, job.employment_type),
          exp,
        ]
          .filter(Boolean)
          .join(' · ') || 'No details yet'}
      </p>
      <p className="job-meta">Created {new Date(job.created_at).toLocaleString()}</p>

      {error && <p role="alert" className="jobs-error">{error}</p>}

      <div className="jobs-actions" style={{ marginTop: 16 }}>
        {!archived && (
          <Link to={`/jobs/${id}/edit`} className="btn">Edit</Link>
        )}
        {NEXT_STATUSES[job.status].map((s) => (
          <button key={s.to} type="button" disabled={busy} onClick={() => changeStatus(s.to)}>
            {s.label}
          </button>
        ))}
        {!archived && (
          <button type="button" className="btn-danger" disabled={busy} onClick={archive}>
            Archive
          </button>
        )}
      </div>

      <div className="job-description">{job.description || 'No description provided.'}</div>
    </main>
  )
}
