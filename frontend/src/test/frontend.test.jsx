import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, errorMessage, tokenStore } from '../api'
import { AuthProvider } from '../auth'
import BookmarkButton from '../components/BookmarkButton'
import CitedText from '../components/CitedText'
import { splitCitations } from '../components/citations'
import { RequireAuth, RoleGate } from '../components/Layout'
import ResourceCard from '../components/ResourceCard'
import { Login } from '../pages/AuthPages'
import { toPayload } from '../pages/manageUtils'

const resource = {
  id: 7, title: 'Deep Neural Networks', authors: ['A. One', 'B. Two'], year: 2021, type: 'paper',
  subject: 'Deep Learning', has_file: true, snippet: 'Residual connections help.', matched_by: ['semantic'], score: 0.62,
}

describe('errorMessage', () => {
  it('reads FastAPI string and validation errors', () => {
    expect(errorMessage({ detail: 'Email already registered' }, 409)).toBe('Email already registered')
    expect(errorMessage({ detail: [{ loc: ['body', 'password'], msg: 'too short' }, { loc: ['query', 'q'], msg: 'bad' }] }, 422))
      .toBe('password: too short; q: bad')
    expect(errorMessage(null, 500)).toBe('Request failed (500)')
  })
})

describe('api client', () => {
  beforeEach(() => { vi.restoreAllMocks() })

  it('sends the bearer token and drops empty query params', async () => {
    tokenStore.set('abc')
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ total: 0 }), { status: 200 }))
    await api.search({ q: 'x', subject: '', year_min: undefined, page: 2 })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toContain('q=x') && expect(url).toContain('page=2')
    expect(url).not.toContain('subject') && expect(url).not.toContain('year_min')
    expect(init.headers.Authorization).toBe('Bearer abc')
  })

  it('clears the token on 401 and reports server-down as status 0', async () => {
    tokenStore.set('abc')
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'nope' }), { status: 401 }))
    await expect(api.me()).rejects.toMatchObject({ status: 401, message: 'nope' })
    expect(tokenStore.get()).toBeNull()

    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(api.me()).rejects.toBeInstanceOf(ApiError)
    await expect(api.me()).rejects.toMatchObject({ status: 0, message: expect.stringContaining('Cannot reach the server') })
  })

  it('logs in with a form-encoded body and no auth header', async () => {
    tokenStore.set('stale')
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ access_token: 't' }), { status: 200 }))
    await api.login('a@b.co', 'pw')
    const [, init] = fetchMock.mock.calls[0]
    expect(init.headers['Content-Type']).toBe('application/x-www-form-urlencoded')
    expect(init.headers.Authorization).toBeUndefined()
    expect(init.body).toBe('username=a%40b.co&password=pw')
  })
})

describe('citations', () => {
  it('splits text around [n] markers', () => {
    expect(splitCitations('A [1] b [2][3].')).toEqual([
      { type: 'text', value: 'A ' }, { type: 'cite', n: 1, raw: '[1]' }, { type: 'text', value: ' b ' },
      { type: 'cite', n: 2, raw: '[2]' }, { type: 'cite', n: 3, raw: '[3]' }, { type: 'text', value: '.' },
    ])
    expect(splitCitations('')).toEqual([])
  })

  it('links known sources and leaves unknown numbers as plain text', () => {
    render(
      <MemoryRouter>
        <CitedText text="Rubisco fixes CO2 [1] and more [9]." sources={[{ n: 1, resource_id: 72, title: 'Photosynthesis', cited: true }]} />
      </MemoryRouter>,
    )
    const link = screen.getByRole('link', { name: '1' })
    expect(link).toHaveAttribute('href', '/resources/72')
    expect(screen.getByText(/\[9\]/)).toBeInTheDocument()
    expect(screen.getAllByRole('link')).toHaveLength(1)
  })

  it('does not render model output as HTML', () => {
    const { container } = render(<MemoryRouter><CitedText text={'<img src=x onerror=alert(1)> [1]'} sources={[]} /></MemoryRouter>)
    expect(container.querySelector('img')).toBeNull()
    expect(container).toHaveTextContent('<img src=x onerror=alert(1)>')
  })
})

describe('ResourceCard', () => {
  it('shows metadata, snippet and the match reason, and hides score unless asked', () => {
    const { rerender } = render(<MemoryRouter><ResourceCard resource={resource} /></MemoryRouter>)
    expect(screen.getByRole('link', { name: 'Deep Neural Networks' })).toHaveAttribute('href', '/resources/7')
    expect(screen.getByText('A. One, B. Two')).toBeInTheDocument()
    expect(screen.getByText('Residual connections help.')).toBeInTheDocument()
    expect(screen.getByText('Meaning match')).toBeInTheDocument()
    expect(screen.queryByText(/Relevance/)).toBeNull()
    rerender(<MemoryRouter><ResourceCard resource={resource} showScore /></MemoryRouter>)
    expect(screen.getByText('Relevance 62%')).toBeInTheDocument()
  })
})

describe('BookmarkButton', () => {
  beforeEach(() => { vi.restoreAllMocks() })

  it('toggles optimistically and rolls back on failure', async () => {
    const user = userEvent.setup()
    const add = vi.spyOn(api, 'addBookmark').mockRejectedValue(new ApiError(500, 'boom'))
    const onError = vi.fn()
    render(<BookmarkButton resourceId={3} onError={onError} />)
    const btn = screen.getByRole('button', { name: 'Add bookmark' })
    await user.click(btn)
    await waitFor(() => expect(onError).toHaveBeenCalled())
    expect(add).toHaveBeenCalledWith(3)
    expect(screen.getByRole('button', { name: 'Add bookmark' })).toHaveAttribute('aria-pressed', 'false')
  })

  it('keeps the new state when the request succeeds', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'addBookmark').mockResolvedValue(null)
    const onChange = vi.fn()
    const resource = { id: 3, title: 'T' }
    render(<BookmarkButton resourceId={3} resource={resource} onChange={onChange} />)
    await user.click(screen.getByRole('button', { name: 'Add bookmark' }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(true, resource)) // the parent can keep its own lists in sync
    expect(screen.getByRole('button', { name: 'Remove bookmark' })).toHaveAttribute('aria-pressed', 'true')
  })
})

describe('Manage form payload', () => {
  it('converts form text into the API shape', () => {
    expect(toPayload({ title: ' T ', authors: 'A, B ,, C', abstract: ' ', year: '2020', subject: '', type: 'book', identifier: ' X1 ', department: 'CS' }))
      .toEqual({ title: 'T', authors: ['A', 'B', 'C'], abstract: null, year: 2020, subject: null, type: 'book', identifier: 'X1', department: 'CS', total_copies: 1 })
    expect(toPayload({ title: 'T', authors: '', abstract: '', year: '', subject: '', type: 'thesis', identifier: '', department: '' }).year).toBeNull()
  })
})

function renderApp(path, user) {
  vi.spyOn(api, 'me').mockResolvedValue(user)
  if (user) tokenStore.set('tok')
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<RequireAuth />}>
            <Route index element={<div>Search page</div>} />
            <Route element={<RoleGate role="staff" />}><Route path="/manage" element={<div>Manage page</div>} /></Route>
            <Route element={<RoleGate role="admin" />}><Route path="/users" element={<div>Users page</div>} /></Route>
          </Route>
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('routing and roles', () => {
  beforeEach(() => { vi.restoreAllMocks() })
  const student = { id: 1, name: 'Sam', role: 'student' }
  const librarian = { id: 2, name: 'Lia', role: 'librarian' }
  const admin = { id: 3, name: 'Ada', role: 'admin' }

  it('sends visitors without a session to the login page', async () => {
    renderApp('/', null)
    expect(await screen.findByRole('heading', { name: 'Library Search' })).toBeInTheDocument()
    expect(screen.queryByText('Search page')).toBeNull()
  })

  it('hides staff and admin pages from students', async () => {
    renderApp('/manage', student)
    expect(await screen.findByText('Search page')).toBeInTheDocument()
    expect(screen.queryByText('Manage page')).toBeNull()
    expect(screen.queryByRole('link', { name: 'Manage' })).toBeNull()
  })

  it('lets librarians manage but not administer users', async () => {
    renderApp('/manage', librarian)
    expect(await screen.findByText('Manage page')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Manage' }).length).toBeGreaterThan(0)
    expect(screen.queryByRole('link', { name: 'Users' })).toBeNull()
  })

  it('shows admins everything', async () => {
    renderApp('/users', admin)
    expect(await screen.findByText('Users page')).toBeInTheDocument()
    const nav = within(screen.getByRole('navigation', { name: 'Main' }))
    expect(nav.getByRole('link', { name: 'Manage' })).toBeInTheDocument()
    expect(nav.getByRole('link', { name: 'Users' })).toBeInTheDocument()
  })
})

describe('login form', () => {
  beforeEach(() => { vi.restoreAllMocks() })

  it('shows a friendly message for wrong credentials and signs in on success', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'login').mockRejectedValueOnce(new ApiError(401, 'Incorrect email or password'))
    renderApp('/login', null)
    await user.type(await screen.findByLabelText('Email'), 'a@b.co')
    await user.type(screen.getByLabelText('Password'), 'wrongpass')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password.')

    api.login.mockResolvedValueOnce({ access_token: 'tok', user: { id: 1, name: 'Sam', role: 'student' } })
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Search page')).toBeInTheDocument()
    expect(tokenStore.get()).toBe('tok')
  })
})
