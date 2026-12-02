$ErrorActionPreference = 'Continue'

$Root = 'E:\RAG-Studio'
$Evidence = Join-Path $Root 'reports/rc_final/evidence'
$Python = Join-Path $Root '.venv/Scripts/python.exe'
$Backend = 'http://localhost:8000'
$Frontend = 'http://localhost:18080'

function Invoke-Capture {
    param([string]$WorkDir, [string]$Command, [string]$OutFile)
    Push-Location $WorkDir
    try {
        & cmd.exe /c "$Command > `"$OutFile`" 2>&1"
        return $LASTEXITCODE
    } finally {
        Pop-Location
    }
}

Write-Host '[1/6] backend pytest'
$pytestExit = Invoke-Capture (Join-Path $Root 'backend') "$Python -m pytest -q" (Join-Path $Evidence 'pytest_final.txt')
$pytestTail = Get-Content (Join-Path $Evidence 'pytest_final.txt') | Select-Object -Last 5

Write-Host '[2/6] backend ruff'
$ruffExit = Invoke-Capture (Join-Path $Root 'backend') "$Python -m ruff check app tests migrations" (Join-Path $Evidence 'ruff_final.txt')
$ruff = Get-Content (Join-Path $Evidence 'ruff_final.txt')

Write-Host '[3/6] frontend lint / vitest / build'
$lintExit = Invoke-Capture (Join-Path $Root 'frontend') 'npm run lint' (Join-Path $Evidence 'frontend_lint_final.txt')
$vitestExit = Invoke-Capture (Join-Path $Root 'frontend') 'npm run test' (Join-Path $Evidence 'frontend_vitest_final.txt')
$buildExit = Invoke-Capture (Join-Path $Root 'frontend') 'npm run build' (Join-Path $Evidence 'frontend_build_final.txt')

Write-Host '[4/6] npm audit (official registry)'
$null = Invoke-Capture (Join-Path $Root 'frontend') 'npm audit --registry=https://registry.npmjs.org --json' (Join-Path $Evidence 'npm_audit_final.json')

Write-Host '[5/6] git delivery snapshot'
$branch = (git -C $Root branch --show-current).Trim()
$head = (git -C $Root rev-parse HEAD).Trim()
$status = @(git -C $Root status --porcelain=v1)
$commits = @(git -C $Root log --oneline -40)
$ahead = [int](git -C $Root rev-list --count origin/main..HEAD)
$diffStat = @(git -C $Root diff --stat origin/main...HEAD | Select-Object -Last 2)
$trackedEnv = @(git -C $Root ls-files | Select-String -Pattern '(^|/)\.env$' -SimpleMatch:$false)
$gitSnapshot = @{
    branch = $branch
    head = $head
    origin_main = (git -C $Root rev-parse origin/main).Trim()
    commits_ahead = $ahead
    status_clean = ($status.Count -eq 0)
    status_lines = $status
    tracked_env_files = @($trackedEnv | ForEach-Object { $_.Line })
    diff_stat = $diffStat
    log = $commits
    captured_at = (Get-Date).ToUniversalTime().ToString('o')
}
$gitSnapshot | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Evidence 'git_delivery.json') -Encoding UTF8

Write-Host '[6/6] runtime snapshot'
$creds = @{}
foreach ($line in Get-Content (Join-Path $Root '.runtime/container_bootstrap.txt')) {
    $i = $line.IndexOf('=')
    if ($i -gt 0) { $creds[$line.Substring(0, $i).Trim().ToLower()] = $line.Substring($i + 1).Trim() }
}
$login = Invoke-RestMethod -Method Post -Uri "$Backend/api/auth/login" -ContentType 'application/json' `
    -Body (@{ username = $creds['username']; password = $creds['password'] } | ConvertTo-Json)
$headers = @{ Authorization = "Bearer $($login.access_token)" }
$health = Invoke-RestMethod -Uri "$Backend/api/health"
$persistence = Invoke-RestMethod -Uri "$Backend/api/metrics/persistence" -Headers $headers
$providers = Invoke-RestMethod -Uri "$Backend/api/models/providers" -Headers $headers
$probes = Invoke-RestMethod -Uri "$Backend/api/models/providers/probes?limit=5" -Headers $headers
$frontendStatus = (Invoke-WebRequest -Uri "$Frontend/" -UseBasicParsing).StatusCode
$alembic = docker exec rag-studio-backend sh -lc 'cd /app && alembic current 2>/dev/null | tail -1'
$containers = @(docker ps --filter 'name=rag-studio' --format '{{.Names}}|{{.Status}}|{{.Image}}')

$backendFiles = @('app/agent/orchestrator.py', 'app/observability/persistence.py', 'app/api/observability.py')
$backendHashes = @{}
foreach ($rel in $backendFiles) {
    $local = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $Root "backend/$rel")).Hash.ToLower()
    $container = (docker exec rag-studio-backend sha256sum "/app/$rel" | ForEach-Object { ($_ -split '\s+')[0] }).Trim().ToLower()
    $backendHashes[$rel] = @{ local = $local; container = $container; match = ($local -eq $container) }
}
$frontendContainerAssets = @(docker exec rag-studio-frontend sh -lc 'ls /usr/share/nginx/html/assets 2>/dev/null')
$frontendLocalAssets = @()
$localDist = Join-Path $Root 'frontend/dist/assets'
if (Test-Path $localDist) {
    $frontendLocalAssets = @(Get-ChildItem -LiteralPath $localDist -File | Select-Object -ExpandProperty Name)
}
$assetsMatch = (@($frontendContainerAssets | Sort-Object) -join ',') -eq (@($frontendLocalAssets | Sort-Object) -join ',')

$runtime = @{
    captured_at = (Get-Date).ToUniversalTime().ToString('o')
    backend_health = $health
    frontend_http = $frontendStatus
    alembic = ($alembic | Out-String).Trim()
    containers = $containers
    artifact_consistency = @{
        backend_files = $backendHashes
        backend_all_match = (($backendHashes.Values | Where-Object { -not $_.match }).Count -eq 0)
        frontend_assets_match = $assetsMatch
        frontend_container_asset_count = $frontendContainerAssets.Count
        frontend_local_asset_count = $frontendLocalAssets.Count
    }
    persistence = $persistence
    providers = $providers
    probes = $probes
    tests = @{
        pytest_exit = $pytestExit
        pytest_tail = $pytestTail
        ruff_exit = $ruffExit
        ruff_output = $ruff
        frontend_lint_exit = $lintExit
        frontend_vitest_exit = $vitestExit
        frontend_build_exit = $buildExit
    }
}
$runtime | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Evidence 'final_runtime_snapshot.json') -Encoding UTF8

Write-Host "DONE pytest=$pytestExit ruff=$ruffExit lint=$lintExit vitest=$vitestExit build=$buildExit"
