import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { toPayload, fromResource } from './manageUtils'
import Availability from '../components/Availability'
import { Button, Card, ErrorBox, Field, Notice, PageHeader, Pagination, Spinner, TypeBadge, inputCls } from '../components/ui'

const PAGE_SIZE = 15
const TYPES = ['book', 'paper', 'thesis', 'journal']
const EMPTY = { title: '', authors: '', abstract: '', year: '', subject: '', type: 'book', identifier: '', department: '', total_copies: 1 }

function ResourceDialog({ resource, onClose, onSaved }) {
  // `record` is the saved resource. It is set once a new resource has been created, so that a retry
  // after a failed file upload updates that record instead of trying to create a duplicate.
  const [record, setRecord] = useState(resource)
  const editing = !!record
  const [form, setForm] = useState(resource ? fromResource(resource) : EMPTY)
  const [file, setFile] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState('')
  const firstField = useRef(null)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  useEffect(() => {
    firstField.current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  async function submit(e) {
    e.preventDefault()
    setError(null)
    setBusy('Saving…')
    let saved
    try {
      saved = editing ? await api.updateResource(record.id, toPayload(form)) : await api.createResource(toPayload(form))
      setRecord(saved)
    } catch (err) {
      setError(err.message); setBusy(''); return
    }
    if (file) {
      setBusy('Extracting text and creating embeddings… this can take a few seconds')
      try { await api.uploadFile(saved.id, file) } catch (err) {
        // The record itself was saved; keep the dialog open so the file can be retried.
        setError(`Saved, but the file was not attached: ${err.message}`)
        setBusy(''); onSaved(false)
        return
      }
    }
    onSaved(true)
  }

  return (
    <div className="fixed inset-0 z-30 flex items-start justify-center overflow-y-auto bg-black/60 p-4 backdrop-blur-sm" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <form role="dialog" aria-modal="true" aria-labelledby="dlg-title" onSubmit={submit}
        className="my-8 w-full max-w-xl space-y-4 glass rounded-3xl !bg-[#171024]/95 p-6 shadow-2xl">
        <h2 id="dlg-title" className="text-lg font-semibold">{editing ? 'Edit resource' : 'Add resource'}</h2>
        <ErrorBox error={error} />
        <Field label="Title" htmlFor="m-title">
          <input id="m-title" ref={firstField} required maxLength={500} className={inputCls} value={form.title} onChange={set('title')} />
        </Field>
        <Field label="Authors" htmlFor="m-authors" hint="Separate several authors with commas">
          <input id="m-authors" className={inputCls} value={form.authors} onChange={set('authors')} />
        </Field>
        <Field label="Abstract" htmlFor="m-abstract" hint="Used for semantic search and recommendations">
          <textarea id="m-abstract" rows={4} className={inputCls} value={form.abstract} onChange={set('abstract')} />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Type" htmlFor="m-type">
            <select id="m-type" className={inputCls} value={form.type} onChange={set('type')}>
              {TYPES.map((t) => <option key={t} value={t} className="capitalize">{t}</option>)}
            </select>
          </Field>
          <Field label="Year" htmlFor="m-year">
            <input id="m-year" type="number" min="1000" max="2100" className={inputCls} value={form.year} onChange={set('year')} />
          </Field>
          <Field label="Subject" htmlFor="m-subject">
            <input id="m-subject" maxLength={100} className={inputCls} value={form.subject} onChange={set('subject')} />
          </Field>
          <Field label="Department" htmlFor="m-dept">
            <input id="m-dept" maxLength={100} className={inputCls} value={form.department} onChange={set('department')} />
          </Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_10rem]">
          <Field label="ISBN or DOI" htmlFor="m-id" hint="Must be unique in the library">
            <input id="m-id" maxLength={100} className={inputCls} value={form.identifier} onChange={set('identifier')} />
          </Field>
          <Field label="Copies owned" htmlFor="m-copies" hint="0 = digital only">
            <input id="m-copies" type="number" min="0" max="1000" required className={inputCls} value={form.total_copies} onChange={set('total_copies')} />
          </Field>
        </div>
        <Field label={editing && record.has_file ? 'Replace full-text file' : 'Full-text file (optional)'} htmlFor="m-file" hint="PDF, TXT or MD, up to 20 MB. The text is extracted and indexed for search.">
          <input id="m-file" type="file" accept=".pdf,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] || null)}
            className="block w-full text-sm file:mr-3 file:rounded-full file:border-0 file:bg-white/15 file:px-4 file:py-2 file:text-sm file:font-medium file:text-white" />
        </Field>
        {busy && <Notice>{busy}</Notice>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose} disabled={!!busy}>Cancel</Button>
          <Button type="submit" disabled={!!busy}>{editing ? 'Save changes' : 'Add resource'}</Button>
        </div>
      </form>
    </div>
  )
}

export default function Manage() {
  const [params, setParams] = useSearchParams()
  const [page, setPage] = useState(1)
  const [state, setState] = useState({ loading: true, error: null, data: null })
  const [dialog, setDialog] = useState(null)   // null | {resource: null | Resource}
  const [flash, setFlash] = useState(null)
  const [actionError, setActionError] = useState(null)

  const load = useCallback(() => {
    api.listResources({ skip: (page - 1) * PAGE_SIZE, limit: PAGE_SIZE })
      .then((data) => setState({ loading: false, error: null, data }))
      .catch((error) => setState({ loading: false, error, data: null }))
  }, [page])
  useEffect(() => { load() }, [load])

  // ?edit=<id> (from a resource page) opens the editor directly.
  const editId = params.get('edit')
  useEffect(() => {
    if (!editId) return
    api.getResource(editId).then((resource) => setDialog({ resource })).catch((e) => setActionError(e))
  }, [editId])

  const closeDialog = useCallback(() => {
    setDialog(null)
    if (params.get('edit')) { const n = new URLSearchParams(params); n.delete('edit'); setParams(n, { replace: true }) }
  }, [params, setParams])

  async function remove(r) {
    if (!window.confirm(`Delete “${r.title}”? Its file, passages and bookmarks are removed too.`)) return
    setActionError(null)
    try { await api.deleteResource(r.id); setFlash('Resource deleted.'); load() } catch (e) { setActionError(e) }
  }

  return (
    <div>
      <PageHeader title="Manage resources" subtitle="Add, edit and attach full-text files"
        actions={<Button onClick={() => setDialog({ resource: null })}>+ Add resource</Button>} />
      {flash && <Notice className="mb-3">{flash}</Notice>}
      <ErrorBox error={actionError} className="mb-3" />
      {state.loading && <Spinner />}
      <ErrorBox error={state.error} />

      {state.data && (
        <>
          <p className="mb-2 text-sm text-white/55">{state.data.total} resources</p>
          <Card className="overflow-x-auto !p-0">
            <table className="w-full min-w-[34rem] text-left text-sm">
              <thead className="border-b border-white/10 text-xs uppercase tracking-wide text-white/50">
                <tr><th className="px-4 py-2">Title</th><th className="px-2 py-2">Type</th><th className="px-2 py-2">Year</th><th className="px-2 py-2">File</th><th className="px-2 py-2">Available</th><th className="px-4 py-2 text-right">Actions</th></tr>
              </thead>
              <tbody className="divide-y divide-white/10">
                {state.data.items.map((r) => (
                  <tr key={r.id}>
                    <td className="max-w-xs px-4 py-2.5"><Link to={`/resources/${r.id}`} className="font-medium hover:underline">{r.title}</Link></td>
                    <td className="px-2 py-2.5"><TypeBadge type={r.type} /></td>
                    <td className="px-2 py-2.5">{r.year || '—'}</td>
                    <td className="px-2 py-2.5">{r.has_file ? 'Yes' : '—'}</td>
                    <td className="whitespace-nowrap px-2 py-2.5"><Availability resource={r} compact /></td>
                    <td className="whitespace-nowrap px-4 py-2.5 text-right">
                      <Button variant="ghost" onClick={() => setDialog({ resource: r })} aria-label={`Edit ${r.title}`}>Edit</Button>
                      <Button variant="ghost" onClick={() => remove(r)} aria-label={`Delete ${r.title}`} className="!text-red-600">Delete</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Pagination page={page} pageSize={PAGE_SIZE} total={state.data.total} onChange={setPage} />
        </>
      )}

      {dialog && (
        <ResourceDialog
          key={dialog.resource?.id ?? 'new'} resource={dialog.resource} onClose={closeDialog}
          onSaved={(done) => { setFlash(dialog.resource ? 'Changes saved.' : 'Resource added.'); load(); if (done) closeDialog() }}
        />
      )}
    </div>
  )
}
