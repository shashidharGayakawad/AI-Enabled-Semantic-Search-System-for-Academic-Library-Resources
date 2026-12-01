import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import BookmarkButton from '../components/BookmarkButton'
import CitedText, { SourceList } from '../components/CitedText'
import ResourceCard from '../components/ResourceCard'
import { pillCls } from '../components/styles'
import { Button, Card, Chip, ErrorBox, Field, Notice, Pagination, Spinner, inputCls } from '../components/ui'
import Home, { SidePanels } from './Home'

const PAGE_SIZE = 10
const MODES = [
  { id: 'hybrid', label: 'Hybrid', hint: 'Meaning and keywords combined (recommended)' },
  { id: 'semantic', label: 'Meaning', hint: 'Finds related ideas even with different words' },
  { id: 'keyword', label: 'Keywords', hint: 'Exact words, names and ISBN/DOI' },
]
const FILTER_KEYS = ['type', 'subject', 'department', 'author', 'year_min', 'year_max']
const EXAMPLES = ['how do computers recognize pictures', 'protecting data with encryption', 'storing electricity for when the sun is not shining']

export default function Search() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') || ''
  const mode = params.get('mode') || 'hybrid'
  const sort = params.get('sort') || 'relevance'
  const page = Number(params.get('page') || 1)
  const filters = Object.fromEntries(FILTER_KEYS.map((k) => [k, params.get(k) || '']))
  const hasFilters = FILTER_KEYS.some((k) => filters[k])
  const searched = !!q.trim() || hasFilters

  const [filterDraft, setFilterDraft] = useState(filters)
  const [showFilters, setShowFilters] = useState(hasFilters)
  const [state, setState] = useState({ loading: false, error: null, data: null })
  const [ai, setAi] = useState({ overview: null, suggestions: null, loading: null, error: null })
  const [bookmarks, setBookmarks] = useState({ loaded: false, items: [] })
  const [history, setHistory] = useState([])

  // The user's bookmarks (sidebar + "you might like"), loaded once and kept in sync as they toggle.
  useEffect(() => {
    let cancelled = false
    api.bookmarks({ limit: 100 })
      .then((d) => { if (!cancelled) setBookmarks({ loaded: true, items: d.items }) })
      .catch(() => { if (!cancelled) setBookmarks({ loaded: true, items: [] }) })
    return () => { cancelled = true }
  }, [])

  const onToggle = useCallback((on, resource) => {
    if (!resource) return
    setBookmarks((s) => ({
      ...s,
      items: on ? [resource, ...s.items.filter((i) => i.id !== resource.id)] : s.items.filter((i) => i.id !== resource.id),
    }))
  }, [])

  // Recent searches for the sidebar; refreshed after each completed search (the server records it).
  useEffect(() => {
    let cancelled = false
    api.history(6).then((h) => { if (!cancelled) setHistory(h) }).catch(() => {})
    return () => { cancelled = true }
  }, [state.data])

  // Keep the filter form in sync when the URL changes (back/forward, history links).
  const urlKey = params.toString()
  useEffect(() => {
    setFilterDraft(Object.fromEntries(FILTER_KEYS.map((k) => [k, params.get(k) || ''])))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlKey])

  // Run the search whenever the URL parameters change. A newer search cancels an older one.
  useEffect(() => {
    setAi({ overview: null, suggestions: null, loading: null, error: null })
    if (!searched) { setState({ loading: false, error: null, data: null }); return undefined }
    const controller = new AbortController()
    setState((s) => ({ ...s, loading: true, error: null }))
    api.search({ q, mode, sort, page, page_size: PAGE_SIZE, ...filters }, controller.signal)
      .then((data) => setState({ loading: false, error: null, data }))
      .catch((err) => { if (err.name !== 'AbortError') setState({ loading: false, error: err, data: null }) })
    return () => controller.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlKey])

  const update = useCallback((changes, { resetPage = true } = {}) => {
    const next = new URLSearchParams(params)
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
    if (resetPage) next.delete('page')
    setParams(next)
  }, [params, setParams])

  function applyFilters(e) {
    e.preventDefault()
    update({ ...filterDraft })
  }

  function clearFilters() {
    setFilterDraft(Object.fromEntries(FILTER_KEYS.map((k) => [k, ''])))
    update(Object.fromEntries(FILTER_KEYS.map((k) => [k, ''])))
  }

  async function runAi(kind) {
    setAi((a) => ({ ...a, loading: kind, error: null }))
    try {
      if (kind === 'overview') {
        const res = await api.summarizeResults(q)
        setAi((a) => ({ ...a, overview: res, loading: null }))
      } else {
        const res = await api.suggestions(q)
        setAi((a) => ({ ...a, suggestions: res.suggestions, loading: null }))
      }
    } catch (err) {
      setAi((a) => ({ ...a, loading: null, error: err }))
    }
  }

  const { data } = state
  const filterCount = FILTER_KEYS.filter((k) => filters[k]).length

  return (
    <div className="grid gap-6 lg:grid-cols-[17rem_minmax(0,1fr)]">
      <div className="order-2 lg:order-1">
        <SidePanels bookmarks={bookmarks.items} history={history} />
      </div>

      <div className="order-1 min-w-0 lg:order-2">
        <h1 className="sr-only">Search the library</h1>

        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div role="radiogroup" aria-label="Search mode" className="glass inline-flex rounded-full p-1">
            {MODES.map((m) => (
              <button
                key={m.id} type="button" role="radio" aria-checked={mode === m.id} title={m.hint}
                onClick={() => update({ mode: m.id === 'hybrid' ? '' : m.id })}
                className={pillCls(mode === m.id)}
              >{m.label}</button>
            ))}
          </div>
          <Button variant="secondary" onClick={() => setShowFilters((s) => !s)} aria-expanded={showFilters}>
            Filters{filterCount ? ` (${filterCount})` : ''}
          </Button>
        </div>

        {showFilters && (
          <form onSubmit={applyFilters} className="mb-5">
            <Card className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Type" htmlFor="f-type">
                <select id="f-type" className={inputCls} value={filterDraft.type} onChange={(e) => setFilterDraft({ ...filterDraft, type: e.target.value })}>
                  <option value="">Any</option>
                  {['book', 'paper', 'thesis', 'journal'].map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </Field>
              <Field label="Subject" htmlFor="f-subject">
                <input id="f-subject" className={inputCls} placeholder="e.g. Biology" value={filterDraft.subject} onChange={(e) => setFilterDraft({ ...filterDraft, subject: e.target.value })} />
              </Field>
              <Field label="Department" htmlFor="f-dept">
                <input id="f-dept" className={inputCls} placeholder="e.g. Computer Science" value={filterDraft.department} onChange={(e) => setFilterDraft({ ...filterDraft, department: e.target.value })} />
              </Field>
              <Field label="Author" htmlFor="f-author">
                <input id="f-author" className={inputCls} placeholder="Name contains…" value={filterDraft.author} onChange={(e) => setFilterDraft({ ...filterDraft, author: e.target.value })} />
              </Field>
              <Field label="Year from" htmlFor="f-ymin">
                <input id="f-ymin" type="number" min="1000" max="2100" className={inputCls} value={filterDraft.year_min} onChange={(e) => setFilterDraft({ ...filterDraft, year_min: e.target.value })} />
              </Field>
              <Field label="Year to" htmlFor="f-ymax">
                <input id="f-ymax" type="number" min="1000" max="2100" className={inputCls} value={filterDraft.year_max} onChange={(e) => setFilterDraft({ ...filterDraft, year_max: e.target.value })} />
              </Field>
              <div className="flex gap-2 sm:col-span-2 lg:col-span-3">
                <Button type="submit">Apply filters</Button>
                {(hasFilters || Object.values(filterDraft).some(Boolean)) && <Button variant="secondary" onClick={clearFilters}>Clear filters</Button>}
              </div>
            </Card>
          </form>
        )}

        {!searched && (
          <>
            <div className="mb-5 flex flex-wrap items-center gap-2 text-sm">
              <span className="text-white/55">Try:</span>
              {EXAMPLES.map((ex) => (
                <button key={ex} type="button" onClick={() => update({ q: ex })}>
                  <Chip className="cursor-pointer !px-3 !py-1 !text-sm hover:!bg-white/20">{ex}</Chip>
                </button>
              ))}
            </div>
            <Home bookmarks={bookmarks} onToggle={onToggle} />
          </>
        )}

        <section aria-live="polite">
          {searched && state.loading && <Spinner label="Searching…" />}
          <ErrorBox error={state.error} />

          {searched && data && !state.loading && (
            <>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 px-1">
                <p className="text-sm text-white/65">
                  {data.total} result{data.total === 1 ? '' : 's'}{q.trim() ? <> for <strong className="text-white">“{data.query}”</strong></> : ' matching your filters'}
                </p>
                <label className="flex items-center gap-2 text-sm text-white/65">
                  Sort by
                  <select className={`${inputCls} !w-auto !rounded-full !py-1.5`} value={sort} onChange={(e) => update({ sort: e.target.value === 'relevance' ? '' : e.target.value })}>
                    <option value="relevance">Relevance</option>
                    <option value="year">Newest first</option>
                    <option value="title">Title A–Z</option>
                  </select>
                </label>
              </div>

              {data.total === 0 && <Notice>{data.message}</Notice>}

              {q.trim() && data.total > 0 && page === 1 && (
                <div className="mb-4 space-y-3">
                  <div className="flex flex-wrap gap-2">
                    <Button variant="secondary" disabled={!!ai.loading} onClick={() => runAi('overview')}>
                      {ai.loading === 'overview' ? 'Writing overview…' : '✨ AI overview of these results'}
                    </Button>
                    <Button variant="secondary" disabled={!!ai.loading} onClick={() => runAi('suggest')}>
                      {ai.loading === 'suggest' ? 'Thinking…' : 'Suggest related searches'}
                    </Button>
                  </div>
                  <ErrorBox error={ai.error} />
                  {ai.overview && (
                    <Card className="!bg-white/[0.11]">
                      <h2 className="mb-1 text-sm font-semibold">✨ AI overview</h2>
                      {ai.overview.summary
                        ? <><CitedText text={ai.overview.summary} sources={ai.overview.sources} /><SourceList sources={ai.overview.sources} /></>
                        : <p className="text-sm">{ai.overview.message}</p>}
                      <p className="mt-2 text-xs text-white/50">Generated by AI from the top results’ abstracts. Check the sources.</p>
                    </Card>
                  )}
                  {ai.suggestions && (
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="text-white/55">Try:</span>
                      {ai.suggestions.length === 0 && <span className="text-white/55">no suggestions this time</span>}
                      {ai.suggestions.map((s) => (
                        <button key={s} type="button" onClick={() => update({ q: s })} className="rounded-full">
                          <Chip className="cursor-pointer !px-3 !py-1 !text-sm hover:!bg-white/20">{s}</Chip>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <ul className="space-y-3.5">
                {data.results.map((r) => (
                  <li key={r.id}>
                    <ResourceCard
                      resource={r} showScore={mode !== 'hybrid' && !!q.trim()}
                      actions={<BookmarkButton resourceId={r.id} resource={r} initial={r.is_bookmarked} onChange={onToggle} onError={(err) => setState((s) => ({ ...s, error: err }))} />}
                    />
                  </li>
                ))}
              </ul>
              <Pagination page={data.page} pageSize={data.page_size} total={data.total}
                onChange={(p) => { update({ page: p === 1 ? '' : String(p) }, { resetPage: false }); window.scrollTo({ top: 0 }) }} />
            </>
          )}
        </section>
      </div>
    </div>
  )
}
