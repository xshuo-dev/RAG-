<script setup>
/**
 * Evaluation：评估数据集、样本、任务与指标。
 * Judge 类指标严格展示真实 Provider 状态，不伪造评估结果。
 */
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  addSample,
  cancelTask,
  createDataset,
  createTask,
  deleteDataset,
  deleteSample,
  deleteTask,
  getMetricCatalog,
  getTaskResults,
  getTask,
  importSamples,
  listDatasets,
  listSamples,
  listTasks,
  startTask,
  updateDataset,
} from '@/api/evaluation'

const loading = ref(false)
const error = ref('')
const datasets = ref([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 20 })

const tasks = ref([])
const catalog = ref(null)

const datasetDialog = ref(false)
const form = reactive({ name: '', description: '' })
const editingId = ref(null)

const samples = ref([])
const sampleVisible = ref(false)
const sampleDataset = ref(null)
const sampleForm = reactive({ id: '', question: '', category: 'fact', evidence_groups: '[]' })
const addSampleVisible = ref(false)

const importVisible = ref(false)
const importText = ref('')

const resultVisible = ref(false)
const currentTask = ref(null)
const results = ref(null)
const pollTimer = ref(null)

const TASK_STATUS = {
  PENDING: 'pending',
  RUNNING: 'running',
  COMPLETED: 'completed',
  FAILED: 'failed',
  CANCELLED: 'cancelled',
}

const taskStatusTag = (status) => TASK_STATUS[status] || status

const metricsRows = computed(() => {
  if (!results.value?.metrics) return []
  return Object.entries(results.value.metrics).map(([key, value]) => ({ key, value }))
})

async function loadCatalog() {
  try {
    catalog.value = await getMetricCatalog()
  } catch {
    catalog.value = null
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [dsRes, taskRes] = await Promise.all([
      listDatasets({ page: query.page, page_size: query.page_size }),
      listTasks({ page: 1, page_size: 50 }),
    ])
    datasets.value = dsRes.items || []
    total.value = dsRes.total || 0
    tasks.value = taskRes.items || []
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '评估数据加载失败'
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingId.value = null
  form.name = ''
  form.description = ''
  datasetDialog.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.name = row.name
  form.description = row.description
  datasetDialog.value = true
}

async function submitDataset() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写数据集名称')
    return
  }
  try {
    if (editingId.value) {
      await updateDataset(editingId.value, { name: form.name, description: form.description })
      ElMessage.success('数据集已更新')
    } else {
      await createDataset({ name: form.name, description: form.description })
      ElMessage.success('数据集已创建')
    }
    datasetDialog.value = false
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '保存失败')
  }
}

async function handleDeleteDataset(row) {
  await ElMessageBox.confirm(`确认删除数据集「${row.name}」？相关样本与任务将一并删除。`, '删除数据集', {
    type: 'warning',
  })
  try {
    await deleteDataset(row.id)
    ElMessage.success('数据集已删除')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '删除失败')
  }
}

async function openSamples(row) {
  sampleDataset.value = row
  try {
    const res = await listSamples(row.id)
    samples.value = res.items || []
    sampleVisible.value = true
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '样本加载失败')
  }
}

async function submitSample() {
  let groups
  try {
    groups = JSON.parse(sampleForm.evidence_groups || '[]')
  } catch {
    ElMessage.error('证据分组需为合法 JSON 数组')
    return
  }
  try {
    await addSample(sampleDataset.value.id, {
      id: sampleForm.id,
      question: sampleForm.question,
      category: sampleForm.category,
      evidence_groups: groups,
    })
    ElMessage.success('样本已添加')
    sampleForm.id = ''
    sampleForm.question = ''
    sampleForm.evidence_groups = '[]'
    await openSamples(sampleDataset.value)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '样本添加失败')
  }
}

function openAddSample() {
  sampleForm.id = `c${Date.now()}`
  sampleForm.question = ''
  sampleForm.category = 'fact'
  sampleForm.evidence_groups = '[]'
  addSampleVisible.value = true
}

async function submitImport() {
  let cases
  try {
    cases = JSON.parse(importText.value)
  } catch {
    ElMessage.error('导入内容需为合法 JSON')
    return
  }
  if (!Array.isArray(cases) || !cases.length) {
    ElMessage.error('导入内容需为非空数组')
    return
  }
  try {
    await importSamples(sampleDataset.value.id, { cases })
    ElMessage.success(`已导入 ${cases.length} 条样本`)
    importVisible.value = false
    importText.value = ''
    await openSamples(sampleDataset.value)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '导入失败')
  }
}

async function handleDeleteSample(sample) {
  await ElMessageBox.confirm('确认删除该样本？', '删除样本', { type: 'warning' })
  try {
    await deleteSample(sampleDataset.value.id, sample.id)
    ElMessage.success('样本已删除')
    await openSamples(sampleDataset.value)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '删除失败')
  }
}

async function runTask(dataset) {
  try {
    const task = await createTask(dataset.id, { name: `评估-${dataset.name}`, top_k: 12, rerank_top_n: 6 })
    await startTask(task.id)
    ElMessage.success('评估任务已启动')
    await load()
    openResult(task.id)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '任务创建失败')
  }
}

async function openResult(taskId) {
  currentTask.value = await getTask(taskId)
  resultVisible.value = true
  await pollResult(taskId)
}

async function pollResult(taskId) {
  stopPolling()
  pollTimer.value = setInterval(async () => {
    // 轮询必须自带错误处理：接口失败时若继续每 4 秒抛一次未捕获异常，
    // 定时器会永远停不下来，并且刷屏控制台。
    let fresh
    try {
      fresh = await getTask(taskId)
    } catch (err) {
      stopPolling()
      ElMessage.error(err.response?.data?.detail?.message || '任务状态查询失败，已停止轮询')
      return
    }
    currentTask.value = fresh
    if (['COMPLETED', 'FAILED', 'CANCELLED'].includes(fresh.status)) {
      stopPolling()
      if (fresh.status === 'COMPLETED') {
        try {
          results.value = await getTaskResults(taskId)
        } catch (err) {
          ElMessage.error(err.response?.data?.detail?.message || '结果加载失败')
        }
      }
    }
  }, 4000)
}

function stopPolling() {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
}

async function handleCancel(task) {
  await ElMessageBox.confirm('确认取消该评估任务？', '取消任务', { type: 'warning' })
  try {
    await cancelTask(task.id)
    ElMessage.success('任务已取消')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '取消失败')
  }
}

async function handleDeleteTask(task) {
  await ElMessageBox.confirm('确认删除该评估任务记录？', '删除任务', { type: 'warning' })
  try {
    await deleteTask(task.id)
    ElMessage.success('任务已删除')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '删除失败')
  }
}

onMounted(async () => {
  await loadCatalog()
  load()
})

// 切换路由后必须停止轮询，否则离开页面仍在请求后端。
onUnmounted(stopPolling)
</script>

<template>
  <div class="rs-stack">
    <div class="rs-card">
      <div class="rs-card__head">
        <span class="rs-card__title">评估数据集</span>
        <el-button type="primary" @click="openCreate">新建数据集</el-button>
      </div>
      <div class="rs-card__body rs-card__body--flush">
        <RsState
          :loading="loading"
          :error="error"
          :empty="!datasets.length"
          empty-title="暂无评估数据集"
          empty-desc="创建数据集并添加样本后即可运行评估任务"
          @retry="load"
        >
          <template #emptyAction>
            <el-button type="primary" @click="openCreate">新建数据集</el-button>
          </template>
          <div class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>名称</th>
                  <th>描述</th>
                  <th>样本数</th>
                  <th>创建时间</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in datasets" :key="row.id">
                  <td class="rs-text-strong">{{ row.name }}</td>
                  <td>{{ row.description || '—' }}</td>
                  <td>{{ row.case_count }}</td>
                  <td>{{ row.created_at }}</td>
                  <td>
                    <div class="rs-table__actions">
                      <el-button size="small" text type="primary" @click="openSamples(row)">样本</el-button>
                      <el-button size="small" text type="primary" @click="runTask(row)">运行评估</el-button>
                      <el-button size="small" text type="primary" @click="openEdit(row)">编辑</el-button>
                      <el-button size="small" text type="danger" @click="handleDeleteDataset(row)">删除</el-button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="rs-pagination">
            <span>共 {{ total }} 条</span>
            <el-pagination
              v-model:current-page="query.page"
              :page-size="query.page_size"
              :total="total"
              layout="prev, pager, next"
              @current-change="load"
            />
          </div>
        </RsState>
      </div>
    </div>

    <div class="rs-card">
      <div class="rs-card__head"><span class="rs-card__title">评估任务</span></div>
      <div class="rs-card__body rs-card__body--flush">
        <RsState :loading="loading" :empty="!tasks.length" empty-title="暂无评估任务">
          <div class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>名称</th>
                  <th>数据集</th>
                  <th>状态</th>
                  <th>进度</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="task in tasks" :key="task.id">
                  <td class="rs-text-strong">{{ task.name }}</td>
                  <td>{{ task.dataset_id }}</td>
                  <td><StatusTag :status="taskStatusTag(task.status)" /></td>
                  <td>{{ task.progress }} / {{ task.total_cases }}</td>
                  <td>
                    <div class="rs-table__actions">
                      <el-button size="small" text type="primary" @click="openResult(task.id)">结果</el-button>
                      <el-button
                        v-if="task.status === 'RUNNING' || task.status === 'PENDING'"
                        size="small"
                        text
                        type="warning"
                        @click="handleCancel(task)"
                      >
                        取消
                      </el-button>
                      <el-button size="small" text type="danger" @click="handleDeleteTask(task)">删除</el-button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </RsState>
      </div>
    </div>

    <div v-if="catalog" class="rs-card">
      <div class="rs-card__head"><span class="rs-card__title">指标目录</span></div>
      <div class="rs-card__body">
        <div class="rs-grid-2">
          <div>
            <div class="rs-text-muted" style="margin-bottom: 8px">本地确定性指标（无需 LLM）</div>
            <div class="rs-row rs-row--wrap">
              <el-tag v-for="name in catalog.local_deterministic" :key="name" effect="plain" style="margin: 0 6px 6px 0">
                {{ name }}
              </el-tag>
            </div>
          </div>
          <div>
            <div class="rs-row rs-row--between">
              <span class="rs-text-muted">需 LLM Judge 指标</span>
              <StatusTag :status="catalog.judge_status === 'BLOCKED' ? 'blocked' : 'not_configured'" />
            </div>
            <div class="rs-row rs-row--wrap" style="margin-top: 8px">
              <el-tag
                v-for="name in catalog.judge_required"
                :key="name"
                effect="plain"
                :type="catalog.judge_status === 'BLOCKED' ? 'warning' : 'info'"
                style="margin: 0 6px 6px 0"
              >
                {{ name }}
              </el-tag>
            </div>
          </div>
        </div>
      </div>
    </div>

    <el-dialog v-model="datasetDialog" :title="editingId ? '编辑数据集' : '新建数据集'" width="480px">
      <el-form label-width="80px">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" maxlength="120" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="datasetDialog = false">取消</el-button>
        <el-button type="primary" @click="submitDataset">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="sampleVisible" :title="`样本管理 - ${sampleDataset?.name || ''}`" width="720px">
      <div class="rs-stack">
        <div class="rs-row">
          <el-button type="primary" @click="openAddSample">添加样本</el-button>
          <el-button @click="importVisible = true">批量导入</el-button>
        </div>
        <RsState :empty="!samples.length" empty-title="暂无样本" empty-desc="添加或导入评估样本后即可运行任务">
          <div class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>问题</th>
                  <th>分类</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="sample in samples" :key="sample.id">
                  <td class="rs-mono">{{ sample.case_id }}</td>
                  <td style="max-width: 320px">{{ sample.question }}</td>
                  <td>{{ sample.category }}</td>
                  <td>
                    <el-button size="small" text type="danger" @click="handleDeleteSample(sample)">删除</el-button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </RsState>
      </div>
      <template #footer>
        <el-button @click="sampleVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="addSampleVisible" title="添加评估样本" width="560px">
      <el-form label-width="90px">
        <el-form-item label="样本 ID" required>
          <el-input v-model="sampleForm.id" maxlength="64" />
        </el-form-item>
        <el-form-item label="问题" required>
          <el-input v-model="sampleForm.question" type="textarea" :rows="3" maxlength="2000" />
        </el-form-item>
        <el-form-item label="分类">
          <el-input v-model="sampleForm.category" maxlength="32" />
        </el-form-item>
        <el-form-item label="证据分组">
          <el-input
            v-model="sampleForm.evidence_groups"
            type="textarea"
            :rows="3"
            placeholder="[[&quot;关键词A&quot;], [&quot;关键词B&quot;]]"
          />
          <div class="rs-text-muted" style="font-size: 12px; margin-top: 4px">
            需为合法 JSON 数组；可回答样本必须提供证据分组。
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addSampleVisible = false">取消</el-button>
        <el-button type="primary" @click="submitSample">添加</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importVisible" title="批量导入样本" width="560px">
      <el-input
        v-model="importText"
        type="textarea"
        :rows="10"
        placeholder="[{&quot;id&quot;:&quot;c1&quot;,&quot;question&quot;:&quot;示例问题&quot;,&quot;evidence_groups&quot;:[[&quot;关键词&quot;]]}]"
      />
      <template #footer>
        <el-button @click="importVisible = false">取消</el-button>
        <el-button type="primary" @click="submitImport">导入</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resultVisible" title="评估结果" width="760px">
      <div v-if="currentTask" class="rs-stack">
        <div class="rs-row rs-row--between">
          <span class="rs-text-strong">{{ currentTask.name }}</span>
          <StatusTag :status="taskStatusTag(currentTask.status)" />
        </div>
        <div v-if="currentTask.error" style="color: var(--rs-color-danger)">失败原因：{{ currentTask.error }}</div>
        <div v-if="results?.answer_quality_status === 'BLOCKED'" class="rs-card">
          <div class="rs-card__body">
            <el-alert type="warning" :closable="false" show-icon title="Judge 类指标 BLOCKED" description="缺少真实模型凭据，回答质量类指标未执行，不代表评估失败。" />
          </div>
        </div>
        <div v-if="metricsRows.length" class="rs-stats">
          <div v-for="row in metricsRows" :key="row.key" class="rs-stat">
            <div class="rs-stat__label rs-mono">{{ row.key }}</div>
            <div class="rs-stat__value" style="font-size: 18px">{{ row.value }}</div>
          </div>
        </div>
        <div v-if="results?.per_case?.length" class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">样本明细（{{ results.per_case.length }}）</span></div>
          <div class="rs-card__body rs-card__body--flush">
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>问题</th>
                    <th>召回</th>
                    <th>首次命中</th>
                    <th>延迟</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in results.per_case" :key="item.id">
                    <td class="rs-mono">{{ item.id }}</td>
                    <td style="max-width: 280px">{{ item.question }}</td>
                    <td>{{ item.returned ?? '—' }}</td>
                    <td>{{ item.first_relevant_rank ?? '—' }}</td>
                    <td>{{ item.latency_ms ?? '—' }} ms</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="resultVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>
