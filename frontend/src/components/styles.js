// Round tab-style button, as used for navigation and the search-mode switch.
export function pillCls(active) {
  return `rounded-full px-4 py-2 text-sm font-medium transition-colors ${
    active ? 'bg-white/25 text-white shadow-inner' : 'text-white/65 hover:bg-white/10 hover:text-white'}`
}
