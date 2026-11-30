import request from './request'

export function listDatasets(params = {}) {
  return request.get('/evaluation/datasets', { params })
}

export function createDataset(data) {
  return request.post('/evaluation/datasets', data)
}

export function getDataset(id) {
  return request.get(`/evaluation/datasets/${id}`)
}

export function updateDataset(id, data) {
  return request.put(`/evaluation/datasets/${id}`, data)
}

export function deleteDataset(id) {
  return request.delete(`/evaluation/datasets/${id}`)
}

export function listSamples(datasetId, params = {}) {
  return request.get(`/evaluation/datasets/${datasetId}/samples`, { params })
}

export function addSample(datasetId, data) {
  return request.post(`/evaluation/datasets/${datasetId}/samples`, data)
}

export function importSamples(datasetId, data) {
  return request.post(`/evaluation/datasets/${datasetId}/samples/import`, data)
}

export function deleteSample(datasetId, sampleId) {
  return request.delete(`/evaluation/datasets/${datasetId}/samples/${sampleId}`)
}

export function getMetricCatalog() {
  return request.get('/evaluation/metrics/catalog')
}

export function listTasks(params = {}) {
  return request.get('/evaluation/tasks', { params })
}

export function createTask(datasetId, data) {
  return request.post('/evaluation/tasks', data, { params: { dataset_id: datasetId } })
}

export function getTask(taskId) {
  return request.get(`/evaluation/tasks/${taskId}`)
}

export function startTask(taskId) {
  return request.post(`/evaluation/tasks/${taskId}/start`)
}

export function cancelTask(taskId) {
  return request.post(`/evaluation/tasks/${taskId}/cancel`)
}

export function getTaskResults(taskId) {
  return request.get(`/evaluation/tasks/${taskId}/results`)
}

export function deleteTask(taskId) {
  return request.delete(`/evaluation/tasks/${taskId}`)
}
