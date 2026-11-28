<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Promotion, Search } from '@element-plus/icons-vue'
import { askAgent, searchRetrieval } from '@/api/retrieval'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

const mode = ref('search')
const query = ref('')
const topK = ref(6)
const running = ref(false)
const result = ref(null)

async function run() {
  const q = query.value.trim()
  if (!q || running.value) return
  running.value = true
  result.value = null
  try {
    if (mode.value === 'search') {
      result.value = await searchRetrieval({ query: q, top_k: topK.value })
    } else {
      result.value = await askAgent({ question: q, max_steps: 4 })
    }
  } catch {
    // 错误提示由 axios 拦截器统一处理
  } finally {
    running.value = false
  }
}
</script>

<template>
  <div class="admin-page">
    <header class="topbar">
      <div class="title">检索 / Agent 测试台</div>
      <div class="spacer" />
      <el-button text @click="router.push('/admin')">知识库管理</el-button>
      <el-button text @click="router.push('/chat')">返回问答</el-button>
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
        <el-radio-group v-model="mode">
          <el-radio-button value="search">混合检索</el-radio-button>
          <el-radio-button value="agent">Agent 问答</el-radio-button>
        </el-radio-group>

        <div class="query-row">
          <el-input
            v-model="query"
            class="query-input"
            type="textarea"
            :rows="3"
            placeholder="输入检索问题或 Agent 问题，例如：退换货流程涉及哪些系统"
            @keyup.ctrl.enter="run"
          />
          <el-input-number v-if="mode === 'search'" v-model="topK" :min="1" :max="50" class="topk" />
          <el-button type="primary" :icon="mode === 'search' ? Search : Promotion" :loading="running" @click="run">
            执行
          </el-button>
        </div>

        <el-alert
          v-if="result?.degraded"
          class="degraded-alert"
          type="warning"
          :closable="false"
          title="本次结果包含降级（degraded=true）"
          :description="(result.warnings || []).join('；') || '部分能力已降级，请检查模型凭据配置。'"
        />

        <template v-if="mode === 'search' && result">
          <div class="result-block">
            <div class="block-title">检索结果（{{ result.sources?.length || 0 }}）</div>
            <el-empty v-if="!result.sources?.length" description="无匹配来源" :image-size="70" />
            <div v-for="(s, i) in result.sources" :key="s.chunk_id || i" class="source-card">
              <div class="source-head">
                <span class="source-name">{{ s.filename }}</span>
                <span class="source-score">score {{ s.score }}</span>
              </div>
              <div class="source-meta">
                <el-tag size="small" type="info">{{ s.kind }}</el-tag>
                <span>版本 {{ s.version_id }}</span>
                <span v-if="s.page">页 {{ s.page }}</span>
                <span v-if="s.section">章节 {{ s.section }}</span>
              </div>
              <div class="source-text">{{ s.text }}</div>
            </div>
          </div>
          <el-collapse class="trace-collapse">
            <el-collapse-item title="查看 trace 详情">
              <pre class="trace-pre">{{ JSON.stringify(result.trace, null, 2) }}</pre>
            </el-collapse-item>
          </el-collapse>
        </template>

        <template v-if="mode === 'agent' && result">
          <div class="result-block">
            <div class="block-title">
              Agent 状态：<el-tag :type="result.status === 'PASS' ? 'success' : 'warning'" size="small">
                {{ result.status }}
              </el-tag>
              <span class="stop-reason">停止原因：{{ result.stop_reason }}</span>
              <span class="stop-reason">回答方式：{{ result.answer_mode }}</span>
            </div>
            <div class="answer-box">{{ result.answer }}</div>

            <div class="block-title">执行步骤（{{ result.steps?.length || 0 }}）</div>
            <el-empty v-if="!result.steps?.length" description="无步骤" :image-size="70" />
            <el-timeline v-else>
              <el-timeline-item
                v-for="s in result.steps"
                :key="s.step"
                :timestamp="`第 ${s.step} 步 · ${s.action}`"
                placement="top"
              >
                <pre class="step-pre">{{ JSON.stringify(s, null, 2) }}</pre>
              </el-timeline-item>
            </el-timeline>

            <div class="block-title">来源（{{ result.sources?.length || 0 }}）</div>
            <el-empty v-if="!result.sources?.length" description="无来源" :image-size="70" />
            <div v-for="(s, i) in result.sources" :key="s.chunk_id || i" class="source-card">
              <div class="source-head">
                <span class="source-name">{{ s.filename }}</span>
                <span class="source-score">score {{ s.score }}</span>
              </div>
              <div class="source-text">{{ s.text }}</div>
            </div>
          </div>
          <el-collapse class="trace-collapse">
            <el-collapse-item title="查看 trace 与证据详情">
              <pre class="trace-pre">{{ JSON.stringify({ trace: result.trace, evidence: result.evidence, citations: result.citations }, null, 2) }}</pre>
            </el-collapse-item>
          </el-collapse>
        </template>
      </el-card>
    </main>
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
  max-width: 900px;
  margin: 0 auto;
}
.query-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin: 16px 0;
}
.query-input {
  flex: 1;
}
.topk {
  width: 110px;
}
.degraded-alert {
  margin-bottom: 16px;
}
.result-block {
  margin-top: 8px;
}
.block-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 500;
  font-size: 14px;
  margin: 16px 0 10px;
}
.stop-reason {
  font-weight: 400;
  font-size: 13px;
  color: #606266;
}
.answer-box {
  padding: 14px;
  border-radius: 8px;
  background: #f5f7fa;
  white-space: pre-wrap;
  line-height: 1.7;
}
.source-card {
  padding: 12px;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  margin-bottom: 10px;
}
.source-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.source-name {
  font-weight: 500;
}
.source-score {
  font-size: 12px;
  color: #909399;
}
.source-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 12px;
  color: #909399;
  margin: 6px 0;
}
.source-text {
  font-size: 13px;
  color: #303133;
  line-height: 1.6;
  max-height: 96px;
  overflow: hidden;
}
.trace-collapse {
  margin-top: 16px;
}
.trace-pre,
.step-pre {
  margin: 0;
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
