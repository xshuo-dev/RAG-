import request from './request'

export function fetchMetrics() {
  return request.get('/metrics')
}

export function fetchTraces(limit = 20) {
  return request.get('/traces', { params: { limit } })
}

export function fetchTraceDetail(trace_id) {
  return request.get(`/traces/${trace_id}`)
}

export function fetchAuditEvents(params = {}) {
  return request.get('/audit/events', { params })
}

export function fetchMetricsPersistence() {
  return request.get('/metrics/persistence')
}

export function fetchPersistedMetrics(params = {}) {
  return request.get('/metrics/persisted', { params })
}
