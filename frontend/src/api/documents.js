import request from './request'

export function fetchDocuments(params = {}) {
  return request.get('/documents', { params })
}

export function uploadDocument(file, kbId = null) {
  const form = new FormData()
  form.append('file', file)
  const params = kbId ? { kb_id: kbId } : undefined
  return request.post('/documents', form, { timeout: 300000, params })
}

export function removeDocument(id) {
  return request.delete(`/documents/${id}`)
}

export function fetchDocumentVersions(id) {
  return request.get(`/documents/${id}/versions`)
}

export function addDocumentVersion(id, file) {
  const form = new FormData()
  form.append('file', file)
  return request.post(`/documents/${id}/versions`, form, { timeout: 300000 })
}

export function publishDocumentVersion(id, version_id) {
  return request.post(`/documents/${id}/versions/${version_id}/publish`)
}

export function reindexDocument(id) {
  return request.post(`/documents/${id}/reindex`)
}

export function analyzeDocument(file) {
  const form = new FormData()
  form.append('file', file)
  return request.post('/documents/analyze', form, { timeout: 300000 })
}

export function fetchDocumentProcessing(id) {
  return request.get(`/documents/${id}/processing`)
}

export function fetchDocumentDetail(id) {
  return request.get(`/documents/${id}/detail`)
}

export function retryParseDocument(id) {
  return request.post(`/documents/${id}/retry-parse`)
}
