import request from './request'

export function getAllSettings() {
  return request.get('/settings')
}

export function getServerInfo() {
  return request.get('/settings/server')
}

export function getSecurityInfo() {
  return request.get('/settings/security')
}

export function updateGroupSettings(group, changes) {
  return request.put(`/settings/${group}`, { changes })
}

export function resetGroupSettings(group) {
  return request.post(`/settings/${group}/reset`, { confirm: true })
}

export function getUserSettings() {
  return request.get('/settings/user')
}

export function updateUserSettings(changes) {
  return request.put('/settings/user', { changes })
}

export function resetUserSettings() {
  return request.post('/settings/user/reset', { confirm: true })
}
