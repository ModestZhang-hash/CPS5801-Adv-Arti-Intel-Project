$ErrorActionPreference = 'Stop'

$packageRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence\CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3_a2'
$auditRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence\audit\cp0_06b\r003_preflight_only\20260803T024145Z'
$childExecutable = 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
$selectedPython = 'D:\WKU_CIS\Advanced Artificial Intelligence\CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package\execution\.venv\Scripts\python.exe'
$exactCommand = '.\scripts\run_cp0_06b.ps1 -PreflightOnly'
$stdoutPath = [System.IO.Path]::Combine($auditRoot, 'PREFLIGHT_STDOUT.txt')
$stderrPath = [System.IO.Path]::Combine($auditRoot, 'PREFLIGHT_STDERR.txt')
$receiptPath = [System.IO.Path]::Combine($auditRoot, 'PREFLIGHT_COMMAND_RECEIPT.json')
$failurePath = [System.IO.Path]::Combine($auditRoot, 'PREFLIGHT_LAUNCHER_FAILURE.json')
$utf8 = [System.Text.UTF8Encoding]::new($false)

function Get-Sha256String([string]$Path) {
    $stream = [System.IO.File]::OpenRead($Path)
    try {
        $sha = [System.Security.Cryptography.SHA256]::Create()
        try {
            $bytes = $sha.ComputeHash($stream)
        }
        finally {
            $sha.Dispose()
        }
    }
    finally {
        $stream.Dispose()
    }
    return ([System.BitConverter]::ToString($bytes)).Replace('-', '').ToLowerInvariant()
}

try {
    $childExecutableSha256 = [string](Get-Sha256String $childExecutable)
    $selectedPythonSha256 = [string](Get-Sha256String $selectedPython)
    $startUtc = [System.DateTime]::UtcNow

    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $childExecutable
    $startInfo.WorkingDirectory = $packageRoot
    $startInfo.Arguments = '-NoLogo -NoProfile -NonInteractive -Command ".\scripts\run_cp0_06b.ps1 -PreflightOnly"'
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $startInfo.StandardOutputEncoding = $utf8
    $startInfo.StandardErrorEncoding = $utf8

    $child = [System.Diagnostics.Process]::new()
    $child.StartInfo = $startInfo
    if (-not $child.Start()) {
        throw 'Dedicated child PowerShell process did not start.'
    }

    $child.WaitForExit()

    # Mandatory primitive capture: this is the first observation after exit.
    [int]$wrapperExitCode = $child.ExitCode
    $endUtc = [System.DateTime]::UtcNow

    # Read only plain strings after the integer exit code has been saved.
    [string]$stdout = $child.StandardOutput.ReadToEnd()
    [string]$stderr = $child.StandardError.ReadToEnd()
    $child.Dispose()

    [System.IO.File]::WriteAllText($stdoutPath, $stdout, $utf8)
    [System.IO.File]::WriteAllText($stderrPath, $stderr, $utf8)

    $receipt = [ordered]@{
        schema = 'cp0_06b_r003_preflight_command_receipt_v1'
        exact_command = [string]$exactCommand
        package_working_directory = [string]$packageRoot
        child_process_executable = [string]$childExecutable
        child_process_executable_sha256 = [string]$childExecutableSha256
        start_utc = [string]$startUtc.ToString('o')
        end_utc = [string]$endUtc.ToString('o')
        elapsed_seconds = [double]($endUtc - $startUtc).TotalSeconds
        wrapper_exit_code = [int]$wrapperExitCode
        stdout = [string]$stdout
        stderr = [string]$stderr
        stdout_path = [string]$stdoutPath
        stderr_path = [string]$stderrPath
        selected_python_path = [string]$selectedPython
        selected_python_sha256 = [string]$selectedPythonSha256
        discovery_rerun = $false
        execute_run = $false
        invocation_count = 1
        historical_discovery_qualification = @(
            'WRAPPER_EXIT_SCALAR_NOT_DIRECTLY_PERSISTED',
            'SUCCESS_RETURN_DETERMINISTICALLY_RECONSTRUCTED'
        )
    }
    [string]$json = $receipt | ConvertTo-Json -Depth 4 -Compress
    [System.IO.File]::WriteAllText($receiptPath, $json + "`n", $utf8)
}
catch {
    $failure = [ordered]@{
        schema = 'cp0_06b_r003_preflight_launcher_failure_v1'
        status = 'PREFLIGHT_COMMAND_EXIT_CODE_NOT_DIRECTLY_CAPTURED'
        captured_utc = [string][System.DateTime]::UtcNow.ToString('o')
        error_type = [string]$_.Exception.GetType().FullName
        error_message = [string]$_.Exception.Message
        discovery_rerun = $false
        execute_run = $false
    }
    [string]$failureJson = $failure | ConvertTo-Json -Depth 3 -Compress
    [System.IO.File]::WriteAllText($failurePath, $failureJson + "`n", $utf8)
    exit 97
}
