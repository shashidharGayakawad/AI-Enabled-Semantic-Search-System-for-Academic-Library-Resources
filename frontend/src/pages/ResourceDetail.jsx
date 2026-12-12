import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, downloadFile } from '../api'
import { useAuth } from '../auth'
import BookmarkButton from '../components/BookmarkButton'
import BorrowPanel from '../components/BorrowPanel'
import Thumb from '../components/Thumb'
import TileCard from '../components/TileCard'
import { Button, ButtonLink, Chip, ErrorBox, Spinner, TypeBadge } from '../components/ui'

export default function ResourceDetail() {
  const { id } = useParams()
  const { isStaff } = useAuth()
  const navigate = useNavigate()
  const [state, setState] = useState({ loading: true, error: null, resource: null, similar: [] })
  const [summary, setSummary] = useState({ loading: false, error: null, text: null })
  const [actionError, setActionError] = useState(null)
  const [downloading, setDownloading] = useState(false)

  useEffect(() => {
    let cancelled = false
    setState({ loading: true, error: null, resource: null, similar: [] })
    setSummary({ loading: false, error: null, text: null })
    setActionError(null)
    Promise.all([api.getResource(id), api.similar(id, 4).catch(() => [])])
      .then(([resource, similar]) => { if (!cancelled) setState({ loading: false, error: null, resource, similar }) })
      .catch((error) => { if (!cancelled) setState({ loading: false, error, resource: null, similar: [] }) })
    return () => { cancelled = true }
  }, [id])

  // Refresh the resource (copies, queue, my request) after a borrow action, keeping the similar list.
  async function reload() {
    const resource = await api.getResource(id)
    setState((s) => ({ ...s, resource }))
  }

  async function loadSummary() {
    setSummary({ loading: true, error: null, text: null })
    try {
      const res = await api.summary(id)
      setSummary({ loading: false, error: null, text: res.summary })
    } catch (error) {
      setSummary({ loading: false, error, text: null })
    }
  }

  async function download() {
    setDownloading(true)
    setActionError(null)
    try { await downloadFile(state.resource) } catch (e) { setActionError(e) } finally { setDownloading(false) }
  }

  async function remove() {
    if (!window.confirm(`Delete “${state.resource.title}”? This cannot be undone.`)) return
    try { await api.deleteResource(id); navigate('/manage', { replace: true }) } catch (e) { setActionError(e) }
  }

  if (state.loading) return <Spinner />
  if (state.error) {
    return (
      <div className="space-y-3">
        <ErrorBox error={state.error.status === 404 ? 'This resource does not exist or was removed.' : state.error} />
        <Link to="/" className="text-sm text-white/80 hover:underline">← Back to search</Link>
      </div>
    )
  }

  const r = state.resource
  return (
    <article>
      <button type="button" onClick={() => navigate(-1)} className="mb-3 rounded-full bg-white/10 px-4 py-1.5 text-sm text-white/80 hover:bg-white/20">← Back</button>

      <section className="glass overflow-hidden rounded-[2rem]">
        <div className="grid md:grid-cols-[17rem_minmax(0,1fr)]">
          <Thumb resource={r} className="h-52 w-full md:h-full md:min-h-[20rem]" iconSize="h-1/3" />
          <div className="p-6 sm:p-8">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <TypeBadge type={r.type} />
              {r.subject && <Chip>{r.subject}</Chip>}
              {r.department && <Chip>{r.department}</Chip>}
              {r.year && <span className="text-sm text-white/55">{r.year}</span>}
            </div>
            <h1 className="text-3xl font-semibold leading-tight tracking-tight">{r.title}</h1>
            {r.authors?.length > 0 && <p className="mt-2 text-white/65">{r.authors.join(', ')}</p>}
            {r.identifier && <p className="mt-3 text-sm text-white/55">Identifier: <code className="rounded-md bg-white/10 px-1.5">{r.identifier}</code></p>}

            <BorrowPanel resource={r} onChange={reload} />

            {r.abstract && (
              <section className="mt-5">
                <h2 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-white/50">Abstract</h2>
                <p className="leading-relaxed text-white/85">{r.abstract}</p>
              </section>
            )}

            <div className="mt-6 flex flex-wrap items-center gap-2.5">
              {r.has_file && <Button variant="primary" onClick={download} disabled={downloading} className="!px-6">{downloading ? 'Preparing…' : 'Download full text'}</Button>}
              <Button variant="secondary" onClick={loadSummary} disabled={summary.loading}>
                {summary.loading ? 'Summarising…' : '✨ AI summary'}
              </Button>
              <BookmarkButton resourceId={r.id} initial={r.is_bookmarked} onError={setActionError} />
              {isStaff && <ButtonLink to={`/manage?edit=${r.id}`}>Edit</ButtonLink>}
              {isStaff && <Button variant="danger" onClick={remove}>Delete</Button>}
            </div>
            {r.has_file && <p className="mt-3 text-xs text-white/50">Full text is searchable ({r.chunk_count} passage{r.chunk_count === 1 ? '' : 's'} indexed).</p>}
            <ErrorBox error={actionError} className="mt-3" />
            <ErrorBox error={summary.error} className="mt-3" />
            {summary.text && (
              <div className="mt-5 rounded-2xl border border-white/15 bg-white/[0.08] p-4">
                <h2 className="mb-1 text-sm font-semibold">✨ AI summary</h2>
                <p className="leading-relaxed text-white/85">{summary.text}</p>
                <p className="mt-2 text-xs text-white/50">Generated by AI from this resource’s abstract and text.</p>
              </div>
            )}
          </div>
        </div>
      </section>

      <section className="mt-8" aria-labelledby="similar-heading">
        <h2 id="similar-heading" className="mb-3 px-1 text-lg font-semibold">Similar resources</h2>
        {state.similar.length === 0
          ? <p className="px-1 text-sm text-white/55">No closely related items in the collection.</p>
          : (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {state.similar.map((s) => (
                <TileCard key={s.id} resource={s} label={`${Math.round(s.score * 100)}% similar`} />
              ))}
            </div>
          )}
      </section>
    </article>
  )
}
