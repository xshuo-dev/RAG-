<script setup>
/**
 * Settings：检索参数、分块配置、模型配置、Graph RAG、个人设置、
 * 系统信息、安全状态与备份管理。
 * 所有改动通过真实后端接口保存；恢复默认需二次确认；不展示任何密钥明文。
 */
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import RsState from '@/components/RsState.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  getAllSettings,
  getServerInfo,
  getSecurityInfo,
  getUserSettings,
  updateGroupSettings,
  resetGroupSettings,
  updateUserSettings,
  resetUserSettings,
} from '@/api/settings'
import {
  listBackups,
  createBackup,
  verifyBackup,
  restorePrecheck,
  restoreBackup,
  downloadBackup,
  deleteBackup,
} from '@/api/backup'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const isAdmin = computed(() => auth.role === 'admin')

const loading = ref(false)
const error = ref('')

const groups = ref({})
const server = ref(null)
const security = ref(null)
const userItems = ref([])

const savingGroup = ref('')
const resettingGroup = ref('')
const savingUser = ref(false)

const GROUP_META = [
  { key: 'retrieval', title: '检索参数', desc: '混合检索、重排与召回相关参数，多数即时生效。' },
  { key: 'chunk', title: '分块配置', desc: '分块策略与大小，变更后需重新索引才能对新文档生效。' },
  { key: 'model', title: '模型配置', desc: '模型相关默认参数，密钥请在环境变量中配置，不在此处展示。' },
  { key: 'graph', title: 'Graph RAG', desc: '图谱抽取与社区摘要参数，Graph RAG 为可选模块。' },
]

const drafts = ref({})

function isBool(item) {
  return item.type === 'bool'
}

function isNumber(item) {
  return item.type === 'int' || item.type === 'float'
}

function setDraft(group, key, value) {
  if (!drafts.value[group]) {
    drafts.value[group] = {}
  }
  drafts.value[group][key] = value
}

function draftFor(group, key) {
  return drafts.value[group]?.[key]
}

function initDrafts() {
  const next = {}
  for (const meta of GROUP_META) {
    const items = groups.value[meta.key] || []
    next[meta.key] = Object.fromEntries(items.map((item) => [item.key, item.value]))
  }
  next.user = Object.fromEntries(userItems.value.map((item) => [item.key, item.value]))
  drafts.value = next
}

function groupItems(group) {
  return groups.value[group] || []
}

function isDirty(group) {
  const items = groupItems(group)
  return items.some((item) => draftFor(group, item.key) !== item.value)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [settingsRes, userRes] = await Promise.all([getAllSettings(), getUserSettings()])
    groups.value = settingsRes.groups || {}
    userItems.value = userRes.items || []
    if (isAdmin.value) {
      const [serverRes, securityRes] = await Promise.all([getServerInfo(), getSecurityInfo()])
      server.value = serverRes
      security.value = securityRes
    }
    initDrafts()
  } catch (err) {
    error.value = err.response?.data?.detail?.message || err.message || '设置加载失败'
  } finally {
    loading.value = false
  }
}

async function saveGroup(meta) {
  const items = groupItems(meta.key)
  const changes = {}
  for (const item of items) {
    const value = draftFor(meta.key, item.key)
    if (value !== item.value) {
      changes[item.key] = value
    }
  }
  if (!Object.keys(changes).length) {
    ElMessage.info('没有需要保存的修改')
    return
  }
  savingGroup.value = meta.key
  try {
    await updateGroupSettings(meta.key, changes)
    ElMessage.success(`${meta.title}已保存`)
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '保存失败')
  } finally {
    savingGroup.value = ''
  }
}

async function resetGroup(meta) {
  try {
    await ElMessageBox.confirm(
      `确认将${meta.title}恢复为默认值？该操作会覆盖当前自定义配置。`,
      '恢复默认值',
      { type: 'warning', confirmButtonText: '确认恢复', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  resettingGroup.value = meta.key
  try {
    await resetGroupSettings(meta.key)
    ElMessage.success(`${meta.title}已恢复默认值`)
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '恢复默认失败')
  } finally {
    resettingGroup.value = ''
  }
}

async function saveUser() {
  const changes = {}
  for (const item of userItems.value) {
    const value = draftFor('user', item.key)
    if (value !== item.value) {
      changes[item.key] = value
    }
  }
  if (!Object.keys(changes).length) {
    ElMessage.info('没有需要保存的修改')
    return
  }
  savingUser.value = true
  try {
    await updateUserSettings(changes)
    ElMessage.success('个人设置已保存')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '保存失败')
  } finally {
    savingUser.value = false
  }
}

async function resetUser() {
  try {
    await ElMessageBox.confirm('确认将个人设置恢复为默认值？', '恢复默认值', {
      type: 'warning',
      confirmButtonText: '确认恢复',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await resetUserSettings()
    ElMessage.success('个人设置已恢复默认值')
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '恢复默认失败')
  }
}

/* ---------------- 备份管理 ---------------- */

const backups = ref([])
const backupLoading = ref(false)
const backupError = ref('')
const creatingBackup = ref(false)
const restoringId = ref(null)
const precheckResult = ref(null)

async function loadBackups() {
  backupLoading.value = true
  backupError.value = ''
  try {
    const res = await listBackups()
    backups.value = res.items || []
  } catch (err) {
    backupError.value = err.response?.data?.detail?.message || err.message || '备份列表加载失败'
  } finally {
    backupLoading.value = false
  }
}

function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) {
    return '—'
  }
  if (bytes < 1024) {
    return `${bytes} B`
  }
  const units = ['KB', 'MB', 'GB']
  let value = bytes / 1024
  let idx = 0
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024
    idx += 1
  }
  return `${value.toFixed(1)} ${units[idx]}`
}

async function createBackupNow() {
  try {
    await ElMessageBox.confirm(
      '确认立即创建一份包含 SQLite 与配置文件的备份？',
      '新建备份',
      { type: 'warning', confirmButtonText: '创建', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  creatingBackup.value = true
  try {
    await createBackup()
    ElMessage.success('备份已创建')
    precheckResult.value = null
    await loadBackups()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '创建备份失败')
  } finally {
    creatingBackup.value = false
  }
}

async function verifyBackupNow(row) {
  try {
    const res = await verifyBackup(row.id)
    const ok = res.status === 'verified'
    ElMessage[ok ? 'success' : 'warning'](
      `备份「${row.name}」校验${ok ? '通过' : '未通过'}，检查文件 ${res.files_checked} 个`,
    )
    await loadBackups()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '备份校验失败')
  }
}

async function runPrecheck(row) {
  try {
    const res = await restorePrecheck(row.id)
    precheckResult.value = { id: row.id, name: row.name, ...res }
    if (res.restore_blocked) {
      ElMessage.warning(`恢复预检未通过：${res.warning}`)
    } else {
      ElMessage.success('恢复预检通过，可执行恢复')
    }
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '恢复预检失败')
  }
}

async function restoreBackupNow(row) {
  try {
    await ElMessageBox.confirm(
      `确认从备份「${row.name}」恢复？恢复会替换现有配置，并自动创建回滚备份。`,
      '确认恢复',
      { type: 'warning', confirmButtonText: '确认恢复', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  restoringId.value = row.id
  try {
    const res = await restoreBackup(row.id)
    ElMessage.success(`备份「${row.name}」恢复完成，回滚备份 ID ${res.rollback_backup_id}`)
    precheckResult.value = null
    await loadBackups()
    await load()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '恢复失败')
  } finally {
    restoringId.value = null
  }
}

async function downloadBackupNow(row) {
  try {
    const blob = await downloadBackup(row.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${row.name || 'backup'}.tar.gz`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '备份下载失败')
  }
}

async function deleteBackupNow(row) {
  try {
    await ElMessageBox.confirm(`确认删除备份「${row.name}」？删除后不可恢复。`, '删除备份', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await deleteBackup(row.id)
    ElMessage.success('备份已删除')
    await loadBackups()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail?.message || err.message || '删除备份失败')
  }
}

onMounted(() => {
  load()
  if (isAdmin.value) loadBackups()
})
</script>

<template>
  <div class="rs-stack">
    <RsState :loading="loading" :error="error" loading-text="正在加载设置…" @retry="load">
      <el-alert
        v-if="!isAdmin"
        type="info"
        :closable="false"
        show-icon
        title="全局配置为只读，仅管理员可修改；个人设置仍可编辑。"
      />
      <!-- 系统信息 -->
      <div v-if="isAdmin" class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">系统信息</span>
          <el-text type="info" size="small">运行环境与存储位置</el-text>
        </div>
        <div class="rs-card__body">
          <div v-if="server" class="rs-grid">
            <div><span class="rs-text-muted">应用</span><span class="rs-text-strong">{{ server.app_name }}</span></div>
            <div><span class="rs-text-muted">版本</span><span class="rs-mono">{{ server.app_version }}</span></div>
            <div><span class="rs-text-muted">环境</span><span class="rs-mono">{{ server.app_env }}</span></div>
            <div><span class="rs-text-muted">监听</span><span class="rs-mono">{{ server.app_host }}:{{ server.app_port }}</span></div>
            <div><span class="rs-text-muted">日志级别</span><span class="rs-mono">{{ server.log_level }}</span></div>
            <div><span class="rs-text-muted">向量集合</span><span class="rs-mono">{{ server.index_collection }}</span></div>
            <div><span class="rs-text-muted">SQLite</span><span class="rs-mono">{{ server.sqlite_path }}</span></div>
            <div><span class="rs-text-muted">Milvus 目录</span><span class="rs-mono">{{ server.milvus_db_path }}</span></div>
            <div><span class="rs-text-muted">上传目录</span><span class="rs-mono">{{ server.upload_dir }}</span></div>
            <div><span class="rs-text-muted">备份目录</span><span class="rs-mono">{{ server.backup_dir }}</span></div>
            <div>
              <span class="rs-text-muted">上传上限</span>
              <span class="rs-mono">{{ formatBytes(server.max_upload_bytes) }}</span>
            </div>
            <div>
              <span class="rs-text-muted">允许扩展名</span>
              <span class="rs-mono">{{ (server.allowed_extensions || []).join(', ') || '—' }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 安全状态 -->
      <div v-if="isAdmin" class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">安全状态</span>
          <el-text type="info" size="small">仅展示配置状态，不展示密钥明文</el-text>
        </div>
        <div class="rs-card__body">
          <div v-if="security" class="rs-grid">
            <div>
              <span class="rs-text-muted">JWT 密钥</span>
              <StatusTag :status="security.jwt_secret_configured ? 'PASS' : 'FAIL'" />
            </div>
            <div>
              <span class="rs-text-muted">JWT 密钥强度</span>
              <StatusTag :status="security.jwt_secret_length_ok ? 'PASS' : 'FAIL'" />
            </div>
            <div><span class="rs-text-muted">JWT 有效期</span><span class="rs-mono">{{ security.jwt_expire_minutes }} 分钟</span></div>
            <div><span class="rs-text-muted">管理员账号</span><span class="rs-mono">{{ security.admin_username }}</span></div>
            <div>
              <span class="rs-text-muted">自动引导管理员</span>
              <StatusTag :status="security.auto_bootstrap_admin ? 'PASS' : 'PARTIAL'" />
            </div>
            <div><span class="rs-text-muted">CORS 来源数</span><span class="rs-mono">{{ security.cors_origin_count }}</span></div>
            <div>
              <span class="rs-text-muted">DashScope 凭据</span>
              <StatusTag :status="security.dashscope_api_key_configured ? 'PASS' : 'BLOCKED'" />
            </div>
            <div>
              <span class="rs-text-muted">敏感环境变量可写</span>
              <StatusTag :status="security.sensitive_env_writable ? 'PARTIAL' : 'PASS'" />
            </div>
          </div>
          <el-alert
            v-if="security"
            type="info"
            :closable="false"
            show-icon
            class="rs-stack"
            title="安全说明"
            :description="security.note"
          />
        </div>
      </div>

      <!-- 分组设置 -->
      <div v-for="meta in GROUP_META" :key="meta.key" class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">{{ meta.title }}</span>
          <div class="rs-row">
            <el-text type="info" size="small">{{ meta.desc }}</el-text>
            <el-button
              v-if="isAdmin"
              size="small"
              :loading="resettingGroup === meta.key"
              @click="resetGroup(meta)"
            >
              恢复默认
            </el-button>
            <el-button
              v-if="isAdmin"
              type="primary"
              size="small"
              :disabled="!isDirty(meta.key)"
              :loading="savingGroup === meta.key"
              @click="saveGroup(meta)"
            >
              保存
            </el-button>
          </div>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState :empty="!groupItems(meta.key).length" empty-title="暂无该分组配置">
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th style="width: 180px">参数键</th>
                    <th>说明</th>
                    <th style="width: 220px">当前值</th>
                    <th style="width: 120px">默认值</th>
                    <th style="width: 100px">来源</th>
                    <th style="width: 120px">生效方式</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in groupItems(meta.key)" :key="item.key">
                    <td class="rs-mono">{{ item.key }}</td>
                    <td class="rs-text-muted">{{ item.description }}</td>
                    <td>
                      <el-input-number
                        v-if="isNumber(item)"
                        :disabled="!isAdmin"
                        :model-value="draftFor(meta.key, item.key)"
                        :min="item.minimum"
                        :max="item.maximum"
                        :step="item.type === 'int' ? 1 : 0.1"
                        :precision="item.type === 'int' ? 0 : undefined"
                        size="small"
                        style="width: 150px"
                        @update:model-value="(v) => setDraft(meta.key, item.key, v)"
                      />
                      <el-switch
                        v-else-if="isBool(item)"
                        :disabled="!isAdmin"
                        :model-value="draftFor(meta.key, item.key) === true"
                        @update:model-value="(v) => setDraft(meta.key, item.key, v)"
                      />
                      <el-input
                        v-else
                        :disabled="!isAdmin"
                        :model-value="String(draftFor(meta.key, item.key) ?? '')"
                        size="small"
                        style="width: 170px"
                        @update:model-value="(v) => setDraft(meta.key, item.key, v)"
                      />
                    </td>
                    <td class="rs-mono rs-text-muted">
                      {{ item.default === null || item.default === undefined ? '—' : item.default }}
                    </td>
                    <td><StatusTag :status="item.source === 'env' ? 'PARTIAL' : 'PASS'" /><span class="rs-mono" style="margin-left: 6px">{{ item.source || 'default' }}</span></td>
                    <td class="rs-text-muted">
                      <el-tag v-if="item.restart_required" type="warning" size="small" effect="plain">需重启</el-tag>
                      <el-tag v-else-if="item.apply_live" type="success" size="small" effect="plain">即时生效</el-tag>
                      <el-tag v-else type="info" size="small" effect="plain">索引后生效</el-tag>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </RsState>
        </div>
      </div>

      <!-- 个人设置 -->
      <div class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">个人设置</span>
          <div class="rs-row">
            <el-button size="small" @click="resetUser">恢复默认</el-button>
            <el-button
              type="primary"
              size="small"
              :disabled="!userItems.length"
              :loading="savingUser"
              @click="saveUser"
            >
              保存
            </el-button>
          </div>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState :empty="!userItems.length" empty-title="暂无个人设置项">
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th style="width: 180px">参数键</th>
                    <th>说明</th>
                    <th style="width: 220px">当前值</th>
                    <th style="width: 120px">默认值</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in userItems" :key="item.key">
                    <td class="rs-mono">{{ item.key }}</td>
                    <td class="rs-text-muted">{{ item.description }}</td>
                    <td>
                      <el-switch
                        v-if="isBool(item)"
                        :model-value="draftFor('user', item.key) === true"
                        @update:model-value="(v) => setDraft('user', item.key, v)"
                      />
                      <el-input-number
                        v-else-if="isNumber(item)"
                        :model-value="draftFor('user', item.key)"
                        :min="item.minimum"
                        :max="item.maximum"
                        :step="item.type === 'int' ? 1 : 0.1"
                        :precision="item.type === 'int' ? 0 : undefined"
                        size="small"
                        style="width: 150px"
                        @update:model-value="(v) => setDraft('user', item.key, v)"
                      />
                      <el-input
                        v-else
                        :model-value="String(draftFor('user', item.key) ?? '')"
                        size="small"
                        style="width: 170px"
                        @update:model-value="(v) => setDraft('user', item.key, v)"
                      />
                    </td>
                    <td class="rs-mono rs-text-muted">
                      {{ item.default === null || item.default === undefined ? '—' : item.default }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </RsState>
        </div>
      </div>

      <!-- 备份管理 -->
      <div v-if="isAdmin" class="rs-card">
        <div class="rs-card__head">
          <span class="rs-card__title">备份管理</span>
          <el-button type="primary" size="small" :loading="creatingBackup" @click="createBackupNow">
            新建备份
          </el-button>
        </div>
        <div class="rs-card__body rs-card__body--flush">
          <RsState
            :loading="backupLoading"
            :error="backupError"
            loading-text="正在加载备份列表…"
            empty-title="暂无备份"
            empty-desc="新建备份后可在此校验、恢复、下载或删除"
            @retry="loadBackups"
          >
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr>
                    <th style="width: 70px">ID</th>
                    <th>名称</th>
                    <th style="width: 100px">状态</th>
                    <th style="width: 100px">大小</th>
                    <th style="width: 90px">校验</th>
                    <th>包含组件</th>
                    <th style="width: 160px">创建时间</th>
                    <th style="width: 280px">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in backups" :key="row.id">
                    <td class="rs-mono">{{ row.id }}</td>
                    <td class="rs-text-strong">{{ row.name }}</td>
                    <td><StatusTag :status="row.status" /></td>
                    <td class="rs-mono">{{ formatBytes(row.size_bytes) }}</td>
                    <td>
                      <el-tag :type="row.verified ? 'success' : 'info'" size="small" effect="plain">
                        {{ row.verified ? '已校验' : '未校验' }}
                      </el-tag>
                    </td>
                    <td class="rs-text-muted">
                      <span v-for="comp in Object.keys(row.components || {})" :key="comp" class="rs-mono" style="margin-right: 6px">
                        {{ comp }}
                      </span>
                    </td>
                    <td class="rs-mono">{{ row.created_at }}</td>
                    <td>
                      <div class="rs-row">
                        <el-button size="small" @click="verifyBackupNow(row)">校验</el-button>
                        <el-button size="small" @click="runPrecheck(row)">预检</el-button>
                        <el-button size="small" @click="downloadBackupNow(row)">下载</el-button>
                        <el-button
                          type="primary"
                          size="small"
                          :loading="restoringId === row.id"
                          @click="restoreBackupNow(row)"
                        >
                          恢复
                        </el-button>
                        <el-button type="danger" size="small" plain @click="deleteBackupNow(row)">
                          删除
                        </el-button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </RsState>

          <div v-if="precheckResult" class="rs-card__inner">
            <div class="rs-card__title">恢复预检结果：{{ precheckResult.name }}</div>
            <div class="rs-row">
              <StatusTag :status="precheckResult.restore_blocked ? 'FAIL' : 'PASS'" />
              <span class="rs-text-muted">{{ precheckResult.warning }}</span>
            </div>
            <div class="rs-table-wrap">
              <table class="rs-table">
                <thead>
                  <tr><th>检查项</th><th style="width: 120px">结果</th><th>说明</th></tr>
                </thead>
                <tbody>
                  <tr v-for="check in precheckResult.checks" :key="check.name">
                    <td class="rs-text-strong">{{ check.name }}</td>
                    <td><StatusTag :status="check.status" /></td>
                    <td class="rs-text-muted">{{ check.detail }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </RsState>
  </div>
</template>
