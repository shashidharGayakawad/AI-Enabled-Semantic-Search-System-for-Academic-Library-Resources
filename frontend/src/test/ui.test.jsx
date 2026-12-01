import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, tokenStore } from '../api'
import { AuthProvider } from '../auth'
import Layout from '../components/Layout'
import { hashString, paletteFor } from '../components/palette'
import { pillCls } from '../components/styles'
import Thumb from '../components/Thumb'
import TileCard from '../components/TileCard'
import { SidePanels } from '../pages/Home'

const res = (over = {}) => ({ id: 1, title: 'Deep Neural Networks', authors: ['A. One'], subject: 'Deep Learning', type: 'paper', year: 2021, ...over })

describe('generated cover art', () => {
  it('is deterministic: the same resource always gets the same colours', () => {
    expect(paletteFor(res())).toEqual(paletteFor(res()))
    expect(hashString('abc')).toBe(hashString('abc'))
    expect(hashString('abc')).not.toBe(hashString('abd'))
  })

  it('varies between resources and always yields a two-colour gradient', () => {
    const palettes = new Set(Array.from({ length: 40 }, (_, i) => paletteFor(res({ title: `Title ${i}` })).join()))
    expect(palettes.size).toBeGreaterThan(3)
    expect(paletteFor(res({ title: undefined, subject: undefined }))).toHaveLength(2)
  })

  it('renders as a decorative element for every resource type', () => {
    for (const type of ['book', 'paper', 'thesis', 'journal', 'unknown']) {
      const { container, unmount } = render(<Thumb resource={res({ type })} className="h-10 w-10" />)
      expect(container.firstChild).toHaveAttribute('aria-hidden', 'true')
      expect(container.querySelector('svg path')).not.toBeNull()
      unmount()
    }
  })
})

describe('pill styling', () => {
  it('marks the active tab differently from inactive ones', () => {
    expect(pillCls(true)).toContain('bg-white/25')
    expect(pillCls(false)).not.toContain('bg-white/25')
  })
})

describe('TileCard', () => {
  beforeEach(() => { vi.restoreAllMocks() })

  it('links to the resource, shows the label and authors, and offers a bookmark toggle', () => {
    render(<MemoryRouter><TileCard resource={res({ id: 9 })} label="82% similar" bookmark={{ initial: true }} /></MemoryRouter>)
    expect(screen.getByRole('link', { name: /Deep Neural Networks/ })).toHaveAttribute('href', '/resources/9')
    expect(screen.getByText('82% similar')).toBeInTheDocument()
    expect(screen.getByText('A. One')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Remove bookmark' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('has no bookmark button unless asked, and falls back to the type label', () => {
    render(<MemoryRouter><TileCard resource={res()} /></MemoryRouter>)
    expect(screen.queryByRole('button')).toBeNull()
    expect(screen.getByText('paper')).toBeInTheDocument()
  })
})

describe('sidebar panels', () => {
  it('shows friendly empty states', () => {
    render(<MemoryRouter><SidePanels bookmarks={[]} history={[]} /></MemoryRouter>)
    expect(screen.getByText(/bookmark button on any resource/i)).toBeInTheDocument()
    expect(screen.getByText(/searches will appear here/i)).toBeInTheDocument()
  })

  it('lists at most 4 saved resources and 6 searches, each linking somewhere useful', () => {
    const bookmarks = Array.from({ length: 6 }, (_, i) => res({ id: i + 1, title: `Saved ${i + 1}` }))
    const history = Array.from({ length: 9 }, (_, i) => ({ id: i + 1, query: `query ${i + 1}` }))
    render(<MemoryRouter><SidePanels bookmarks={bookmarks} history={history} /></MemoryRouter>)
    expect(screen.getAllByRole('link', { name: /Saved \d/ })).toHaveLength(4)
    expect(screen.getByRole('link', { name: 'query 2' })).toHaveAttribute('href', '/?q=query%202')
    expect(screen.queryByRole('link', { name: 'query 7' })).toBeNull()
  })
})

// ---- top bar search ----------------------------------------------------------

function Where() {
  const loc = useLocation()
  return <div data-testid="where">{loc.pathname + loc.search}</div>
}

function renderLayout(path) {
  vi.spyOn(api, 'me').mockResolvedValue({ id: 1, name: 'Sam Lee', email: 'sam@x.co', role: 'student' })
  tokenStore.set('tok')
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route path="*" element={<Where />} />
          </Route>
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('top bar', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.spyOn(api, 'history').mockResolvedValue([])
  })

  it('searches from any page and lands on the search page', async () => {
    const user = userEvent.setup()
    renderLayout('/bookmarks')
    await user.type(await screen.findByRole('searchbox', { name: 'Search query' }), 'machine learning{Enter}')
    expect(screen.getByTestId('where')).toHaveTextContent('/?q=machine+learning')
  })

  it('keeps the chosen mode and filters when searching again on the search page', async () => {
    const user = userEvent.setup()
    renderLayout('/?q=old&mode=semantic&type=thesis&page=3')
    const box = await screen.findByRole('searchbox', { name: 'Search query' })
    expect(box).toHaveValue('old') // shows the current query
    await user.clear(box)
    await user.type(box, 'new topic{Enter}')
    const where = screen.getByTestId('where').textContent
    expect(where).toContain('q=new+topic')
    expect(where).toContain('mode=semantic')
    expect(where).toContain('type=thesis')
    expect(where).not.toContain('page=') // a new query starts again at page 1
  })

  it('does not carry the old query over when leaving the search page', async () => {
    renderLayout('/ask')
    expect(await screen.findByRole('searchbox', { name: 'Search query' })).toHaveValue('')
  })

  it('offers recent searches on focus and runs the one that is clicked', async () => {
    const user = userEvent.setup()
    api.history.mockResolvedValue([{ id: 1, query: 'rubisco' }, { id: 2, query: 'quantum' }])
    renderLayout('/history')
    await user.click(await screen.findByRole('searchbox', { name: 'Search query' }))
    await user.click(await screen.findByRole('button', { name: 'quantum' }))
    expect(screen.getByTestId('where')).toHaveTextContent('/?q=quantum')
  })

  it('shows the signed-in user and a working log-out', async () => {
    const user = userEvent.setup()
    renderLayout('/')
    await user.click(await screen.findByRole('button', { name: /Sam Lee/ }))
    expect(screen.getByText('sam@x.co')).toBeInTheDocument()
    await user.click(within(screen.getByRole('menu')).getByRole('menuitem', { name: 'Log out' }))
    await waitFor(() => expect(tokenStore.get()).toBeNull())
  })
})
