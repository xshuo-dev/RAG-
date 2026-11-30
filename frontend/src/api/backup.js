import request from './request'

export function listBackups(params = {}) {
  return request.get('/backups', { params })
}

export function createBackup(name = '') {
  return request.post('/backups', { name })
}

export function getBackup(id) {
  return request.get(`/backups/${id}`)
}

export function verifyBackup(id) {
  return request.post(`/backups/${id}/verify`)
}

export function downloadBackup(id) {
  return request.get(`/backups/${id}/download`, { responseType: 'blob' })
}

export function restorePrecheck(id) {
  return request.post(`/backups/${id}/restore-precheck`)
}

export function restoreBackup(id) {
  return request.post(`/backups/${id}/restore`, { confirm: true })
}

export function deleteBackup(id) {
  return request.delete(`/backups/${id}`)
}
