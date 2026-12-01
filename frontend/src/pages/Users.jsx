import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Button, Card, ErrorBox, PageHeader, Spinner, inputCls } from '../components/ui'

export default function Users() {
  const { user: me } = useAuth()
  const [state, setState] = useState({ loading: true, error: null, users: [] })
  const [actionError, setActionError] = useState(null)

  const load = useCallback(() => {
    api.users()
      .then((users) => setState({ loading: false, error: null, users }))
      .catch((error) => setState({ loading: false, error, users: [] }))
  }, [])
  useEffect(() => { load() }, [load])

  async function changeRole(u, role) {
    setActionError(null)
    try { await api.setRole(u.id, role) } catch (e) { setActionError(e) }
    load()  // reload either way so the select always shows the stored value
  }

  async function remove(u) {
    if (!window.confirm(`Delete the account of ${u.name} (${u.email})? Their bookmarks and history are removed.`)) return
    setActionError(null)
    try { await api.deleteUser(u.id); load() } catch (e) { setActionError(e) }
  }

  return (
    <div>
      <PageHeader title="Users" subtitle="Change roles or remove accounts" />
      {state.loading && <Spinner />}
      <ErrorBox error={state.error} />
      <ErrorBox error={actionError} className="mb-3" />
      {!state.loading && !state.error && (
        <Card className="overflow-x-auto !p-0">
          <table className="w-full min-w-[34rem] text-left text-sm">
            <thead className="border-b border-white/10 text-xs uppercase tracking-wide text-white/50">
              <tr><th className="px-4 py-2">Name</th><th className="px-2 py-2">Email</th><th className="px-2 py-2">Role</th><th className="px-4 py-2 text-right">Actions</th></tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {state.users.map((u) => {
                const self = u.id === me.id
                return (
                  <tr key={u.id}>
                    <td className="px-4 py-2.5 font-medium">{u.name}{self && <span className="ml-2 text-xs text-white/40">(you)</span>}</td>
                    <td className="px-2 py-2.5">{u.email}</td>
                    <td className="px-2 py-2.5">
                      <select aria-label={`Role of ${u.name}`} className={`${inputCls} !w-auto py-1`} value={u.role}
                        disabled={self} title={self ? 'You cannot change your own role' : undefined}
                        onChange={(e) => changeRole(u, e.target.value)}>
                        <option value="student">student</option><option value="librarian">librarian</option><option value="admin">admin</option>
                      </select>
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <Button variant="ghost" className="!text-red-600" disabled={self} onClick={() => remove(u)} aria-label={`Delete ${u.name}`}>Delete</Button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}
