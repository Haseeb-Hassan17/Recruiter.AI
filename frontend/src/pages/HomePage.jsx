import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/auth-context'
import { api } from '../lib/api'

export default function HomePage() {
  const { signOut } = useAuth()
  const [me, setMe] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let ignore = false
    api
      .me()
      .then((data) => !ignore && setMe(data))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [])

  return (
    <main style={{ maxWidth: 640, margin: '60px auto', padding: 24 }}>
      <h1>Dashboard</h1>
      {error && <p role="alert" style={{ color: 'crimson' }}>API error: {error}</p>}
      {me && (
        <p>
          Signed in as <strong>{me.email}</strong> (verified by the backend)
        </p>
      )}
      <p style={{ margin: '16px 0' }}>
        <Link to="/jobs">Manage jobs →</Link>
      </p>
      <p style={{ margin: '16px 0' }}>
        <Link to="/candidates">Manage candidates →</Link>
      </p>
      <button type="button" onClick={signOut}>Sign out</button>
    </main>
  )
}
