import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'

const POLL_MS = 20000

function timeAgo(d) {
  const s = Math.max(0, (Date.now() - new Date(d)) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return new Date(d).toLocaleDateString()
}

// Bell in the top bar: unread count, polled every 20 s, with a dropdown list of recent notifications.
export default function NotificationBell() {
  const navigate = useNavigate()
  const [data, setData] = useState({ unread: 0, items: [] })
  const [open, setOpen] = useState(false)
  const box = useRef(null)

  const load = useCallback(() => {
    api.notifications(15).then(setData).catch(() => {})
  }, [])

  useEffect(() => {
    load()
    const t = setInterval(load, POLL_MS)
    return () => clearInterval(t)
  }, [load])

  useEffect(() => {
    if (!open) return
    const onDown = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false) }
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])

  async function openItem(n) {
    setOpen(false)
    if (!n.is_read) { try { await api.readNotification(n.id) } catch { /* ignore */ } load() }
    navigate(n.resource_id ? `/resources/${n.resource_id}` : '/my-loans')
  }

  async function readAll() {
    try { await api.readAllNotifications() } catch { /* ignore */ }
    load()
  }

  return (
    <div className="relative" ref={box}>
      <button
        type="button" onClick={() => { setOpen((o) => !o); if (!open) load() }} aria-haspopup="true" aria-expanded={open}
        aria-label={data.unread ? `Notifications, ${data.unread} unread` : 'Notifications'}
        className="relative flex h-10 w-10 items-center justify-center rounded-full bg-white/10 hover:bg-white/[0.16]"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path strokeLinecap="round" strokeLinejoin="round" d="M15 17h5l-1.4-1.4A2 2 0 0 1 18 14.2V11a6 6 0 1 0-12 0v3.2a2 2 0 0 1-.6 1.4L4 17h5m6 0a3 3 0 1 1-6 0m6 0H9" />
        </svg>
        {data.unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-rose-500 px-1 text-[11px] font-semibold text-white">
            {data.unread > 9 ? '9+' : data.unread}
          </span>
        )}
      </button>
      {open && (
        <div className="glass absolute right-0 top-full z-40 mt-2 w-80 max-w-[calc(100vw-1.5rem)] overflow-hidden rounded-2xl !bg-[#1a1228]/95">
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-2.5">
            <span className="text-sm font-semibold">Notifications</span>
            {data.unread > 0 && <button type="button" onClick={readAll} className="text-xs text-white/60 hover:text-white">Mark all read</button>}
          </div>
          {data.items.length === 0
            ? <p className="px-4 py-6 text-center text-sm text-white/55">No notifications yet.</p>
            : (
              <ul className="max-h-96 overflow-y-auto">
                {data.items.map((n) => (
                  <li key={n.id}>
                    <button type="button" onClick={() => openItem(n)}
                      className={`flex w-full gap-2.5 px-4 py-3 text-left text-sm hover:bg-white/10 ${n.is_read ? 'text-white/60' : 'text-white'}`}>
                      <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.is_read ? 'bg-transparent' : 'bg-rose-400'}`} />
                      <span>
                        <span className="block leading-snug">{n.message}</span>
                        <span className="mt-0.5 block text-xs text-white/45">{timeAgo(n.created_at)}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </div>
      )}
    </div>
  )
}
