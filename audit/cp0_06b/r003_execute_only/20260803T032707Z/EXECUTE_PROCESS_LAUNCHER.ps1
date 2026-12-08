$ErrorActionPreference = 'Stop'

$auditDirectory = 'D:\WKU_CIS\Advanced Artificial Intelligence\audit\cp0_06b\r003_execute_only\20260803T032707Z'
$packageDirectory = 'D:\WKU_CIS\Advanced Artificial Intelligence\CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3_a2'
$executionRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence\execution\cp0_06b'
$childPowerShell = 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
$exactCommand = '.\scripts\run_cp0_06b.ps1 -Execute'
$selectedPython = 'D:\WKU_CIS\Advanced Artificial Intelligence\CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package\execution\.venv\Scripts\python.exe'
$selectedPythonSha256 = 'b70275ad94210fce7548761143be5e177769721045e287bb6c80aac3f928c65b'

$receiptPath = Join-Path $auditDirectory 'EXECUTE_COMMAND_RECEIPT.json'
$stdoutPath = Join-Path $auditDirectory 'EXECUTE_STDOUT.txt'
$stderrPath = Join-Path $auditDirectory 'EXECUTE_STDERR.txt'
$exitCodePrimitivePath = Join-Path $auditDirectory 'EXECUTE_EXIT_CODE_PRIMITIVE.txt'
$launchGuardPath = Join-Path $auditDirectory 'EXECUTE_LAUNCH_GUARD.json'

foreach ($path in @($receiptPath, $stdoutPath, $stderrPath, $exitCodePrimitivePath, $launchGuardPath)) {
    if (Test-Path -LiteralPath $path) {
        throw "Formal Execute evidence path already exists; refusing a second invocation: $path"
    }
}

$gate = Get-Content -LiteralPath (Join-Path $auditDirectory 'PRE_EXECUTE_GATE_RESULT.json') -Raw | ConvertFrom-Json
if ($gate.status -ne 'PASS') {
    throw 'Pre-Execute gate is not PASS; formal Execute was not started.'
}

$utf8 = New-Object System.Text.UTF8Encoding($false)
$startUtc = [DateTime]::UtcNow
$stopwatch = [Diagnostics.Stopwatch]::StartNew()

$launchGuard = [ordered]@{
    schema = 'cp0_06b_r003_execute_launch_guard_v1'
    exact_command = $exactCommand
    invocation_count = 1
    launcher_process_id = [int]$PID
    launch_utc = $startUtc.ToString('o')
}
[IO.File]::WriteAllText(
    $launchGuardPath,
    ($launchGuard | ConvertTo-Json -Depth 3) + "`n",
    $utf8
)

$startInfo = New-Object Diagnostics.ProcessStartInfo
$startInfo.FileName = $childPowerShell
$startInfo.Arguments = '-NoProfile -NonInteractive -Command ".\scripts\run_cp0_06b.ps1 -Execute"'
$startInfo.WorkingDirectory = $packageDirectory
$startInfo.UseShellExecute = $false
$startInfo.CreateNoWindow = $true
$startInfo.RedirectStandardOutput = $true
$startInfo.RedirectStandardError = $true
$startInfo.StandardOutputEncoding = $utf8
$startInfo.StandardErrorEncoding = $utf8

$process = New-Object Diagnostics.Process
$process.StartInfo = $startInfo

if (-not $process.Start()) {
    throw 'The dedicated Execute child process did not start.'
}

$childProcessId = [int]$process.Id
$process.WaitForExit()

# This integer is captured and persisted immediately after child termination,
# before stdout, stderr, filesystem objects, or provider objects are read.
[int]$wrapperExitCode = $process.ExitCode
[IO.File]::WriteAllText(
    $exitCodePrimitivePath,
    $wrapperExitCode.ToString([Globalization.CultureInfo]::InvariantCulture) + "`n",
    $utf8
)

$stopwatch.Stop()
$endUtc = [DateTime]::UtcNow

$stdout = [string]$process.StandardOutput.ReadToEnd()
$stderr = [string]$process.StandardError.ReadToEnd()
[IO.File]::WriteAllText($stdoutPath, $stdout, $utf8)
[IO.File]::WriteAllText($stderrPath, $stderr, $utf8)

$childPowerShellSha256 = (Get-FileHash -LiteralPath $childPowerShell -Algorithm SHA256).Hash.ToLowerInvariant()
$r004Created = Test-Path -LiteralPath (Join-Path $executionRoot 'r004')

$receipt = [ordered]@{
    schema = 'cp0_06b_r003_execute_command_receipt_v1'
    exact_command = $exactCommand
    invocation_count = 1
    package_working_directory = $packageDirectory
    child_powershell_path = $childPowerShell
    child_powershell_sha256 = $childPowerShellSha256
    child_process_id = $childProcessId
    start_utc = $startUtc.ToString('o')
    end_utc = $endUtc.ToString('o')
    elapsed_seconds = [double]$stopwatch.Elapsed.TotalSeconds
    wrapper_exit_code = [int]$wrapperExitCode
    direct_exit_code_capture = $true
    exit_code_primitive_path = $exitCodePrimitivePath
    launch_guard_path = $launchGuardPath
    stdout = $stdout
    stderr = $stderr
    stdout_path = $stdoutPath
    stderr_path = $stderrPath
    selected_python_path = $selectedPython
    selected_python_sha256 = $selectedPythonSha256
    discovery_rerun = $false
    preflight_rerun = $false
    execute_invocation_count = 1
    r004_created = [bool]$r004Created
    historical_discovery_qualification = @(
        'WRAPPER_EXIT_SCALAR_NOT_DIRECTLY_PERSISTED',
        'SUCCESS_RETURN_DETERMINISTICALLY_RECONSTRUCTED'
    )
}

[IO.File]::WriteAllText(
    $receiptPath,
    ($receipt | ConvertTo-Json -Depth 6) + "`n",
    $utf8
)

$process.Dispose()
exit $wrapperExitCode
