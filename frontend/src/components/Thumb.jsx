import { hashString, paletteFor } from './palette'

// Generated cover art. There are no cover images in the library data, so each resource gets a
// gradient and a few soft shapes derived from its title, giving it a stable, recognisable look.
const ICONS = {
  book: 'M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2V5zm2 12h11V5H6v12z',
  paper: 'M6 3h9l4 4v14H6V3zm8 1.5V8h3.5L14 4.5zM8.5 12h7v1.5h-7V12zm0 3h7v1.5h-7V15z',
  thesis: 'M12 3 1 9l11 6 9-4.9V17h2V9L12 3zM5 13.2v3.5L12 21l7-4.3v-3.5l-7 3.8-7-3.8z',
  journal: 'M5 3h14a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zm1.5 3v4h11V6h-11zm0 6v1.5h11V12h-11zm0 3v1.5h7V15h-7z',
}

export default function Thumb({ resource, className = '', iconSize = 'h-1/3', showIcon = true }) {
  const [a, b] = paletteFor(resource)
  const h = hashString(resource.title)
  const sunX = 15 + (h % 55)
  const sunY = 12 + ((h >> 3) % 35)
  // The cover is `relative` (so its shapes can be placed inside it) unless the caller positions it
  // itself, e.g. `absolute inset-0` as a card background; two position classes would conflict.
  const position = /(^|\s)(absolute|fixed|sticky)(\s|$)/.test(className) ? '' : 'relative'
  return (
    <div
      className={`${position} overflow-hidden ${className}`}
      style={{ background: `linear-gradient(135deg, ${a}, ${b})` }}
      aria-hidden="true"
    >
      <div className="absolute rounded-full bg-white/35 blur-[2px]" style={{ width: '38%', aspectRatio: '1', left: `${sunX}%`, top: `${sunY}%` }} />
      <div className="absolute -bottom-1/4 -left-1/4 h-3/4 w-3/4 rounded-full bg-black/20 blur-xl" />
      <div className="absolute -bottom-1/3 -right-1/5 h-3/4 w-4/5 rounded-full bg-white/15 blur-lg" />
      {showIcon && (
        <svg viewBox="0 0 24 24" className={`absolute bottom-[12%] right-[10%] ${iconSize} fill-white/70`}>
          <path d={ICONS[resource.type] || ICONS.book} />
        </svg>
      )}
    </div>
  )
}
