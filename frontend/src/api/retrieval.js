import request from './request'

export function searchRetrieval(payload) {
  return request.post('/retrieval/search', payload)
}

export function askAgent(payload) {
  return request.post('/agent/answer', payload)
}
