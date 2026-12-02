$ErrorActionPreference = 'Stop'

$Root = 'E:\RAG-Studio'
$Out = Join-Path $Root 'reports/rc_final/evidence/docker_recovery.json'
$Backend = 'http://localhost:8000'
$Frontend = 'http://localhost:18080'

$creds = @{}
foreach ($line in Get-Content (Join-Path $Root '.runtime/container_bootstrap.txt')) {
    $i = $line.IndexOf('=')
    if ($i -gt 0) { $creds[$line.Substring(0, $i).Trim().ToLower()] = $line.Substring($i + 1).Trim() }
}

function Get-Health {
    param([string]$Container)
    $raw = docker inspect --format '{{.State.Health.Status}}|{{.State.StartedAt}}' $Container
    $parts = $raw.Trim().Split('|')
    return @{ status = $parts[0]; started_at = $parts[1] }
}

function Wait-Healthy {
    param([string]$Container, [int]$TimeoutSeconds = 180)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $h = Get-Health -Container $Container
        if ($h.status -eq 'healthy') { return $h }
        Start-Sleep -Seconds 3
    }
    throw "container $Container not healthy within $TimeoutSeconds s"
}

function Get-ApiSnapshot {
    $login = Invoke-RestMethod -Method Post -Uri "$Backend/api/auth/login" -ContentType 'application/json' `
        -Body (@{ username = $creds['username']; password = $creds['password'] } | ConvertTo-Json)
    $headers = @{ Authorization = "Bearer $($login.access_token)" }

    $health = Invoke-RestMethod -Uri "$Backend/api/health" -Headers $headers
    $stats = Invoke-RestMethod -Uri "$Backend/api/stats" -Headers $headers
    $kbs = Invoke-RestMethod -Uri "$Backend/api/knowledge-bases?page=1&page_size=1" -Headers $headers
    $docs = Invoke-RestMethod -Uri "$Backend/api/documents?page=1&page_size=1" -Headers $headers
    $chunks = Invoke-RestMethod -Uri "$Backend/api/chunks?page=1&page_size=1" -Headers $headers
    $probes = Invoke-RestMethod -Uri "$Backend/api/models/providers/probes?limit=1" -Headers $headers
    $persistence = Invoke-RestMethod -Uri "$Backend/api/metrics/persistence" -Headers $headers

    return @{
        health = $health.status
        user_count = $stats.user_count
        kb_count = $kbs.total
        document_count = $docs.total
        chunk_count = $chunks.total
        probe_count = $probes.total
        metric_series = $persistence.persistence.series_count
        metric_samples = $persistence.persistence.sample_count
        metric_flush_count = $persistence.persistence.flush_count
        metric_flush_errors = $persistence.persistence.flush_errors
    }
}

function Get-DbSnapshot {
    $script = @'
import json, sqlite3
c = sqlite3.connect('/app/data/app.db')
tables = ['users', 'knowledge_bases', 'documents', 'chunks', 'provider_probe_records', 'metric_series', 'metric_samples', 'audit_events']
out = {}
for t in tables:
    out[t] = c.execute(f'select count(*) from {t}').fetchone()[0]
out['alembic_version'] = c.execute('select version_num from alembic_version').fetchone()[0]
print(json.dumps(out))
'@
    $json = $script | docker exec -i rag-studio-backend python -
    return $json | ConvertFrom-Json
}

function Take-Snapshot {
    param([string]$Label)
    $api = Get-ApiSnapshot
    $db = Get-DbSnapshot
    $backendHealth = Get-Health -Container 'rag-studio-backend'
    $frontendHealth = Get-Health -Container 'rag-studio-frontend'
    $frontendStatus = (Invoke-WebRequest -Uri "$Frontend/" -UseBasicParsing).StatusCode
    return @{
        label = $Label
        captured_at = (Get-Date).ToUniversalTime().ToString('o')
        api = $api
        db = $db
        backend = $backendHealth
        frontend = $frontendHealth
        frontend_http = $frontendStatus
    }
}

$result = @{
    started_at = (Get-Date).ToUniversalTime().ToString('o')
    snapshots = @()
    steps = @()
}

Write-Host '[1/4] baseline snapshot'
$result.snapshots += Take-Snapshot -Label 'baseline'

Write-Host '[2/4] restart backend only'
docker restart rag-studio-backend | Out-Null
$null = Wait-Healthy -Container 'rag-studio-backend'
Start-Sleep -Seconds 5
$result.snapshots += Take-Snapshot -Label 'after_backend_restart'
$result.steps += @{ step = 'backend_restart'; status = 'PASS' }

Write-Host '[3/4] restart frontend only'
docker restart rag-studio-frontend | Out-Null
$null = Wait-Healthy -Container 'rag-studio-frontend'
Start-Sleep -Seconds 5
$result.snapshots += Take-Snapshot -Label 'after_frontend_restart'
$result.steps += @{ step = 'frontend_restart'; status = 'PASS' }

Write-Host '[4/4] restart both sequentially'
docker restart rag-studio-backend | Out-Null
$null = Wait-Healthy -Container 'rag-studio-backend'
docker restart rag-studio-frontend | Out-Null
$null = Wait-Healthy -Container 'rag-studio-frontend'
Start-Sleep -Seconds 5
$result.snapshots += Take-Snapshot -Label 'after_both_restart'
$result.steps += @{ step = 'both_restart'; status = 'PASS' }

$baseline = $result.snapshots[0]
$final = $result.snapshots[-1]
$result.invariants = @{
    kb_count_kept = ($baseline.api.kb_count -eq $final.api.kb_count)
    document_count_kept = ($baseline.api.document_count -eq $final.api.document_count)
    chunk_count_kept = ($baseline.api.chunk_count -eq $final.api.chunk_count)
    probe_count_kept = ($baseline.api.probe_count -eq $final.api.probe_count)
    metric_series_not_lost = ($final.api.metric_series -ge $baseline.api.metric_series)
    metric_samples_not_lost = ($final.api.metric_samples -ge $baseline.api.metric_samples)
    users_kept = ($baseline.db.users -eq $final.db.users)
    alembic_unchanged = ($baseline.db.alembic_version -eq $final.db.alembic_version)
}
$result.status = if (($result.invariants.Values | Where-Object { $_ -ne $true }).Count -eq 0) { 'PASS' } else { 'FAIL' }
$result.finished_at = (Get-Date).ToUniversalTime().ToString('o')

$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $Out -Encoding UTF8
Write-Host "DOCKER RECOVERY $($result.status) -> $Out"
