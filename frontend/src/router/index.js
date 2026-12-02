import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/dashboard' },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
  },
  {
    path: '/admin',
    name: 'admin',
    component: () => import('@/views/AdminView.vue'),
    meta: {
      requiresAuth: true,
      requiresAdmin: true,
      title: '管理中心',
      subtitle: '用户、权限与系统治理',
    },
  },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true, title: '仪表盘', subtitle: '平台整体运行概览' },
  },
  {
    path: '/knowledge-bases',
    name: 'knowledge-bases',
    component: () => import('@/views/KnowledgeBasesView.vue'),
    meta: { requiresAuth: true, title: '知识库', subtitle: '创建与管理知识库' },
  },
  {
    path: '/documents',
    name: 'documents',
    component: () => import('@/views/DocumentsView.vue'),
    meta: {
      requiresAuth: true,
      requiresAdmin: true,
      title: '文档',
      subtitle: '上传、解析与索引管理',
    },
  },
  {
    path: '/chunks',
    name: 'chunks',
    component: () => import('@/views/ChunkExplorerView.vue'),
    meta: { requiresAuth: true, title: 'Chunk 浏览器', subtitle: '查看索引分块内容与元数据' },
  },
  {
    path: '/retrieval',
    name: 'retrieval',
    component: () => import('@/views/RetrievalLabView.vue'),
    meta: { requiresAuth: true, title: '检索实验室', subtitle: '验证混合检索与重排效果' },
  },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('@/views/ChatView.vue'),
    meta: { requiresAuth: true, title: '对话', subtitle: '基于知识库的多轮问答' },
  },
  {
    path: '/agent-trace',
    name: 'agent-trace',
    component: () => import('@/views/AgentTraceView.vue'),
    meta: { requiresAuth: true, title: 'Agent 追踪', subtitle: '查看 Agent 规划与工具调用' },
  },
  {
    path: '/evaluation',
    name: 'evaluation',
    component: () => import('@/views/EvaluationView.vue'),
    meta: { requiresAuth: true, title: '评估', subtitle: '数据集、任务与指标' },
  },
  {
    path: '/models',
    name: 'models',
    component: () => import('@/views/ModelsView.vue'),
    meta: { requiresAuth: true, title: '模型管理', subtitle: 'Provider 与模型配置状态' },
  },
  {
    path: '/observability',
    name: 'observability',
    component: () => import('@/views/ObservabilityView.vue'),
    meta: {
      requiresAuth: true,
      requiresAdmin: true,
      title: '可观测性',
      subtitle: '指标、追踪与审计日志',
    },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { requiresAuth: true, title: '设置', subtitle: '检索参数、分块配置与备份管理' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 路由守卫：登录态 + 角色双重校验（前端第一道防线）
router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  const role = localStorage.getItem('role')
  if (to.meta.requiresAuth && !token) {
    return { name: 'login' }
  }
  if (to.meta.requiresAdmin && role !== 'admin') {
    return { name: role ? 'chat' : 'login' }
  }
})

export default router
