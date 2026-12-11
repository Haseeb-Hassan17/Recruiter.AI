import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from './auth-context'

export default function ProtectedRoute() {
  const { session, loading } = useAuth()
  const location = useLocation()

  if (loading) return <p style={{ padding: 24 }}>Loading…</p>
  if (!session) return <Navigate to="/login" replace state={{ from: location }} />
  return <Outlet />
}
