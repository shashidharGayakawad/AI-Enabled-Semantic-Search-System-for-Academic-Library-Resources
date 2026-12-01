import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, downloadFile } from '../api'
import BookmarkButton from '../components/BookmarkButton'
import Thumb from '../components/Thumb'
import TileCard from '../components/TileCard'
import { Button, ButtonLink, Card, Chip, ErrorBox, Spinner } from '../components/ui'

const arrowCls = 'flex h-11 w-11 items-center justify-center rounded-full border border-white/30 bg-black/20 text-white backdrop-blur transition-colors hover:bg-white/20 disabled:opacity-40'

// Left column: the user's recent bookmarks and recent searches.
export function SidePanels({ bookmarks, history }) {
  return (
    <aside className="space-y-5" aria-label="Your library">
      <Card className="!p-4">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-sm font-semibold">Saved for later</h2>
          <Link to="/bookmarks" className="text-xs text-white/55 hover:text-white">View all</Link>
        </div>
        {bookmarks.length === 0 ? (
          <p className="text-xs leading-relaxed text-white/50">Use the bookmark button on any resource to keep it here.</p>
        ) : (
          <ul className="space-y-1.5">
            {bookmarks.slice(0, 4).map((r) => (
              <li key={r.id}>
                <Link to={`/resources/${r.id}`} className="flex items-center gap-3 rounded-2xl p-1.5 hover:bg-white/10">
                  <Thumb resource={r} className="h-12 w-12 shrink-0 rounded-xl" iconSize="h-1/2" />
                  <span className="min-w-0">
                    <span className="line-clamp-2 text-sm font-medium leading-snug">{r.title}</span>
                    <span className="block text-xs capitalize text-white/50">{r.subject || r.type}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="!p-4">
        <div className="mb-3 flex items-baseline justify-between">
          <h2 className="text-sm font-semibold">Recent searches</h2>
          <Link to="/history" className="text-xs text-white/55 hover:text-white">History</Link>
        </div>
        {history.length === 0 ? (
          <p className="text-xs text-white/50">Your searches will appear here.</p>
        ) : (
          <ul className="space-y-0.5">
            {history.slice(0, 6).map((h) => (
              <li key={h.id}>
                <Link to={`/?q=${encodeURIComponent(h.query)}`} className="flex items-center gap-2.5 rounded-xl px-2 py-1.5 text-sm text-white/80 hover:bg-white/10 hover:text-white">
                  <svg viewBox="0 0 24 24" className="h-3.5 w-3.5 shrink-0 text-white/45" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path strokeLinecap="round" d="M12 7v5l3 2" /></svg>
                  <span className="truncate">{h.query}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </aside>
  )
}

function Featured({ items, bookmarkedIds, onToggle }) {
  const [index, setIndex] = useState(0)
  const [error, setError] = useState(null)
  const cur = items[index]

  async function download() {
    setError(null)
    try { await downloadFile(cur) } catch (e) { setError(e) }
  }

  return (
    <section aria-label="Featured resource" className="glass relative overflow-hidden rounded-[2rem]">
      <Thumb resource={cur} className="absolute inset-0 h-full w-full" showIcon={false} />
      <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/40 to-black/5" />
      <div className="relative flex min-h-[22rem] flex-col justify-end gap-3.5 p-6 sm:min-h-[25rem] sm:p-9">
        <span className="w-fit rounded-full bg-black/35 px-3 py-1 text-xs font-medium backdrop-blur">✨ New in the library</span>
        <div className="flex flex-wrap gap-2">
          <Chip className="capitalize">{cur.type}</Chip>
          {cur.subject && <Chip>{cur.subject}</Chip>}
          {cur.year && <Chip>{cur.year}</Chip>}
        </div>
        <h2 className="max-w-2xl text-3xl font-semibold leading-tight tracking-tight sm:text-[2.6rem]">{cur.title}</h2>
        {cur.authors?.length > 0 && <p className="text-sm text-white/70">{cur.authors.join(', ')}</p>}
        {cur.abstract && <p className="line-clamp-3 max-w-2xl text-sm leading-relaxed text-white/80">{cur.abstract}</p>}
        <div className="flex flex-wrap items-center gap-2.5 pt-1">
          <ButtonLink variant="primary" to={`/resources/${cur.id}`} className="!px-7 !py-2.5 !text-[15px]">Open</ButtonLink>
          {cur.has_file && <Button variant="secondary" onClick={download} className="!px-5 !py-2.5">Full text</Button>}
          <BookmarkButton key={cur.id} resourceId={cur.id} resource={cur} initial={bookmarkedIds.has(cur.id)} onChange={onToggle} onError={setError} className="!h-11 !w-11" />
        </div>
        <ErrorBox error={error} className="max-w-md" />
        {items.length > 1 && (
          <div className="absolute right-5 top-5 flex items-center gap-2.5 sm:bottom-8 sm:right-8 sm:top-auto">
            <span className="mr-1 hidden text-xs text-white/60 sm:block" aria-live="polite">{index + 1} / {items.length}</span>
            <button type="button" className={arrowCls} aria-label="Previous featured resource" onClick={() => setIndex((i) => (i - 1 + items.length) % items.length)}>‹</button>
            <button type="button" className={arrowCls} aria-label="Next featured resource" onClick={() => setIndex((i) => (i + 1) % items.length)}>›</button>
          </div>
        )}
      </div>
    </section>
  )
}

// Landing view of the search page: a featured resource, then a row picked for the user.
export default function Home({ bookmarks, onToggle }) {
  const [newest, setNewest] = useState({ loading: true, error: null, items: [] })
  const [similar, setSimilar] = useState({ forId: null, items: [] })
  const seed = bookmarks.items[0]   // most recently bookmarked resource drives the recommendations
  const bookmarkedIds = new Set(bookmarks.items.map((b) => b.id))

  useEffect(() => {
    let cancelled = false
    api.listResources({ limit: 9 })
      .then((d) => { if (!cancelled) setNewest({ loading: false, error: null, items: d.items }) })
      .catch((error) => { if (!cancelled) setNewest({ loading: false, error, items: [] }) })
    return () => { cancelled = true }
  }, [])

  const seedId = seed?.id ?? null
  useEffect(() => {
    if (seedId === null) return undefined
    let cancelled = false
    api.similar(seedId, 4)
      .then((items) => { if (!cancelled) setSimilar({ forId: seedId, items }) })
      .catch(() => { if (!cancelled) setSimilar({ forId: seedId, items: [] }) })
    return () => { cancelled = true }
  }, [seedId])

  if (newest.loading || !bookmarks.loaded) return <Spinner label="Loading the library…" />
  if (newest.error) return <ErrorBox error={newest.error} />
  if (newest.items.length === 0) {
    return <Card className="text-sm text-white/70">The library is empty. A librarian can add resources from the Manage page.</Card>
  }

  const featured = newest.items.slice(0, 5)
  const personal = seedId !== null && similar.forId === seedId && similar.items.length > 0
  const rowItems = personal ? similar.items : newest.items.slice(5, 9)
  const bookmarkProps = { initial: false, onChange: onToggle, onError: () => {} }

  return (
    <div className="space-y-8">
      <Featured items={featured} bookmarkedIds={bookmarkedIds} onToggle={onToggle} />
      {rowItems.length > 0 && (
        <section aria-labelledby="row-heading">
          <div className="mb-3 flex items-baseline justify-between gap-3 px-1">
            <h2 id="row-heading" className="text-lg font-semibold">
              {personal ? <>You might like <span className="font-normal text-white/55">· because you saved “{seed.title}”</span></> : 'Recently added'}
            </h2>
            <Link to="/bookmarks" className="shrink-0 rounded-full bg-white/10 px-3 py-1 text-xs text-white/70 hover:bg-white/20">See saved</Link>
          </div>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {rowItems.map((r) => (
              <TileCard
                key={r.id} resource={r} label={personal ? `${Math.round(r.score * 100)}% similar` : undefined}
                bookmark={{ ...bookmarkProps, initial: bookmarkedIds.has(r.id) }}
              />
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
