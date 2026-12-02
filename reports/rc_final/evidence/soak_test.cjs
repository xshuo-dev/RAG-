/**
 * RCF-02 Soak Test：只访问本地确定性路径，不触发真实付费模型调用。
 * 用法：node soak_test.cjs <minutes> <roundName>
 */
const { execSync } = require('child_process')
const fs = require('fs')
const path = require('path')

const ROOT = 'E:/RAG-Studio'
const OUT = path.join(ROOT, 'reports/rc_final/evidence')
const MINUTES = Number(process.argv[2] || 30)
const ROUND = process.argv[3] || 'round1'
const BASE = 'http://localhost:8000'
const FRONTEND = 'http://localhost:18080'

fs.mkdirSync(OUT, { recursive: true })

const creds = {}
for (const line of fs.readFileSync(path.join(ROOT, '.runtime/container_bootstrap.txt'), 'utf8').split(/\r?\n/)) {
  const i = line.indexOf('=')
  if (i > 0) creds[line.slice(0, i).trim().toLowerCase()] = line.slice(i + 1).trim()
}

const LIGHT = [
  ['health', `${BASE}/api/health`, 'GET', null, false],
  ['stats', `${BASE}/api/stats`, 'GET', null, true],
  ['knowledge_bases', `${BASE}/api/knowledge-bases`, 'GET', null, true],
  ['documents', `${BASE}/api/documents?page=1&page_size=10`, 'GET', null, true],
  ['chunks', `${BASE}/api/chunks?page=1&page_size=10`, 'GET', null, true],
  ['providers', `${BASE}/api/models/providers`, 'GET', null, true],
  ['probes_latest', `${BASE}/api/models/providers/probes/latest`, 'GET', null, true],
  ['metrics_persisted', `${BASE}/api/metrics/persisted?limit=200`, 'GET', null, true],
  ['metrics_persistence', `${BASE}/api/metrics/persistence`, 'GET', null, true],
  ['traces', `${BASE}/api/traces?limit=5`, 'GET', null, true],
  ['audit', `${BASE}/api/audit/events?limit=5`, 'GET', null, true],
  ['frontend', `${FRONTEND}/`, 'GET', null, false],
]

const RETRIEVAL = [
  'retrieval',
  `${BASE}/api/retrieval/search`,
  'POST',
  { query: '商品 退换货 政策', top_k: 5, rerank_top_n: 3 },
  true,
]

const stats = {
  round: ROUND,
  started_at: new Date().toISOString(),
  planned_minutes: MINUTES,
  base_url: BASE,
  frontend_url: FRONTEND,
  total_requests: 0,
  success: 0,
  errors: 0,
  error_rate: 0,
  status_codes: {},
  by_endpoint: {},
  latencies_ms: [],
  p50_ms: null,
  p95_ms: null,
  p99_ms: null,
  max_ms: null,
  first_stats: null,
  last_stats: null,
  docker_samples: [],
  progress: [],
  failures: [],
}

function pct(values, p) {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b)
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil((p / 100) * sorted.length) - 1))
  return Math.round(sorted[idx] * 100) / 100
}

function dockerSample() {
  try {
    const raw = execSync(
      'docker stats --no-stream --format "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}"',
      { encoding: 'utf8', timeout: 20000 },
    )
    const rows = raw
      .trim()
      .split(/\r?\n/)
      .filter((line) => line.startsWith('rag-studio-'))
      .map((line) => {
        const [name, cpu, mem, memPct] = line.split('|')
        return { name, cpu, mem, mem_pct: memPct }
      })
    let health = {}
    try {
      health = {
        backend: execSync('docker inspect --format "{{.State.Health.Status}}" rag-studio-backend', {
          encoding: 'utf8',
          timeout: 10000,
        }).trim(),
        frontend: execSync('docker inspect --format "{{.State.Health.Status}}" rag-studio-frontend', {
          encoding: 'utf8',
          timeout: 10000,
        }).trim(),
      }
    } catch {
      health = { error: 'inspect_failed' }
    }
    return { at: new Date().toISOString(), containers: rows, health }
  } catch (err) {
    return { at: new Date().toISOString(), error: String(err.message || err).slice(0, 200) }
  }
}

async function request(spec, token) {
  const [name, url, method, body, auth] = spec
  const headers = { Accept: 'application/json' }
  if (body) headers['Content-Type'] = 'application/json'
  if (auth && token) headers.Authorization = `Bearer ${token}`
  const started = performance.now()
  try {
    const res = await fetch(url, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(20000),
    })
    const latency = performance.now() - started
    let parsed = null
    try {
      parsed = await res.json()
    } catch {
      parsed = null
    }
    return { name, status: res.status, ok: res.ok, latency, parsed }
  } catch (err) {
    return {
      name,
      status: 0,
      ok: false,
      latency: performance.now() - started,
      error: String(err.message || err).slice(0, 200),
    }
  }
}

function record(result) {
  stats.total_requests += 1
  const ep = (stats.by_endpoint[result.name] ||= { count: 0, success: 0, errors: 0, statuses: {} })
  ep.count += 1
  ep.statuses[result.status] = (ep.statuses[result.status] || 0) + 1
  stats.status_codes[result.status] = (stats.status_codes[result.status] || 0) + 1
  stats.latencies_ms.push(Math.round(result.latency * 100) / 100)
  if (result.ok) {
    stats.success += 1
    ep.success += 1
  } else {
    stats.errors += 1
    ep.errors += 1
    if (stats.failures.length < 50) {
      stats.failures.push({
        at: new Date().toISOString(),
        endpoint: result.name,
        status: result.status,
        error: result.error || '',
      })
    }
  }
}

async function login() {
  const res = await fetch(`${BASE}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: creds.username, password: creds.password }),
    signal: AbortSignal.timeout(20000),
  })
  if (!res.ok) throw new Error(`login failed: HTTP ${res.status}`)
  const body = await res.json()
  return body.access_token
}

async function main() {
  const token = await login()
  const initial = await request(LIGHT[1], token)
  stats.first_stats = initial.parsed
  record(initial)

  const started = Date.now()
  const durationMs = MINUTES * 60 * 1000
  let tick = 0
  let lastDocker = 0
  let lastProgress = 0
  let nextLight = 0

  stats.docker_samples.push(dockerSample())

  while (Date.now() - started < durationMs) {
    tick += 1
    const elapsed = Date.now() - started
    let spec
    if (tick % 6 === 0) {
      spec = RETRIEVAL
    } else {
      spec = LIGHT[nextLight % LIGHT.length]
      nextLight += 1
    }
    const result = await request(spec, token)
    record(result)
    if (spec[0] === 'stats' && result.ok && result.parsed) stats.last_stats = result.parsed

    if (elapsed - lastDocker >= 30000) {
      stats.docker_samples.push(dockerSample())
      lastDocker = elapsed
    }
    if (elapsed - lastProgress >= 60000) {
      const recent = stats.latencies_ms.slice(-300)
      stats.progress.push({
        at: new Date().toISOString(),
        elapsed_s: Math.round(elapsed / 1000),
        requests: stats.total_requests,
        errors: stats.errors,
        p95_ms: pct(recent, 95),
      })
      lastProgress = elapsed
    }
    await new Promise((resolve) => setTimeout(resolve, 500))
  }

  stats.finished_at = new Date().toISOString()
  stats.actual_duration_seconds = Math.round((Date.now() - started) / 1000)
  stats.p50_ms = pct(stats.latencies_ms, 50)
  stats.p95_ms = pct(stats.latencies_ms, 95)
  stats.p99_ms = pct(stats.latencies_ms, 99)
  stats.max_ms = stats.latencies_ms.length ? Math.max(...stats.latencies_ms) : null
  stats.error_rate = stats.total_requests ? stats.errors / stats.total_requests : 0
  stats.docker_samples.push(dockerSample())

  const outFile = path.join(OUT, `soak_${ROUND}.json`)
  fs.writeFileSync(outFile, JSON.stringify(stats, null, 2), 'utf8')
  console.log(
    `DONE ${ROUND} requests=${stats.total_requests} errors=${stats.errors} ` +
      `p95=${stats.p95_ms}ms p99=${stats.p99_ms}ms duration=${stats.actual_duration_seconds}s`,
  )
}

main().catch((err) => {
  console.error('SOAK FAILED', err.stack || err.message)
  fs.writeFileSync(
    path.join(OUT, `soak_${ROUND}_failed.json`),
    JSON.stringify({ ...stats, error: String(err.stack || err.message) }, null, 2),
    'utf8',
  )
  process.exit(1)
})
