<script setup>
/**
 * Retrieval Lab：真实混合检索验证。
 * 展示稠密/稀疏检索、RRF 融合、Rerank、Top-K、得分、耗时、命中来源与降级状态。
 * 仅展示后端真实支持的检索能力，不虚构检索方式。
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import { searchRetrieval } from '@/api/retrieval'
import { listKnowledgeBases } from '@/api/knowledge'

const loading = ref(false)
const error = ref('')
const result = ref(null)

const kbOptions = ref([])
const form = reactive({ query: '', kb_ids: [], top_k: 12, rerank_top_n: 6 })

const trace = computed(() => result.value?.trace || {})
const sources = computed(() => result.value?.sources || [])
const hasResult = computed(() => Boolean(result.value) && !error.value)

async function loadKbs() {
  try {
    const res = await listKnowledgeBases({ page: 1, page_size: 100 })
    kbOptions.value = res.items || []
  } catch {
    kbOptions.value = []
  }
}

async function run() {
  if (!form.query.trim()) {
    ElMessage.warning('请输入检索问题')
    return
  }
  loading.value = true
  error.value = ''
  result.value = null
  try {
    result.value = await searchRetrieval({
      query: form.query,
      kb_ids: form.kb_ids.length ? form.kb_ids : undefined,
      top_k: form.top_k,
      rerank_top_n: form.rerank_top_n,
    })
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '检索失败'
  } finally {
    loading.value = false
  }
}

function formatLatency() {
  const raw = trace.value.duration_ms ?? trace.value.latency_ms
  return raw == null ? '—' : `${Number(raw).toFixed(2)} ms`
}

onMounted(async () => {
  await loadKbs()
})
</script>

<template>
  <div class="rs-stack">
    <div class="rs-card">
      <div class="rs-card__head"><span class="rs-card__title">检索配置</span></div>
      <div class="rs-card__body">
        <div class="rs-stack">
          <el-input
            v-model="form.query"
            type="textarea"
            :rows="3"
            placeholder="输入检索问题，例如：退货政策如何执行"
            maxlength="2000"
            show-word-limit
          />
          <div class="rs-row rs-row--wrap">
            <el-select
              v-model="form.kb_ids"
              multiple
              placeholder="选择知识库（可选）"
              style="width: 320px"
            >
              <el-option v-for="kb in kbOptions" :key="kb.id" :label="kb.name" :value="kb.id" />
            </el-select>
            <el-input-number v-model="form.top_k" :min="1" :max="50" />
            <span class="rs-text-muted">Top-K</span>
            <el-input-number v-model="form.rerank_top_n" :min="0" :max="20" />
            <span class="rs-text-muted">Rerank 保留数</span>
            <el-button type="primary" :loading="loading" @click="run">执行检索</el-button>
          </div>
        </div>
      </div>
    </div>

    <RsState :loading="loading" :error="error" loading-text="正在执行检索…" @retry="run">
      <div v-if="hasResult" class="rs-stack">
        <div class="rs-stats">
          <div class="rs-stat">
            <div class="rs-stat__label">耗时</div>
            <div class="rs-stat__value" style="font-size: 18px">{{ formatLatency() }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">命中来源</div>
            <div class="rs-stat__value" style="font-size: 18px">{{ sources.length }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">稠密命中</div>
            <div class="rs-stat__value" style="font-size: 18px">{{ trace.dense_hits ?? 0 }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">稀疏命中</div>
            <div class="rs-stat__value" style="font-size: 18px">{{ trace.sparse_hits ?? 0 }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">融合候选</div>
            <div class="rs-stat__value" style="font-size: 18px">{{ trace.fused_candidates ?? 0 }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">重排状态</div>
            <div class="rs-stat__value" style="font-size: 16px; padding-top: 6px">
              <StatusTag :status="trace.rerank_status || 'none'" />
            </div>
          </div>
        </div>

        <div v-if="result?.degraded" class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">降级提示</span></div>
          <div class="rs-card__body">
            <el-alert type="warning" :closable="false" show-icon title="部分检索通道失败，已使用可用通道继续检索" />
          </div>
        </div>

        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">检索过程</span></div>
          <div class="rs-card__body">
            <div class="rs-pre">{{ JSON.stringify(trace, null, 2) }}</div>
          </div>
        </div>

        <div class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">命中来源（{{ sources.length }}）</span></div>
          <div class="rs-card__body rs-card__body--flush">
            <RsState
              :empty="!sources.length"
              empty-title="未检索到相关内容"
              empty-desc="可尝试更换关键词或扩大 Top-K"
            >
              <div class="rs-table-wrap">
                <table class="rs-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>文档</th>
                      <th>分块</th>
                      <th>章节</th>
                      <th>融合得分</th>
                      <th>重排得分</th>
                      <th>内容预览</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(source, index) in sources" :key="`${source.chunk_id}-${index}`">
                      <td>{{ index + 1 }}</td>
                      <td class="rs-text-strong">{{ source.filename }}</td>
                      <td class="rs-mono">{{ source.chunk_id || '—' }}</td>
                      <td>{{ source.section || '—' }}</td>
                      <td>{{ Number(source.score).toFixed(4) }}</td>
                      <td>{{ Number(source.rerank_score).toFixed(4) }}</td>
                      <td style="max-width: 380px">{{ source.text.slice(0, 120) }}…</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </RsState>
          </div>
        </div>
      </div>

      <div v-else class="rs-card">
        <div class="rs-card__body">
          <div class="rs-state">
            <el-icon :size="26" color="var(--rs-text-muted)"><Search /></el-icon>
            <div class="rs-state__title">尚未执行检索</div>
            <div class="rs-state__desc">输入问题并点击执行，查看真实检索结果</div>
          </div>
        </div>
      </div>
    </RsState>
  </div>
</template>
