<script setup>
/**
 * Documents：文档上传、列表、搜索、处理状态、重试解析与重试索引、删除。
 * 状态全部来自后端真实任务结果，不显示未完成任务为已完成。
 */
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  fetchDocumentDetail,
  fetchDocumentProcessing,
  fetchDocuments,
  removeDocument,
  reindexDocument,
  retryParseDocument,
  uploadDocument,
} from '@/api/documents'
const loading = ref(false)
const error = ref('')
const items = ref([])
const total = ref(0)
const route = useRoute()
const query = reactive({ search: '', page: 1, page_size: 20, kb_id: null })

const uploadVisible = ref(false)
const uploadFile = ref(null)
const uploading = ref(false)
const uploadProgress = ref(false)

const detailVisible = ref(false)
const detail = ref(null)
const processing = ref(null)
const pollTimer = ref(null)

function formatSize(bytes) {
  const value = Number(bytes || 0)
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(2)} MB`
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await fetchDocuments({
      search: query.search,
      page: query.page,
      page_size: query.page_size,
    })
    items.value = res.items || []
    total.value = res.total || 0
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '文档加载失败'
  } finally {
    loading.value = false
  }
}

function search() {
  query.page = 1
  load()
}

function onFileChange(file) {
  uploadFile.value = file.raw
  return false
}

async function submitUpload() {
  if (!uploadFile.value) {
    ElMessage.warning('请选择文件')
    return
  }
  uploading.value = true
  uploadProgress.value = true
  try {
    const doc = await uploadDocument(uploadFile.value, query.kb_id)
    ElMessage.success(`文档已上传：${doc.filename}`)
    uploadVisible.value = false
    uploadFile.value = null
    await load()
    openDetail(doc.id)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || err.message || '上传失败')
  } finally {
    uploading.value = false
    uploadProgress.value = false
  }
}

async function handleRetryParse(row) {
  try {
    await retryParseDocument(row.id)
    ElMessage.success('已重新触发解析')
    await load()
    await openDetail(row.id)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '重试解析失败')
  }
}

async function handleReindex(row) {
  await ElMessageBox.confirm('确认重新建立该文档的向量索引？', '重试索引', { type: 'warning' })
  try {
    await reindexDocument(row.id)
    ElMessage.success('索引重建已触发')
    await load()
    await openDetail(row.id)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '重试索引失败')
  }
}

async function handleDelete(row) {
  await ElMessageBox.confirm(`确认删除文档「${row.filename}」？该操作会同步清理向量数据。`, '删除文档', {
    type: 'warning',
  })
  try {
    await removeDocument(row.id)
    ElMessage.success('文档已删除')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '删除失败')
  }
}

async function openDetail(id) {
  try {
    detail.value = await fetchDocumentDetail(id)
    processing.value = await fetchDocumentProcessing(id)
    detailVisible.value = true
    startPolling(id)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '详情加载失败')
  }
}

function startPolling(id) {
  stopPolling()
  pollTimer.value = setInterval(async () => {
    try {
      const fresh = await fetchDocumentProcessing(id)
      processing.value = fresh
      if (['ready', 'failed', 'partial'].includes(fresh.status)) {
        stopPolling()
      }
    } catch {
      stopPolling()
    }
  }, 4000)
}

function stopPolling() {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
}

onMounted(async () => {
  if (route.query.kb_id) query.kb_id = Number(route.query.kb_id) || null
  load()
})

onUnmounted(stopPolling)
</script>

<template>
  <div class="rs-stack">
    <div class="rs-card">
      <div class="rs-card__head">
        <span class="rs-card__title">文档列表</span>
        <div class="rs-row">
          <el-input
            v-model="query.search"
            placeholder="按文件名搜索"
            style="width: 220px"
            clearable
            @keyup.enter="search"
            @clear="search"
          />
          <el-button @click="search">搜索</el-button>
          <el-button type="primary" @click="uploadVisible = true">上传文档</el-button>
        </div>
      </div>
      <div class="rs-card__body rs-card__body--flush">
        <RsState
          :loading="loading"
          :error="error"
          :empty="!items.length"
          empty-title="暂无文档"
          empty-desc="上传文档后将自动进入解析、切块与索引流程"
          @retry="load"
        >
          <template #emptyAction>
            <el-button type="primary" @click="uploadVisible = true">上传文档</el-button>
          </template>
          <div class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>文件名</th>
                  <th>类型</th>
                  <th>大小</th>
                  <th>分块数</th>
                  <th>状态</th>
                  <th>更新时间</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in items" :key="row.id">
                  <td class="rs-text-strong">{{ row.filename }}</td>
                  <td>{{ row.file_type }}</td>
                  <td>{{ formatSize(row.size) }}</td>
                  <td>{{ row.chunk_count }}</td>
                  <td><StatusTag :status="row.status" /></td>
                  <td>{{ row.updated_at || row.created_at }}</td>
                  <td>
                    <div class="rs-table__actions">
                      <el-button size="small" text type="primary" @click="openDetail(row.id)">状态</el-button>
                      <el-button
                        v-if="row.status === 'failed'"
                        size="small"
                        text
                        type="warning"
                        @click="handleRetryParse(row)"
                      >
                        重试解析
                      </el-button>
                      <el-button size="small" text type="primary" @click="handleReindex(row)">重试索引</el-button>
                      <el-button size="small" text type="danger" @click="handleDelete(row)">删除</el-button>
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

    <el-dialog v-model="uploadVisible" title="上传文档" width="520px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="上传后自动执行解析、切块与向量化"
        description="仅支持后端允许的文档类型，超限或解析失败会给出明确提示。"
        style="margin-bottom: 16px"
      />
      <el-upload
        :auto-upload="false"
        :limit="1"
        accept=".txt,.md,.pdf,.docx,.html,.htm"
        :on-change="onFileChange"
        :file-list="[]"
      >
        <el-button type="primary" plain>选择文件</el-button>
      </el-upload>
      <div v-if="uploadFile" class="rs-row" style="margin-top: 12px">
        <span class="rs-text-strong">{{ uploadFile.name }}</span>
        <span class="rs-text-muted">{{ formatSize(uploadFile.size) }}</span>
      </div>
      <template #footer>
        <el-button @click="uploadVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploading" @click="submitUpload">上传</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="detailVisible" title="文档处理详情" width="600px">
      <div v-if="detail" class="rs-stack">
        <div class="rs-row rs-row--between">
          <span class="rs-text-strong">{{ detail.filename }}</span>
          <StatusTag :status="detail.status" />
        </div>
        <div class="rs-grid-2">
          <div class="rs-stat">
            <div class="rs-stat__label">文件大小</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ formatSize(detail.size) }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">分块数量</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ detail.chunk_count }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">解析器</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ detail.parser || '默认' }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">页数</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ detail.page_count }}</div>
          </div>
        </div>
        <div v-if="processing" class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">处理流水线</span></div>
          <div class="rs-card__body">
            <div class="rs-row rs-row--between" style="padding: 8px 0">
              <span>文档状态</span><StatusTag :status="processing.status" />
            </div>
            <div class="rs-row rs-row--between" style="padding: 8px 0">
              <span>解析状态</span><StatusTag :status="processing.parser_status" />
            </div>
            <div class="rs-row rs-row--between" style="padding: 8px 0">
              <span>索引状态</span><StatusTag :status="processing.index_status" />
            </div>
            <div v-if="processing.error" class="rs-row" style="padding: 8px 0; color: var(--rs-color-danger)">
              失败原因：{{ processing.error }}
            </div>
            <div v-if="processing.warnings?.length" style="padding: 8px 0">
              <div class="rs-text-muted">警告：</div>
              <div v-for="warning in processing.warnings" :key="warning" class="rs-text-muted">
                · {{ warning }}
              </div>
            </div>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
        <el-button
          v-if="detail && detail.status === 'failed'"
          type="warning"
          @click="handleRetryParse(detail)"
        >
          重试解析
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>
