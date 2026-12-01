const PALETTES = [
  ['#f472b6', '#6366f1'], ['#fb923c', '#db2777'], ['#38bdf8', '#7c3aed'], ['#34d399', '#0ea5e9'],
  ['#a78bfa', '#ec4899'], ['#fbbf24', '#ef4444'], ['#60a5fa', '#c026d3'], ['#2dd4bf', '#6366f1'],
]

export function hashString(str = '') {
  let h = 2166136261
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

export function paletteFor(resource) {
  const key = `${resource.subject || ''}|${resource.title || ''}`
  return PALETTES[hashString(key) % PALETTES.length]
}
