import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import BookmarkButton from '../components/BookmarkButton'
import ResourceCard from '../components/ResourceCard'
import { Button, ButtonLink, Card, ErrorBox, Notice, PageHeader, Pagination, Spinner } from '../components/ui'

const PAGE_SIZE = 20

export function Bookmarks() {
  const [page, setPage] = useState(1)
  // `loaded` records which page the data belongs to, so "loading" is derived rather than set in the effect.
  const [state, setState] = useState({ loaded: null, error: null, data: null })
  const loading = state.loaded !== page

  useEffect(() => {
    let cancelled = false
    api.bookmarks({ skip: (page - 1) * PAGE_SIZE, limit: PAGE_SIZE })
      .then((data) => { if (!cancelled) setState({ loaded: page, error: null, data }) })
      .catch((error) => { if (!cancelled) setState({ loaded: page, error, data: null }) })
    return () => { cancelled = true }
  }, [page])

  // Removing an item hides it right away; the BookmarkButton already called the API.
  const hide = (id) => setState((s) => ({ ...s, data: { total: s.data.total - 1, items: s.data.items.filter((i) => i.id !== id) } }))

  return (
    <div>
      <PageHeader title="Bookmarks" subtitle="Resources you saved for later" />
      {loading && <Spinner />}
      <ErrorBox error={state.error} />
      {state.data && state.data.items.length === 0 && !loading && (
        <Notice>
          You haven’t bookmarked anything yet. Use the bookmark icon on a search result to save it here.{' '}
          <Link to="/" className="font-medium text-white underline">Start searching</Link>
        </Notice>
      )}
      {state.data && (
        <>
          <ul className="space-y-3">
            {state.data.items.map((r) => (
              <li key={r.id}>
                <ResourceCard resource={r}
                  actions={<BookmarkButton resourceId={r.id} initial onChange={(on) => { if (!on) hide(r.id) }} />} />
              </li>
            ))}
          </ul>
          <Pagination page={page} pageSize={PAGE_SIZE} total={state.data.total} onChange={setPage} />
        </>
      )}
    </div>
  )
}

export function History() {
  const [state, setState] = useState({ loading: true, error: null, items: [] })
  const [actionError, setActionError] = useState(null)

  const load = useCallback(() => {
    api.history(100)
      .then((items) => setState({ loading: false, error: null, items }))
      .catch((error) => setState({ loading: false, error, items: [] }))
  }, [])
  useEffect(() => { load() }, [load])

  async function remove(id) {
    setActionError(null)
    try { await api.deleteHistory(id); load() } catch (e) { setActionError(e) }
  }

  async function clearAll() {
    if (!window.confirm('Clear your whole search history?')) return
    setActionError(null)
    try { await api.clearHistory(); load() } catch (e) { setActionError(e) }
  }

  return (
    <div>
      <PageHeader title="Search history" subtitle="Your recent searches, newest first"
        actions={state.items.length > 0 && <Button variant="secondary" onClick={clearAll}>Clear all</Button>} />
      {state.loading && <Spinner />}
      <ErrorBox error={state.error} />
      <ErrorBox error={actionError} className="mb-3" />
      {!state.loading && !state.error && state.items.length === 0 && <Notice>No searches yet.</Notice>}
      <ul className="space-y-2">
        {state.items.map((h) => (
          <li key={h.id}>
            <Card className="flex items-center justify-between gap-3 !p-3">
              <div className="min-w-0">
                <Link to={`/?q=${encodeURIComponent(h.query)}`} className="block truncate font-medium text-white hover:underline">{h.query}</Link>
                <span className="text-xs text-white/55">{new Date(h.created_at).toLocaleString()}</span>
              </div>
              <div className="flex shrink-0 gap-2">
                <ButtonLink to={`/?q=${encodeURIComponent(h.query)}`}>Search again</ButtonLink>
                <Button variant="ghost" onClick={() => remove(h.id)} aria-label={`Delete “${h.query}” from history`}>Delete</Button>
              </div>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  )
}
