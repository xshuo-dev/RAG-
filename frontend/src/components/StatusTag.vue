<script setup>
/** 统一状态标签：把后端状态映射为一致的视觉语义。 */
import { computed } from 'vue'

const props = defineProps({
  status: { type: String, default: '' },
})

const FALLBACK = { type: 'muted', text: '未知' }

function map(status) {
  const value = String(status || '').toLowerCase()
  if (['pass', 'passed', 'available', 'closed', 'ready', 'completed', 'complete', 'success', 'ok', 'ready_indexed', 'verified', 'restored'].includes(value)) {
    return { type: 'success', text: String(status) }
  }
  if (['pending', 'running', 'processing', 'parsing', 'indexing', 'uploading', 'configured', 'half_open'].includes(value)) {
    return { type: 'info', text: String(status) }
  }
  if (['quota_exhausted', 'degraded', 'blocked'].includes(value)) {
    return { type: 'warning', text: String(status).toUpperCase() }
  }
  if (['auth_error'].includes(value)) {
    return { type: 'danger', text: String(status).toUpperCase() }
  }
  if (['failed', 'fail', 'error', 'blocked', 'cancelled', 'canceled'].includes(value)) {
    return value === 'blocked' ? { type: 'warning', text: 'BLOCKED' } : { type: 'danger', text: String(status) }
  }
  if (['local_hash', 'lexical', 'none', 'disabled', 'not_configured', 'not verified'].includes(value)) {
    return { type: 'muted', text: String(status).toUpperCase() }
  }
  return { ...FALLBACK, text: String(status || '未知') }
}

const meta = computed(() => map(props.status))
</script>

<template>
  <span class="rs-tag" :class="`rs-tag--${meta.type}`">{{ meta.text }}</span>
</template>
