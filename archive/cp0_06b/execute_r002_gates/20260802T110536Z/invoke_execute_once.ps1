$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$project = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$package = Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2'
$r002 = Join-Path $project 'execution\cp0_06b\r002'
$gate = Join-Path $project 'archive\cp0_06b\execute_r002_gates\20260802T110536Z'
$preGate = Get-Content -Raw -LiteralPath (Join-Path $gate '00_PRE_EXECUTE_GATE.json') | ConvertFrom-Json
if ($preGate.result -ne 'PASS' -or [int]$preGate.failure_count -ne 0) { throw 'Pre-Execute gate is not PASS' }
if (Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r003')) { throw 'r003 exists at invocation boundary' }
$forbidden = @('FORMAL_EXECUTION_STARTED.json','POST_EXECUTION_PROTECTED_INPUT_INVENTORY.json','TECHNICAL_EXECUTION_STATUS.json','BLOCKED_STATUS.json','run_a','run_b','comparison','return_to_chat','CP0-06B_r002_Return_To_Chat.zip','CP0-06B_r002_Return_To_Chat.zip.sha256')
$found = @(Get-ChildItem -LiteralPath $r002 -Recurse -Force | Where-Object { $forbidden -contains $_.Name })
if ($found.Count -ne 0) { throw 'r002 is not clean at invocation boundary' }
$files = @(Get-ChildItem -LiteralPath $r002 -Recurse -File)
if ($files.Count -ne 8 -or (($files | Measure-Object Length -Sum).Sum) -ne 493385) { throw 'r002 eight-file boundary state drifted' }
$free = [IO.DriveInfo]::new('D').AvailableFreeSpace
if ($free -lt 21474836480) { throw 'BLOCKED_INSUFFICIENT_OUTPUT_CAPACITY_BEFORE_EXECUTE' }

$stdoutPath = Join-Path $gate '01_EXECUTE_WRAPPER.stdout.txt'
$stderrPath = Join-Path $gate '01_EXECUTE_WRAPPER.stderr.txt'
$receiptPath = Join-Path $gate '01_EXECUTE_WRAPPER_INVOCATION.json'
foreach ($path in @($stdoutPath,$stderrPath,$receiptPath)) { if (Test-Path -LiteralPath $path) { throw "Append-only invocation evidence already exists: $path" } }
$before = @(Get-ChildItem -LiteralPath (Join-Path $project 'execution\cp0_06b') -Directory | Sort-Object Name | Select-Object -ExpandProperty Name)
$start = [DateTime]::UtcNow.ToString('o')
Push-Location $package
try {
    $stdoutLines = @(& .\scripts\run_cp0_06b.ps1 -Execute 2> $stderrPath)
    $exitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
$end = [DateTime]::UtcNow.ToString('o')
$stdoutText = if ($stdoutLines.Count) { ($stdoutLines | ForEach-Object { [string]$_ }) -join "`r`n" } else { '' }
if ($stdoutText.Length) { $stdoutText += "`r`n" }
[IO.File]::WriteAllText($stdoutPath,$stdoutText,[Text.UTF8Encoding]::new($false))
$stderrText = if (Test-Path -LiteralPath $stderrPath) { Get-Content -Raw -LiteralPath $stderrPath } else { '' }
$after = @(Get-ChildItem -LiteralPath (Join-Path $project 'execution\cp0_06b') -Directory | Sort-Object Name | Select-Object -ExpandProperty Name)
$receipt = [ordered]@{
    receipt_schema = 'cp0_06b_r002_execute_wrapper_invocation_v1'
    command = '.\scripts\run_cp0_06b.ps1 -Execute'
    working_directory = $package
    start_utc = $start
    end_utc = $end
    free_disk_bytes_immediately_before_execute = [int64]$free
    exit_code = [int]$exitCode
    stdout_path = $stdoutPath
    stderr_path = $stderrPath
    stdout = $stdoutText
    stderr = $stderrText
    revision_directories_before = $before
    revision_directories_after = $after
    r003_exists_after = Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r003')
}
[IO.File]::WriteAllText($receiptPath,(($receipt | ConvertTo-Json -Depth 20)+"`n"),[Text.UTF8Encoding]::new($false))
$receipt | ConvertTo-Json -Depth 20
exit $exitCode
