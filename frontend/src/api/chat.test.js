import { describe, expect, it } from 'vitest'
import { normalizeError } from '../api/chat'

describe('normalizeError', () => {
  it('normalizes a structured object payload', () => {
    const result = normalizeError({
      code: 'provider_auth',
      message: '模型服务鉴权失败，请检查 API Key 或凭据权限。',
      category: 'auth',
      status: 'BLOCKED',
      trace_id: 'abc123',
    })
    expect(result.code).toBe('provider_auth')
    expect(result.message).toContain('鉴权失败')
    expect(result.category).toBe('auth')
    expect(result.status).toBe('BLOCKED')
    expect(result.trace_id).toBe('abc123')
  })

  it('normalizes a plain string payload', () => {
    const result = normalizeError('会话不存在')
    expect(result.message).toBe('会话不存在')
    expect(result.code).toBe('unknown')
  })

  it('normalizes an unknown/null payload without producing [object Object]', () => {
    const result = normalizeError(null)
    expect(result.message).not.toContain('[object Object]')
    expect(result.code).toBe('unknown')
  })

  it('stringifies non-string message objects', () => {
    const result = normalizeError({ code: 'x', message: { detail: 'bad' } })
    expect(result.message).not.toContain('[object Object]')
    expect(result.message).toContain('bad')
  })
})
