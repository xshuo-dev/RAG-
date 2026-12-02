const { chromium } = require('playwright')
const fs = require('fs')
const path = require('path')

const ROOT = 'E:/RAG-Studio'
const OUT = path.join(ROOT, 'reports/rc_final')
const SHOTS = path.join(OUT, 'screenshots')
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
    pages: {},
    observability: {},
    models: {},
    admin: {},
    normal_user: {},
    anonymous: {},
    responsive: {},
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
  page.on('pageerror', (err) => result.page_errors.push(String(err)))
  page.on('requestfailed', (req) =>
    result.failed_requests.push({ method: req.method(), url: req.url(), error: req.failure()?.errorText || '' }),
  )
  page.on('response', (resp) => {
    const url = new URL(resp.url())
    if (!url.pathname.startsWith('/api/')) return
    if (resp.status() >= 400) pageApi.push({ method: resp.request().method(), path: url.pathname, status: resp.status() })
  })

  async function shot(name) {
    const file = path.join(SHOTS, name)
    await page.screenshot({ path: file, fullPage: true })
    result.screenshots.push(`screenshots/${name}`)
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
    await page.waitForTimeout(600)
    let textFound = false
    try {
      await page.getByText(waitText, { exact: false }).first().waitFor({ timeout: 15000 })
      textFound = true
    } catch {
      textFound = false
    }
    const body = (await page.locator('body').innerText()).slice(0, 6000)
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
    await shot(`${String(Object.keys(result.pages).length).padStart(2, '0')}_${name}.png`)
  }

  const adminStatus = await login(creds.username, creds.password, '/admin')
  result.admin.login_http_status = adminStatus
  result.admin.after_login_url = page.url()
  await page.waitForTimeout(800)
  result.admin.page_loaded = (await page.getByText('管理员专属页面', { exact: false }).count()) > 0
  await shot('00_admin_after_login.png')

  pageConsole = []
  pageApi = []
  const reload = await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(500)
  result.admin.refresh_http_status = reload ? reload.status() : null
  result.admin.refresh_page_loaded = (await page.getByText('管理员专属页面', { exact: false }).count()) > 0
  result.admin.refresh_console_errors = [...pageConsole]
  result.admin.refresh_api_errors = [...pageApi]

  for (const [name, route, waitText] of PAGES) {
    await snapshot(name, route, waitText)
  }

  // Observability：持久化面板、Token/成本 UNKNOWN、Probe 计数
  await page.goto(`${BASE}/observability`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.rs-stat', { timeout: 30000 })
  await page.waitForTimeout(800)
  const obsText = await page.locator('body').innerText()
  result.observability.stats = await page.locator('.rs-stat').allInnerTexts()
  result.observability.has_persistence_card = obsText.includes('指标持久化')
  result.observability.has_series_count = obsText.includes('持久化序列')
  result.observability.has_probe_card = obsText.includes('Provider Probe 次数')
  result.observability.has_prompt_tokens = obsText.includes('Prompt Tokens')
  result.observability.cost_unknown = obsText.includes('UNKNOWN')
  result.observability.metrics_api = await page.evaluate(async () => {
    const res = await fetch('/api/metrics', { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } })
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
  result.observability.persistence_api = await page.evaluate(async () => {
    const res = await fetch('/api/metrics/persistence', {
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    })
    return { status: res.status, body: await res.json() }
  })
  await shot('12_observability_persistence.png')

  // Models：只读检查，不触发真实 Probe
  await page.goto(`${BASE}/models`, { waitUntil: 'networkidle' })
  await page.getByText('Provider 状态', { exact: false }).first().waitFor({ timeout: 30000 })
  await page.waitForTimeout(800)
  const modelsText = await page.locator('body').innerText()
  result.models.body_text = modelsText.slice(0, 8000)
  result.models.has_deepseek = modelsText.includes('DeepSeek')
  result.models.has_quota_state = modelsText.includes('QUOTA_EXHAUSTED')
  result.models.has_rerank_circuit = modelsText.includes('熔断')
  result.models.has_probe_history = modelsText.includes('Probe 历史记录')
  result.models.providers_api = await page.evaluate(async () => {
    const res = await fetch('/api/models/providers', {
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    })
    return { status: res.status, body: await res.json() }
  })
  await shot('13_models_readonly.png')

  // 响应式：窄屏不得出现横向溢出
  for (const [name, route] of [
    ['dashboard', '/dashboard'],
    ['chat', '/chat'],
    ['observability', '/observability'],
  ]) {
    await page.setViewportSize({ width: 760, height: 1000 })
    await page.goto(`${BASE}${route}`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(500)
    result.responsive[name] = await page.evaluate(() => ({
      inner_width: window.innerWidth,
      scroll_width: document.documentElement.scrollWidth,
      overflow: document.documentElement.scrollWidth > window.innerWidth + 2,
    }))
    await shot(`14_responsive_${name}.png`)
  }
  await page.setViewportSize({ width: 1500, height: 1100 })

  // 普通用户：复用隔离 QA 账号，不新建数据
  const normalName = 'qa_perm_1796136499740'
  const normalPassword = 'QaPerm#2026x'
  result.normal_user.login_http_status = await login(normalName, normalPassword, '/chat')
  result.normal_user.after_login_url = page.url()
  pageConsole = []
  pageApi = []
  await page.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(800)
  result.normal_user.admin_final_url = page.url()
  result.normal_user.admin_redirected = page.url().includes('/chat')
  result.normal_user.backend_users_api = await page.evaluate(async () => {
    const res = await fetch('/api/auth/users', {
      headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
    })
    return { status: res.status }
  })
  result.normal_user.intentional_403 = [...pageApi]
  await shot('15_normal_user_admin_redirect.png')

  await page.evaluate(() => localStorage.clear())
  await page.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  result.normal_user.after_logout_admin_url = page.url()

  const anonymous = await browser.newContext({ viewport: { width: 1200, height: 900 } })
  const anonPage = await anonymous.newPage()
  const anonResp = await anonPage.goto(`${BASE}/admin`, { waitUntil: 'networkidle' })
  await anonPage.waitForTimeout(600)
  result.anonymous.admin_http_status = anonResp ? anonResp.status() : null
  result.anonymous.final_url = anonPage.url()
  await anonPage.screenshot({ path: path.join(SHOTS, '16_anonymous_admin_redirect.png'), fullPage: true })
  result.screenshots.push('screenshots/16_anonymous_admin_redirect.png')
  await anonymous.close()

  result.finished_at = new Date().toISOString()
  fs.writeFileSync(path.join(OUT, 'evidence', 'playwright_rc_final.json'), JSON.stringify(result, null, 2), 'utf8')
  await browser.close()
  console.log(
    `OK pages=${Object.keys(result.pages).length} screenshots=${result.screenshots.length} ` +
      `console_errors=${result.console_errors.length} page_errors=${result.page_errors.length} ` +
      `failed_requests=${result.failed_requests.length}`,
  )
}

main().catch((err) => {
  console.error('FAILED', err.stack || err.message)
  process.exit(1)
})
