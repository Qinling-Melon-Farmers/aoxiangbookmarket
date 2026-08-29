param(
    [Parameter(Mandatory = $true)][string]$ScriptPath,
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$StatusPath,
    [Parameter(Mandatory = $true)][string]$ProgressPath,
    [Parameter(Mandatory = $true)][string]$ShutdownPath,
    [Parameter(Mandatory = $true)][string]$ExpectedNonce,
    [int]$LifetimeSeconds = 3600
)

$listener = [System.Net.HttpListener]::new()
$listener.Prefixes.Add("http://127.0.0.1:$Port/")
$listener.Start()
$deadline = [DateTime]::UtcNow.AddSeconds($LifetimeSeconds)
$pending = $null
$termPlan = $null
$planCurrentTerm = $null
$planAvailableCount = $null
try {
    while (
        [DateTime]::UtcNow -lt $deadline -and
        -not (Test-Path -LiteralPath $ShutdownPath)
    ) {
        if (-not $pending) {
            $pending = $listener.GetContextAsync()
        }
        if (-not $pending.Wait(1000)) {
            continue
        }
        $context = $pending.Result
        $pending = $null
        if ($context.Request.Url.AbsolutePath -eq "/term-plan") {
            $nonce = $context.Request.QueryString["nonce"]
            $currentTerm = $context.Request.QueryString["current_term"]
            $termsText = $context.Request.QueryString["terms"]
            $availableCountText = $context.Request.QueryString["available_count"]
            $availableCount = 0
            $terms = @($termsText -split ",")
            if (
                $nonce -ne $ExpectedNonce -or
                $currentTerm -notmatch "^[0-9]{4}-[0-9]{4}-[123]$" -or
                $terms.Count -ne 4 -or
                @($terms | Where-Object { $_ -notmatch "^[0-9]{4}-[0-9]{4}-[123]$" }).Count -ne 0 -or
                $terms[-1] -ne $currentTerm -or
                -not [int]::TryParse($availableCountText, [ref]$availableCount) -or
                $availableCount -lt 4 -or
                $availableCount -gt 100
            ) {
                $context.Response.StatusCode = 403
                $context.Response.Close()
                continue
            }
            $termPlan = $terms
            $planCurrentTerm = $currentTerm
            $planAvailableCount = $availableCount
            $context.Response.StatusCode = 200
            $context.Response.Close()
            continue
        }
        if ($context.Request.Url.AbsolutePath -eq "/progress") {
            $nonce = $context.Request.QueryString["nonce"]
            $stage = $context.Request.QueryString["stage"]
            $term = $context.Request.QueryString["term"]
            $countText = $context.Request.QueryString["count"]
            $count = 0
            $validStage = @(
                "started",
                "term_discovery",
                "capture",
                "term_completed"
            ) -contains $stage
            $validTerm = (
                $stage -eq "started" -or
                $term -match "^[0-9]{4}-[0-9]{4}-[123]$"
            )
            if (
                $nonce -ne $ExpectedNonce -or
                -not $validStage -or
                -not $validTerm -or
                -not [int]::TryParse($countText, [ref]$count) -or
                $count -lt 0 -or
                $count -gt 100000
            ) {
                $context.Response.StatusCode = 403
                $context.Response.Close()
                continue
            }
            @{
                stage = $stage
                term = $term
                count = $count
                planned_terms = $termPlan
                current_term = $planCurrentTerm
                available_term_count = $planAvailableCount
                received_at = [DateTime]::UtcNow.ToString("o")
            } | ConvertTo-Json -Compress | Set-Content -LiteralPath $ProgressPath -Encoding UTF8
            $context.Response.StatusCode = 200
            $context.Response.Close()
            continue
        }
        if ($context.Request.Url.AbsolutePath -eq "/complete") {
            $nonce = $context.Request.QueryString["nonce"]
            $status = $context.Request.QueryString["status"]
            if ($nonce -ne $ExpectedNonce) {
                $context.Response.StatusCode = 403
                $context.Response.Close()
                continue
            }
            if ($status -eq "failed") {
                $errorCode = $context.Request.QueryString["error_code"]
                $allowedErrors = @(
                    "authentication_lost",
                    "risk_control",
                    "term_control_changed",
                    "term_options_duplicate",
                    "term_options_insufficient",
                    "term_options_noncontiguous",
                    "term_checkpoint_invalid",
                    "term_switch_timeout",
                    "page_size_contract_changed",
                    "pagination_contract_changed",
                    "course_table_contract_changed",
                    "credit_contract_changed",
                    "page_contract_changed",
                    "capture_failed"
                )
                if ($allowedErrors -notcontains $errorCode) {
                    $context.Response.StatusCode = 403
                    $context.Response.Close()
                    continue
                }
                @{ status = "failed"; error_code = $errorCode } |
                    ConvertTo-Json -Compress |
                    Set-Content -LiteralPath $StatusPath -Encoding UTF8
                $context.Response.StatusCode = 200
                $context.Response.Close()
                break
            }
            $filename = [IO.Path]::GetFileName($context.Request.QueryString["filename"])
            $expectedPrefix = "nwpu-capture-$($ExpectedNonce.Substring(0, 12))-"
            if (
                $status -ne "completed" -or
                -not $filename.StartsWith($expectedPrefix) -or
                -not $filename.EndsWith(".json")
            ) {
                $context.Response.StatusCode = 403
                $context.Response.Close()
                continue
            }
            @{ status = "completed"; filename = $filename } |
                ConvertTo-Json -Compress |
                Set-Content -LiteralPath $StatusPath -Encoding UTF8
            $htmlText = "<!doctype html><meta charset='utf-8'><title>采集完成</title><p>课程目录已下载，控制器正在验证并恢复原标签页。</p>"
            $html = [Text.Encoding]::UTF8.GetBytes($htmlText)
            $context.Response.StatusCode = 200
            $context.Response.ContentType = "text/html; charset=utf-8"
            $context.Response.ContentLength64 = $html.Length
            $context.Response.OutputStream.Write($html, 0, $html.Length)
            $context.Response.Close()
            break
        }
        if ($context.Request.Url.AbsolutePath -ne "/collector.user.js") {
            $context.Response.StatusCode = 404
            $context.Response.Close()
            continue
        }
        $bytes = [IO.File]::ReadAllBytes($ScriptPath)
        $context.Response.StatusCode = 200
        $context.Response.ContentType = "application/javascript; charset=utf-8"
        $context.Response.Headers["Cache-Control"] = "no-store"
        $context.Response.ContentLength64 = $bytes.Length
        $context.Response.OutputStream.Write($bytes, 0, $bytes.Length)
        $context.Response.Close()
    }
}
finally {
    $listener.Stop()
    $listener.Close()
}
