// Splits "…is true [1][2]." into text and citation parts. CitedText renders each [n] as a link to its source;
// numbers that match no source stay plain text, so a model slip can never produce a dead link.
export function splitCitations(text) {
  const parts = []
  const re = /\[(\d{1,2})\]/g
  let last = 0
  let m
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) parts.push({ type: 'text', value: text.slice(last, m.index) })
    parts.push({ type: 'cite', n: Number(m[1]), raw: m[0] })
    last = m.index + m[0].length
  }
  if (last < text.length) parts.push({ type: 'text', value: text.slice(last) })
  return parts
}

