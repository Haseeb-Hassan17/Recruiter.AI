import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import '../jobs/jobs.css'

const EMPTY = { full_name: '', email: '', phone: '', location: '', profile_notes: '' }

// Empty strings become null so the API stores "no value".
function toPayload(form) {
  const text = (v) => (v.trim() === '' ? null : v.trim())
  return {
    full_name: form.full_name.trim(),
    email: text(form.email),
    phone: text(form.phone),
    location: text(form.location),
    profile_notes: text(form.profile_notes),
  }
}

export default function CandidateFormPage() {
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
    api.candidates
      .get(id)
      .then((c) => {
        if (ignore) return
        setForm({
          full_name: c.full_name,
          email: c.email ?? '',
          phone: c.phone ?? '',
          location: c.location ?? '',
          profile_notes: c.profile_notes ?? '',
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
    setSaving(true)
    try {
      const payload = toPayload(form)
      const c = isEdit ? await api.candidates.update(id, payload) : await api.candidates.create(payload)
      navigate(`/candidates/${c.id}`, { replace: true })
    } catch (err) {
      // 409 = duplicate email: the API message is already user-friendly.
      setError(typeof err.message === 'string' ? err.message : 'Could not save candidate')
      setSaving(false)
    }
  }

  if (loading) return <main className="jobs-page"><p>Loading…</p></main>

  return (
    <main className="jobs-page">
      <div className="jobs-nav">
        <Link to={isEdit ? `/candidates/${id}` : '/candidates'}>← Back</Link>
      </div>
      <h1>{isEdit ? 'Edit candidate' : 'New candidate'}</h1>
      <form className="job-form" onSubmit={handleSubmit} style={{ marginTop: 20 }}>
        <label>
          Full name *
          <input required maxLength={200} value={form.full_name} onChange={set('full_name')} />
        </label>
        <div className="row">
          <label>
            Email
            <input type="email" maxLength={254} value={form.email} onChange={set('email')} />
          </label>
          <label>
            Phone
            <input maxLength={50} value={form.phone} onChange={set('phone')} />
          </label>
        </div>
        <label>
          Location
          <input maxLength={200} value={form.location} onChange={set('location')} />
        </label>
        <label>
          Notes
          <textarea maxLength={10000} value={form.profile_notes} onChange={set('profile_notes')} />
        </label>
        {error && <p role="alert" className="jobs-error">{error}</p>}
        <div className="jobs-actions">
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? 'Saving…' : isEdit ? 'Save changes' : 'Create candidate'}
          </button>
          <button type="button" onClick={() => navigate(-1)}>Cancel</button>
        </div>
      </form>
    </main>
  )
}
