"""课程采集控制器的离线安全与闭环契约测试。"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
CRAWLER = ROOT / "scripts" / "course-crawler"


def read(name: str) -> str:
    return (CRAWLER / name).read_text(encoding="utf-8")


def test_controller_uses_ui_automation_and_validates_jwxt():
    controller = read("run-edge-collector.ps1")
    collector = read("collector.user.js")
    assert "[string[]]$Terms" not in controller
    assert "UIAutomationClient" in controller
    assert '$ErrorActionPreference = "Stop"' in controller
    assert "AoxiangWindowActivation" in controller
    assert "GetForegroundWindow() -ne $handle" in controller
    assert "AppActivate($Window.Current.ProcessId)" in controller
    assert "SwitchToThisWindow($handle, $true)" in controller
    assert "$pattern.SetValue($Address)" in controller
    assert 'ClassName -eq "OmniboxViewViews"' in controller
    assert "AutomationElement]::FromHandle($handle)" in controller
    assert 'Host -eq "jwxt.nwpu.edu.cn"' in controller
    assert "SendKeys($triggerUrl)" not in controller
    assert 'SendKeys]::SendWait("{ENTER}")' in controller
    assert "Start-Process -FilePath $edgePath" not in controller
    assert "$reuseOriginalTab" in controller
    assert "控制器将复用当前教务标签页" in controller
    assert "Find-TabByRuntimeId" in controller
    assert "Find-TabByNameMarker" in controller
    assert "$temporaryTabRuntimeId" in controller
    assert "[翱翔采集:${config.nonce.slice(0, 12)}]" in collector
    assert "Dismiss-CollectorFailureAlert" in controller
    assert "课程目录采集已停止：*" in controller


def test_controller_never_reads_browser_secrets_or_closes_process():
    scripts = read("run-edge-collector.ps1") + read("serve-collector.ps1")
    forbidden = [
        r"document\.cookie",
        r"Get-Cookie",
        r"Network\.getAllCookies",
        r"--user-data-dir",
        r"Stop-Process[^\n]*msedge",
        r"taskkill[^\n]*msedge",
        r"CloseMainWindow",
    ]
    for pattern in forbidden:
        assert re.search(pattern, scripts, re.IGNORECASE) is None
    assert 'SendWait("^w")' in scripts
    assert "$originalAddress" in scripts
    assert "$controllerOwnsAddress" in scripts
    assert "Stop-Process -Id $serverProcess.Id" in scripts
    assert "$pending = $null" in scripts
    assert "if (-not $pending)" in scripts
    assert "Invoke-WebRequest -UseBasicParsing -Uri $readyUrl" in scripts
    assert 'AbsolutePath -eq "/progress"' in scripts
    assert 'AbsolutePath -eq "/term-plan"' in scripts
    assert "capture_plan current=" in scripts
    assert '"term_control_changed"' in scripts
    assert "capture_progress stage=" in scripts
    assert "$failureProgress.stage" in scripts
    assert "超过 5 分钟未更新" in scripts


def test_nonce_checkpoint_and_capture_whitelist_are_isolated():
    collector = read("collector.user.js")
    assert 'schema_version: "nwpu-capture-v1"' in collector
    assert "discoverTerms(options)" in collector
    assert "const currentTerm = academicTermForDate(new Date());" in collector
    assert "selectTermWindow(entries, currentTerm)" in collector
    assert '"term_discovery"' in collector
    assert "currentIndex - 3" in collector
    assert "aoxiang-checkpoint-${options.nonce}" in collector
    assert "value.nonce !== nonce" in collector
    assert "JSON.stringify(value.terms)" in collector
    assert "termsFromCheckpoint(storedCheckpoint, options.nonce)" in collector
    assert "断点学期已不在当前教务下拉框中" in collector
    assert "GM_deleteValue(checkpointKey)" in collector
    assert "stableNameSourceCode(unitName)" in collector
    assert "课程表缺少可识别的学分表头" in collector
    assert "CREDIT_COLUMN_INDEX" not in collector
    assert "normalizeTermLabel" in collector
    assert "status=failed&error_code=" in collector
    assert collector.count("saveCheckpoint(") >= 4
    assert "/student/for-std-lessons/info/" not in collector
    assert "fetch(" not in collector
    assert "textbooks: []" in collector
    assert "已拒绝静默截断" in collector
    assert "actualTermRecords !== expectedTermRecords" in collector
    assert "parsePaginationTotal" in collector
    assert "if (!paginationHasNext(paginator.textContent)) return false;" in collector
    assert "document.cookie" not in collector
    assert "localStorage" not in collector
    for forbidden_field in ("teacher", "student_id", "capacity"):
        assert forbidden_field not in collector
    assert re.search(r"\blocation\s*:", collector) is None


def test_download_filename_drives_ignored_inbox_and_import_pipeline():
    controller = read("run-edge-collector.ps1")
    server = read("serve-collector.ps1")
    assert "filename = $filename" in server
    assert "nwpu-capture-" in server
    assert '"data\\inbox"' in controller
    assert "Move-Item -LiteralPath $resolvedCapture" in controller
    for action in ("convert", "validate", "dry-run", "apply"):
        assert f'@("{action}"' in controller
    assert "$secondReport.stats.added -ne 0" in controller
    assert "$secondReport.stats.updated -ne 0" in controller
    assert "CompletionTimeoutSeconds = 129600" in controller
    assert '"iikmkjmpaadaobahmlepeloendndfphd"' in controller
    assert '"dhdgffkkebhmkfjojejmpbldmpobfkfo"' in controller
    assert 'Host -eq "www.tampermonkey.net"' in controller
    assert 'AbsolutePath -eq "/script_installation.php"' in controller
    assert '"#url=$ExpectedSourceUrl"' in controller
    assert '$env:PYTHONIOENCODING = "utf-8"' in controller
    assert "$ResumeNonce" in controller
    assert "RandomNumberGenerator]::Create()" in controller
    assert "Get-AvailableLoopbackPort" in controller
    assert "TcpListener" in controller
    assert "RandomNumberGenerator]::Fill" not in controller
    assert "ToHexString" not in controller
    assert "-DownloadsPath 必须是绝对路径" in controller
    assert "dry-run 存在阻断冲突" in controller
    assert '@("workbook", $catalogPath' in controller
    assert "aoxiang-catalog-summary-v1" in controller
    assert "aoxiang-catalog-sample-v1" in controller
    assert 'ChangeExtension($destination, ".dry-run.json")' in controller
    assert "Get-Random -Count" in controller
    assert 'textbook_capture_mode = "deferred_to_listing"' in controller
    assert "records_with_teaching_unit = $teachingUnitRecordCount" in controller
    assert "课程目录采集模式不接受教材详情" in controller
    assert "$secondReport.stats.deactivated -ne 0" in controller
    assert "$secondReport.stats.conflicts -ne 0" in controller
    assert "$secondReport.stats.errors -ne 0" in controller
    assert 'Write-Output "resume_nonce=$nonce"' in controller
    assert "一次性控制文件路径校验失败" in controller


def test_capture_and_catalog_schemas_are_distinct_and_strict():
    capture = json.loads(read("schema/nwpu-capture-v1.schema.json"))
    catalog = json.loads(read("schema/aoxiang-catalog-v1.schema.json"))
    assert capture["additionalProperties"] is False
    assert catalog["additionalProperties"] is False
    assert capture["properties"]["schema_version"]["const"] == "nwpu-capture-v1"
    assert catalog["properties"]["schema_version"]["const"] == "aoxiang-catalog-v1"
    assert capture["properties"]["terms"]["minItems"] == 4
    assert capture["properties"]["terms"]["maxItems"] == 4
    assert "raw_term" in capture["$defs"]["record"]["required"]
    assert "raw_term" not in catalog["$defs"]["record"]["properties"]
    assert capture["$defs"]["record"]["properties"]["textbooks"]["maxItems"] == 0
    assert catalog["$defs"]["record"]["properties"]["textbooks"]["maxItems"] == 20
