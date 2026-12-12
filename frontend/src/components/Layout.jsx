import { useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Spinner } from './ui'
import NotificationBell from './NotificationBell'
import { pillCls } from './styles'

const navCls = ({ isActive }) => pillCls(isActive)

// The search box lives in the top bar on every page. It is re-created (via `key`) whenever the URL's
// query changes, so the text always matches the current search without needing an effect.
function TopSearch({ initial }) {
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const [value, setValue] = useState(initial)
  const [history, setHistory] = useState([])
  const [open, setOpen] = useState(false)

  function run(query) {
    // On the search page keep the chosen mode and filters; from other pages start a fresh search.
    const next = new URLSearchParams(location.pathname === '/' ? params : undefined)
    next.delete('page')
    if (query) next.set('q', query); else next.delete('q')
    setOpen(false)
    navigate({ pathname: '/', search: next.toString() })
  }

  async function onFocus() {
    setOpen(true)
    try { setHistory(await api.history(6)) } catch { setHistory([]) }
  }

  return (
    <form role="search" onSubmit={(e) => { e.preventDefault(); run(value.trim()) }} className="relative min-w-0 flex-1">
      <svg viewBox="0 0 24 24" className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-white/60" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <circle cx="11" cy="11" r="7" /><path strokeLinecap="round" d="m20 20-3.5-3.5" />
      </svg>
      <input
        type="search" value={value} maxLength={500} onChange={(e) => setValue(e.target.value)}
        onFocus={onFocus} onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder="Search the library in your own words…" aria-label="Search query"
        className="w-full rounded-full border border-white/10 bg-white/10 py-2.5 pl-10 pr-4 text-sm text-white placeholder-white/50 hover:bg-white/[0.14] focus:bg-white/[0.16]"
      />
      {open && history.length > 0 && !value && (
        <ul className="glass absolute left-0 right-0 top-full z-40 mt-2 overflow-hidden rounded-2xl !bg-[#1a1228]/90">
          <li className="px-4 pb-1 pt-3 text-xs font-medium uppercase tracking-wide text-white/45">Recent searches</li>
          {history.map((h) => (
            <li key={h.id}>
              <button type="button" className="w-full px-4 py-2 text-left text-sm text-white/85 hover:bg-white/10"
                onMouseDown={(e) => { e.preventDefault(); setValue(h.query); run(h.query) }}>
                {h.query}
              </button>
            </li>
          ))}
        </ul>
      )}
    </form>
  )
}

function UserMenu() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  return (
    <div className="relative">
      <button
        type="button" onClick={() => setOpen((o) => !o)} aria-haspopup="menu" aria-expanded={open}
        className="flex items-center gap-2.5 rounded-full bg-white/10 py-1.5 pl-1.5 pr-3 hover:bg-white/[0.16]"
      >
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-pink-400 to-indigo-500 text-sm font-semibold text-white" aria-hidden="true">
          {(user?.name || '?').charAt(0).toUpperCase()}
        </span>
        <span className="hidden text-left leading-tight sm:block">
          <span className="block max-w-28 truncate text-sm font-medium">{user?.name}</span>
          <span className="block text-[11px] capitalize text-white/55">{user?.role}</span>
        </span>
        <svg viewBox="0 0 24 24" className="h-4 w-4 text-white/60" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" d="m6 9 6 6 6-6" /></svg>
      </button>
      {open && (
        <div role="menu" className="glass absolute right-0 top-full z-40 mt-2 w-44 overflow-hidden rounded-2xl !bg-[#1a1228]/90">
          <p className="truncate px-4 pt-3 text-xs text-white/50">{user?.email}</p>
          <button type="button" role="menuitem" onClick={logout} className="mt-1 w-full px-4 py-2.5 text-left text-sm text-white hover:bg-white/10">Log out</button>
        </div>
      )}
    </div>
  )
}

export default function Layout() {
  const { isStaff, isAdmin } = useAuth()
  const [params] = useSearchParams()
  const location = useLocation()
  const q = location.pathname === '/' ? params.get('q') || '' : ''

  const links = [
    { to: '/', label: 'Search', end: true },
    { to: '/ask', label: 'Ask the library' },
    { to: '/bookmarks', label: 'Bookmarks' },
    { to: '/history', label: 'History' },
    { to: '/my-loans', label: 'My loans' },
    ...(isStaff ? [{ to: '/loans', label: 'Loan desk' }, { to: '/manage', label: 'Manage' }] : []),
    ...(isAdmin ? [{ to: '/users', label: 'Users' }] : []),
  ]

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 px-3 pt-3 sm:px-6">
        <div className="glass mx-auto flex max-w-7xl items-center gap-3 rounded-full px-3 py-2">
          <Link to="/" className="flex shrink-0 items-center gap-2 pl-1 text-base font-semibold" aria-label="Library Search home">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-slate-900" aria-hidden="true">L</span>
          </Link>
          <TopSearch key={q} initial={q} />
          <nav aria-label="Main" className="hidden items-center gap-1 lg:flex">
            {links.map((l) => <NavLink key={l.to} to={l.to} end={l.end} className={navCls}>{l.label}</NavLink>)}
          </nav>
          <NotificationBell />
          <UserMenu />
        </div>
        <nav aria-label="Mobile" className="glass mx-auto mt-2 flex max-w-7xl gap-1 overflow-x-auto rounded-full p-1.5 lg:hidden">
          {links.map((l) => <NavLink key={l.to} to={l.to} end={l.end} className={({ isActive }) => `${pillCls(isActive)} shrink-0 !py-1.5`}>{l.label}</NavLink>)}
        </nav>
      </header>
      <main className="mx-auto max-w-7xl px-3 py-6 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}

// Wraps every page that needs a logged-in user; unauthenticated visitors go to /login and come back after.
export function RequireAuth() {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <Spinner label="Checking your session…" />
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />
  return <Layout />
}

// Nested inside RequireAuth for pages restricted to librarians/admins ("staff") or admins only.
export function RoleGate({ role }) {
  const { isStaff, isAdmin } = useAuth()
  const allowed = role === 'admin' ? isAdmin : isStaff
  return allowed ? <Outlet /> : <Navigate to="/" replace />
}
