<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { fetchUsers } from '@/api/auth'
import {
  fetchDocuments,
  uploadDocument,
  removeDocument,
  fetchDocumentVersions,
  addDocumentVersion,
  publishDocumentVersion,
  reindexDocument,
} from '@/api/documents'
import { fetchStats } from '@/api/stats'
import { fetchMetrics, fetchTraces, fetchAuditEvents } from '@/api/observability'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

const activeTab = ref('dashboard')
const users = ref([])
const docs = ref([])
const metrics = ref({})
const traces = ref([])
const auditEvents = ref([])
const loading = ref(false)
const uploading = ref(false)
const versionLoading = ref(false)
const reindexing = ref(null)

// 文档版本抽屉
const versionsDialog = ref(false)
const versionDocId = ref(null)
const versionDocName = ref('')
const versions = ref([])

// 文档分页与搜索
const searchKey = ref('')
const page = ref(1)
const pageSize = ref(10)
const total = ref(0)

// 统计概览
const stats = ref(null)

const ACCEPT = '.txt,.md,.pdf,.docx,.html,.htm'

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

async function loadDocs() {
  const data = await fetchDocuments({ search: searchKey.value, page: page.value, page_size: pageSize.value })
  docs.value = data.items
  total.value = data.total
}
async function loadUsers() {
  users.value = await fetchUsers()
}
async function loadStats() {
  stats.value = await fetchStats()
}

async function loadMetrics() {
  const data = await fetchMetrics()
  metrics.value = data.metrics || data
}

async function loadTraces() {
  const data = await fetchTraces(20)
  traces.value = data.items || []
}

async function loadAuditEvents() {
  const data = await fetchAuditEvents({ limit: 50 })
  auditEvents.value = data.items || data || []
}

async function loadObservability() {
  await Promise.all([loadMetrics(), loadTraces(), loadAuditEvents()])
}

function onSearch() {
  page.value = 1
  loadDocs()
}

function handlePageChange(p) {
  page.value = p
  loadDocs()
}

function handleSizeChange(s) {
  pageSize.value = s
  page.value = 1
  loadDocs()
}

onMounted(async () => {
  // 角色以服务端返回为准（/api/auth/me），防止本地 localStorage 被篡改绕过守卫
  try {
    await auth.refreshMe()
  } catch {
    // token 失效时由 axios 拦截器统一跳转登录页
    return
  }
  if (auth.role !== 'admin') {
    ElMessage.error('仅管理员可访问知识库管理')
    return router.push('/chat')
  }
  loading.value = true
  try {
    await Promise.all([loadDocs(), loadUsers(), loadStats(), loadObservability()])
  } finally {
    loading.value = false
  }
})

async function openVersions(row) {
  versionDocId.value = row.id
  versionDocName.value = row.filename
  versionsDialog.value = true
  await loadVersions(row.id)
}

async function loadVersions(id) {
  versionLoading.value = true
  try {
    versions.value = await fetchDocumentVersions(id)
  } finally {
    versionLoading.value = false
  }
}

async function handleAddVersion(options) {
  const doc = await addDocumentVersion(versionDocId.value, options.file)
  if (doc.status === 'failed') {
    ElMessage.warning(`版本处理失败：${doc.error || '未知错误'}`)
  } else {
    ElMessage.success(`《${doc.filename}》新版本已处理`)
  }
  await Promise.all([loadDocs(), loadStats()])
  await loadVersions(versionDocId.value)
}

async function handlePublishVersion(row) {
  await ElMessageBox.confirm(
    `确认将《${versionDocName.value}》切换到版本 ${row.version_number}？当前活动版本将被替换。`,
    '发布版本',
    { type: 'warning' },
  )
  await publishDocumentVersion(versionDocId.value, row.id)
  ElMessage.success(`已切换到版本 ${row.version_number}`)
  await Promise.all([loadDocs(), loadStats()])
  await loadVersions(versionDocId.value)
}

async function handleReindex(row) {
  await ElMessageBox.confirm(
    `确认重新索引《${row.filename}》？将重算向量并刷新索引。`,
    '重新索引',
    { type: 'warning' },
  )
  reindexing.value = row.id
  try {
    const doc = await reindexDocument(row.id)
    if (doc.status === 'failed') {
      ElMessage.warning(`重新索引失败：${doc.error || '未知错误'}`)
    } else {
      ElMessage.success('重新索引完成')
    }
    await Promise.all([loadDocs(), loadStats()])
  } finally {
    reindexing.value = null
  }
}

async function handleUpload(options) {
  uploading.value = true
  try {
    const doc = await uploadDocument(options.file)
    if (doc.status === 'failed') {
      ElMessage.warning(`处理失败：${doc.error || '未知错误'}`)
    } else {
      ElMessage.success(`《${doc.filename}》入库完成，共 ${doc.chunk_count} 个分块`)
    }
    await Promise.all([loadDocs(), loadStats()])
  } catch {
    // 错误提示由 axios 拦截器统一处理
  } finally {
    uploading.value = false
  }
}

function beforeUpload(file) {
  const ext = file.name.split('.').pop().toLowerCase()
  const allowed = ['txt', 'md', 'pdf', 'docx', 'html', 'htm']
  if (!allowed.includes(ext)) {
    ElMessage.warning('仅支持 txt / md / pdf / docx / html 格式')
    return false
  }
  return true
}

async function handleDelete(row) {
  await ElMessageBox.confirm(
    `确认删除《${row.filename}》？其向量数据将一并清除。`,
    '删除文档',
    { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
  )
  await removeDocument(row.id)
  ElMessage.success('文档已删除')
  await Promise.all([loadDocs(), loadStats()])
}
</script>

<template>
  <div class="admin-page">
    <header class="topbar">
      <div class="title">知识库管理</div>
      <div class="spacer" />
      <el-button text @click="router.push('/chat')">返回问答</el-button>
      <el-button text @click="router.push('/tools')">检索测试</el-button>
      <el-dropdown>
        <span class="user-chip">{{ auth.username }}</span>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item @click="auth.clearSession(); router.push('/login')">退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </header>

    <main class="admin-main">
      <el-card class="main-card">
        <el-tabs v-model="activeTab">
          <!-- 仪表盘 -->
          <el-tab-pane label="使用统计" name="dashboard">
            <div v-if="stats" class="stat-grid">
              <div class="stat-card">
                <div class="stat-num">{{ stats.document_count }}</div>
                <div class="stat-label">知识库文档</div>
              </div>
              <div class="stat-card">
                <div class="stat-num">{{ stats.user_count }}</div>
                <div class="stat-label">注册用户</div>
              </div>
              <div class="stat-card">
                <div class="stat-num">{{ stats.conversation_count }}</div>
                <div class="stat-label">会话总数</div>
              </div>
              <div class="stat-card">
                <div class="stat-num">{{ stats.message_count }}</div>
                <div class="stat-label">消息总数</div>
              </div>
              <div class="stat-card">
                <div class="stat-num">{{ stats.cached_count }}</div>
                <div class="stat-label">语义缓存命中</div>
              </div>
              <div class="stat-card highlight">
                <div class="stat-num">{{ stats.cache_hit_rate }}%</div>
                <div class="stat-label">缓存命中率</div>
              </div>
            </div>
            <el-empty v-else description="暂无统计数据" :image-size="80" />
          </el-tab-pane>

          <!-- 知识库文档 -->
          <el-tab-pane label="知识库文档" name="docs">
            <div class="toolbar">
              <el-upload
                :show-file-list="false"
                :http-request="handleUpload"
                :before-upload="beforeUpload"
                :accept="ACCEPT"
              >
                <el-button type="primary" :icon="UploadFilled" :loading="uploading">
                  上传文档
                </el-button>
              </el-upload>
              <el-input
                v-model="searchKey"
                class="search-input"
                placeholder="按文件名搜索"
                clearable
                @keyup.enter="onSearch"
                @clear="onSearch"
              />
              <el-button @click="onSearch">搜索</el-button>
              <el-button @click="loadDocs">刷新</el-button>
              <span class="hint">支持 txt / md / pdf / docx / html</span>
            </div>

            <el-table v-loading="loading" :data="docs" size="default">
              <el-table-column prop="id" label="ID" width="60" />
              <el-table-column prop="filename" label="文件名" min-width="200" show-overflow-tooltip />
              <el-table-column label="类型" width="80">
                <template #default="{ row }">
                  <el-tag size="small" type="info">{{ row.file_type }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="大小" width="100">
                <template #default="{ row }">{{ formatSize(row.size) }}</template>
              </el-table-column>
              <el-table-column prop="chunk_count" label="分块数" width="80" />
              <el-table-column label="状态" width="90">
                <template #default="{ row }">
                  <el-tag :type="row.status === 'ready' ? 'success' : 'danger'" size="small">
                    {{ row.status === 'ready' ? '就绪' : '失败' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="created_at" label="上传时间" width="160" />
              <el-table-column label="操作" width="90" fixed="right">
                <template #default="{ row }">
                  <el-button link type="primary" @click="openVersions(row)">版本</el-button>
                  <el-button link type="warning" :loading="reindexing === row.id" @click="handleReindex(row)">
                    重建
                  </el-button>
                  <el-button link type="danger" @click="handleDelete(row)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>

            <div class="pager">
              <el-pagination
                :current-page="page"
                :page-size="pageSize"
                :page-sizes="[10, 20, 50]"
                :total="total"
                layout="total, sizes, prev, pager, next, jumper"
                @current-change="handlePageChange"
                @size-change="handleSizeChange"
              />
            </div>
          </el-tab-pane>

          <!-- 注册用户 -->
          <el-tab-pane :label="`注册用户（${users.length}）`" name="users">
            <el-table v-loading="loading" :data="users" size="default">
              <el-table-column prop="id" label="ID" width="60" />
              <el-table-column prop="username" label="用户名" />
              <el-table-column label="角色" width="100">
                <template #default="{ row }">
                  <el-tag :type="row.role === 'admin' ? 'warning' : 'info'" size="small">
                    {{ row.role }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="created_at" label="注册时间" width="180" />
            </el-table>
          </el-tab-pane>

          <!-- 可观测性：指标 -->
          <el-tab-pane :label="`监控指标（${metrics.counters?.length || 0}）`" name="metrics">
            <el-table :data="metrics.counters || []" size="default" max-height="360">
              <el-table-column prop="name" label="指标" min-width="220" />
              <el-table-column label="标签" min-width="240">
                <template #default="{ row }">
                  <span class="labels">{{ JSON.stringify(row.labels) }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="value" label="值" width="120" />
            </el-table>
            <el-empty v-if="!metrics.counters?.length" description="暂无指标" :image-size="80" />
          </el-tab-pane>

          <!-- 可观测性：Trace -->
          <el-tab-pane :label="`请求追踪（${traces.length}）`" name="traces">
            <el-table :data="traces" size="default" max-height="360">
              <el-table-column prop="trace_id" label="Trace ID" min-width="240" show-overflow-tooltip />
              <el-table-column prop="request_id" label="Request ID" min-width="180" show-overflow-tooltip />
              <el-table-column prop="span_count" label="Spans" width="80" />
              <el-table-column label="耗时(ms)" width="110">
                <template #default="{ row }">{{ row.duration_ms ?? '-' }}</template>
              </el-table-column>
            </el-table>
            <el-empty v-if="!traces.length" description="暂无追踪记录" :image-size="80" />
          </el-tab-pane>

          <!-- 可观测性：审计 -->
          <el-tab-pane :label="`审计日志（${auditEvents.length}）`" name="audit">
            <el-table :data="auditEvents" size="default" max-height="360">
              <el-table-column prop="created_at" label="时间" width="180" />
              <el-table-column prop="action" label="操作" width="180" />
              <el-table-column prop="resource_type" label="资源" width="120" />
              <el-table-column prop="result" label="结果" width="90">
                <template #default="{ row }">
                  <el-tag :type="row.result === 'success' ? 'success' : 'danger'" size="small">
                    {{ row.result }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="client_ip" label="来源 IP" width="140" />
            </el-table>
            <el-empty v-if="!auditEvents.length" description="暂无审计记录" :image-size="80" />
          </el-tab-pane>
        </el-tabs>
      </el-card>
    </main>

    <!-- 文档版本抽屉 -->
    <el-dialog v-model="versionsDialog" :title="`文档版本 - ${versionDocName}`" width="760px">
      <el-upload
        :show-file-list="false"
        :http-request="handleAddVersion"
        :before-upload="beforeUpload"
        :accept="ACCEPT"
      >
        <el-button type="primary" :icon="UploadFilled">上传新版本</el-button>
      </el-upload>
      <el-table v-loading="versionLoading" :data="versions" size="default" class="version-table">
        <el-table-column prop="version_number" label="版本" width="80" />
        <el-table-column prop="status" label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.active ? 'success' : (row.status === 'ready' ? 'info' : 'danger')" size="small">
              {{ row.active ? '当前' : row.status === 'ready' ? '就绪' : row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="filename" label="文件名" min-width="160" show-overflow-tooltip />
        <el-table-column prop="char_count" label="字符数" width="100" />
        <el-table-column prop="quality_score" label="质量分" width="100" />
        <el-table-column prop="created_at" label="创建时间" width="150" />
        <el-table-column label="操作" width="110">
          <template #default="{ row }">
            <el-button link type="primary" :disabled="row.active" @click="handlePublishVersion(row)">
              设为当前
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<style scoped>
.admin-page {
  height: 100vh;
  display: flex;
  flex-direction: column;
}
.topbar {
  height: 56px;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 20px;
  border-bottom: 1px solid #e4e7ed;
  background: #fff;
}
.title {
  font-weight: 500;
  font-size: 15px;
}
.spacer {
  flex: 1;
}
.user-chip {
  cursor: pointer;
  font-size: 14px;
}
.admin-main {
  flex: 1;
  overflow: auto;
  padding: 20px;
  background: #f5f7fa;
}
.main-card {
  max-width: 1000px;
  margin: 0 auto;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}
.search-input {
  width: 220px;
}
.hint {
  font-size: 12px;
  color: #909399;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  padding: 8px 0;
}
.stat-card {
  padding: 20px;
  border-radius: 8px;
  background: #f5f7fa;
  text-align: center;
}
.stat-card.highlight {
  background: #ecf5ff;
}
.labels {
  font-family: monospace;
  font-size: 12px;
  color: #606266;
}
.version-table {
  margin-top: 16px;
}
.stat-num {
  font-size: 28px;
  font-weight: 600;
  color: #303133;
}
.stat-card.highlight .stat-num {
  color: #409eff;
}
.stat-label {
  margin-top: 6px;
  font-size: 13px;
  color: #909399;
}
</style>
