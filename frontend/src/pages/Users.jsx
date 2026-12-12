import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Button, Card, ErrorBox, PageHeader, Spinner, inputCls } from '../components/ui'

export default function Users() {
  const { user: me, refresh, logout } = useAuth()
  const [state, setState] = useState({ loading: true, error: null, users: [] })
  const [actionError, setActionError] = useState(null)

  const load = useCallback(() => {
    api.users()
      .then((users) => setState({ loading: false, error: null, users }))
      .catch((error) => setState({ loading: false, error, users: [] }))
  }, [])
  useEffect(() => { load() }, [load])

  // An admin may change or delete their own account too, but never the last admin's (the server enforces it).
  const adminCount = state.users.filter((x) => x.role === 'admin').length
  const isOnlyAdmin = (u) => u.role === 'admin' && adminCount <= 1
  const ONLY_ADMIN_HINT = 'This is the only admin. Make someone else an admin first.'

  async function changeRole(u, role) {
    setActionError(null)
    const self = u.id === me.id
    if (self && role !== 'admin' &&
        !window.confirm(`Change your own role to ${role}? You will lose admin access straight away.`)) {
      load()   // put the dropdown back to the stored value
      return
    }
    try {
      await api.setRole(u.id, role)
      if (self) { await refresh(); return }  // the page closes itself once you are no longer an admin
    } catch (e) { setActionError(e) }
    load()  // reload either way so the select always shows the stored value
  }

  async function remove(u) {
    const self = u.id === me.id
    const message = self
      ? 'Delete YOUR OWN account? You will be logged out immediately and cannot undo this.'
      : `Delete the account of ${u.name} (${u.email})? Their bookmarks and history are removed.`
    if (!window.confirm(message)) return
    setActionError(null)
    try {
      await api.deleteUser(u.id)
      if (self) { logout(); return }
      load()
    } catch (e) { setActionError(e) }
  }

  return (
    <div>
      <PageHeader title="Users" subtitle="Change roles or remove accounts. To hand over as admin, make someone else an admin first; then you can step down or delete your own account." />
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
                        disabled={isOnlyAdmin(u)} title={isOnlyAdmin(u) ? ONLY_ADMIN_HINT : undefined}
                        onChange={(e) => changeRole(u, e.target.value)}>
                        <option value="student">student</option><option value="librarian">librarian</option><option value="admin">admin</option>
                      </select>
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <Button variant="ghost" className="!text-red-600" disabled={isOnlyAdmin(u)} title={isOnlyAdmin(u) ? ONLY_ADMIN_HINT : undefined} onClick={() => remove(u)} aria-label={`Delete ${u.name}`}>Delete</Button>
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
