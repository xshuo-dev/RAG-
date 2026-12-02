<script setup>
/**
 * R6 统一布局壳：左侧主导航 + 顶部标题与用户区 + 主内容区。
 * 登录页与未知路由不套用此布局。
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// 业务页面导航（登录页不在此列）
const navGroups = [
  {
    label: '管理中心',
    adminOnly: true,
    items: [{ path: '/admin', label: '管理中心', icon: 'Avatar' }],
  },
  {
    label: '工作台',
    items: [{ path: '/dashboard', label: '仪表盘', icon: 'DataLine', adminOnly: true }],
  },
  {
    label: '知识管理',
    items: [
      { path: '/knowledge-bases', label: '知识库', icon: 'Files' },
      { path: '/documents', label: '文档', icon: 'Document', adminOnly: true },
      { path: '/chunks', label: 'Chunk 浏览器', icon: 'Grid' },
    ],
  },
  {
    label: '检索与问答',
    items: [
      { path: '/retrieval', label: '检索实验室', icon: 'Search' },
      { path: '/chat', label: '对话', icon: 'ChatDotRound' },
      { path: '/agent-trace', label: 'Agent 追踪', icon: 'Connection' },
    ],
  },
  {
    label: '评估与运维',
    items: [
      { path: '/evaluation', label: '评估', icon: 'Histogram' },
      { path: '/models', label: '模型管理', icon: 'Cpu' },
      { path: '/observability', label: '可观测性', icon: 'Monitor', adminOnly: true },
      { path: '/settings', label: '设置', icon: 'Setting' },
    ],
  },
]

const currentTitle = computed(() => route.meta?.title || 'RAG Studio')
const currentSubtitle = computed(() => route.meta?.subtitle || '')
const isAdmin = computed(() => auth.role === 'admin')
const visibleGroups = computed(() =>
  navGroups
    .filter((group) => !group.adminOnly || isAdmin.value)
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => !item.adminOnly || isAdmin.value),
    }))
    .filter((group) => group.items.length > 0),
)

function isActive(path) {
  return route.path === path || route.path.startsWith(path + '/')
}

async function handleLogout() {
  await ElMessageBox.confirm('确认退出登录？', '退出登录', { type: 'warning' })
  auth.clearSession()
  ElMessage.success('已退出登录')
  router.push('/login')
}
</script>

<template>
  <div class="rs-layout">
    <aside class="rs-sidebar">
      <div class="rs-sidebar__brand">
        <span class="rs-sidebar__brand-mark">RS</span>
        <span>RAG Studio</span>
      </div>
      <nav class="rs-nav">
        <div v-for="group in visibleGroups" :key="group.label" class="rs-nav__group">
          {{ group.label }}
        </div>
        <template v-for="group in visibleGroups" :key="group.label">
          <router-link
            v-for="item in group.items"
            :key="item.path"
            :to="item.path"
            class="rs-nav__item"
            :class="{ 'is-active': isActive(item.path) }"
          >
            <el-icon><component :is="item.icon" /></el-icon>
            <span>{{ item.label }}</span>
          </router-link>
        </template>
      </nav>
    </aside>

    <div class="rs-main">
      <header class="rs-header">
        <div>
          <div class="rs-header__title">{{ currentTitle }}</div>
          <div v-if="currentSubtitle" class="rs-header__subtitle">{{ currentSubtitle }}</div>
        </div>
        <div class="rs-header__user">
          <el-tag size="small" :type="isAdmin ? 'primary' : 'info'" effect="plain">
            {{ isAdmin ? '管理员' : '普通用户' }}
          </el-tag>
          <el-dropdown trigger="click">
            <span class="rs-row" style="cursor: pointer">
              <el-avatar :size="26" style="background: var(--rs-color-primary)">
                {{ (auth.username || 'U').slice(0, 1).toUpperCase() }}
              </el-avatar>
              <span class="rs-text-strong">{{ auth.username }}</span>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="router.push('/settings')">设置</el-dropdown-item>
                <el-dropdown-item divided @click="handleLogout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>
      <main class="rs-content">
        <router-view />
      </main>
    </div>
  </div>
</template>
