param(
    [string]$CatalogUrl = "https://jwxt.nwpu.edu.cn/student/for-std/lesson-search",
    [int]$InstallWaitSeconds = 8,
    [int]$CompletionTimeoutSeconds = 129600,
    [ValidatePattern("^[a-fA-F0-9]{64}$")][string]$ResumeNonce,
    [string]$DownloadsPath,
    [string]$TeachingUnitMapPath
)

$ErrorActionPreference = "Stop"

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class AoxiangWindowActivation {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern void SwitchToThisWindow(IntPtr hWnd, bool altTab);
}
'@

function Focus-EdgeWindow([System.Windows.Automation.AutomationElement]$Window) {
    $handle = [IntPtr]$Window.Current.NativeWindowHandle
    try {
        $Window.SetFocus()
    }
    catch {
        # UI Automation 在浏览器重绘期间可能短暂拒绝 SetFocus，下面仍只操作已确认句柄。
    }
    $activationHelper = New-Object -ComObject WScript.Shell
    Start-Sleep -Milliseconds 500
    $deadline = [DateTime]::UtcNow.AddSeconds(10)
    while (
        [DateTime]::UtcNow -lt $deadline -and
        [AoxiangWindowActivation]::GetForegroundWindow() -ne $handle
    ) {
        [void][AoxiangWindowActivation]::ShowWindowAsync($handle, 9)
        [void]$activationHelper.AppActivate($Window.Current.Name)
        [void]$activationHelper.AppActivate($Window.Current.ProcessId)
        [void][AoxiangWindowActivation]::BringWindowToTop($handle)
        [AoxiangWindowActivation]::SwitchToThisWindow($handle, $true)
        [void][AoxiangWindowActivation]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 200
    }
    if ([AoxiangWindowActivation]::GetForegroundWindow() -ne $handle) {
        throw "无法激活已确认的 Edge 教务窗口"
    }
}

function Get-AvailableLoopbackPort {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    try {
        $listener.Start()
        return [int]$listener.LocalEndpoint.Port
    }
    finally {
        $listener.Stop()
    }
}

function Get-AddressElement([System.Windows.Automation.AutomationElement]$Window) {
    $condition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Edit
    )
    $deadline = [DateTime]::UtcNow.AddSeconds(5)
    while ([DateTime]::UtcNow -lt $deadline) {
        $handle = [IntPtr]$Window.Current.NativeWindowHandle
        $refreshedWindow = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
        $elements = $refreshedWindow.FindAll(
            [System.Windows.Automation.TreeScope]::Descendants,
            $condition
        )
        $absoluteAddressElement = $null
        foreach ($element in $elements) {
            try {
                $pattern = $element.GetCurrentPattern(
                    [System.Windows.Automation.ValuePattern]::Pattern
                )
                $value = $pattern.Current.Value
                if ($element.Current.ClassName -eq "OmniboxViewViews") {
                    return $element
                }
                $uri = $null
                if ([Uri]::TryCreate($value, [UriKind]::Absolute, [ref]$uri)) {
                    $absoluteAddressElement = $element
                }
            }
            catch {
                continue
            }
        }
        if ($absoluteAddressElement) {
            return $absoluteAddressElement
        }
        Start-Sleep -Milliseconds 200
    }
    throw "无法通过 UI Automation 定位 Edge 地址栏"
}

function Get-Address([System.Windows.Automation.AutomationElement]$Window) {
    $element = Get-AddressElement $Window
    $pattern = $element.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    return $pattern.Current.Value
}

function Set-Address(
    [System.Windows.Automation.AutomationElement]$Window,
    [string]$Address
) {
    $element = Get-AddressElement $Window
    $pattern = $element.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    $pattern.SetValue($Address)
    Focus-EdgeWindow $Window
    [System.Windows.Forms.SendKeys]::SendWait("{ENTER}")
}

function Get-SelectedTab([System.Windows.Automation.AutomationElement]$Window) {
    $handle = [IntPtr]$Window.Current.NativeWindowHandle
    $Window = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
    $condition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::TabItem
    )
    $tabs = $Window.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        $condition
    )
    foreach ($tab in $tabs) {
        try {
            $selection = $tab.GetCurrentPattern(
                [System.Windows.Automation.SelectionItemPattern]::Pattern
            )
            if ($selection.Current.IsSelected) {
                return $tab
            }
        }
        catch {
            continue
        }
    }
    return $null
}

function Select-Tab([System.Windows.Automation.AutomationElement]$Tab) {
    $selection = $Tab.GetCurrentPattern(
        [System.Windows.Automation.SelectionItemPattern]::Pattern
    )
    $selection.Select()
}

function Get-TabRuntimeId([System.Windows.Automation.AutomationElement]$Tab) {
    return [string]::Join(".", $Tab.GetRuntimeId())
}

function Find-TabByRuntimeId(
    [System.Windows.Automation.AutomationElement]$Window,
    [string]$RuntimeId
) {
    if (-not $RuntimeId) {
        return $null
    }
    $handle = [IntPtr]$Window.Current.NativeWindowHandle
    $refreshedWindow = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
    $condition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::TabItem
    )
    $tabs = $refreshedWindow.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        $condition
    )
    foreach ($tab in $tabs) {
        try {
            if ((Get-TabRuntimeId $tab) -eq $RuntimeId) {
                return $tab
            }
        }
        catch {
            continue
        }
    }
    return $null
}

function Find-TabByNameMarker(
    [System.Windows.Automation.AutomationElement]$Window,
    [string]$Marker
) {
    $handle = [IntPtr]$Window.Current.NativeWindowHandle
    $refreshedWindow = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
    $condition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::TabItem
    )
    $tabs = $refreshedWindow.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        $condition
    )
    foreach ($tab in $tabs) {
        try {
            if ($tab.Current.Name -like "*$Marker*") {
                return $tab
            }
        }
        catch {
            continue
        }
    }
    return $null
}

function Find-JwxtEdgeWindow {
    $edgeIds = @(Get-Process -Name "msedge" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
    if ($edgeIds.Count -eq 0) {
        throw "未找到正在运行的 Microsoft Edge"
    }
    $windows = [System.Windows.Automation.AutomationElement]::RootElement.FindAll(
        [System.Windows.Automation.TreeScope]::Children,
        [System.Windows.Automation.Condition]::TrueCondition
    )
    $fallbackWindows = @()
    $tampermonkeyWindow = $null
    foreach ($window in $windows) {
        if ($edgeIds -notcontains $window.Current.ProcessId) {
            continue
        }
        if ($window.Current.Name -match "InPrivate|隐私浏览") {
            continue
        }
        $fallbackWindows += $window
        try {
            $address = Get-Address $window
            $uri = [Uri]$address
            if ($uri.Scheme -eq "https" -and $uri.Host -eq "jwxt.nwpu.edu.cn") {
                return $window
            }
            if ($uri.Scheme -eq "https" -and $uri.Host -eq "www.tampermonkey.net") {
                $tampermonkeyWindow = $window
            }
        }
        catch {
            # 当前标签页不是可读的教务页面时，继续查找标题明确的全校开课标签页。
        }
        $previousTab = Get-SelectedTab $window
        $handle = [IntPtr]$window.Current.NativeWindowHandle
        $refreshedWindow = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
        $tabCondition = [System.Windows.Automation.PropertyCondition]::new(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::TabItem
        )
        $tabs = $refreshedWindow.FindAll(
            [System.Windows.Automation.TreeScope]::Descendants,
            $tabCondition
        )
        foreach ($tab in $tabs) {
            try {
                if (
                    $tab.Current.Name -notlike "*全校开课*" -and
                    $tab.Current.Name -notlike "*教务*" -and
                    $tab.Current.Name -notlike "*翱翔*"
                ) {
                    continue
                }
                Focus-EdgeWindow $window
                Select-Tab $tab
                Start-Sleep -Milliseconds 500
                $candidate = [Uri](Get-Address $window)
                if ($candidate.Scheme -eq "https" -and $candidate.Host -eq "jwxt.nwpu.edu.cn") {
                    return $window
                }
            }
            catch {
                continue
            }
        }
        if ($previousTab) {
            try {
                Select-Tab $previousTab
            }
            catch {
                # 标签页在扫描期间被用户关闭时，不再操作其他标签。
            }
        }
    }
    if ($tampermonkeyWindow) {
        return $tampermonkeyWindow
    }
    if ($fallbackWindows.Count -eq 1) {
        return $fallbackWindows[0]
    }
    throw "未能唯一定位包含教务登录态的普通 Edge 窗口，已拒绝启动"
}

function Dismiss-CollectorFailureAlert(
    [System.Windows.Automation.AutomationElement]$Window
) {
    $handle = [IntPtr]$Window.Current.NativeWindowHandle
    $refreshedWindow = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
    $elements = $refreshedWindow.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        [System.Windows.Automation.Condition]::TrueCondition
    )
    $isCollectorAlert = $false
    $collectorAlertText = $null
    foreach ($element in $elements) {
        if (
            $element.Current.ControlType -eq [System.Windows.Automation.ControlType]::Text -and
            $element.Current.Name -like "课程目录采集已停止：*"
        ) {
            $isCollectorAlert = $true
            $collectorAlertText = $element.Current.Name
            break
        }
    }
    if (-not $isCollectorAlert) {
        return
    }
    Write-Output "collector_alert=$collectorAlertText"
    foreach ($element in $elements) {
        if (
            $element.Current.ControlType -ne [System.Windows.Automation.ControlType]::Button -or
            @("确定", "OK") -notcontains $element.Current.Name.Trim()
        ) {
            continue
        }
        $invoke = $element.GetCurrentPattern(
            [System.Windows.Automation.InvokePattern]::Pattern
        )
        $invoke.Invoke()
        return
    }
    Write-Warning "已识别采集停止弹窗，但未找到精确的确定按钮"
}

function Invoke-InstallButton(
    [System.Windows.Automation.AutomationElement]$Window,
    [string]$ExpectedSourceUrl
) {
    $approvedExtensionIds = @(
        "iikmkjmpaadaobahmlepeloendndfphd",
        "dhdgffkkebhmkfjojejmpbldmpobfkfo"
    )
    $deadline = [DateTime]::UtcNow.AddSeconds(30)
    $installAddress = $null
    $isApprovedExtensionPage = $false
    while ([DateTime]::UtcNow -lt $deadline) {
        $installAddress = [Uri](Get-Address $Window)
        $isApprovedExtensionPage = (
            @("chrome-extension", "extension") -contains $installAddress.Scheme -and
            $approvedExtensionIds -contains $installAddress.Host -and
            $installAddress.AbsolutePath -match "^/(ask|install)\.html$"
        )
        if ($isApprovedExtensionPage) {
            break
        }
        $expectedIntermediateFragment = "#url=$ExpectedSourceUrl"
        $isApprovedIntermediatePage = (
            $installAddress.Scheme -eq "https" -and
            $installAddress.Host -eq "www.tampermonkey.net" -and
            $installAddress.AbsolutePath -eq "/script_installation.php" -and
            [Uri]::UnescapeDataString($installAddress.Fragment) -eq $expectedIntermediateFragment
        )
        if (-not $isApprovedIntermediatePage) {
            throw "当前页面不是已批准 Tampermonkey 扩展的用户脚本安装流程"
        }
        Start-Sleep -Milliseconds 200
    }
    if (-not $isApprovedExtensionPage) {
        throw "Tampermonkey 扩展安装确认页等待超时"
    }
    $condition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Button
    )
    $approvedNames = @("安装", "Install", "更新", "Update", "重新安装", "Reinstall")
    $buttons = $Window.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        $condition
    )
    foreach ($button in $buttons) {
        if ($approvedNames -notcontains $button.Current.Name.Trim()) {
            continue
        }
        $invoke = $button.GetCurrentPattern(
            [System.Windows.Automation.InvokePattern]::Pattern
        )
        $invoke.Invoke()
        return
    }
    throw "未找到 Tampermonkey 安装或更新确认按钮"
}

function Invoke-CatalogCli([string[]]$Arguments, [string]$BackendPath) {
    Push-Location $BackendPath
    $previousPythonUtf8 = $env:PYTHONUTF8
    $previousPythonIoEncoding = $env:PYTHONIOENCODING
    try {
        $env:PYTHONUTF8 = "1"
        $env:PYTHONIOENCODING = "utf-8"
        $output = & conda run -n aoxiang python -m app.cli course-import @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "课程目录命令失败：$($Arguments[0])"
        }
        return ($output -join [Environment]::NewLine)
    }
    finally {
        $env:PYTHONUTF8 = $previousPythonUtf8
        $env:PYTHONIOENCODING = $previousPythonIoEncoding
        Pop-Location
    }
}

$scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$workspacePath = (Resolve-Path -LiteralPath (Join-Path $scriptDirectory "..\..")).Path
$backendPath = (Resolve-Path -LiteralPath (Join-Path $workspacePath "backend")).Path
$collectorPath = (Resolve-Path -LiteralPath (Join-Path $scriptDirectory "collector.user.js")).Path
$serverPath = (Resolve-Path -LiteralPath (Join-Path $scriptDirectory "serve-collector.ps1")).Path
$inboxPath = Join-Path $scriptDirectory "data\inbox"
[IO.Directory]::CreateDirectory($inboxPath) | Out-Null

$edgeWindow = Find-JwxtEdgeWindow
$originalAddress = Get-Address $edgeWindow
$originalTab = Get-SelectedTab $edgeWindow
$originalTabRuntimeId = if ($originalTab) { Get-TabRuntimeId $originalTab } else { $null }
$reuseOriginalTab = $null -eq $originalTab
Focus-EdgeWindow $edgeWindow
$temporaryTabOpened = $false
$temporaryTab = $null
$temporaryTabRuntimeId = $null
$statusPath = $null
$progressPath = $null
$shutdownPath = $null
$serverProcess = $null
try {
    $port = Get-AvailableLoopbackPort
    if ($ResumeNonce) {
        $nonce = $ResumeNonce.ToLowerInvariant()
    }
    else {
        $nonceBytes = [byte[]]::new(32)
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try {
            $rng.GetBytes($nonceBytes)
        }
        finally {
            $rng.Dispose()
        }
        $nonce = ($nonceBytes | ForEach-Object { $_.ToString("x2") }) -join ""
    }
    $statusPath = Join-Path ([IO.Path]::GetTempPath()) "aoxiang-catalog-$nonce.status"
    $progressPath = Join-Path ([IO.Path]::GetTempPath()) "aoxiang-catalog-$nonce.progress"
    $shutdownPath = Join-Path ([IO.Path]::GetTempPath()) "aoxiang-catalog-$nonce.shutdown"
    $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd("\") + "\"
    foreach ($controlPath in @($statusPath, $progressPath, $shutdownPath)) {
        $fullControlPath = [IO.Path]::GetFullPath($controlPath)
        if (
            -not $fullControlPath.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) -or
            [IO.Path]::GetFileName($fullControlPath) -notmatch "^aoxiang-catalog-[a-f0-9]{64}\.(status|progress|shutdown)$"
        ) {
            throw "一次性控制文件路径校验失败"
        }
        if (Test-Path -LiteralPath $fullControlPath -PathType Leaf) {
            Remove-Item -LiteralPath $fullControlPath -Force
        }
    }
    Write-Output "resume_nonce=$nonce"
    $temporaryTabMarker = "翱翔采集:$($nonce.Substring(0, 12))"
    $serverArguments = @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", $serverPath,
        "-ScriptPath", $collectorPath,
        "-Port", $port,
        "-StatusPath", $statusPath,
        "-ProgressPath", $progressPath,
        "-ShutdownPath", $shutdownPath,
        "-ExpectedNonce", $nonce,
        "-LifetimeSeconds", $CompletionTimeoutSeconds
    )
    $serverProcess = Start-Process -FilePath "powershell.exe" -ArgumentList $serverArguments -WindowStyle Hidden -PassThru
    $readyUrl = "http://127.0.0.1:$port/collector.user.js"
    $readyDeadline = [DateTime]::UtcNow.AddSeconds(10)
    $ready = $false
    while ([DateTime]::UtcNow -lt $readyDeadline -and -not $ready) {
        if ($serverProcess.HasExited) {
            throw "一次性采集服务器启动失败"
        }
        try {
            $readyResponse = Invoke-WebRequest -UseBasicParsing -Uri $readyUrl -TimeoutSec 2
            $ready = (
                $readyResponse.StatusCode -eq 200 -and
                $readyResponse.Content -match "@name\s+翱翔书库课程目录采集器"
            )
        }
        catch {
            Start-Sleep -Milliseconds 200
        }
    }
    if (-not $ready) {
        throw "一次性采集服务器未在 10 秒内就绪"
    }

    if (-not $reuseOriginalTab) {
        Focus-EdgeWindow $edgeWindow
        [System.Windows.Forms.SendKeys]::SendWait("^t")
        $temporaryTabOpened = $true
        Start-Sleep -Milliseconds 500
        $temporaryTab = Get-SelectedTab $edgeWindow
        if (-not $temporaryTab) {
            [System.Windows.Forms.SendKeys]::SendWait("^w")
            $temporaryTabOpened = $false
            throw "Edge 新标签页未暴露可追踪的 UI Automation 元素，已安全关闭"
        }
        $temporaryTabRuntimeId = Get-TabRuntimeId $temporaryTab
    }
    else {
        Write-Output "Edge 未暴露标签页元素；控制器将复用当前教务标签页并在结束后恢复原地址。"
    }
    Set-Address $edgeWindow $readyUrl
    Start-Sleep -Seconds $InstallWaitSeconds
    Focus-EdgeWindow $edgeWindow
    Invoke-InstallButton $edgeWindow $readyUrl
    Start-Sleep -Seconds 2

    if (-not $reuseOriginalTab) {
        $trackedTemporaryTab = Find-TabByRuntimeId $edgeWindow $temporaryTabRuntimeId
        if ($trackedTemporaryTab) {
            Select-Tab $trackedTemporaryTab
        }
        else {
            Focus-EdgeWindow $edgeWindow
            [System.Windows.Forms.SendKeys]::SendWait("^t")
            Start-Sleep -Milliseconds 500
            $temporaryTab = Get-SelectedTab $edgeWindow
            if (-not $temporaryTab) {
                [System.Windows.Forms.SendKeys]::SendWait("^w")
                throw "Tampermonkey 安装页关闭后无法追踪新建的采集标签页"
            }
            $temporaryTabRuntimeId = Get-TabRuntimeId $temporaryTab
        }
    }

    $callbackUrl = "http://127.0.0.1:$port/complete"
    $config = @{ nonce = $nonce; callback_url = $callbackUrl } | ConvertTo-Json -Compress
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($config)).TrimEnd("=").Replace("+", "-").Replace("/", "_")
    Set-Address $edgeWindow "$CatalogUrl#aoxiang-catalog=$encoded"
    Start-Sleep -Seconds 2
    $launchedUri = [Uri](Get-Address $edgeWindow)
    if ($launchedUri.Scheme -ne "https" -or $launchedUri.Host -ne "jwxt.nwpu.edu.cn") {
        throw "采集标签页未进入 https://jwxt.nwpu.edu.cn，已拒绝继续"
    }
    Write-Output "已启动当前学期及此前三个学期的低频课程采集。"

    $deadline = [DateTime]::UtcNow.AddSeconds($CompletionTimeoutSeconds)
    $lastProgressAt = [DateTime]::UtcNow
    $lastProgressWrite = [DateTime]::MinValue
    $lastReportedCount = -250
    $lastReportedTerm = ""
    $planReported = $false
    while ([DateTime]::UtcNow -lt $deadline -and -not (Test-Path -LiteralPath $statusPath)) {
        if ($serverProcess.HasExited) {
            throw "一次性采集服务器在完成回调前退出"
        }
        if (Test-Path -LiteralPath $progressPath -PathType Leaf) {
            $progressItem = Get-Item -LiteralPath $progressPath
            if ($progressItem.LastWriteTimeUtc -gt $lastProgressWrite) {
                try {
                    $progress = Get-Content -Raw -Encoding UTF8 -LiteralPath $progressPath | ConvertFrom-Json
                    $lastProgressWrite = $progressItem.LastWriteTimeUtc
                    $lastProgressAt = [DateTime]::UtcNow
                    if (-not $planReported -and @($progress.planned_terms).Count -eq 4) {
                        Write-Output "capture_plan current=$($progress.current_term) terms=$(@($progress.planned_terms) -join ',') available=$($progress.available_term_count)"
                        $planReported = $true
                    }
                    if (
                        $progress.count -ge ($lastReportedCount + 250) -or
                        $progress.term -ne $lastReportedTerm -or
                        $progress.stage -eq "term_completed"
                    ) {
                        Write-Output "capture_progress stage=$($progress.stage) term=$($progress.term) records=$($progress.count)"
                        $lastReportedCount = [int]$progress.count
                        $lastReportedTerm = [string]$progress.term
                    }
                }
                catch {
                    Start-Sleep -Milliseconds 100
                }
            }
        }
        if (([DateTime]::UtcNow - $lastProgressAt).TotalMinutes -gt 5) {
            throw "采集进度超过 5 分钟未更新，已安全停止"
        }
        Start-Sleep -Seconds 1
    }
    if (-not (Test-Path -LiteralPath $statusPath)) {
        throw "等待采集器下载完成超时"
    }
    $completion = Get-Content -Raw -Encoding UTF8 -LiteralPath $statusPath | ConvertFrom-Json
    if ($completion.status -eq "failed") {
        if (Test-Path -LiteralPath $progressPath -PathType Leaf) {
            try {
                $failureProgress = Get-Content -Raw -Encoding UTF8 -LiteralPath $progressPath |
                    ConvertFrom-Json
                Write-Output "capture_progress stage=$($failureProgress.stage) term=$($failureProgress.term) records=$($failureProgress.count)"
            }
            catch {
                Write-Warning "采集失败且最后一条进度心跳不可读"
            }
        }
        Dismiss-CollectorFailureAlert $edgeWindow
        throw "采集器失败并已安全停止：$($completion.error_code)。可使用 -ResumeNonce $nonce 恢复课程断点"
    }
    if ($completion.status -ne "completed") {
        throw "采集器未返回成功状态"
    }

    if ($DownloadsPath) {
        if (-not [IO.Path]::IsPathFullyQualified($DownloadsPath)) {
            throw "-DownloadsPath 必须是绝对路径"
        }
        if (-not (Test-Path -LiteralPath $DownloadsPath -PathType Container)) {
            throw "-DownloadsPath 目录不存在"
        }
        $resolvedDownloadDirectory = (Resolve-Path -LiteralPath $DownloadsPath).Path
    }
    else {
        $resolvedDownloadDirectory = (
            New-Object -ComObject Shell.Application
        ).Namespace("shell:Downloads").Self.Path
        $resolvedDownloadDirectory = (
            Resolve-Path -LiteralPath $resolvedDownloadDirectory
        ).Path
    }
    $downloadDeadline = [DateTime]::UtcNow.AddSeconds(30)
    $capturePath = Join-Path $resolvedDownloadDirectory ([IO.Path]::GetFileName($completion.filename))
    while ([DateTime]::UtcNow -lt $downloadDeadline -and -not (Test-Path -LiteralPath $capturePath)) {
        Start-Sleep -Milliseconds 500
    }
    if (-not (Test-Path -LiteralPath $capturePath)) {
        throw "下载完成回调已收到，但未在 Downloads 中定位精确采集文件"
    }
    $resolvedCapture = (Resolve-Path -LiteralPath $capturePath).Path
    $resolvedDownloads = $resolvedDownloadDirectory.TrimEnd("\") + "\"
    if (-not $resolvedCapture.StartsWith($resolvedDownloads, [StringComparison]::OrdinalIgnoreCase)) {
        throw "下载文件不在系统 Downloads 目录"
    }
    $destination = Join-Path $inboxPath ([IO.Path]::GetFileName($resolvedCapture))
    if (Test-Path -LiteralPath $destination) {
        throw "ignored inbox 中已存在同名采集文件"
    }
    Move-Item -LiteralPath $resolvedCapture -Destination $destination

    $mappingArguments = @()
    if ($TeachingUnitMapPath) {
        if (-not [IO.Path]::IsPathFullyQualified($TeachingUnitMapPath)) {
            throw "-TeachingUnitMapPath 必须是绝对路径"
        }
        if (-not (Test-Path -LiteralPath $TeachingUnitMapPath -PathType Leaf)) {
            throw "-TeachingUnitMapPath 文件不存在"
        }
        $resolvedTeachingUnitMap = (Resolve-Path -LiteralPath $TeachingUnitMapPath).Path
        $mappingArguments = @("--teaching-unit-map", $resolvedTeachingUnitMap)
    }
    else {
        Write-Output "未提供显式开课单位映射；新建 teaching_units 的 college_id 将保持为空"
    }

    $catalogPath = [IO.Path]::ChangeExtension($destination, ".catalog.json")
    $workbookPath = [IO.Path]::ChangeExtension($destination, ".review.xlsx")
    $summaryPath = [IO.Path]::ChangeExtension($destination, ".summary.json")
    $samplePath = [IO.Path]::ChangeExtension($destination, ".sample.json")
    $dryRunPath = [IO.Path]::ChangeExtension($destination, ".dry-run.json")
    Invoke-CatalogCli @("convert", $destination, $catalogPath) $backendPath | Write-Output
    Invoke-CatalogCli @("validate", $catalogPath) $backendPath | Write-Output
    Invoke-CatalogCli @("workbook", $catalogPath, "--output", $workbookPath) $backendPath | Write-Output
    $catalogPayload = Get-Content -Raw -Encoding UTF8 -LiteralPath $catalogPath | ConvertFrom-Json
    $recordCount = @($catalogPayload.records).Count
    $textbookRecordCount = @(
        $catalogPayload.records | Where-Object { @($_.textbooks).Count -gt 0 }
    ).Count
    $textbookLinkCount = [int](
        $catalogPayload.records |
            ForEach-Object { @($_.textbooks).Count } |
            Measure-Object -Sum
    ).Sum
    $warningCount = [int](
        $catalogPayload.records |
            ForEach-Object { @($_.warnings).Count } |
            Measure-Object -Sum
    ).Sum
    $teachingUnitRecordCount = @(
        $catalogPayload.records |
            Where-Object { $_.teaching_unit_code -or $_.teaching_unit_name }
    ).Count
    $termStats = @(
        $catalogPayload.records |
            Group-Object -Property term |
            Sort-Object -Property Name |
            ForEach-Object {
                $termRows = @($_.Group)
                [ordered]@{
                    term = $_.Name
                    records = $_.Count
                    records_with_textbooks = @(
                        $termRows | Where-Object { @($_.textbooks).Count -gt 0 }
                    ).Count
                    records_with_teaching_unit = @(
                        $termRows | Where-Object { $_.teaching_unit_code -or $_.teaching_unit_name }
                    ).Count
                }
            }
    )
    if ($recordCount -eq 0 -or $termStats.Count -ne 4) {
        throw "目录摘要不满足四学期非空要求，控制器拒绝 apply"
    }
    if ($textbookLinkCount -ne 0) {
        throw "课程目录采集模式不接受教材详情；检测到旧断点或异常教材数据，控制器拒绝 apply"
    }
    $catalogChecksum = (Get-FileHash -Algorithm SHA256 -LiteralPath $catalogPath).Hash.ToLowerInvariant()
    $summary = [ordered]@{
        schema_version = "aoxiang-catalog-summary-v1"
        catalog_sha256 = $catalogChecksum
        records = $recordCount
        records_with_textbooks = $textbookRecordCount
        textbook_links = $textbookLinkCount
        textbook_capture_mode = "deferred_to_listing"
        records_with_teaching_unit = $teachingUnitRecordCount
        collector_warnings = $warningCount
        terms = $termStats
    }
    $summary | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $summaryPath -Encoding UTF8
    $summary | ConvertTo-Json -Depth 6 | Write-Output
    $samples = @(
        $catalogPayload.records |
            Group-Object -Property term |
            Sort-Object -Property Name |
            ForEach-Object {
                @($_.Group | Get-Random -Count ([Math]::Min(5, $_.Count))) |
                    ForEach-Object {
                        [ordered]@{
                            term = $_.term
                            external_id = $_.external_id
                            lesson_code = $_.lesson_code
                            course_code = $_.course_code
                            course_name = $_.course_name
                            credit = $_.credit
                            teaching_unit_code = $_.teaching_unit_code
                            teaching_unit_name = $_.teaching_unit_name
                            textbooks = @($_.textbooks)
                            warnings = @($_.warnings)
                        }
                    }
            }
    )
    [ordered]@{
        schema_version = "aoxiang-catalog-sample-v1"
        catalog_sha256 = $catalogChecksum
        sampled_at = [DateTime]::UtcNow.ToString("o")
        records = $samples
    } | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $samplePath -Encoding UTF8
    $dryRunOutput = Invoke-CatalogCli (@("dry-run", $catalogPath) + $mappingArguments) $backendPath
    Write-Output $dryRunOutput
    $dryRunReport = $dryRunOutput | ConvertFrom-Json
    $dryRunReport | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $dryRunPath -Encoding UTF8
    if ($dryRunReport.stats.conflicts -ne 0 -or $dryRunReport.stats.errors -ne 0) {
        throw "dry-run 存在阻断冲突或错误，控制器拒绝 apply"
    }
    $firstOutput = Invoke-CatalogCli (@("apply", $catalogPath) + $mappingArguments) $backendPath
    $firstReport = $firstOutput | ConvertFrom-Json
    if ($firstReport.stats.conflicts -ne 0 -or $firstReport.stats.errors -ne 0) {
        throw "首次导入报告含冲突或错误"
    }
    Write-Output $firstOutput
    $secondOutput = Invoke-CatalogCli (@("apply", $catalogPath) + $mappingArguments) $backendPath
    $secondReport = $secondOutput | ConvertFrom-Json
    if (
        $secondReport.stats.added -ne 0 -or
        $secondReport.stats.updated -ne 0 -or
        $secondReport.stats.deactivated -ne 0 -or
        $secondReport.stats.conflicts -ne 0 -or
        $secondReport.stats.errors -ne 0
    ) {
        throw "二次导入幂等检查失败：新增、更新、停用、冲突或错误不为 0"
    }
    Write-Output $secondOutput
    Write-Output "采集文件已进入 ignored inbox，转换、校验、预演和两次幂等导入均完成。"
}
finally {
    if ($statusPath -and (Test-Path -LiteralPath $statusPath)) {
        Remove-Item -LiteralPath $statusPath -Force
    }
    if ($progressPath -and (Test-Path -LiteralPath $progressPath)) {
        Remove-Item -LiteralPath $progressPath -Force
    }
    if ($temporaryTabOpened -and $temporaryTabRuntimeId) {
        try {
            Focus-EdgeWindow $edgeWindow
            $trackedTemporaryTab = Find-TabByRuntimeId $edgeWindow $temporaryTabRuntimeId
            if (-not $trackedTemporaryTab) {
                $trackedTemporaryTab = Find-TabByNameMarker $edgeWindow $temporaryTabMarker
            }
            if (-not $trackedTemporaryTab) {
                throw "本次临时标签页已不存在"
            }
            Select-Tab $trackedTemporaryTab
            [System.Windows.Forms.SendKeys]::SendWait("^w")
            Start-Sleep -Seconds 1
        }
        catch {
            Write-Warning "无法重新定位本次临时标签页；为避免关闭用户标签页，已将其保留"
        }
    }
    if ($originalTabRuntimeId) {
        try {
            $trackedOriginalTab = Find-TabByRuntimeId $edgeWindow $originalTabRuntimeId
            if (-not $trackedOriginalTab) {
                throw "原标签页已不存在"
            }
            Select-Tab $trackedOriginalTab
            if ((Get-Address $edgeWindow) -ne $originalAddress) {
                Write-Warning "原标签页地址已由外部操作改变，控制器未覆盖该地址"
            }
        }
        catch {
            Write-Warning "无法重新选中原 Edge 标签页；控制器未关闭或改写其他标签页"
        }
    }
    elseif ($reuseOriginalTab) {
        try {
            $currentAddress = Get-Address $edgeWindow
            $currentUri = [Uri]$currentAddress
            $controllerOwnsAddress = (
                $currentUri.Host -eq "jwxt.nwpu.edu.cn" -or
                $currentUri.Host -eq "127.0.0.1" -or
                @("chrome-extension", "extension") -contains $currentUri.Scheme
            )
            if ($controllerOwnsAddress -and $currentAddress -ne $originalAddress) {
                Set-Address $edgeWindow $originalAddress
            }
            elseif (-not $controllerOwnsAddress) {
                Write-Warning "当前标签页已由外部操作切换到其他站点，控制器未覆盖该地址"
            }
        }
        catch {
            Write-Warning "无法恢复复用的原 Edge 标签页；控制器未关闭浏览器或其他标签页"
        }
    }
    if ($shutdownPath) {
        Set-Content -LiteralPath $shutdownPath -Value "stop" -Encoding ASCII
    }
    if ($serverProcess -and -not $serverProcess.WaitForExit(3000)) {
        Stop-Process -Id $serverProcess.Id -Force
    }
    if ($shutdownPath -and (Test-Path -LiteralPath $shutdownPath)) {
        Remove-Item -LiteralPath $shutdownPath -Force
    }
}
