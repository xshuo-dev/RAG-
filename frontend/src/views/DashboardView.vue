<script setup>
/**
 * Dashboard：真实数据概览。
 * 数据全部来自后端 /api/stats 与 /api/metrics，不使用硬编码数字或伪造图表。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import { fetchStats } from '@/api/stats'
import { fetchMetrics } from '@/api/observability'
import { listKnowledgeBases } from '@/api/knowledge'

const router = useRouter()

const loading = ref(false)
const error = ref('')
const stats = ref(null)
const metrics = ref(null)
const kbCount = ref(0)

// 从真实指标中提取可读的聚合值，指标不存在时保持空状态而非伪造。
const counterValue = (name, labelKey, labelValue) => {
  const rows = metrics.value?.counters || []
  return rows
    .filter((row) => row.name === name && (!labelKey || row.labels?.[labelKey] === labelValue))
    .reduce((sum, row) => sum + row.value, 0)
}

const latency = computed(() => {
  const hist = (metrics.value?.histograms || []).find((row) => row.name === 'retrieval_duration_seconds')
  if (!hist || !hist.count) return null
  return { count: hist.count, avg: hist.sum / hist.count }
})

function errorRate() {
  const total = counterValue('llm_requests_total')
  const failed = counterValue('llm_requests_total', 'result', 'failure')
    + counterValue('llm_requests_total', 'result', 'blocked')
  return total ? ((failed / total) * 100).toFixed(1) : '0.0'
}

const cards = computed(() => [
  { label: '知识库数量', value: kbCount.value, hint: '来自知识库接口' },
  { label: '文档数量', value: stats.value?.document_count ?? 0, hint: '来自统计接口' },
  { label: '用户数量', value: stats.value?.user_count ?? 0, hint: '来自统计接口' },
  { label: '会话数量', value: stats.value?.conversation_count ?? 0, hint: '来自统计接口' },
  { label: '消息数量', value: stats.value?.message_count ?? 0, hint: '来自统计接口' },
  { label: '缓存命中率', value: `${stats.value?.cache_hit_rate ?? 0}%`, hint: '语义缓存' },
  { label: '检索请求数', value: counterValue('retrieval_requests_total'), hint: '指标接口' },
  {
    label: '平均检索延迟',
    value: latency.value ? `${latency.value.avg.toFixed(3)}s` : '无数据',
    hint: latency.value ? `样本 ${latency.value.count}` : '尚无检索记录',
  },
  { label: 'LLM 请求数', value: counterValue('llm_requests_total'), hint: '指标接口' },
  { label: '错误率', value: `${errorRate()}%`, hint: 'LLM 请求维度' },
])

const recentTraces = ref([])
const traceLoading = ref(false)

async function loadTraces() {
  traceLoading.value = true
  try {
    const { fetchTraces } = await import('@/api/observability')
    // 后端返回 { status, items }，直接赋值会让列表恒为空。
    const res = await fetchTraces(10)
    recentTraces.value = res.items || []
  } catch {

    recentTraces.value = []
  } finally {
    traceLoading.value = false
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [statsRes, metricsRes, kbRes] = await Promise.all([
      fetchStats(),
      fetchMetrics(),
      listKnowledgeBases({ page: 1, page_size: 1 }),
    ])
    stats.value = statsRes
    metrics.value = metricsRes.metrics || metricsRes
    kbCount.value = kbRes.total ?? kbRes.items?.length ?? 0
  } catch (err) {

    error.value = err.response?.data?.detail?.message || err.message || '仪表盘数据加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  load()
  loadTraces()
})
</script>

<template>
  <div class="rs-stack">
    <RsState :loading="loading" :error="error" loading-text="正在加载仪表盘…" @retry="load">
      <div class="rs-stats">
        <div v-for="card in cards" :key="card.label" class="rs-stat">
          <div class="rs-stat__label">{{ card.label }}</div>
          <div class="rs-stat__value">{{ card.value }}</div>
          <div class="rs-stat__hint">{{ card.hint }}</div>
        </div>
      </div>

      <div class="rs-grid-2">
        <div class="rs-card">
          <div class="rs-card__head">
            <span class="rs-card__title">近期 Agent 追踪</span>
            <el-button text type="primary" @click="router.push('/agent-trace')">查看全部</el-button>
          </div>
          <div class="rs-card__body rs-card__body--flush">
            <RsState
              :loading="traceLoading"
              :empty="!recentTraces.length"
              empty-title="暂无追踪记录"
              empty-desc="发起一次对话或 Agent 查询后，这里会显示真实追踪"
            >
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>追踪 ID</th>
                    <th>路径</th>
                    <th>耗时</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="trace in recentTraces"
                    :key="trace.trace_id"
                    style="cursor: pointer"
                    @click="router.push(`/agent-trace?id=${trace.trace_id}`)"
                  >
                    <td class="rs-mono">{{ trace.trace_id.slice(0, 16) }}…</td>
                    <td>{{ trace.attributes?.path || '—' }}</td>
                    <td>{{ trace.duration_ms == null ? '—' : `${Number(trace.duration_ms).toFixed(1)} ms` }}</td>
                  </tr>
                </tbody>
              </table>
            </RsState>
          </div>
        </div>

        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">服务状态</span></div>
          <div class="rs-card__body">
            <div class="rs-row rs-row--between" style="padding: 10px 0; border-bottom: 1px solid var(--rs-border)">
              <span>数据加载</span>
              <StatusTag :status="error ? 'failed' : 'passed'" />
            </div>
            <div class="rs-row rs-row--between" style="padding: 10px 0">
              <span>指标采集</span>
              <StatusTag :status="metrics ? 'passed' : 'not_configured'" />
            </div>
            <el-button style="margin-top: 16px" @click="load">刷新数据</el-button>
            <el-button type="primary" style="margin-left: 8px" @click="router.push('/chat')">
              前往对话
            </el-button>
          </div>
        </div>
      </div>
    </RsState>
  </div>
</template>
