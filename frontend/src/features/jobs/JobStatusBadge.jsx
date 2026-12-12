import { STATUSES, labelOf } from './constants'

export default function JobStatusBadge({ status }) {
  return <span className={`badge badge-${status}`}>{labelOf(STATUSES, status)}</span>
}
