import { Link } from 'react-router-dom'
import { Chip, TypeBadge } from './ui'
import Thumb from './Thumb'
import Availability from './Availability'

const matchLabels = { semantic: 'Meaning match', keyword: 'Keyword match' }

// score is a cosine similarity in semantic mode and a normalised rank in keyword mode.
// In hybrid mode it comes from rank fusion and is not a meaningful percentage, so it is not shown.
export default function ResourceCard({ resource, showScore = false, actions, footer }) {
  const r = resource
  return (
    <article className="glass flex gap-4 rounded-3xl p-3.5 transition-colors hover:bg-white/[0.10] sm:p-4">
      <Link to={`/resources/${r.id}`} tabIndex={-1} aria-hidden="true" className="hidden shrink-0 sm:block">
        <Thumb resource={r} className="h-28 w-28 rounded-2xl" />
      </Link>
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <TypeBadge type={r.type} />
              {r.subject && <Chip>{r.subject}</Chip>}
              {r.year && <span className="text-xs text-white/55">{r.year}</span>}
              {r.has_file && <Chip className="!border-emerald-200/30 !bg-emerald-300/20 !text-emerald-100">Full text</Chip>}
              <Availability resource={r} compact />
            </div>
            <h3 className="text-base font-semibold leading-snug">
              <Link to={`/resources/${r.id}`} className="text-white hover:underline">{r.title}</Link>
            </h3>
            {r.authors?.length > 0 && <p className="mt-0.5 text-sm text-white/60">{r.authors.join(', ')}</p>}
          </div>
          {actions && <div className="shrink-0">{actions}</div>}
        </div>

        {(r.snippet || r.abstract) && (
          <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-white/75">{r.snippet || r.abstract}</p>
        )}

        {(showScore || r.matched_by?.length > 0 || footer) && (
          <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-white/55">
            {r.matched_by?.map((m) => <Chip key={m}>{matchLabels[m] || m}</Chip>)}
            {showScore && r.score != null && <span>Relevance {Math.round(r.score * 100)}%</span>}
            {footer}
          </div>
        )}
      </div>
    </article>
  )
}
