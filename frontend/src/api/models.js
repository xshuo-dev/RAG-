import request from './request'

export function listProviders() {
  return request.get('/models/providers')
}

export function getProvider(type) {
  return request.get(`/models/providers/${type}`)
}

export function getModelCatalog(providerType = 'llm') {
  return request.get('/models/catalog', { params: { provider_type: providerType } })
}

export function probeProvider(providerType) {
  return request.post('/models/providers/probe', { provider_type: providerType })
}

export function getProbeHistory(params = {}) {
  return request.get('/models/providers/probes', { params })
}

export function getLatestProbes() {
  return request.get('/models/providers/probes/latest')
}

export function switchProvider(data) {
  return request.post('/models/providers/switch', data)
}

export function getRerankCircuit() {
  return request.get('/models/providers/rerank/circuit')
}

export function resetRerankCircuit() {
  return request.post('/models/providers/rerank/reset')
}
