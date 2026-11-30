import request from './request'

export function listKnowledgeBases(params = {}) {
  return request.get('/knowledge-bases', { params })
}

export function createKnowledgeBase(data) {
  return request.post('/knowledge-bases', data)
}

export function getKnowledgeBase(id) {
  return request.get(`/knowledge-bases/${id}`)
}

export function updateKnowledgeBase(id, data) {
  return request.put(`/knowledge-bases/${id}`, data)
}

export function deleteKnowledgeBase(id) {
  return request.delete(`/knowledge-bases/${id}`)
}

export function getKnowledgeBaseStats(id) {
  return request.get(`/knowledge-bases/${id}/stats`)
}

export function getKnowledgeBaseDocuments(id, params = {}) {
  return request.get(`/knowledge-bases/${id}/documents`, { params })
}

export function getKnowledgeBaseIndexStatus(id) {
  return request.get(`/knowledge-bases/${id}/index-status`)
}
