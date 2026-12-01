const { chromium } = require('playwright')
const fs = require('fs')
const path = require('path')

const ROOT = 'E:/RAG-Studio'
const OUT = path.join(ROOT, 'reports/provider_no_credit_mode')
const BASE = 'http://localhost:18080'

const creds = {}
for (const line of fs.readFileSync(path.join(ROOT, '.runtime/container_bootstrap.txt'), 'utf8').split(/\r?\n/)) {
  const i = line.indexOf('=')
  if (i > 0) creds[line.slice(0, i).trim().toLowerCase()] = line.slice(i + 1).trim()
}

async function main() {
  const result = {
    started_at: new Date().toISOString(),
    base_url: BASE,
    console_errors: [],
    page_errors: [],
    failed_requests: [],
    api_responses: [],
    toasts: [],
    pages: {},
    screenshots: [],
  }

  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, locale: 'zh-CN' })
  const page = await context.newPage()

  page.on('console', (msg) => {
    if (msg.type() === 'error') result.console_errors.push(msg.text())
  })
  page.on('pageerror', (err) => result.page_errors.push(String(err)))
  page.on('requestfailed', (req) => {
    result.failed_requests.push({
      method: req.method(),
      url: req.url(),
      error: req.failure()?.errorText || '',
    })
  })
  page.on('response', (resp) => {
    const url = new URL(resp.url())
    if (!url.pathname.startsWith('/api/')) return
    if (resp.status() >= 400) {
      result.api_responses.push({ method: resp.request().method(), path: url.pathname, status: resp.status() })
    }
  })

  async function shot(name) {
    await page.screenshot({ path: path.join(OUT, 'screenshots', name), fullPage: true })
    result.screenshots.push(`screenshots/${name}`)
  }

  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
  result.pages.login = {
    url: page.url(),
    title: await page.title(),
    health: await page.locator('.health').innerText().catch(() => ''),
  }
  await shot('online_01_login.png')

  await page.fill('input[placeholder="2-32 位中文、字母、数字、下划线"]', creds.username)
  await page.fill('input[type="password"]', creds.password)
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/api/auth/login') && r.request().method() === 'POST'),
    page.click('button.submit-btn'),
  ])
  await page.waitForTimeout(1500)
  result.pages.after_login = {
    url: page.url(),
    body_text: (await page.locator('body').innerText()).slice(0, 600),
  }
  await shot('online_02_after_login.png')

  await page.goto(`${BASE}/models`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('.rs-table tbody tr', { timeout: 30000 })
  await page.waitForTimeout(1200)
  result.pages.models_before = {
    url: page.url(),
    rows: await page.locator('.rs-table tbody tr').allInnerTexts(),
    cards: (await page.locator('body').innerText()).slice(0, 5000),
  }
  await shot('online_03_models_before.png')

  const llmRow = page.locator('.rs-table tbody tr').filter({ hasText: 'LLM' }).first()
  const probePromise = page.waitForResponse(
    (r) => r.url().includes('/api/models/providers/probe') && r.request().method() === 'POST',
    { timeout: 180000 },
  )
  await llmRow.locator('button', { hasText: '连接测试' }).click()
  const probeResp = await probePromise
  result.probe_http_status = probeResp.status()
  result.probe_response = await probeResp.json().catch(() => null)
  await page.waitForTimeout(600)
  result.toasts.push(...(await page.locator('.el-message').allInnerTexts().catch(() => [])))
  await shot('online_04_models_after_probe.png')
  await page.waitForTimeout(1500)
  result.pages.models_after_probe = {
    rows: await page.locator('.rs-table tbody tr').allInnerTexts(),
  }

  const rerankRow = page.locator('.rs-table tbody tr').filter({ hasText: 'Rerank' }).first()
  const resetPromise = page.waitForResponse(
    (r) => r.url().includes('/api/models/providers/rerank/reset') && r.request().method() === 'POST',
    { timeout: 30000 },
  )
  await rerankRow.locator('button', { hasText: '重置熔断' }).click()
  const resetResp = await resetPromise
  result.reset_http_status = resetResp.status()
  result.reset_response = await resetResp.json().catch(() => null)
  await page.waitForTimeout(600)
  result.toasts.push(...(await page.locator('.el-message').allInnerTexts().catch(() => [])))
  result.pages.models_circuit = {
    body_text: (await page.locator('body').innerText()).slice(0, 5000),
  }
  await shot('online_05_models_circuit.png')

  await page.goto(`${BASE}/observability`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('.rs-stat', { timeout: 30000 })
  await page.waitForTimeout(1500)
  result.pages.observability = {
    url: page.url(),
    stats: await page.locator('.rs-stat').allInnerTexts(),
    body_text: (await page.locator('body').innerText()).slice(0, 6000),
  }
  await shot('online_06_observability.png')

  result.finished_at = new Date().toISOString()
  fs.writeFileSync(path.join(OUT, 'evidence', 'playwright_online.json'), JSON.stringify(result, null, 2), 'utf8')
  await browser.close()
  console.log('OK screenshots=' + result.screenshots.length + ' console_errors=' + result.console_errors.length)
}

main().catch((err) => {
  console.error('FAILED', err.message)
  process.exit(1)
})
