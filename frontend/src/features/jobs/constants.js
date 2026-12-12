export const EMPLOYMENT_TYPES = [
  { value: 'full_time', label: 'Full-time' },
  { value: 'part_time', label: 'Part-time' },
  { value: 'contract', label: 'Contract' },
  { value: 'internship', label: 'Internship' },
  { value: 'temporary', label: 'Temporary' },
]

export const STATUSES = [
  { value: 'draft', label: 'Draft' },
  { value: 'published', label: 'Published' },
  { value: 'paused', label: 'Paused' },
  { value: 'closed', label: 'Closed' },
  { value: 'archived', label: 'Archived' },
]

// Mirrors backend/app/services/jobs.py TRANSITIONS (archive handled separately).
export const NEXT_STATUSES = {
  draft: [{ to: 'published', label: 'Publish' }],
  published: [
    { to: 'paused', label: 'Pause' },
    { to: 'closed', label: 'Close' },
  ],
  paused: [
    { to: 'published', label: 'Resume' },
    { to: 'closed', label: 'Close' },
  ],
  closed: [{ to: 'published', label: 'Reopen' }],
  archived: [],
}

export const labelOf = (list, value) => list.find((i) => i.value === value)?.label ?? value ?? '—'
