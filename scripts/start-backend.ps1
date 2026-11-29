param(
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = (Get-Command python -ErrorAction Stop).Source
}
if (-not (Test-Path (Join-Path $root "backend\.env"))) {
    Write-Warning "backend\.env 不存在。请先复制 backend\.env.example 并配置 JWT_SECRET。"
}
Push-Location (Join-Path $root "backend")
try {
    & $python -m uvicorn app.main:app --host $HostAddress --port $Port
}
finally {
    Pop-Location
}
