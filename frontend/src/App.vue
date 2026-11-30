<script setup>
/**
 * 根组件：登录页单独呈现，其余业务页面套用统一布局壳。
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AppShell from '@/components/AppShell.vue'

const route = useRoute()
const isLogin = computed(() => route.name === 'login' || route.name === 'not-found')
</script>

<template>
  <router-view v-if="isLogin" />
  <AppShell v-else />
</template>
