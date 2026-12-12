// Text for the copies on the shelf; null when the data carries no copy counts.
export function availabilityText(r) {
  if (r.total_copies == null) return null
  if (r.total_copies === 0) return 'Digital only'
  const free = Math.max(0, r.available_copies ?? 0)
  if (free === 0) return `All ${r.total_copies} cop${r.total_copies === 1 ? 'y' : 'ies'} out`
  return `${free} of ${r.total_copies} available`
}

export const STATUS_LABELS = {
  pending: 'In queue',
  ready: 'Ready to collect',
  borrowed: 'Borrowed',
  returned: 'Returned',
  rejected: 'Declined',
  cancelled: 'Cancelled',
}

export const fmtDate = (d) => (d ? new Date(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '—')

export function daysLeft(due) {
  if (!due) return null
  return Math.ceil((new Date(due) - Date.now()) / 86400000)
}
