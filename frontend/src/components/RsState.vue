<script setup>
/**
 * 统一状态组件：加载 / 空数据 / 错误三种状态。
 * 所有页面通过它保证一致的 Loading、Empty、Error 反馈。
 */
defineProps({
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' },
  empty: { type: Boolean, default: false },
  loadingText: { type: String, default: '正在加载…' },
  emptyTitle: { type: String, default: '暂无数据' },
  emptyDesc: { type: String, default: '' },
  errorTitle: { type: String, default: '加载失败' },
})

defineEmits(['retry', 'refresh'])
</script>

<template>
  <div v-if="loading" class="rs-state">
    <el-icon class="is-loading" :size="26"><Loading /></el-icon>
    <div class="rs-state__title">{{ loadingText }}</div>
  </div>

  <div v-else-if="error" class="rs-state rs-state--error">
    <el-icon :size="26" color="var(--rs-color-danger)"><WarningFilled /></el-icon>
    <div class="rs-state__title">{{ errorTitle }}</div>
    <div class="rs-state__desc">{{ error }}</div>
    <div class="rs-state__actions">
      <el-button type="primary" @click="$emit('retry')">重新加载</el-button>
    </div>
  </div>

  <div v-else-if="empty" class="rs-state">
    <el-icon :size="26" color="var(--rs-text-muted)"><Inbox /></el-icon>
    <div class="rs-state__title">{{ emptyTitle }}</div>
    <div v-if="emptyDesc" class="rs-state__desc">{{ emptyDesc }}</div>
    <div v-if="$slots.emptyAction" class="rs-state__actions">
      <slot name="emptyAction" />
    </div>
  </div>

  <slot v-else />
</template>
