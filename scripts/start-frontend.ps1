param([int]$Port = 5173)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $root "frontend")
try {
    if (-not (Test-Path "node_modules")) {
        throw "frontend/node_modules 不存在，请先运行 npm ci"
    }
    npm run dev -- --port $Port
}
finally {
    Pop-Location
}
