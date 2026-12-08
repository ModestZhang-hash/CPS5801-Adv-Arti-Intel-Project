$ErrorActionPreference = "Stop"
$ExecutionRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PackageRoot = Split-Path -Parent $ExecutionRoot
$Venv = Join-Path $ExecutionRoot ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"
$Logs = Join-Path $ExecutionRoot "logs"
$Reports = Join-Path $ExecutionRoot "reports"

New-Item -ItemType Directory -Force -Path $Logs | Out-Null
New-Item -ItemType Directory -Force -Path $Reports | Out-Null

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python launcher 'py' is unavailable. Install CPython 3.13.14 for Windows x64."
}

$Version = & py -3.13 -c "import platform; print(platform.python_version())"
if ($Version.Trim() -ne "3.13.14") {
    throw "Frozen runtime mismatch. Required CPython 3.13.14; found $Version"
}

if (-not (Test-Path $Python)) {
    & py -3.13 -m venv $Venv
}

& $Python (Join-Path $ExecutionRoot "verify_handoff_integrity.py") --package-root $PackageRoot
if ($LASTEXITCODE -ne 0) {
    throw "Handoff package integrity verification failed."
}

& $Python (Join-Path $ExecutionRoot "preflight_check.py") --execution-root $ExecutionRoot
if ($LASTEXITCODE -ne 0) {
    throw "CP0-04B preflight failed. Read reports\preflight_report.json and return the block to Chat."
}

$Stdout = Join-Path $Logs "execution_stdout.log"
$Stderr = Join-Path $Logs "execution_stderr.log"

& $Python (Join-Path $ExecutionRoot "cp0_04b_acquire_verify.py") --root $ExecutionRoot --attempts 3 --timeout-seconds 180 1> $Stdout 2> $Stderr
$Code = $LASTEXITCODE
Get-Content $Stdout
if ($Code -ne 0) {
    Write-Error "CP0-04B did not pass. Review reports and logs. CP0-04 remains open; CP0-05 remains blocked."
}
exit $Code
