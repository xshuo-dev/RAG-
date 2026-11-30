<script setup>
/**
 * Chunk Explorer：查看真实索引分块。
 * 支持按知识库、文档筛选，关键词搜索，原文预览与元数据查看。
 */
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import RsState from '@/components/RsState.vue'
import { getChunkMetadata, listChunks } from '@/api/chunks'
import { listKnowledgeBases } from '@/api/knowledge'

const loading = ref(false)
const error = ref('')
const items = ref([])
const total = ref(0)
const query = reactive({ kb_id: null, document_id: null, search: '', page: 1, page_size: 20 })

const kbOptions = ref([])
const selectedChunk = ref(null)
const metaVisible = ref(false)
const meta = ref(null)

async function loadKbs() {
  try {
    const res = await listKnowledgeBases({ page: 1, page_size: 100 })
    kbOptions.value = res.items || []
  } catch {
    kbOptions.value = []
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const params = { search: query.search, page: query.page, page_size: query.page_size }
    if (query.kb_id) params.kb_id = query.kb_id
    if (query.document_id) params.document_id = query.document_id
    const res = await listChunks(params)
    items.value = res.items || []
    total.value = res.total || 0
    if (!items.value.length) selectedChunk.value = null
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '分块加载失败'
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  query.page = 1
  load()
}

async function showMeta(row) {
  try {
    meta.value = await getChunkMetadata(row.chunk_id)
    selectedChunk.value = row
    metaVisible.value = true
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || '元数据加载失败')
  }
}

function previewText(text) {
  return text && text.length > 160 ? `${text.slice(0, 160)}…` : text
}

onMounted(async () => {
  await loadKbs()
  load()
})
</script>

<template>
  <div class="rs-stack">
    <div class="rs-card">
      <div class="rs-card__head">
        <span class="rs-card__title">分块列表</span>
        <div class="rs-row rs-row--wrap">
          <el-select
            v-model="query.kb_id"
            placeholder="全部知识库"
            style="width: 200px"
            clearable
            @change="applyFilters"
          >
            <el-option v-for="kb in kbOptions" :key="kb.id" :label="kb.name" :value="kb.id" />
          </el-select>
          <el-input
            v-model.number="query.document_id"
            placeholder="文档 ID"
            style="width: 130px"
            clearable
            @change="applyFilters"
          />
          <el-input
            v-model="query.search"
            placeholder="关键词过滤"
            style="width: 200px"
            clearable
            @keyup.enter="applyFilters"
            @clear="applyFilters"
          />
          <el-button @click="applyFilters">筛选</el-button>
        </div>
      </div>
      <div class="rs-card__body rs-card__body--flush">
        <RsState
          :loading="loading"
          :error="error"
          :empty="!items.length"
          empty-title="暂无分块"
          empty-desc="文档完成解析与索引后，分块会在此展示"
          @retry="load"
        >
          <div class="rs-table-wrap">
            <table class="rs-table">
              <thead>
                <tr>
                  <th>序号</th>
                  <th>分块内容</th>
                  <th>文档 ID</th>
                  <th>知识库</th>
                  <th>字符数</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in items" :key="row.chunk_id">
                  <td>{{ row.ordinal }}</td>
                  <td style="max-width: 420px">{{ previewText(row.text) }}</td>
                  <td>{{ row.document_id }}</td>
                  <td>{{ row.kb_id }}</td>
                  <td>{{ row.char_count }}</td>
                  <td>
                    <el-button size="small" text type="primary" @click="showMeta(row)">查看元数据</el-button>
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

    <el-dialog v-model="metaVisible" title="分块详情" width="640px">
      <div v-if="selectedChunk" class="rs-stack">
        <div class="rs-row rs-row--between">
          <span class="rs-text-strong">分块 {{ selectedChunk.ordinal }}</span>
          <el-tag size="small" effect="plain">{{ selectedChunk.kind }}</el-tag>
        </div>
        <div class="rs-pre">{{ selectedChunk.text }}</div>
        <div v-if="meta" class="rs-grid-2">
          <div class="rs-stat">
            <div class="rs-stat__label">序号</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ meta.ordinal }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">页码</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ meta.page }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">章节</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ meta.section || '—' }}</div>
          </div>
          <div class="rs-stat">
            <div class="rs-stat__label">字符数</div>
            <div class="rs-stat__value" style="font-size: 16px">{{ meta.char_count }}</div>
          </div>
        </div>
        <div v-if="meta?.metadata && Object.keys(meta.metadata).length" class="rs-card">
          <div class="rs-card__head"><span class="rs-card__title">附加元数据</span></div>
          <div class="rs-card__body">
            <div class="rs-pre">{{ JSON.stringify(meta.metadata, null, 2) }}</div>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>
