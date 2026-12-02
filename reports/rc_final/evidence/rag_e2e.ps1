$ErrorActionPreference = 'Stop'
$Root = 'E:\RAG-Studio'
$Base = 'http://localhost:8000'
$Out = Join-Path $Root 'reports\rc_final\evidence\rag_e2e_result.json'

$creds = @{}
Get-Content (Join-Path $Root '.runtime\container_bootstrap.txt') | ForEach-Object {
    $i = $_.IndexOf('=')
    if ($i -gt 0) { $creds[$_.Substring(0, $i).Trim().ToLower()] = $_.Substring($i + 1).Trim() }
}

$login = Invoke-RestMethod -Method Post -Uri "$Base/api/auth/login" -ContentType 'application/json' `
    -Body (@{ username = $creds['username']; password = $creds['password'] } | ConvertTo-Json)
$headers = @{ Authorization = "Bearer $($login.access_token)" }

$stamp = Get-Date -Format 'yyyyMMddHHmmss'
$marker = "RCFINAL-E2E-$stamp"
$filename = "rcfinal-e2e-$stamp.txt"
$localPath = Join-Path $Root ".runtime\$filename"
$content = @(
    $marker
    'RAG Studio return policy for RC Final isolated regression.'
    'Customers may return unused goods within 7 days after delivery.'
    'Refunds are issued to the original payment method within 3 business days.'
    'This file is temporary test data and is deleted after verification.'
) -join "`n"
Set-Content -LiteralPath $localPath -Value $content -Encoding utf8

$result = [ordered]@{
    started_at = (Get-Date).ToUniversalTime().ToString('o')
    marker = $marker
    filename = $filename
    upload = $null
    processing = $null
    chunks = $null
    retrieval = $null
    detail = $null
    delete = $null
    errors = @()
}

try {
    $raw = curl.exe -s -H "Authorization: Bearer $($login.access_token)" `
        -F "file=@$localPath" "$Base/api/documents"
    $upload = $raw | ConvertFrom-Json
    $result.upload = [ordered]@{ id = $upload.id; filename = $upload.filename; status = $upload.status; chunk_count = $upload.chunk_count }
    $docId = $upload.id

    $deadline = (Get-Date).AddSeconds(90)
    do {
        Start-Sleep -Seconds 2
        $proc = Invoke-RestMethod -Uri "$Base/api/documents/$docId/processing" -Headers $headers
        $result.processing = $proc
    } while ($proc.status -notin @('ready', 'failed') -and (Get-Date) -lt $deadline)

    $chunkRes = Invoke-RestMethod -Uri "$Base/api/chunks?document_id=$docId&page_size=100" -Headers $headers
    $texts = @($chunkRes.items | ForEach-Object { $_.text })
    $result.chunks = [ordered]@{
        total = $chunkRes.total
        first_chunk = if ($texts.Count -gt 0) { $texts[0].Substring(0, [Math]::Min(200, $texts[0].Length)) } else { '' }
        marker_present = [bool]($texts -match [regex]::Escape($marker))
    }

    $body = @{ query = 'return policy 7 days refund'; top_k = 5; rerank_top_n = 3 } | ConvertTo-Json
    $search = Invoke-RestMethod -Method Post -Uri "$Base/api/retrieval/search" -Headers $headers `
        -ContentType 'application/json' -Body $body
    $sources = @($search.sources)
    $result.retrieval = [ordered]@{
        source_count = $sources.Count
        degraded = $search.degraded
        warnings = $search.warnings
        top_source = if ($sources.Count -gt 0) {
            [ordered]@{
                doc_id = $sources[0].doc_id
                filename = $sources[0].filename
                score = $sources[0].score
                chunk_id = $sources[0].chunk_id
                text = $sources[0].text.Substring(0, [Math]::Min(160, $sources[0].text.Length))
            }
        } else { $null }
        test_doc_hit = [bool]($sources | Where-Object { $_.doc_id -eq $docId })
        trace = $search.trace
    }

    $result.detail = Invoke-RestMethod -Uri "$Base/api/documents/$docId/detail" -Headers $headers
    $result.delete = Invoke-RestMethod -Method Delete -Uri "$Base/api/documents/$docId" -Headers $headers
} catch {
    $result.errors += $_.Exception.Message
} finally {
    $result.finished_at = (Get-Date).ToUniversalTime().ToString('o')
    $result | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $Out -Encoding utf8
}

$result | ConvertTo-Json -Depth 6
