import { describe, expect, it } from 'vitest'
import { parseCitations } from './text'

describe('parseCitations', () => {
  it('keeps plain text when there are no citations', () => {
    expect(parseCitations('hello')).toEqual([{ type: 'text', text: 'hello' }])
  })

  it('extracts citation markers and surrounding text', () => {
    expect(parseCitations('A[1]B[12]')).toEqual([
      { type: 'text', text: 'A' },
      { type: 'cite', n: 1 },
      { type: 'text', text: 'B' },
      { type: 'cite', n: 12 },
    ])
  })
})
