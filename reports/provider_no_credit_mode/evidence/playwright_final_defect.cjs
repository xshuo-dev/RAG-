const { chromium } = require('playwright')
const fs = require('fs')
const path = require('path')

const ROOT = 'E:/RAG-Studio'
const OUT = path.join(ROOT, 'reports/provider_no_credit_mode')
const SHOTS = path.join(OUT, 'screenshots', 'final_defect')
const BASE = 'http://localhost:18080'
fs.mkdirSync(SHOTS, { recursive: true })

const creds = {}
for (const line of fs.readFileSync(path.join(ROOT, '.runtime/container_bootstrap.txt'), 'utf8').split(/\r?\n/)) {
  const i = line.indexOf('=')
  if (i > 0) creds[line.slice(0, i).trim().toLowerCase()] = line.slice(i + 1).trim()
}

const PAGES = [
  ['dashboard', '/dashboard', '知识库数量'],
  ['knowledge_bases', '/knowledge-bases', '知识库'],
  ['documents', '/documents', '文档'],
  ['chunks', '/chunks', 'Chunk'],
  ['retrieval', '/retrieval', '检索'],
  ['chat', '/chat', '对话'],
  ['agent_trace', '/agent-trace', 'Agent'],
  ['evaluation', '/evaluation', '评估'],
  ['models', '/models', 'Provider 状态'],
  ['observability', '/observability', '可观测性'],
  ['settings', '/settings', '设置'],
  ['admin', '/admin', '管理员专属页面'],
]

async function main() {
  const result = {
    started_at: new Date().toISOString(),
    base_url: BASE,
    admin: {},
    pages: {},
    models: {},
    observability: {},
    normal_user: {},
    unauthenticated: {},
    console_errors: [],
    page_errors: [],
    failed_requests: [],
    screenshots: [],
  }
  const browser = await chromium.launch({
    headless: true,
    executablePath:
      'C:/Users/24866/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe',
  })
  const context = await browser.newContext({ viewport: { width: 1500, height: 1100 }, locale: 'zh-CN' })
  const page = await context.newPage()
  let pageConsole = []
  let pageApi = []

  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      pageConsole.push(msg.text())
      result.console_errors.push(msg.text())
    }
  })
  page.on('pageerror', (err) => {
    result.page_errors.push(String(err))
  })
  page.on('requestfailed', (req) => {
    result.failed_requests.push({ method: req.method(), url: req.url(), error: req.failure()?.errorText || '' })
  })
  page.on('response', (resp) => {
    const url = new URL(resp.url())
    if (!url.pathname.startsWith('/api/')) return
    if (resp.status() >= 400) {
      pageApi.push({ method: resp.request().method(), path: url.pathname, status: resp.status() })
    }
  })

  async function shot(name) {
    const file = path.join(SHOTS, name)
    await page.screenshot({ path: file, fullPage: true })
    result.screenshots.push(`screenshots/final_defect/${name}`)
  }

  async function login(username, password, expected) {
    await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
    await page.fill('input[placeholder="2-32 位中文、字母、数字、下划线"]', username)
    await page.fill('input[type="password"]', password)
    const responsePromise = page.waitForResponse(
      (r) => r.url().includes('/api/auth/login') && r.request().method() === 'POST',
      { timeout: 30000 },
    )
    await page.click('button.submit-btn')
    const response = await responsePromise
    await page.waitForURL(`**${expected}`, { timeout: 30000 })
    await page.waitForLoadState('networkidle')
    return response.status()
  }

  async function snapshot(name, route, waitText) {
    pageConsole = []
    pageApi = []
    const response = await page.goto(`${BASE}${route}`, { waitUntil: 'networkidle', timeout: 45000 })
    await page.waitForTimeout(700)
    let textFound = false
    try {
      await page.getByText(waitText, { exact: false }).first().waitFor({ timeout: 15000 })
      textFound = true
    } catch {
      textFound = false
    }
    const body = (await page.locator('body').innerText()).slice(0, 4000)
    result.pages[name] = {
      route,
      http_status: response ? response.status() : null,
      final_url: page.url(),
      wait_text: waitText,
      wait_text_found: textFound,
      title: await page.title(),
      cards: await page.locator('.rs-card').count(),
      tables: await page.locator('.rs-table').count(),
      console_errors: [...pageConsole],
      api_errors: [...pageApi],
      body_text: body,
    }
    await shot(`final_${String(Object.keys(result.pages).length).padStart(2, '0')}_${name}.png`)
    return result.pages[name]
  }

  // 管理员登录 → /admin
  const adminLoginStatus = await login(creds.username, creds.password, '/admin')
  await page.waitForTimeout(800)
  result.admin.login_http_status = adminLoginStatus
  result.admin.after_login_url = page.url()
  result.admin.admin_page_loaded = await page.getByText('管理员专属页面', { exact: false }).count()
  await shot('final_00_admin_after_login.png')

  // 刷新 /admin 不得 404
  pageConsole = []
  pageApi = []
  const reload = await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(600)
  result.admin.refresh_http_status = reload ? reload.status() : null
  result.admin.refresh_url = page.url()
  result.admin.refresh_has_admin_page = (await page.getByText('管理员专属页面', { exact: false }).count()) > 0
  result.admin.refresh_console_errors = [...pageConsole]
  result.admin.refresh_api_errors = [...pageApi]

  // 11 个业务页面 + 管理中心
  for (const [name, route, waitText] of PAGES) {
    await snapshot(name, route, waitText)
  }

  // Models：真实最小 Probe（DeepSeek 额度耗尽，预期 402 / QUOTA_EXHAUSTED）
  pageConsole = []
  pageApi = []
  await page.goto(`${BASE}/models`, { waitUntil: 'networkidle' })
  await page.getByText('Provider 状态', { exact: false }).first().waitFor({ timeout: 30000 })
  const llmRow = page.locator('.rs-table tbody tr').filter({ hasText: 'LLM' }).first()
  const probePromise = page.waitForResponse(
    (r) => r.url().includes('/api/models/providers/probe') && r.request().method() === 'POST',
    { timeout: 180000 },
  )
  await llmRow.locator('button', { hasText: '连接测试' }).click()
  const probeResp = await probePromise
  result.models.probe_http_status = probeResp.status()
  result.models.probe_response = await probeResp.json().catch(() => null)
  await page.waitForTimeout(1200)
  result.models.toast = await page.locator('.el-message').allInnerTexts().catch(() => [])
  await shot('final_12_models_after_probe.png')

  // 刷新后从后端读取 Probe 历史
  const modelsReload = await page.reload({ waitUntil: 'networkidle' })
  await page.getByText('Probe 历史记录', { exact: false }).first().waitFor({ timeout: 30000 })
  await page.waitForTimeout(800)
  const historyText = await page.locator('body').innerText()
  result.models.reload_http_status = modelsReload ? modelsReload.status() : null
  result.models.history_card_present = historyText.includes('Probe 历史记录')
  result.models.history_contains_llm = historyText.includes('LLM')
  result.models.history_contains_state = historyText.includes('QUOTA_EXHAUSTED') || historyText.includes('BLOCKED')
  result.models.body_after_reload = historyText.slice(0, 5000)
  result.models.latest_api = await page.evaluate(async () => {
    const res = await fetch('/api/models/providers/probes/latest', {
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    })
    return { status: res.status, body: await res.json() }
  })
  await shot('final_13_models_after_reload.png')

  // 重置熔断按钮
  const rerankRow = page.locator('.rs-table tbody tr').filter({ hasText: 'Rerank' }).first()
  const resetPromise = page.waitForResponse(
    (r) => r.url().includes('/api/models/providers/rerank/reset') && r.request().method() === 'POST',
    { timeout: 30000 },
  )
  await rerankRow.locator('button', { hasText: '重置熔断' }).click()
  const resetResp = await resetPromise
  result.models.rerank_reset_http_status = resetResp.status()
  result.models.rerank_reset_response = await resetResp.json().catch(() => null)
  await page.waitForTimeout(500)

  // Observability：Token 口径、成本 UNKNOWN、Probe 计数
  await page.goto(`${BASE}/observability`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.rs-stat', { timeout: 30000 })
  await page.waitForTimeout(1000)
  result.observability.stats = await page.locator('.rs-stat').allInnerTexts()
  const obsText = await page.locator('body').innerText()
  result.observability.body_text = obsText.slice(0, 8000)
  result.observability.has_probe_card = obsText.includes('Provider Probe 次数')
  result.observability.has_prompt_tokens = obsText.includes('Prompt Tokens')
  result.observability.has_completion_tokens = obsText.includes('Completion Tokens')
  result.observability.cost_unknown = obsText.includes('UNKNOWN')
  result.observability.token_table_rows = await page.locator('.rs-table tbody tr').allInnerTexts()
  result.observability.metrics_api = await page.evaluate(async () => {
    const res = await fetch('/api/metrics', {
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    })
    const body = await res.json()
    return {
      status: res.status,
      counters: (body.metrics?.counters || []).filter((row) =>
        [
          'http_requests_total',
          'provider_probe_total',
          'llm_generation_requests_total',
          'llm_usage_total',
          'llm_tokens_total',
          'llm_cost_total',
          'llm_cost_unknown_total',
        ].includes(row.name),
      ),
    }
  })
  await shot('final_14_observability.png')

  // 管理员退出登录
  pageConsole = []
  pageApi = []
  await page.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  await page.getByText('管理员专属页面', { exact: false }).first().waitFor({ timeout: 30000 })
  let logoutMode = 'ui'
  try {
    await page.locator('.rs-header__user').click()
    await page.getByText('退出登录', { exact: true }).last().click({ timeout: 8000 })
    await page.locator('.el-message-box__btns button').filter({ hasText: /确定|确认/ }).last().click({ timeout: 8000 })
    await page.waitForURL('**/login', { timeout: 15000 })
  } catch (err) {
    logoutMode = `fallback:${err.message.slice(0, 120)}`
    await page.evaluate(() => localStorage.clear())
  }
  result.admin.logout_mode = logoutMode
  result.admin.after_logout_url = page.url()
  result.admin.after_logout_token = await page.evaluate(() => localStorage.getItem('token'))
  await page.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  result.admin.admin_after_logout_url = page.url()

  // 普通用户：注册隔离测试账号 → 登录 → /admin 应被重定向
  const normalName = `qa_perm_${Date.now()}`
  const normalPassword = 'QaPerm#2026x'
  const reg = await fetch(`${BASE}/api/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: normalName, password: normalPassword }),
  })
  result.normal_user.register_status = reg.status
  result.normal_user.username = normalName
  result.normal_user.login_http_status = await login(normalName, normalPassword, '/chat')
  result.normal_user.after_login_url = page.url()
  await shot('final_15_normal_user_chat.png')

  const normalAdminResp = await page.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  result.normal_user.admin_http_status = normalAdminResp ? normalAdminResp.status() : null
  result.normal_user.admin_final_url = page.url()
  result.normal_user.admin_redirected = page.url().includes('/chat')
  result.normal_user.backend_users_api = await page.evaluate(async () => {
    const res = await fetch('/api/auth/users', {
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    })
    return { status: res.status, body: await res.json().catch(() => null) }
  })
  await shot('final_16_normal_user_admin_redirect.png')

  // 普通用户退出后访问 /admin
  await page.evaluate(() => localStorage.clear())
  await page.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  result.normal_user.after_logout_admin_url = page.url()

  // 全新未登录上下文访问 /admin
  const anonymous = await browser.newContext({ viewport: { width: 1200, height: 900 } })
  const anonPage = await anonymous.newPage()
  const anonResp = await anonPage.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  await anonPage.waitForTimeout(800)
  result.unauthenticated.admin_http_status = anonResp ? anonResp.status() : null
  result.unauthenticated.final_url = anonPage.url()
  await anonPage.screenshot({ path: path.join(SHOTS, 'final_17_anonymous_admin_redirect.png'), fullPage: true })
  result.screenshots.push('screenshots/final_defect/final_17_anonymous_admin_redirect.png')
  await anonymous.close()

  result.finished_at = new Date().toISOString()
  fs.writeFileSync(path.join(OUT, 'evidence', 'playwright_final_defect.json'), JSON.stringify(result, null, 2), 'utf8')
  await browser.close()
  console.log(
    `OK pages=${Object.keys(result.pages).length} screenshots=${result.screenshots.length} ` +
      `console_errors=${result.console_errors.length} page_errors=${result.page_errors.length}`,
  )
}

main().catch((err) => {
  console.error('FAILED', err.stack || err.message)
  process.exit(1)
})
