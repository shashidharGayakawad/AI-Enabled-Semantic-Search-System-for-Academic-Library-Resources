import { BrowserRouter, Link, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth'
import { RequireAuth, RoleGate } from './components/Layout'
import Ask from './pages/Ask'
import { Login, Register } from './pages/AuthPages'
import { Bookmarks, History } from './pages/Lists'
import { LoanDesk, MyLoans } from './pages/Loans'
import Manage from './pages/Manage'
import ResourceDetail from './pages/ResourceDetail'
import Search from './pages/Search'
import Users from './pages/Users'

function NotFound() {
  return (
    <div className="py-16 text-center">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-slate-500 dark:text-slate-400">That page doesn’t exist.</p>
      <Link to="/" className="mt-4 inline-block text-indigo-600 hover:underline dark:text-indigo-400">Back to search</Link>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route element={<RequireAuth />}>
            <Route index element={<Search />} />
            <Route path="/resources/:id" element={<ResourceDetail />} />
            <Route path="/ask" element={<Ask />} />
            <Route path="/bookmarks" element={<Bookmarks />} />
            <Route path="/history" element={<History />} />
            <Route path="/my-loans" element={<MyLoans />} />
            <Route element={<RoleGate role="staff" />}>
              <Route path="/manage" element={<Manage />} />
              <Route path="/loans" element={<LoanDesk />} />
            </Route>
            <Route element={<RoleGate role="admin" />}>
              <Route path="/users" element={<Users />} />
            </Route>
            <Route path="/home" element={<Navigate to="/" replace />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
