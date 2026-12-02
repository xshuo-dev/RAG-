<script setup>
/**
 * Observability：指标、追踪与审计日志。
 * 数据全部来自后端真实采集，无数据时显示真实空状态，不编造图表。
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  fetchAuditEvents,
  fetchMetrics,
  fetchMetricsPersistence,
  fetchPersistedMetrics,
  fetchTraces,
} from '@/api/observability'
import { listProviders } from '@/api/models'

const loading = ref(false)
const error = ref('')
const metrics = ref(null)
const traces = ref([])
const auditEvents = ref([])
const auditTotal = ref(0)
const providers = ref([])
const persistence = ref(null)
const persistedTotals = ref({})

const auditQuery = reactive({ action: '', result: '', limit: 50, offset: 0 })
const selectedTrace = ref('')
const traceDialog = ref(false)
const traceDetail = ref(null)
const detailLoading = ref(false)

const counters = computed(() => metrics.value?.counters || [])
const histograms = computed(() => metrics.value?.histograms || [])

function counterValue(name, labels = {}) {
  return counters.value
    .filter((row) => {
      if (row.name !== name) return false
      return Object.entries(labels).every(([key, value]) => row.labels?.[key] === value)
    })
    .reduce((sum, row) => sum + row.value, 0)
}

const tokenModels = computed(() => {
  const names = new Set()
  for (const row of counters.value) {
    if (
      ['llm_tokens_total', 'llm_prompt_tokens_total', 'llm_completion_tokens_total', 'llm_cached_tokens_total', 'llm_usage_total'].includes(
        row.name,
      )
    ) {
      names.add(row.labels?.model || '未知')
    }
  }
  return [...names]
})

const tokenByModel = computed(() =>
  tokenModels.value.map((model) => {
    const reported = counterValue('llm_usage_total', { model, status: 'REPORTED' })
    const missing = counterValue('llm_usage_total', { model, status: 'MISSING' })
    const total = counterValue('llm_tokens_total', { model })
    const usageKnown = reported > 0
    const unknown = !usageKnown && missing > 0
    return {
      model,
      usage: usageKnown ? 'REPORTED' : unknown ? 'UNKNOWN' : '无数据',
      prompt: usageKnown ? counterValue('llm_prompt_tokens_total', { model }) : unknown ? 'UNKNOWN' : '无数据',
      completion: usageKnown
        ? counterValue('llm_completion_tokens_total', { model })
        : unknown
          ? 'UNKNOWN'
          : '无数据',
      cached: usageKnown ? counterValue('llm_cached_tokens_total', { model }) : unknown ? 'UNKNOWN' : '无数据',
      total: usageKnown ? total : unknown ? 'UNKNOWN' : '无数据',
    }
  }),
)

const generationRequests = computed(() => counterValue('llm_generation_requests_total'))
const usageReported = computed(() => counterValue('llm_usage_total', { status: 'REPORTED' }))
const usageMissing = computed(() => counterValue('llm_usage_total', { status: 'MISSING' }))
const tokensUnknown = computed(() => generationRequests.value > 0 && usageReported.value === 0 && usageMissing.value > 0)
const tokenTotal = computed(() => {
  if (!generationRequests.value) return '无数据'
  if (tokensUnknown.value) return 'UNKNOWN'
  return counterValue('llm_tokens_total')
})
const promptTotal = computed(() => {
  if (!generationRequests.value) return '无数据'
  if (tokensUnknown.value) return 'UNKNOWN'
  return counterValue('llm_prompt_tokens_total')
})
const completionTotal = computed(() => {
  if (!generationRequests.value) return '无数据'
  if (tokensUnknown.value) return 'UNKNOWN'
  return counterValue('llm_completion_tokens_total')
})
const cachedTotal = computed(() => {
  if (!generationRequests.value) return '无数据'
  if (tokensUnknown.value) return 'UNKNOWN'
  return counterValue('llm_cached_tokens_total')
})

const costDisplay = computed(() => {
  const rows = counters.value.filter((row) => row.name === 'llm_cost_total')
  const known = rows.filter((row) => row.labels?.status === 'KNOWN')
  if (!known.length) return 'UNKNOWN'
  return known.reduce((sum, row) => sum + row.value, 0).toFixed(6)
})

const costMeta = computed(() => {
  const row = counters.value.find((item) => item.name === 'llm_cost_total')
  if (!row) return { source: '未记录', effective_at: '未记录' }
  return {
    source: row.labels?.price_source || '未配置',
    effective_at: row.labels?.price_effective_at || '未配置',
  }
})

const summaryCards = computed(() => {
  const find = (name, labelKey, labelValue) =>
    counters.value
      .filter((row) => row.name === name && (!labelKey || row.labels?.[labelKey] === labelValue))
      .reduce((sum, row) => sum + row.value, 0)

  const llmTotal = find('llm_requests_total')
  const llmFailed = find('llm_requests_total', 'result', 'failure') + find('llm_requests_total', 'result', 'blocked')
  const retrieval = histograms.value.find((row) => row.name === 'retrieval_duration_seconds')
  const agent = histograms.value.find((row) => row.name === 'agent_duration_seconds')
  const cacheHit = find('cache_lookup_total', 'result', 'hit')
  const cacheMiss = find('cache_lookup_total', 'result', 'miss')
  const cacheRate = cacheHit + cacheMiss ? `${((cacheHit / (cacheHit + cacheMiss)) * 100).toFixed(1)}%` : '无数据'

  return [
    { label: 'HTTP 请求数', value: find('http_requests_total') },
    { label: 'Provider Probe 次数', value: find('provider_probe_total') },
    { label: '模型生成请求数', value: generationRequests.value },
    { label: 'Prompt Tokens', value: promptTotal.value },
    { label: 'Completion Tokens', value: completionTotal.value },
    { label: 'LLM Token 总数', value: tokenTotal.value },
    { label: '缓存 Tokens', value: cachedTotal.value },
    { label: '失败请求数', value: llmFailed },
    { label: 'LLM 请求数', value: llmTotal },
    { label: 'LLM 错误数', value: llmFailed },
    { label: '错误率', value: llmTotal ? `${((llmFailed / llmTotal) * 100).toFixed(1)}%` : '0.0%' },
    { label: '缓存命中率', value: cacheRate },
    { label: '成本估算', value: costDisplay.value },
    { label: '检索请求数', value: find('retrieval_requests_total') },
    { label: '检索平均延迟', value: retrieval?.count ? `${(retrieval.sum / retrieval.count).toFixed(3)}s` : '无数据' },
    { label: 'Agent 请求数', value: find('agent_requests_total') },
    { label: 'Agent 平均延迟', value: agent?.count ? `${(agent.sum / agent.count).toFixed(3)}s` : '无数据' },
    { label: '文档上传数', value: find('document_uploads_total') },
    { label: '追踪记录数', value: traces.value.length },
    { label: '审计事件数', value: auditTotal.value },
  ]
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [metricRes, traceRes, auditRes, providerRes, persistenceRes, persistedRes] = await Promise.all([
      fetchMetrics(),
      fetchTraces(20),
      fetchAuditEvents({
        action: auditQuery.action,
        result: auditQuery.result,
        limit: auditQuery.limit,
        offset: auditQuery.offset,
      }),
      listProviders(),
      fetchMetricsPersistence(),
      fetchPersistedMetrics({ limit: 500 }),
    ])
    metrics.value = metricRes.metrics || metricRes
    traces.value = traceRes.items || []
    auditEvents.value = auditRes.items || []
    auditTotal.value = auditRes.total ?? auditEvents.value.length
    providers.value = providerRes.items || []
    persistence.value = persistenceRes.persistence || null
    persistedTotals.value = persistedRes.totals || {}
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '可观测性数据加载失败'
  } finally {
    loading.value = false
  }
}

async function openTrace(id) {
  selectedTrace.value = id
  traceDialog.value = true
  detailLoading.value = true
  traceDetail.value = null
  try {
    const { fetchTraceDetail } = await import('@/api/observability')
    const res = await fetchTraceDetail(id)
    traceDetail.value = res.trace
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '追踪详情加载失败')
  } finally {
    detailLoading.value = false
  }
}

function searchAudit() {
  auditQuery.offset = 0
  load()
}

function auditNext() {
  auditQuery.offset += auditQuery.limit
  load()
}

function auditPrev() {
  auditQuery.offset = Math.max(0, auditQuery.offset - auditQuery.limit)
  load()
}

onMounted(load)
</script>

<template>
  <div class="rs-stack">
    <RsState :loading="loading" :error="error" loading-text="正在加载观测数据…" @retry="load">
      <div class="rs-stats">
        <div v-for="card in summaryCards" :key="card.label" class="rs-stat">
          <div class="rs-stat__label">{{ card.label }}</div>
          <div class="rs-stat__value" style="font-size: 18px">{{ card.value }}</div>
        </div>
      </div>

      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">指标持久化</span>
          <el-tag
            v-if="persistence"
            :type="persistence.enabled && persistence.worker_alive ? 'success' : 'warning'"
            effect="plain"
            size="small"
          >
            {{ persistence.enabled && persistence.worker_alive ? '运行中' : '未运行' }}
          </el-tag>
        </div>
        <div class="rs-card__body">
          <RsState :empty="!persistence" empty-title="暂无持久化状态" empty-desc="后端未返回指标持久化信息" />
          <div v-if="persistence" class="rs-stats">
            <div class="rs-stat">
              <div class="rs-stat__label">持久化序列</div>
              <div class="rs-stat__value" style="font-size: 18px">{{ persistence.series_count }}</div>
            </div>
            <div class="rs-stat">
              <div class="rs-stat__label">历史采样</div>
              <div class="rs-stat__value" style="font-size: 18px">{{ persistence.sample_count }}</div>
            </div>
            <div class="rs-stat">
              <div class="rs-stat__label">落盘间隔</div>
              <div class="rs-stat__value" style="font-size: 18px">{{ persistence.interval_seconds }}s</div>
            </div>
            <div class="rs-stat">
              <div class="rs-stat__label">采样间隔</div>
              <div class="rs-stat__value" style="font-size: 18px">{{ persistence.history_interval_seconds }}s</div>
            </div>
            <div class="rs-stat">
              <div class="rs-stat__label">保留天数</div>
              <div class="rs-stat__value" style="font-size: 18px">{{ persistence.retention_days }}</div>
            </div>
            <div class="rs-stat">
              <div class="rs-stat__label">最近落盘</div>
              <div class="rs-stat__value" style="font-size: 13px">
                {{ persistence.last_flush_at?.replace('T', ' ').slice(0, 19) || '—' }}
              </div>
            </div>
            <div class="rs-stat">
              <div class="rs-stat__label">落盘失败</div>
              <div class="rs-stat__value" style="font-size: 18px">{{ persistence.flush_errors }}</div>
            </div>
            <div class="rs-stat">
              <div class="rs-stat__label">HTTP 累计（持久化）</div>
              <div class="rs-stat__value" style="font-size: 18px">
                {{ persistedTotals.http_requests_total ?? '无数据' }}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="rs-grid-2">
        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">计数器指标</span></div>
          <div class="rs-card__body rs-card__body--flush">
            <RsState :empty="!counters.length" empty-title="暂无计数指标" empty-desc="产生业务请求后会记录真实计数" />
            <div v-show="counters.length" class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>指标</th>
                    <th>标签</th>
                    <th>数值</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(row, index) in counters" :key="`${row.name}-${index}`">
                    <td class="rs-mono">{{ row.name }}</td>
                    <td class="rs-mono">{{ JSON.stringify(row.labels || {}) }}</td>
                    <td>{{ row.value }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">直方图指标</span></div>
          <div class="rs-card__body rs-card__body--flush">
            <RsState :empty="!histograms.length" empty-title="暂无延迟指标" empty-desc="执行检索或问答后会记录真实耗时" />
            <div v-show="histograms.length" class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>指标</th>
                    <th>样本数</th>
                    <th>总耗时</th>
                    <th>平均</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in histograms" :key="row.name">
                    <td class="rs-mono">{{ row.name }}</td>
                    <td>{{ row.count }}</td>
                    <td>{{ row.sum }} s</td>
                    <td>{{ row.count ? (row.sum / row.count).toFixed(4) : '—' }} s</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div class="rs-grid-2">
        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">Token 消耗（按模型）</span></div>
          <div class="rs-card__body rs-card__body--flush">
            <RsState
              :empty="!tokenByModel.length"
              empty-title="暂无 Token 记录"
              empty-desc="发生真实 LLM 调用后会按模型累计 Token"
            />
            <div v-show="tokenByModel.length" class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>模型</th>
                    <th>Usage</th>
                    <th>Prompt</th>
                    <th>Completion</th>
                    <th>Total</th>
                    <th>缓存</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in tokenByModel" :key="row.model">
                    <td class="rs-mono">{{ row.model }}</td>
                    <td>
                      <StatusTag :status="row.usage === 'UNKNOWN' ? 'NOT VERIFIED' : row.usage === 'REPORTED' ? 'PASS' : 'CONFIGURED'" />
                      <span class="rs-text-muted" style="margin-left: 6px">{{ row.usage }}</span>
                    </td>
                    <td>{{ row.prompt }}</td>
                    <td>{{ row.completion }}</td>
                    <td>{{ row.total }}</td>
                    <td>{{ row.cached }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="rs-pagination">
              <span>
                成本估算：<span class="rs-text-strong">{{ costDisplay }}</span>
                <span class="rs-text-muted">（UNKNOWN 表示未配置单价，不虚构金额）</span>
              </span>
              <span class="rs-text-muted">
                价格来源：{{ costMeta.source }} · 生效时间：{{ costMeta.effective_at }}
              </span>
            </div>
          </div>
        </div>

        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">Provider 概览</span></div>
          <div class="rs-card__body rs-card__body--flush">
            <RsState
              :empty="!providers.length"
              empty-title="暂无 Provider"
              empty-desc="后端未返回 Provider 状态"
            />
            <div v-show="providers.length" class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>类型</th>
                    <th>Provider</th>
                    <th>状态</th>
                    <th>延迟</th>
                    <th>错误</th>
                    <th>最近验证</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in providers" :key="item.provider_type">
                    <td>{{ item.provider_type }}</td>
                    <td class="rs-mono">{{ item.provider }}</td>
                    <td>
                      <StatusTag :status="item.state" />
                      <el-tag v-if="item.degraded" type="warning" effect="plain" size="small" style="margin-left: 6px">
                        降级
                      </el-tag>
                    </td>
                    <td>{{ item.latency_ms == null ? '—' : `${item.latency_ms} ms` }}</td>
                    <td class="rs-mono">{{ item.error_code || '—' }}</td>
                    <td class="rs-mono">{{ item.last_verified || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">追踪记录</span>
          <el-button text size="small" @click="load">刷新</el-button>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState :empty="!traces.length" empty-title="暂无追踪记录" empty-desc="发起对话或检索后会生成真实追踪">
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>追踪 ID</th>
                    <th>请求 ID</th>
                    <th>步骤数</th>
                    <th>耗时</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="trace in traces" :key="trace.trace_id">
                    <td class="rs-mono">{{ trace.trace_id.slice(0, 16) }}…</td>
                    <td class="rs-mono">{{ trace.request_id || '—' }}</td>
                    <td>{{ trace.span_count }}</td>
                    <td>{{ trace.duration_ms == null ? '—' : `${trace.duration_ms} ms` }}</td>
                    <td>
                      <el-button size="small" text type="primary" @click="openTrace(trace.trace_id)">详情</el-button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </RsState>
        </div>
      </div>

      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">审计日志</span>
          <div class="rs-row">
            <el-input v-model="auditQuery.action" placeholder="按动作过滤" style="width: 180px" clearable />
            <el-input v-model="auditQuery.result" placeholder="按结果过滤" style="width: 150px" clearable />
            <el-button @click="searchAudit">筛选</el-button>
          </div>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState :empty="!auditEvents.length" empty-title="暂无审计日志" empty-desc="执行管理操作后会记录真实审计事件" />
          <div v-show="auditEvents.length" class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>动作</th>
                  <th>资源</th>
                  <th>结果</th>
                  <th>追踪</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="event in auditEvents" :key="event.id">
                  <td class="rs-mono">{{ event.created_at?.replace('T', ' ').slice(0, 19) }}</td>
                  <td>{{ event.action }}</td>
                  <td>{{ event.resource_type }} / {{ event.resource_id }}</td>
                  <td><StatusTag :status="event.result" /></td>
                  <td class="rs-mono">{{ event.trace_id || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="rs-pagination">
            <span>共 {{ auditTotal }} 条</span>
            <el-button size="small" :disabled="!auditQuery.offset" @click="auditPrev">上一页</el-button>
            <el-button size="small" :disabled="auditQuery.offset + auditQuery.limit >= auditTotal" @click="auditNext">
              下一页
            </el-button>
          </div>
        </div>
      </div>

      <el-dialog v-model="traceDialog" title="追踪详情" width="720px" :close-on-click-modal="false">
        <RsState :loading="detailLoading" :empty="!traceDetail" empty-title="暂无详情" @retry="openTrace(selectedTrace)">
          <div v-if="traceDetail" class="rs-stack">
            <div class="rs-row rs-row--between">
              <span class="rs-text-strong rs-mono">{{ traceDetail.trace_id }}</span>
              <StatusTag :status="traceDetail.spans?.some((s) => s.status === 'ERROR') ? 'failed' : 'passed'" />
            </div>
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>步骤</th>
                    <th>耗时</th>
                    <th>状态</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="span in traceDetail.spans || []" :key="span.span_id">
                    <td class="rs-text-strong">{{ span.name }}</td>
                    <td>{{ span.duration_ms == null ? '—' : `${span.duration_ms} ms` }}</td>
                    <td><StatusTag :status="span.status === 'ERROR' ? 'failed' : 'passed'" /></td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="rs-pre">{{ JSON.stringify(traceDetail.attributes || {}, null, 2) }}</div>
          </div>
        </RsState>
      </el-dialog>
    </RsState>
  </div>
</template>
