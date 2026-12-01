<script setup>
/**
 * Models：Provider 与模型管理。
 * 展示配置状态、连接测试、模型能力与维度；不展示任何密钥明文。
 */
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  getModelCatalog,
  getRerankCircuit,
  listProviders,
  probeProvider,
  resetRerankCircuit,
} from '@/api/models'

const loading = ref(false)
const error = ref('')
const providers = ref([])
const catalog = ref([])
const probing = ref('')
const circuit = ref(null)
const resettingCircuit = ref(false)

const TYPE_LABEL = { llm: 'LLM', embedding: 'Embedding', rerank: 'Rerank', ocr: 'OCR', judge: 'Judge' }

const activeProvider = ref('llm')

const currentModel = computed(() => catalog.value.find((item) => item.current)?.model || '—')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [providerRes, catalogRes] = await Promise.all([
      listProviders(),
      getModelCatalog(activeProvider.value),
    ])
    providers.value = providerRes.items || []
    catalog.value = catalogRes.items || []
    circuit.value = await getRerankCircuit().catch(() => null)
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '模型信息加载失败'
  } finally {
    loading.value = false
  }
}

async function switchType(type) {
  activeProvider.value = type
  await load()
}

async function probe(providerType) {
  probing.value = providerType
  try {
    const res = await probeProvider(providerType)
    const latency = res.latency_ms == null ? '' : `，延迟 ${res.latency_ms} ms`
    if (res.state === 'PASS' || res.state === 'AVAILABLE') {
      ElMessage.success(`${TYPE_LABEL[providerType]} 连接测试成功${latency}`)
    } else if (res.state === 'QUOTA_EXHAUSTED') {
      ElMessage.warning(`${TYPE_LABEL[providerType]} 账户额度不足，真实调用不可用（QUOTA_EXHAUSTED）`)
    } else if (res.state === 'AUTH_ERROR') {
      ElMessage.error(`${TYPE_LABEL[providerType]} 鉴权失败，请检查 Provider 与 API Key 是否匹配`)
    } else if (res.state === 'DEGRADED') {
      ElMessage.warning(`${TYPE_LABEL[providerType]} 处于降级状态：${res.degradation_note || res.detail}`)
    } else if (res.state === 'DISABLED') {
      ElMessage.warning(`${TYPE_LABEL[providerType]} 已禁用或端点不可用`)
    } else if (res.state === 'BLOCKED') {
      ElMessage.warning(`${TYPE_LABEL[providerType]} 未配置或凭据无效，连接测试保持 BLOCKED`)
    } else {
      const code = res.error_code ? `（${res.error_code}）` : ''
      ElMessage.error(`${TYPE_LABEL[providerType]} 连接测试失败${code}：${res.detail}`)
    }
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '连接测试失败')
  } finally {
    probing.value = ''
  }
}

async function resetCircuit() {
  resettingCircuit.value = true
  try {
    circuit.value = await resetRerankCircuit()
    ElMessage.success('Rerank 熔断已重置，下次检索将重新真实探测')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '重置熔断失败')
  } finally {
    resettingCircuit.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="rs-stack">
    <RsState :loading="loading" :error="error" loading-text="正在加载模型信息…" @retry="load">
      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">Provider 状态</span>
          <el-text type="info" size="small">密钥仅显示配置状态，不展示明文</el-text>
        </div>
        <div class="rs-card__body">
          <div class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>类型</th>
                  <th>Provider</th>
                  <th>当前模型</th>
                  <th>已配置</th>
                  <th>状态</th>
                  <th>维度</th>
                  <th>延迟</th>
                  <th>错误</th>
                  <th>最近验证</th>
                  <th>说明</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in providers" :key="item.provider_type">
                  <td>{{ TYPE_LABEL[item.provider_type] || item.provider_type }}</td>
                  <td class="rs-mono">{{ item.provider }}</td>
                  <td>{{ item.model || '—' }}</td>
                  <td>
                    <el-tag :type="item.configured ? 'success' : 'info'" effect="plain" size="small">
                      {{ item.configured ? '已配置' : '未配置' }}
                    </el-tag>
                  </td>
                  <td>
                    <StatusTag :status="item.state" />
                    <el-tag
                      v-if="item.degraded"
                      type="warning"
                      effect="plain"
                      size="small"
                      style="margin-left: 6px"
                      :title="item.degradation_note"
                    >
                      降级
                    </el-tag>
                  </td>
                  <td>{{ item.dimension ?? '—' }}</td>
                  <td>{{ item.latency_ms == null ? '—' : `${item.latency_ms} ms` }}</td>
                  <td class="rs-mono" style="max-width: 180px">{{ item.error_code || '—' }}</td>
                  <td class="rs-mono" style="max-width: 200px">{{ item.last_verified || '—' }}</td>
                  <td style="max-width: 260px" class="rs-text-muted">{{ item.detail }}</td>
                  <td>
                    <el-button
                      size="small"
                      :loading="probing === item.provider_type"
                      @click="probe(item.provider_type)"
                    >
                      连接测试
                    </el-button>
                    <el-button
                      v-if="item.provider_type === 'rerank'"
                      size="small"
                      type="warning"
                      plain
                      :loading="resettingCircuit"
                      @click="resetCircuit"
                    >
                      重置熔断
                    </el-button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div v-if="circuit" class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">Rerank 熔断状态</span>
          <el-text type="info" size="small">冷却期内检索直接 lexical 降级，不重复请求外部服务</el-text>
        </div>
        <div class="rs-card__body">
          <div class="rs-row" style="gap: 16px; flex-wrap: wrap">
            <span>状态：<StatusTag :status="circuit.state" /></span>
            <span>失败次数：<span class="rs-mono">{{ circuit.failures }} / {{ circuit.failure_threshold }}</span></span>
            <span v-if="circuit.state === 'open'">冷却剩余：<span class="rs-mono">{{ circuit.remaining_seconds }}s</span></span>
            <span v-if="circuit.error_code">错误：<span class="rs-mono">{{ circuit.error_code }}</span></span>
            <span v-if="circuit.opened_at_text" class="rs-text-muted">开启时间：{{ circuit.opened_at_text }}</span>
          </div>
        </div>
      </div>

      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">模型目录</span>
          <div class="rs-row">
            <el-radio-group v-model="activeProvider" @change="switchType">
              <el-radio-button v-for="(label, key) in TYPE_LABEL" :key="key" :value="key">
                {{ label }}
              </el-radio-button>
            </el-radio-group>
          </div>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState
            :empty="!catalog.length"
            empty-title="暂无模型"
            empty-desc="切换到其它 Provider 类型查看对应模型"
          >
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>模型</th>
                    <th>Provider</th>
                    <th>状态</th>
                    <th>当前启用</th>
                    <th>能力</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="model in catalog" :key="model.name">
                    <td class="rs-text-strong">{{ model.name }}</td>
                    <td class="rs-mono">{{ model.provider }}</td>
                    <td><StatusTag :status="model.status" /></td>
                    <td>
                      <el-tag v-if="model.current" type="success" size="small" effect="plain">当前</el-tag>
                      <span v-else class="rs-text-muted">—</span>
                    </td>
                    <td style="max-width: 320px" class="rs-text-muted">
                      <span v-for="cap in model.capabilities" :key="cap" class="rs-mono" style="margin-right: 8px">
                        {{ cap }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </RsState>
          <div class="rs-pagination">
            <span>当前启用模型：<span class="rs-text-strong">{{ currentModel }}</span></span>
          </div>
        </div>
      </div>

      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="凭据安全说明"
        description="模型接口仅返回是否已配置与脱敏状态，API Key 等敏感信息不通过前端读取，也不写入日志与版本库。"
      />
    </RsState>
  </div>
</template>
