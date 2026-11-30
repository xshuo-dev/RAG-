<script setup>
/**
 * Knowledge Bases：知识库完整管理。
 * 支持搜索、创建、编辑、删除、详情、文档统计与索引状态。
 */
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  createKnowledgeBase,
  deleteKnowledgeBase,
  getKnowledgeBase,
  getKnowledgeBaseIndexStatus,
  getKnowledgeBaseStats,
  listKnowledgeBases,
  updateKnowledgeBase,
} from '@/api/knowledge'

const router = useRouter()

const loading = ref(false)
const error = ref('')
const items = ref([])
const total = ref(0)
const query = reactive({ search: '', page: 1, page_size: 20 })

const dialogVisible = ref(false)
const editingId = ref(null)
const form = reactive({ name: '', slug: '', description: '' })
const submitting = ref(false)

const detailVisible = ref(false)
const detail = ref(null)
const detailStats = ref(null)
const detailIndex = ref(null)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await listKnowledgeBases({
      search: query.search,
      page: query.page,
      page_size: query.page_size,
    })
    items.value = res.items || []
    total.value = res.total || 0
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '知识库加载失败'
  } finally {
    loading.value = false
  }
}

function search() {
  query.page = 1
  load()
}

function openCreate() {
  editingId.value = null
  form.name = ''
  form.slug = ''
  form.description = ''
  dialogVisible.value = true
}

function openEdit(row) {
  editingId.value = row.id
  form.name = row.name
  form.slug = row.slug
  form.description = row.description
  dialogVisible.value = true
}

async function submitForm() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写知识库名称')
    return
  }
  submitting.value = true
  try {
    if (editingId.value) {
      await updateKnowledgeBase(editingId.value, {
        name: form.name,
        description: form.description,
      })
      ElMessage.success('知识库已更新')
    } else {
      await createKnowledgeBase({
        name: form.name,
        slug: form.slug || undefined,
        description: form.description,
      })
      ElMessage.success('知识库已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '保存失败')
  } finally {
    submitting.value = false
  }
}

async function handleDelete(row) {
  await ElMessageBox.confirm(`确认删除知识库「${row.name}」？`, '删除知识库', { type: 'warning' })
  try {
    await deleteKnowledgeBase(row.id)
    ElMessage.success('知识库已删除')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '删除失败')
  }
}

async function openDetail(row) {
  try {
    detail.value = await getKnowledgeBase(row.id)
    detailStats.value = await getKnowledgeBaseStats(row.id)
    detailIndex.value = await getKnowledgeBaseIndexStatus(row.id)
    detailVisible.value = true
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '详情加载失败')
  }
}

function goDocuments(row) {
  router.push({ path: '/documents', query: { kb_id: row.id } })
}

onMounted(load)
</script>

<template>
  <div class="rs-stack">
    <div class="rs-card">
      <div class="rs-card__head">
        <span class="rs-card__title">知识库列表</span>
        <div class="rs-row">
          <el-input
            v-model="query.search"
            placeholder="搜索知识库名称"
            style="width: 220px"
            clearable
            @keyup.enter="search"
            @clear="search"
          />
          <el-button @click="search">搜索</el-button>
          <el-button type="primary" @click="openCreate">新建知识库</el-button>
        </div>
      </div>
      <div class="rs-card__body rs-card__body--flush">
        <RsState
          :loading="loading"
          :error="error"
          :empty="!items.length"
          empty-title="暂无知识库"
          empty-desc="创建第一个知识库以开始导入文档"
          @retry="load"
        >
          <template #emptyAction>
            <el-button type="primary" @click="openCreate">新建知识库</el-button>
          </template>
          <div class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>名称</th>
                  <th>标识</th>
                  <th>文档数</th>
                  <th>分块数</th>
                  <th>创建时间</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in items" :key="row.id">
                  <td class="rs-text-strong">{{ row.name }}</td>
                  <td class="rs-mono">{{ row.slug }}</td>
                  <td>{{ row.document_count }}</td>
                  <td>{{ row.chunk_count }}</td>
                  <td>{{ row.created_at }}</td>
                  <td>
                    <div class="rs-table__actions">
                      <el-button size="small" text type="primary" @click="goDocuments(row)">文档</el-button>
                      <el-button size="small" text type="primary" @click="openDetail(row)">详情</el-button>
                      <el-button size="small" text type="primary" @click="openEdit(row)">编辑</el-button>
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

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑知识库' : '新建知识库'" width="480px">
      <el-form label-width="90px">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" maxlength="120" show-word-limit />
        </el-form-item>
        <el-form-item label="标识">
          <el-input v-model="form.slug" placeholder="可选，留空自动生成" maxlength="80" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="detailVisible" title="知识库详情" width="560px">
      <div v-if="detail" class="rs-stack">
        <div class="rs-row rs-row--between">
          <span class="rs-text-strong">{{ detail.name }}</span>
          <StatusTag :status="detailIndex?.status || 'ready'" />
        </div>
        <div class="rs-row" style="gap: 32px">
          <span class="rs-text-muted">标识：<span class="rs-mono">{{ detail.slug }}</span></span>
          <span class="rs-text-muted">{{ detail.description || '无描述' }}</span>
        </div>
        <div class="rs-stats">
          <div class="rs-stat">
            <div class="rs-stat__label">文档数</div>
            <div class="rs-stat__value">{{ detailStats?.document_count ?? 0 }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">分块数</div>
            <div class="rs-stat__value">{{ detailStats?.chunk_count ?? 0 }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">就绪文档</div>
            <div class="rs-stat__value">{{ detailStats?.ready_documents ?? 0 }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">失败文档</div>
            <div class="rs-stat__value">{{ detailStats?.failed_documents ?? 0 }}</div>
          </div>
        </div>
        <div class="rs-row">
          <el-button type="primary" @click="detailVisible = false; goDocuments(detail)">
            管理文档
          </el-button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>
