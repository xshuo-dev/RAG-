import request from './request'

export function listChunks(params = {}) {
  return request.get('/chunks', { params })
}

export function getChunk(chunkId) {
  return request.get(`/chunks/${chunkId}`)
}

export function getChunkMetadata(chunkId) {
  return request.get(`/chunks/${chunkId}/metadata`)
}
