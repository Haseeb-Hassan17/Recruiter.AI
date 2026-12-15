import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import '../jobs/jobs.css'

const MAX_BYTES = 10 * 1024 * 1024
const ACCEPT = '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document'

const STATUS_LABEL = {
  uploaded: 'Uploaded',
  extracting: 'Extracting text…',
  completed: 'Text extracted',
  needs_review: 'No text found (scanned file?)',
  failed: 'Could not read file',
}

const formatSize = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`)

export default function CandidateDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const fileInput = useRef(null)
  const [candidate, setCandidate] = useState(null)
  const [error, setError] = useState('')
  const [uploadError, setUploadError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState(null) // { id, text }

  useEffect(() => {
    let ignore = false
    api.candidates
      .get(id)
      .then((c) => !ignore && setCandidate(c))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [id])

  async function handleUpload(e) {
    e.preventDefault()
    const file = fileInput.current?.files?.[0]
    setUploadError('')
    if (!file) return setUploadError('Choose a PDF or DOCX file first.')
    if (!/\.(pdf|docx)$/i.test(file.name)) return setUploadError('Only PDF and DOCX files are accepted.')
    if (file.size > MAX_BYTES) return setUploadError('File is larger than 10 MB.')
    setUploading(true)
    try {
      const resume = await api.candidates.uploadResume(id, file)
      setCandidate((c) => ({ ...c, resumes: [resume, ...c.resumes] }))
      fileInput.current.value = ''
    } catch (err) {
      setUploadError(err.message)
    } finally {
      setUploading(false)
    }
  }

  async function download(resume) {
    setError('')
    try {
      // Signed URLs are short-lived, so fetch a fresh one on every click.
      const { url } = await api.candidates.downloadUrl(id, resume.id)
      window.open(url, '_blank', 'noopener')
    } catch (err) {
      setError(err.message)
    }
  }

  async function togglePreview(resume) {
    if (preview?.id === resume.id) return setPreview(null)
    try {
      const detail = await api.candidates.getResume(id, resume.id)
      setPreview({ id: resume.id, text: detail.extracted_text || '(no text extracted)' })
    } catch (err) {
      setError(err.message)
    }
  }

  async function remove() {
    if (!window.confirm('Delete this candidate and all their resumes? This cannot be undone.')) return
    setBusy(true)
    try {
      await api.candidates.remove(id)
      navigate('/candidates', { replace: true })
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  if (error && !candidate) {
    return (
      <main className="jobs-page">
        <p role="alert" className="jobs-error">{error}</p>
        <Link to="/candidates">← Back to candidates</Link>
      </main>
    )
  }
  if (!candidate) return <main className="jobs-page"><p>Loading…</p></main>

  return (
    <main className="jobs-page">
      <div className="jobs-nav">
        <Link to="/candidates">← All candidates</Link>
      </div>
      <div className="jobs-header">
        <h1>{candidate.full_name}</h1>
        <div className="jobs-actions">
          <Link to={`/candidates/${id}/edit`} className="btn">Edit</Link>
          <button type="button" className="btn-danger" disabled={busy} onClick={remove}>Delete</button>
        </div>
      </div>
      <p className="job-meta">
        {[candidate.email, candidate.phone, candidate.location].filter(Boolean).join(' · ') || 'No contact details'}
      </p>
      <p className="job-meta">Added {new Date(candidate.created_at).toLocaleString()}</p>
      {candidate.profile_notes && <div className="job-description">{candidate.profile_notes}</div>}

      {error && <p role="alert" className="jobs-error">{error}</p>}

      <h2 style={{ marginTop: 28 }}>Resumes</h2>
      <form className="jobs-actions" onSubmit={handleUpload}>
        <input ref={fileInput} type="file" accept={ACCEPT} disabled={uploading} />
        <button type="submit" className="btn-primary" disabled={uploading}>
          {uploading ? 'Uploading…' : 'Upload resume'}
        </button>
      </form>
      <p className="job-meta">PDF or DOCX, up to 10 MB.</p>
      {uploadError && <p role="alert" className="jobs-error">{uploadError}</p>}

      {candidate.resumes.length === 0 && <p>No resumes uploaded yet.</p>}
      {candidate.resumes.map((r) => (
        <div key={r.id} className="job-card" style={{ cursor: 'default' }}>
          <h2 style={{ fontSize: 17 }}>{r.original_filename}</h2>
          <div className="job-meta">
            v{r.version} · {formatSize(r.file_size_bytes ?? 0)} · {STATUS_LABEL[r.processing_status] ?? r.processing_status} ·{' '}
            {new Date(r.created_at).toLocaleString()}
          </div>
          <div className="jobs-actions" style={{ marginTop: 8 }}>
            <button type="button" onClick={() => download(r)}>Download</button>
            {r.has_text && (
              <button type="button" onClick={() => togglePreview(r)}>
                {preview?.id === r.id ? 'Hide text' : 'View text'}
              </button>
            )}
          </div>
          {preview?.id === r.id && <div className="job-description">{preview.text}</div>}
        </div>
      ))}
    </main>
  )
}
