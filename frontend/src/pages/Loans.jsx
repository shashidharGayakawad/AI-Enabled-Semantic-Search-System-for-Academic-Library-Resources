import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Availability, { LoanStatus } from '../components/Availability'
import { daysLeft, fmtDate } from '../components/loanUtils'
import { Button, Card, ErrorBox, Notice, PageHeader, Spinner } from '../components/ui'
import { pillCls } from '../components/styles'

function DueText({ loan }) {
  if (loan.status !== 'borrowed') return null
  const left = daysLeft(loan.due_at)
  return (
    <span className={left < 0 ? 'text-rose-200' : left <= 3 ? 'text-amber-200' : ''}>
      Due {fmtDate(loan.due_at)} · {left >= 0 ? `${left} day${left === 1 ? '' : 's'} left` : `${-left} day${left === -1 ? '' : 's'} overdue`}
    </span>
  )
}

// ---- Student / any user: their own requests ----

export function MyLoans() {
  const [state, setState] = useState({ loading: true, error: null, items: [] })
  const [actionError, setActionError] = useState(null)

  const load = useCallback(() => {
    api.myLoans()
      .then((items) => setState({ loading: false, error: null, items }))
      .catch((error) => setState({ loading: false, error, items: [] }))
  }, [])
  useEffect(() => { load() }, [load])

  async function cancel(l) {
    if (!window.confirm(`Withdraw your request for “${l.resource.title}”?`)) return
    setActionError(null)
    try { await api.cancelLoan(l.id); load() } catch (e) { setActionError(e) }
  }

  const open = state.items.filter((l) => ['pending', 'ready', 'borrowed'].includes(l.status))
  const past = state.items.filter((l) => !['pending', 'ready', 'borrowed'].includes(l.status))

  const row = (l) => (
    <li key={l.id}>
      <Card className="flex flex-wrap items-center justify-between gap-3 !p-4">
        <div className="min-w-0">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <LoanStatus loan={l} />
            {l.status === 'pending' && <span className="text-xs text-white/60">#{l.queue_position} in queue</span>}
          </div>
          <Link to={`/resources/${l.resource.id}`} className="font-medium text-white hover:underline">{l.resource.title}</Link>
          <p className="mt-0.5 text-xs text-white/55">
            Requested {fmtDate(l.requested_at)}
            {l.status === 'ready' && <> · <strong className="text-emerald-200">Collect it from the library desk</strong> (15-day loan starts on collection)</>}
            {l.status === 'borrowed' && <> · Collected {fmtDate(l.collected_at)} · <DueText loan={l} /></>}
            {l.status === 'returned' && <> · Returned {fmtDate(l.closed_at)}</>}
            {l.status === 'rejected' && l.note && <> · {l.note}</>}
          </p>
        </div>
        {['pending', 'ready'].includes(l.status) && <Button variant="secondary" onClick={() => cancel(l)}>Withdraw</Button>}
      </Card>
    </li>
  )

  return (
    <div>
      <PageHeader title="My loans" subtitle="Your borrow requests, books to collect, and due dates (15-day loans)" />
      {state.loading && <Spinner />}
      <ErrorBox error={state.error} />
      <ErrorBox error={actionError} className="mb-3" />
      {!state.loading && !state.error && state.items.length === 0 && (
        <Notice>You haven’t requested anything yet. Open a resource and choose <strong>Request to borrow</strong>.</Notice>
      )}
      {open.length > 0 && <ul className="space-y-2">{open.map(row)}</ul>}
      {past.length > 0 && (
        <>
          <h2 className="mb-2 mt-8 px-1 text-sm font-semibold uppercase tracking-wide text-white/50">Past</h2>
          <ul className="space-y-2 opacity-80">{past.map(row)}</ul>
        </>
      )}
    </div>
  )
}

// ---- Librarian / admin: the loan desk ----

const TABS = [
  { view: 'pending', label: 'Requests' },
  { view: 'ready', label: 'Awaiting pickup' },
  { view: 'borrowed', label: 'On loan' },
  { view: 'history', label: 'History' },
]

// Pending requests grouped by resource, in queue order, so the librarian sees availability per book.
function groupByResource(items) {
  const groups = new Map()
  for (const l of items) {
    if (!groups.has(l.resource.id)) groups.set(l.resource.id, { resource: l.resource, loans: [] })
    groups.get(l.resource.id).loans.push(l)
  }
  return [...groups.values()]
}

export function LoanDesk() {
  const [view, setView] = useState('pending')
  const [state, setState] = useState({ loaded: null, error: null, items: [] })
  const [counts, setCounts] = useState({})
  const [busy, setBusy] = useState(null)
  const [actionError, setActionError] = useState(null)
  const [flash, setFlash] = useState(null)
  const loading = state.loaded !== view

  const load = useCallback(() => {
    api.loans(view)
      .then((items) => setState({ loaded: view, error: null, items }))
      .catch((error) => setState({ loaded: view, error, items: [] }))
    api.loanCounts().then(setCounts).catch(() => {})
  }, [view])
  useEffect(() => { load() }, [load])

  async function act(l, fn, done) {
    setBusy(l.id)
    setActionError(null)
    setFlash(null)
    try { await fn(); setFlash(done); load() } catch (e) { setActionError(e); load() } finally { setBusy(null) }
  }

  const assign = (l) => act(l, () => api.assignLoan(l.id), `Copy reserved for ${l.user.name}. They have been notified to collect it.`)
  const reject = (l) => {
    const note = window.prompt(`Decline ${l.user.name}'s request for “${l.resource.title}”? Optional reason:`, '')
    if (note === null) return
    act(l, () => api.rejectLoan(l.id, note), `Request declined. ${l.user.name} has been notified.`)
  }
  const collect = (l) => act(l, () => api.collectLoan(l.id), `${l.user.name} collected the copy. Due back in 15 days.`)
  const giveBack = (l) => act(l, () => api.returnLoan(l.id), 'Marked as returned. The copy is back on the shelf.')
  const cancel = (l) => {
    if (!window.confirm(`Cancel the reservation for ${l.user.name}? The copy goes back on the shelf.`)) return
    act(l, () => api.cancelLoan(l.id), 'Reservation cancelled.')
  }

  const badge = (v) => {
    const n = v === 'pending' ? counts.pending : v === 'ready' ? counts.ready : v === 'borrowed' ? counts.borrowed : 0
    return n ? <span className="ml-1.5 rounded-full bg-white/20 px-1.5 text-xs">{n}</span> : null
  }

  const who = (l) => (
    <div className="min-w-0">
      <p className="font-medium">{l.user.name}</p>
      <p className="truncate text-xs text-white/55">{l.user.email}</p>
    </div>
  )

  return (
    <div>
      <PageHeader title="Loan desk" subtitle="Assign copies to people in the queue, record pickups and returns. Loans run for 15 days from collection." />
      <div role="tablist" className="glass mb-4 inline-flex flex-wrap gap-1 rounded-full p-1.5">
        {TABS.map((t) => (
          <button key={t.view} type="button" role="tab" aria-selected={view === t.view} className={pillCls(view === t.view)} onClick={() => setView(t.view)}>
            {t.label}{badge(t.view)}
          </button>
        ))}
      </div>
      {counts.overdue > 0 && view !== 'borrowed' && (
        <Notice className="mb-3 !border-rose-300/30 !bg-rose-500/15">{counts.overdue} loan{counts.overdue === 1 ? ' is' : 's are'} overdue. See <button type="button" className="underline" onClick={() => setView('borrowed')}>On loan</button>.</Notice>
      )}
      {flash && <Notice className="mb-3">{flash}</Notice>}
      <ErrorBox error={actionError} className="mb-3" />
      {loading && <Spinner />}
      <ErrorBox error={state.error} />
      {!loading && !state.error && state.items.length === 0 && <Notice>Nothing here right now.</Notice>}

      {!loading && view === 'pending' && (
        <div className="space-y-4">
          {groupByResource(state.items).map(({ resource, loans }) => (
            <Card key={resource.id}>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <Link to={`/resources/${resource.id}`} className="font-semibold hover:underline">{resource.title}</Link>
                <div className="flex items-center gap-2">
                  <Availability resource={resource} />
                  <span className="text-xs text-white/55">{loans.length} in queue</span>
                </div>
              </div>
              <ol className="divide-y divide-white/10">
                {loans.map((l) => (
                  <li key={l.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                    <div className="flex min-w-0 items-center gap-3">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white/10 text-xs font-semibold">#{l.queue_position}</span>
                      {who(l)}
                      <span className="text-xs text-white/50">requested {fmtDate(l.requested_at)}</span>
                    </div>
                    <div className="flex gap-2">
                      <Button onClick={() => assign(l)} disabled={busy === l.id || resource.available_copies <= 0}
                        title={resource.available_copies <= 0 ? 'No copies available. Wait for a return.' : undefined}>
                        Assign copy
                      </Button>
                      <Button variant="ghost" onClick={() => reject(l)} disabled={busy === l.id} className="!text-rose-300">Decline</Button>
                    </div>
                  </li>
                ))}
              </ol>
            </Card>
          ))}
        </div>
      )}

      {!loading && view !== 'pending' && state.items.length > 0 && (
        <Card className="overflow-x-auto !p-0">
          <table className="w-full min-w-[42rem] text-left text-sm">
            <thead className="border-b border-white/10 text-xs uppercase tracking-wide text-white/50">
              <tr>
                <th className="px-4 py-2">Borrower</th><th className="px-2 py-2">Resource</th>
                <th className="px-2 py-2">Status</th><th className="px-2 py-2">Dates</th><th className="px-4 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {state.items.map((l) => (
                <tr key={l.id}>
                  <td className="px-4 py-2.5">{who(l)}</td>
                  <td className="max-w-xs px-2 py-2.5"><Link to={`/resources/${l.resource.id}`} className="hover:underline">{l.resource.title}</Link></td>
                  <td className="px-2 py-2.5"><LoanStatus loan={l} /></td>
                  <td className="px-2 py-2.5 text-xs text-white/65">
                    {l.status === 'ready' && <>Reserved {fmtDate(l.assigned_at)}</>}
                    {l.status === 'borrowed' && <DueText loan={l} />}
                    {['returned', 'rejected', 'cancelled'].includes(l.status) && <>{fmtDate(l.closed_at)}{l.note ? ` · ${l.note}` : ''}</>}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5 text-right">
                    {l.status === 'ready' && <>
                      <Button onClick={() => collect(l)} disabled={busy === l.id}>Mark collected</Button>
                      <Button variant="ghost" onClick={() => cancel(l)} disabled={busy === l.id}>Cancel</Button>
                    </>}
                    {l.status === 'borrowed' && <Button onClick={() => giveBack(l)} disabled={busy === l.id}>Mark returned</Button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}
