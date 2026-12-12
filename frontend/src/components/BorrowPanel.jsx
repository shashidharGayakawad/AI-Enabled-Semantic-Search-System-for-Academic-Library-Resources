import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Availability, { LoanStatus } from './Availability'
import { daysLeft, fmtDate } from './loanUtils'
import { Button, ErrorBox } from './ui'

// Shown on a resource page: copies on the shelf, the queue, and the user's own request for this resource.
export default function BorrowPanel({ resource, onChange }) {
  const r = resource
  const loan = r.my_loan
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function act(fn) {
    setBusy(true)
    setError(null)
    try { await fn(); await onChange() } catch (e) { setError(e) } finally { setBusy(false) }
  }

  if (r.total_copies === 0) {
    return (
      <div className="mt-5 rounded-2xl border border-white/10 bg-white/[0.06] p-4 text-sm text-white/70">
        <Availability resource={r} /> <span className="ml-2">This resource has no physical copies to borrow.</span>
      </div>
    )
  }

  let message
  if (!loan) {
    message = r.available_copies > 0
      ? 'Request a copy and a librarian will reserve it for you.'
      : 'All copies are out. Join the queue and you will be notified when a copy is reserved for you.'
  } else if (loan.status === 'pending') {
    message = <>You are <strong className="text-white">#{loan.queue_position}</strong> in the queue. You will get a notification when a librarian reserves a copy for you.</>
  } else if (loan.status === 'ready') {
    message = <>A copy is reserved for you. <strong className="text-white">Collect it from the library desk.</strong> The 15-day loan starts when you collect it.</>
  } else if (loan.status === 'borrowed') {
    const left = daysLeft(loan.due_at)
    message = <>Due back on <strong className="text-white">{fmtDate(loan.due_at)}</strong>{left >= 0 ? ` (${left} day${left === 1 ? '' : 's'} left)` : ` (${-left} day${left === -1 ? '' : 's'} overdue)`}.</>
  }

  return (
    <section aria-labelledby="borrow-heading" className="mt-5 rounded-2xl border border-white/15 bg-white/[0.08] p-4">
      <div className="flex flex-wrap items-center gap-2.5">
        <h2 id="borrow-heading" className="text-sm font-semibold">Borrow</h2>
        <Availability resource={r} />
        {r.queue_length > 0 && <span className="text-xs text-white/55">{r.queue_length} waiting in queue</span>}
        {loan && <LoanStatus loan={loan} />}
      </div>
      <p className="mt-2 text-sm text-white/75">{message}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {!loan && (
          <Button onClick={() => act(() => api.requestLoan(r.id))} disabled={busy}>
            {busy ? 'Sending…' : r.available_copies > 0 ? 'Request to borrow' : 'Join the queue'}
          </Button>
        )}
        {loan && ['pending', 'ready'].includes(loan.status) && (
          <Button variant="secondary" disabled={busy}
            onClick={() => { if (window.confirm('Withdraw your request for this resource?')) act(() => api.cancelLoan(loan.id)) }}>
            Withdraw request
          </Button>
        )}
        {loan && <Link to="/my-loans" className="self-center text-sm text-white/70 hover:underline">My loans →</Link>}
      </div>
      <ErrorBox error={error} className="mt-3" />
    </section>
  )
}
