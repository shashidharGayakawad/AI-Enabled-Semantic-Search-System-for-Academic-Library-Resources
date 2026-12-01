import { useState } from 'react'
import { api } from '../api'

// Optimistic toggle: flips immediately, rolls back and reports if the request fails.
// `resource` (optional) is passed back to onChange so a parent can keep its own lists in sync.
export default function BookmarkButton({ resourceId, resource, initial = false, onChange, onError, className = '' }) {
  const [on, setOn] = useState(initial)
  const [busy, setBusy] = useState(false)

  async function toggle() {
    if (busy) return
    const next = !on
    setOn(next)
    setBusy(true)
    try {
      await (next ? api.addBookmark(resourceId) : api.removeBookmark(resourceId))
      onChange?.(next, resource)
    } catch (err) {
      setOn(!next)
      onError?.(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={on}
      aria-label={on ? 'Remove bookmark' : 'Add bookmark'}
      title={on ? 'Remove bookmark' : 'Bookmark'}
      className={`flex h-10 w-10 items-center justify-center rounded-full border border-white/30 transition-colors hover:bg-white/15 ${on ? 'bg-white text-slate-900 hover:bg-white/90' : 'text-white'} ${className}`}
    >
      <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill={on ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path strokeLinecap="round" strokeLinejoin="round" d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z" />
      </svg>
    </button>
  )
}
