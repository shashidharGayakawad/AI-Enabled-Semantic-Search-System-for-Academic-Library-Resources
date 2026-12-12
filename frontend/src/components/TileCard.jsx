import { Link } from 'react-router-dom'
import BookmarkButton from './BookmarkButton'
import Thumb from './Thumb'
import Availability from './Availability'

// Compact "cover" card for horizontal rows such as "You might like" and "Similar resources".
export default function TileCard({ resource, label, caption, bookmark }) {
  const r = resource
  return (
    <div className="group relative">
      <Link to={`/resources/${r.id}`} className="glass block overflow-hidden rounded-3xl transition-transform duration-200 group-hover:-translate-y-0.5">
        <div className="relative">
          <Thumb resource={r} className="aspect-[4/3] w-full" iconSize="h-2/5" />
          <span className="absolute left-3 top-3 rounded-full bg-black/35 px-2.5 py-0.5 text-xs font-medium capitalize text-white backdrop-blur">
            {label || r.type}
          </span>
        </div>
        <div className="p-3.5">
          <h3 className="line-clamp-2 text-sm font-semibold leading-snug text-white">{r.title}</h3>
          <p className="mt-1 line-clamp-1 text-xs text-white/55">
            {caption || (r.authors?.length ? r.authors.join(', ') : r.subject)}
          </p>
          <div className="mt-2"><Availability resource={r} compact /></div>
        </div>
      </Link>
      {bookmark && (
        <BookmarkButton
          resourceId={r.id} resource={r} initial={bookmark.initial} onChange={bookmark.onChange}
          onError={bookmark.onError} className="absolute right-2.5 top-2.5 !h-8 !w-8 border-white/40 bg-black/30 backdrop-blur"
        />
      )}
    </div>
  )
}
