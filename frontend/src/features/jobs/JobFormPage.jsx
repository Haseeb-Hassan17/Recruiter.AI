import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { EMPLOYMENT_TYPES } from './constants'
import './jobs.css'

const EMPTY = {
  title: '',
  description: '',
  department: '',
  location: '',
  employment_type: '',
  experience_min: '',
  experience_max: '',
}

// Empty strings become null; experience values become integers.
function toPayload(form) {
  const text = (v) => (v.trim() === '' ? null : v.trim())
  const num = (v) => (v === '' ? null : Number(v))
  return {
    title: form.title.trim(),
    description: text(form.description),
    department: text(form.department),
    location: text(form.location),
    employment_type: form.employment_type || null,
    experience_min: num(form.experience_min),
    experience_max: num(form.experience_max),
  }
}

export default function JobFormPage() {
  const { id } = useParams()
  const isEdit = Boolean(id)
  const navigate = useNavigate()
  const [form, setForm] = useState(EMPTY)
  const [loading, setLoading] = useState(isEdit)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!isEdit) return
    let ignore = false
    api.jobs
      .get(id)
      .then((job) => {
        if (ignore) return
        setForm({
          title: job.title,
          description: job.description ?? '',
          department: job.department ?? '',
          location: job.location ?? '',
          employment_type: job.employment_type ?? '',
          experience_min: job.experience_min ?? '',
          experience_max: job.experience_max ?? '',
        })
        setLoading(false)
      })
      .catch((e) => {
        if (ignore) return
        setError(e.message)
        setLoading(false)
      })
    return () => {
      ignore = true
    }
  }, [id, isEdit])

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    const payload = toPayload(form)
    if (
      payload.experience_min !== null &&
      payload.experience_max !== null &&
      payload.experience_min > payload.experience_max
    ) {
      setError('Minimum experience cannot exceed maximum experience.')
      return
    }
    setSaving(true)
    try {
      const job = isEdit ? await api.jobs.update(id, payload) : await api.jobs.create(payload)
      navigate(`/jobs/${job.id}`, { replace: true })
    } catch (err) {
      setError(typeof err.message === 'string' ? err.message : 'Could not save job')
      setSaving(false)
    }
  }

  if (loading) return <main className="jobs-page"><p>Loading…</p></main>

  return (
    <main className="jobs-page">
      <div className="jobs-nav">
        <Link to={isEdit ? `/jobs/${id}` : '/jobs'}>← Back</Link>
      </div>
      <h1>{isEdit ? 'Edit job' : 'New job'}</h1>
      <form className="job-form" onSubmit={handleSubmit} style={{ marginTop: 20 }}>
        <label>
          Title *
          <input required maxLength={200} value={form.title} onChange={set('title')} />
        </label>
        <div className="row">
          <label>
            Department
            <input maxLength={200} value={form.department} onChange={set('department')} />
          </label>
          <label>
            Location
            <input maxLength={200} value={form.location} onChange={set('location')} />
          </label>
        </div>
        <label>
          Employment type
          <select value={form.employment_type} onChange={set('employment_type')}>
            <option value="">—</option>
            {EMPLOYMENT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <div className="row">
          <label>
            Min experience (years)
            <input type="number" min="0" max="60" value={form.experience_min} onChange={set('experience_min')} />
          </label>
          <label>
            Max experience (years)
            <input type="number" min="0" max="60" value={form.experience_max} onChange={set('experience_max')} />
          </label>
        </div>
        <label>
          Description
          <textarea value={form.description} onChange={set('description')} />
        </label>
        {error && <p role="alert" className="jobs-error">{error}</p>}
        <div className="jobs-actions">
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? 'Saving…' : isEdit ? 'Save changes' : 'Create job'}
          </button>
          <button type="button" onClick={() => navigate(-1)}>Cancel</button>
        </div>
      </form>
    </main>
  )
}
