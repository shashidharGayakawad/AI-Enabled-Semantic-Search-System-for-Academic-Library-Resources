import { STATUS_LABELS, availabilityText } from './loanUtils'

// Copies on the shelf, as a coloured pill. Renders nothing when the data carries no copy counts.
export default function Availability({ resource, compact = false, className = '' }) {
  const text = availabilityText(resource)
  if (!text) return null
  const free = resource.total_copies > 0 && (resource.available_copies ?? 0) > 0
  const tone = resource.total_copies === 0
    ? 'border-white/15 bg-white/10 text-white/70'
    : free ? 'border-emerald-200/30 bg-emerald-300/20 text-emerald-100' : 'border-amber-200/30 bg-amber-300/20 text-amber-100'
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border ${compact ? 'px-2.5 py-0.5 text-xs' : 'px-3 py-1 text-sm'} ${tone} ${className}`}>
      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${free ? 'bg-emerald-300' : resource.total_copies === 0 ? 'bg-white/50' : 'bg-amber-300'}`} />
      {text}
    </span>
  )
}

const statusTones = {
  pending: 'bg-sky-300/20 text-sky-100 ring-sky-200/30',
  ready: 'bg-emerald-300/25 text-emerald-100 ring-emerald-200/40',
  borrowed: 'bg-violet-300/20 text-violet-100 ring-violet-200/30',
  returned: 'bg-white/10 text-white/70 ring-white/20',
  rejected: 'bg-rose-300/20 text-rose-100 ring-rose-200/30',
  cancelled: 'bg-white/10 text-white/60 ring-white/20',
}

export function LoanStatus({ loan }) {
  const overdue = loan.status === 'borrowed' && loan.overdue
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${overdue ? 'bg-rose-400/25 text-rose-100 ring-rose-200/40' : statusTones[loan.status]}`}>
      {overdue ? 'Overdue' : STATUS_LABELS[loan.status] || loan.status}
    </span>
  )
}
