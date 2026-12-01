import { Link } from 'react-router-dom'

export const inputCls =
  'w-full rounded-xl border border-white/15 bg-white/[0.06] px-3.5 py-2.5 text-sm text-white ' +
  'placeholder-white/40 transition-colors hover:bg-white/[0.09] focus:bg-white/10'

const buttonBase =
  'inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors ' +
  'disabled:cursor-not-allowed disabled:opacity-50'
const variants = {
  primary: 'bg-white text-slate-900 hover:bg-white/90',
  secondary: 'border border-white/30 text-white hover:bg-white/10',
  danger: 'bg-rose-500/90 text-white hover:bg-rose-500',
  ghost: 'text-white/70 hover:bg-white/10 hover:text-white',
}

export function Button({ variant = 'primary', className = '', ...props }) {
  return <button type="button" className={`${buttonBase} ${variants[variant]} ${className}`} {...props} />
}

export function ButtonLink({ variant = 'secondary', className = '', ...props }) {
  return <Link className={`${buttonBase} ${variants[variant]} ${className}`} {...props} />
}

export function Card({ className = '', ...props }) {
  return <div className={`glass rounded-3xl p-5 ${className}`} {...props} />
}

export function Spinner({ label = 'Loading…' }) {
  return (
    <div role="status" className="flex items-center gap-2 py-6 text-sm text-white/60">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/25 border-t-white" aria-hidden="true" />
      {label}
    </div>
  )
}

export function ErrorBox({ error, className = '' }) {
  if (!error) return null
  const message = typeof error === 'string' ? error : error.message
  return (
    <div role="alert" className={`rounded-2xl border border-rose-300/30 bg-rose-500/15 px-4 py-2.5 text-sm text-rose-100 ${className}`}>
      {message}
    </div>
  )
}

export function Notice({ children, className = '' }) {
  return (
    <div className={`rounded-2xl border border-white/10 bg-white/[0.07] px-4 py-2.5 text-sm text-white/80 ${className}`}>
      {children}
    </div>
  )
}

const typeColors = {
  book: 'bg-amber-300/20 text-amber-100 ring-amber-200/30',
  paper: 'bg-sky-300/20 text-sky-100 ring-sky-200/30',
  thesis: 'bg-violet-300/20 text-violet-100 ring-violet-200/30',
  journal: 'bg-emerald-300/20 text-emerald-100 ring-emerald-200/30',
}

export function TypeBadge({ type }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ring-1 ring-inset ${typeColors[type] || 'bg-white/10 ring-white/20'}`}>
      {type}
    </span>
  )
}

export function Chip({ children, className = '', ...props }) {
  return (
    <span className={`rounded-full border border-white/15 bg-white/10 px-2.5 py-0.5 text-xs text-white/80 ${className}`} {...props}>
      {children}
    </span>
  )
}

export function Field({ label, htmlFor, children, hint }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-sm font-medium text-white/80">{label}</label>
      {children}
      {hint && <p className="mt-1 text-xs text-white/50">{hint}</p>}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-white/60">{subtitle}</p>}
      </div>
      {actions}
    </div>
  )
}

export function Pagination({ page, pageSize, total, onChange }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  if (pages <= 1) return null
  return (
    <nav aria-label="Pagination" className="mt-6 flex items-center justify-center gap-3 text-sm">
      <Button variant="secondary" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</Button>
      <span className="text-white/60">Page {page} of {pages}</span>
      <Button variant="secondary" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</Button>
    </nav>
  )
}
