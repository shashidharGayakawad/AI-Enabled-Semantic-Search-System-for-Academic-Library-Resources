import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, tokenStore } from '../api'
import { AuthProvider, useAuth } from '../auth'
import Users from '../pages/Users'

const ada = { id: 1, name: 'Ada', email: 'ada@x.co', role: 'admin' }
const bob = { id: 2, name: 'Bob', email: 'bob@x.co', role: 'admin' }
const sam = { id: 3, name: 'Sam', email: 'sam@x.co', role: 'student' }

// The real app only shows this page after the session has loaded (RequireAuth); mimic that here.
function Ready({ children }) {
  const { user, loading } = useAuth()
  return loading || !user ? null : children
}

function renderUsers(users, me = ada) {
  tokenStore.set('tok')
  vi.spyOn(api, 'me').mockResolvedValue(me)
  vi.spyOn(api, 'users').mockResolvedValue(users)
  return render(<MemoryRouter><AuthProvider><Ready><Users /></Ready></AuthProvider></MemoryRouter>)
}

describe('Users page: admin handover and account removal', () => {
  beforeEach(() => { vi.restoreAllMocks() })

  it('lets an admin remove another account, e.g. a student who registered by mistake', async () => {
    const user = userEvent.setup()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const del = vi.spyOn(api, 'deleteUser').mockResolvedValue(null)
    renderUsers([ada, sam])
    await user.click(await screen.findByRole('button', { name: 'Delete Sam' }))
    expect(confirm.mock.calls[0][0]).toContain('sam@x.co')
    expect(del).toHaveBeenCalledWith(sam.id)
    await waitFor(() => expect(api.users).toHaveBeenCalledTimes(2)) // the list is reloaded
  })

  it('does nothing when the admin cancels the confirmation', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    const del = vi.spyOn(api, 'deleteUser').mockResolvedValue(null)
    renderUsers([ada, sam])
    await user.click(await screen.findByRole('button', { name: 'Delete Sam' }))
    expect(del).not.toHaveBeenCalled()
  })

  it('lets an admin change another account\'s role', async () => {
    const user = userEvent.setup()
    const set = vi.spyOn(api, 'setRole').mockResolvedValue({})
    renderUsers([ada, sam])
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Role of Sam' }), 'librarian')
    expect(set).toHaveBeenCalledWith(sam.id, 'librarian')
  })

  it('lets an admin step down once another admin exists, then refreshes their session', async () => {
    const user = userEvent.setup()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const set = vi.spyOn(api, 'setRole').mockResolvedValue({})
    renderUsers([ada, bob])
    api.me.mockResolvedValueOnce(ada).mockResolvedValueOnce({ ...ada, role: 'student' }) // after the change
    const select = await screen.findByRole('combobox', { name: 'Role of Ada' })
    expect(select).toBeEnabled()
    await user.selectOptions(select, 'student')
    expect(confirm.mock.calls[0][0]).toMatch(/lose admin access/)
    expect(set).toHaveBeenCalledWith(ada.id, 'student')
    await waitFor(() => expect(api.me).toHaveBeenCalledTimes(2)) // the app re-reads the user's new role
  })

  it('keeps the old role when the admin declines to step down', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'confirm').mockReturnValue(false)
    const set = vi.spyOn(api, 'setRole').mockResolvedValue({})
    renderUsers([ada, bob])
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Role of Ada' }), 'student')
    expect(set).not.toHaveBeenCalled()
    await waitFor(() => expect(api.users).toHaveBeenCalledTimes(2)) // dropdown reset from the server
  })

  it('lets an admin delete their own account when another admin exists, and logs them out', async () => {
    const user = userEvent.setup()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const del = vi.spyOn(api, 'deleteUser').mockResolvedValue(null)
    renderUsers([ada, bob])
    await user.click(await screen.findByRole('button', { name: 'Delete Ada' }))
    expect(confirm.mock.calls[0][0]).toContain('YOUR OWN')
    expect(del).toHaveBeenCalledWith(ada.id)
    await waitFor(() => expect(tokenStore.get()).toBeNull())
  })

  it('protects the only admin: role and delete are disabled with an explanation', async () => {
    renderUsers([ada, sam])
    const select = await screen.findByRole('combobox', { name: 'Role of Ada' })
    expect(select).toBeDisabled()
    expect(select).toHaveAttribute('title', expect.stringMatching(/only admin/i))
    expect(screen.getByRole('button', { name: 'Delete Ada' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Delete Sam' })).toBeEnabled()   // others stay manageable
  })

  it('shows the server\'s message if a change is refused (for example two admins acting at once)', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'setRole').mockRejectedValue(new ApiError(400, 'This is the only admin account.'))
    renderUsers([ada, sam])
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Role of Sam' }), 'admin')
    expect(await screen.findByRole('alert')).toHaveTextContent('only admin')
  })
})
