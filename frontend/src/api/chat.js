import request from './request'

/**
 * 把后端 SSE / HTTP 错误载荷归一为统一结构，兼容对象、字符串和未知结构。
 * 返回 { code, message, category, status, trace_id }，永不返回 [object Object]。
 */
export function normalizeError(payload) {
  if (payload == null) {
    return { code: 'unknown', message: '发生未知错误，请重试', category: 'unknown', status: 'FAIL', trace_id: '' }
  }
  if (typeof payload === 'string') {
    return { code: 'unknown', message: payload, category: 'unknown', status: 'FAIL', trace_id: '' }
  }
  if (typeof payload === 'object') {
    const message = payload.message || payload.detail || payload.error || '发生未知错误，请重试'
    return {
      code: payload.code || 'unknown',
      message: typeof message === 'string' ? message : JSON.stringify(message),
      category: payload.category || 'unknown',
      status: payload.status || 'FAIL',
      trace_id: payload.trace_id || '',
    }
  }
  return { code: 'unknown', message: '发生未知错误，请重试', category: 'unknown', status: 'FAIL', trace_id: '' }
}

export function fetchConversations() {
  return request.get('/conversations')
}

export function createConversation(title = '新对话') {
  return request.post('/conversations', { title })
}

export function fetchMessages(id) {
  return request.get(`/conversations/${id}/messages`)
}

export function removeConversation(id) {
  return request.delete(`/conversations/${id}`)
}

/**
 * 流式问答（SSE）：用 fetch + ReadableStream 逐段解析。
 * handlers: { onSources, onDelta, onDone, onError, onEvent }
 */
export async function askStream({ question, conversation_id, signal }, handlers = {}) {
  const token = localStorage.getItem('token')
  const resp = await fetch('/api/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ question, conversation_id }),
    signal,
  })

  if (!resp.ok) {
    const data = await resp.json().catch(() => ({}))
    const normalized = normalizeError(data.detail ? { message: data.detail } : data)
    const err = new Error(normalized.message)
    err.code = normalized.code
    err.category = normalized.category
    err.status = normalized.status
    err.traceId = normalized.trace_id
    throw err
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let seenError = false
  let seenTerminal = false

  const handleLine = (line) => {
    const trimmed = line.trim()
    if (!trimmed.startsWith('data:')) return
    const payload = trimmed.slice(5).trim()
    if (!payload) return
    let parsed
    try {
      parsed = JSON.parse(payload)
    } catch {
      return
    }
    const { type, data } = parsed
    handlers.onEvent?.(type, data)
    if (type === 'sources') handlers.onSources?.(data)
    else if (type === 'delta') handlers.onDelta?.(data)
    else if (type === 'related') handlers.onRelated?.(data)
    else if (type === 'done') {
      seenTerminal = true
      handlers.onDone?.(data)
    }
    else if (type === 'error') {
      seenError = true
      seenTerminal = true
      handlers.onError?.(normalizeError(data))
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop()
    parts.forEach(handleLine)
  }
  if (buffer.trim()) handleLine(buffer)

  // 流式连接在未收到终态事件（done/error）时中断：明确报错，不伪装为成功回答。
  if (!seenTerminal && !seenError) {
    throw new Error('流式连接中断，请重新发起请求')
  }
}
