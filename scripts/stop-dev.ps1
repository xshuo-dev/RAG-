$ports = @(8000, 5173)
foreach ($port in $ports) {
    $connections = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($connection in $connections) {
        $process = Get-Process -Id $connection.OwningProcess -ErrorAction SilentlyContinue
        if ($process -and $process.ProcessName -match "python|node") {
            Stop-Process -Id $process.Id -Force
            Write-Host "Stopped $($process.ProcessName) (PID $($process.Id)) on port $port"
        }
    }
}
