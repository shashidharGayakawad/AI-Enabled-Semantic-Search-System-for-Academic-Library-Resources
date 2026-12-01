import { Link } from 'react-router-dom'
import { splitCitations } from './citations'

export default function CitedText({ text, sources }) {
  const byN = new Map((sources || []).map((s) => [s.n, s]))
  return (
    <p className="whitespace-pre-line leading-relaxed">
      {splitCitations(text || '').map((part, i) => {
        if (part.type === 'text') return <span key={i}>{part.value}</span>
        const src = byN.get(part.n)
        if (!src) return <span key={i}>{part.raw}</span>
        return (
          <Link
            key={i}
            to={`/resources/${src.resource_id}`}
            title={src.title}
            className="mx-0.5 rounded-md bg-white/20 px-1.5 text-xs font-semibold text-white no-underline hover:bg-white/35"
          >
            {part.n}
          </Link>
        )
      })}
    </p>
  )
}

export function SourceList({ sources }) {
  if (!sources || sources.length === 0) return null
  return (
    <ol className="mt-3 space-y-2.5 text-sm">
      {sources.map((s) => (
        <li key={s.n} className={`flex gap-2.5 ${s.cited ? '' : 'opacity-55'}`}>
          <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-white/20 text-xs font-semibold text-white">
            {s.n}
          </span>
          <div className="min-w-0">
            <Link to={`/resources/${s.resource_id}`} className="font-medium text-white hover:underline">{s.title}</Link>
            <span className="text-white/55">
              {s.authors && s.authors.length ? ` — ${s.authors.join(', ')}` : ''}{s.year ? ` (${s.year})` : ''}
            </span>
            {s.snippet && <p className="mt-0.5 text-white/65">{s.snippet}</p>}
          </div>
        </li>
      ))}
    </ol>
  )
}
