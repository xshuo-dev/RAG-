<script setup>
/**
 * Agent Trace：展示真实追踪记录。
 * 包含 Trace 列表与详情（步骤、耗时、状态、错误、降级标记），未发生的步骤不伪造。
 */
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import { fetchTraceDetail, fetchTraces } from '@/api/observability'

const route = useRoute()

const loading = ref(false)
const error = ref('')
const traces = ref([])
const selectedId = ref('')
const detail = ref(null)
const detailLoading = ref(false)

function formatTime(seconds) {
  if (!seconds) return '—'
  return new Date(Number(seconds) * 1000).toLocaleString('zh-CN', { hour12: false })
}

function statusOf(trace) {
  const spans = trace.spans || []
  if (spans.some((span) => span.status === 'ERROR')) return 'failed'
  if (spans.length === 0) return 'unknown'
  return 'passed'
}

async function loadList() {
  loading.value = true
  error.value = ''
  try {
    const res = await fetchTraces(50)
    traces.value = res.items || []
    if (route.query.id) {
      selectedId.value = String(route.query.id)
      await openDetail(String(route.query.id))
    } else if (traces.value.length) {
      selectedId.value = traces.value[0].trace_id
      await openDetail(selectedId.value)
    }
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '追踪列表加载失败'
  } finally {
    loading.value = false
  }
}

async function openDetail(id) {
  selectedId.value = id
  detailLoading.value = true
  try {
    const res = await fetchTraceDetail(id)
    detail.value = res.trace
  } catch (err) {
    detail.value = null
    ElMessage.error(err.response?.data?.detail?.message || err.message || '追踪详情加载失败')
  } finally {
    detailLoading.value = false
  }
}

onMounted(loadList)
</script>

<template>
  <div class="rs-stack">
    <div class="rs-grid-2" style="grid-template-columns: 340px 1fr">
      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">追踪列表</span>
          <el-button text size="small" @click="loadList">刷新</el-button>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState
            :loading="loading"
            :error="error"
            :empty="!traces.length"
            empty-title="暂无追踪记录"
            empty-desc="发起一次对话或检索后会生成真实追踪"
            @retry="loadList"
          >
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>追踪 ID</th>
                    <th>状态</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="item in traces"
                    :key="item.trace_id"
                    :style="{ cursor: 'pointer', background: selectedId === item.trace_id ? 'var(--rs-color-primary-soft)' : undefined }"
                    @click="openDetail(item.trace_id)"
                  >
                    <td class="rs-mono">{{ item.trace_id.slice(0, 12) }}…</td>
                    <td><StatusTag :status="statusOf(item)" /></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </RsState>
        </div>
      </div>

      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">追踪详情</span>
          <StatusTag v-if="detail" :status="statusOf(detail)" />
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState :loading="detailLoading" :empty="!detail" empty-title="暂无详情" @retry="openDetail(selectedId)">
            <div v-if="detail" class="rs-stack" style="padding: 20px">
              <div class="rs-stats">
                <div class="rs-stat">
                  <div class="rs-stat__label">追踪 ID</div>
                  <div class="rs-stat__value rs-mono" style="font-size: 13px">{{ detail.trace_id }}</div>
                </div>
                <div class="rs-stat">
                  <div class="rs-stat__label">请求 ID</div>
                  <div class="rs-stat__value rs-mono" style="font-size: 13px">{{ detail.request_id || '—' }}</div>
                </div>
                <div class="rs-stat">
                  <div class="rs-stat__label">总耗时</div>
                  <div class="rs-stat__value" style="font-size: 18px">
                    {{ detail.duration_ms == null ? '—' : `${detail.duration_ms} ms` }}
                  </div>
                </div>
                <div class="rs-stat">
                  <div class="rs-stat__label">步骤数</div>
                  <div class="rs-stat__value" style="font-size: 18px">{{ detail.span_count }}</div>
                </div>
              </div>

              <div class="rs-row rs-text-muted">
                <span>开始：{{ formatTime(detail.started_at) }}</span>
              </div>

              <div class="rs-card">
                <div class="rs-card__head"><span class="rs-card__title">步骤明细</span></div>
                <div class="rs-card__body rs-card__body--flush">
                  <RsState :empty="!detail.spans?.length" empty-title="该追踪没有步骤记录" />
                  <div v-show="detail.spans?.length" class="rs-table-wrap">
                    <table class="rs-table">
                      <thead>
                        <tr>
                          <th>步骤</th>
                          <th>耗时</th>
                          <th>状态</th>
                          <th>属性</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="span in detail.spans" :key="span.span_id">
                          <td class="rs-text-strong">{{ span.name }}</td>
                          <td>{{ span.duration_ms == null ? '—' : `${span.duration_ms} ms` }}</td>
                          <td><StatusTag :status="span.status === 'ERROR' ? 'failed' : 'passed'" /></td>
                          <td style="max-width: 420px" class="rs-mono">
                            {{ span.attributes ? JSON.stringify(span.attributes) : '—' }}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <div v-if="detail.spans?.some((span) => span.error)" class="rs-card__body" style="padding-top: 0">
                    <div class="rs-text-muted">错误信息：</div>
                    <div
                      v-for="span in detail.spans.filter((s) => s.error)"
                      :key="span.span_id"
                      style="color: var(--rs-color-danger); margin-top: 4px"
                    >
                      · {{ span.name }}：{{ span.error }}
                    </div>
                  </div>
                </div>
              </div>

              <div class="rs-card">
                <div class="rs-card__head"><span class="rs-card__title">追踪属性</span></div>
                <div class="rs-card__body">
                  <div class="rs-pre">{{ JSON.stringify(detail.attributes || {}, null, 2) }}</div>
                </div>
              </div>
            </div>
          </RsState>
        </div>
      </div>
    </div>
  </div>
</template>
