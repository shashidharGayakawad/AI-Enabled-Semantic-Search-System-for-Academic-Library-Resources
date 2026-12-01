import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Button, Card, ErrorBox, Field, Spinner, inputCls } from '../components/ui'

function AuthShell({ title, subtitle, children, footer }) {
  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-white text-xl font-semibold text-slate-900" aria-hidden="true">L</div>
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          <p className="mt-1 text-sm text-white/55">{subtitle}</p>
        </div>
        <Card className="p-6">{children}</Card>
        <p className="mt-4 text-center text-sm text-white/60">{footer}</p>
      </div>
    </div>
  )
}

export function Login() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (loading) return <Spinner />
  const from = location.state?.from?.pathname ? location.state.from.pathname + (location.state.from.search || '') : '/'
  if (user) return <Navigate to={from} replace />

  async function submit(e) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await login(email.trim(), password)
      navigate(from, { replace: true })
    } catch (err) {
      setError(err.status === 401 ? 'Incorrect email or password.' : err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell
      title="Library Search" subtitle="Sign in to search the collection"
      footer={<>New here? <Link to="/register" className="font-medium text-white/80 hover:underline">Create an account</Link></>}
    >
      <form onSubmit={submit} className="space-y-4">
        <ErrorBox error={error} />
        <Field label="Email" htmlFor="email">
          <input id="email" type="email" required autoComplete="email" className={inputCls} value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" htmlFor="password">
          <input id="password" type="password" required autoComplete="current-password" className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" className="w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button>
      </form>
    </AuthShell>
  )
}

export function Register() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/" replace />
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  async function submit(e) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await api.register({ name: form.name.trim(), email: form.email.trim(), password: form.password })
      await login(form.email.trim(), form.password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell
      title="Create your account" subtitle="Students can search, bookmark and ask questions"
      footer={<>Already registered? <Link to="/login" className="font-medium text-white/80 hover:underline">Sign in</Link></>}
    >
      <form onSubmit={submit} className="space-y-4">
        <ErrorBox error={error} />
        <Field label="Full name" htmlFor="name">
          <input id="name" required maxLength={100} autoComplete="name" className={inputCls} value={form.name} onChange={set('name')} />
        </Field>
        <Field label="Email" htmlFor="email">
          <input id="email" type="email" required autoComplete="email" className={inputCls} value={form.email} onChange={set('email')} />
        </Field>
        <Field label="Password" htmlFor="password" hint="8 to 72 characters">
          <input id="password" type="password" required minLength={8} maxLength={72} autoComplete="new-password" className={inputCls} value={form.password} onChange={set('password')} />
        </Field>
        <Button type="submit" className="w-full" disabled={busy}>{busy ? 'Creating account…' : 'Create account'}</Button>
      </form>
    </AuthShell>
  )
}
