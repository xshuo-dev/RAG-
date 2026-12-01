<script setup>
/**
 * 管理中心：仅管理员可访问。
 * 权限以服务端 /api/auth/me 与 /api/auth/users 为准，前端守卫只做第一道拦截。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import { fetchMe, fetchUsers } from '@/api/auth'
import { fetchStats } from '@/api/stats'
import { fetchAuditEvents, fetchMetrics } from '@/api/observability'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

const loading = ref(false)
const error = ref('')
const users = ref([])
const stats = ref(null)
const metrics = ref(null)
const auditEvents = ref([])

const counters = computed(() => metrics.value?.counters || [])
const adminCount = computed(() => users.value.filter((item) => item.role === 'admin').length)
const userCount = computed(() => users.value.filter((item) => item.role !== 'admin').length)

const summary = computed(() => [
  { label: '注册用户', value: stats.value?.user_count ?? users.value.length, hint: '来自统计接口' },
  { label: '管理员', value: adminCount.value, hint: '来自用户接口' },
  { label: '普通用户', value: userCount.value, hint: '来自用户接口' },
  { label: '知识库文档', value: stats.value?.document_count ?? 0, hint: '来自统计接口' },
  { label: '会话总数', value: stats.value?.conversation_count ?? 0, hint: '来自统计接口' },
  { label: '消息总数', value: stats.value?.message_count ?? 0, hint: '来自统计接口' },
  { label: 'HTTP 请求数', value: counterValue('http_requests_total'), hint: '指标接口' },
  { label: '审计事件数', value: auditEvents.value.length, hint: '审计接口' },
])

function counterValue(name) {
  return counters.value
    .filter((row) => row.name === name)
    .reduce((sum, row) => sum + row.value, 0)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    // 以服务端角色为准，避免 localStorage 被篡改后进入管理页。
    const me = await fetchMe()
    if (me.role !== 'admin') {
      ElMessage.error('仅管理员可访问管理中心')
      await router.replace('/dashboard')
      return
    }
    auth.username = me.username
    auth.role = me.role
    const [userRes, statsRes, metricRes, auditRes] = await Promise.all([
      fetchUsers(),
      fetchStats(),
      fetchMetrics(),
      fetchAuditEvents({ limit: 20 }),
    ])
    users.value = userRes || []
    stats.value = statsRes
    metrics.value = metricRes.metrics || metricRes
    auditEvents.value = auditRes.items || []
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '管理中心数据加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="rs-stack">
    <RsState :loading="loading" :error="error" loading-text="正在加载管理中心…" @retry="load">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="管理员专属页面"
        description="本页数据来自需要管理员权限的后端接口；普通用户即使手动输入 /admin 也会被重定向，直接调用接口将返回 403。"
      />

      <div class="rs-stats">
        <div v-for="card in summary" :key="card.label" class="rs-stat">
          <div class="rs-stat__label">{{ card.label }}</div>
          <div class="rs-stat__value">{{ card.value }}</div>
          <div class="rs-stat__hint">{{ card.hint }}</div>
        </div>
      </div>

      <div class="rs-grid-2">
        <div class="rs-card">
          <div class="rs-card__head">
            <span class="rs-card__title">用户与角色</span>
            <el-text type="info" size="small">仅展示用户名与角色，不返回密码哈希</el-text>
          </div>
          <div class="rs-card__body rs-card__body--flush">
            <RsState :empty="!users.length" empty-title="暂无用户" empty-desc="注册用户后会显示在此处">
              <div class="rs-table-wrap">
                <table class="rs-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>用户名</th>
                      <th>角色</th>
                      <th>注册时间</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="item in users" :key="item.id">
                      <td>{{ item.id }}</td>
                      <td class="rs-text-strong">{{ item.username }}</td>
                      <td>
                        <el-tag :type="item.role === 'admin' ? 'warning' : 'info'" size="small" effect="plain">
                          {{ item.role }}
                        </el-tag>
                      </td>
                      <td class="rs-mono">{{ item.created_at || '—' }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </RsState>
          </div>
        </div>

        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">管理入口</span></div>
          <div class="rs-card__body rs-stack">
            <el-button @click="router.push('/knowledge-bases')">知识库管理</el-button>
            <el-button @click="router.push('/documents')">文档与索引</el-button>
            <el-button @click="router.push('/models')">模型与 Provider</el-button>
            <el-button @click="router.push('/observability')">可观测性</el-button>
            <el-button @click="router.push('/settings')">系统设置</el-button>
            <el-text type="info" size="small">
              所有写操作仍由后端按角色校验；隐藏按钮不能替代服务端权限验证。
            </el-text>
          </div>
        </div>
      </div>

      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">最近审计事件</span>
          <el-button text size="small" @click="load">刷新</el-button>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState :empty="!auditEvents.length" empty-title="暂无审计事件" empty-desc="执行管理操作后会记录真实审计">
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>动作</th>
                    <th>资源</th>
                    <th>结果</th>
                    <th>来源 IP</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="event in auditEvents" :key="event.id">
                    <td class="rs-mono">{{ event.created_at?.replace('T', ' ').slice(0, 19) }}</td>
                    <td>{{ event.action }}</td>
                    <td>{{ event.resource_type }} / {{ event.resource_id }}</td>
                    <td><StatusTag :status="event.result" /></td>
                    <td class="rs-mono">{{ event.client_ip || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </RsState>
        </div>
      </div>
    </RsState>
  </div>
</template>
