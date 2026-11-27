/**
 * Split answer text into plain text and [n] citation markers.
 * @param {string} text
 * @returns {Array<{type: 'text'|'cite', text?: string, n?: number}>}
 */
export function parseCitations(text) {
  const parts = []
  const re = /\[(\d+)\]/g
  let last = 0
  let match
  while ((match = re.exec(text || ''))) {
    if (match.index > last) parts.push({ type: 'text', text: text.slice(last, match.index) })
    parts.push({ type: 'cite', n: Number(match[1]) })
    last = match.index + match[0].length
  }
  if (last < (text || '').length) parts.push({ type: 'text', text: text.slice(last) })
  return parts
}
