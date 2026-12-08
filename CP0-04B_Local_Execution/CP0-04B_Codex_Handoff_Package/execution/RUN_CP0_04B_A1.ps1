$ErrorActionPreference = "Stop"
$ExecutionRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PackageRoot = Split-Path -Parent $ExecutionRoot
$Python = Join-Path $ExecutionRoot ".venv\Scripts\python.exe"
$Logs = Join-Path $ExecutionRoot "logs"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Project-local CPython environment is missing: $Python"
}

$RuntimeCheck = & $Python -B -c "import json,platform,sys; print(json.dumps({'implementation':platform.python_implementation(),'version':platform.python_version(),'architecture':platform.machine(),'gil_enabled':bool(getattr(sys,'_is_gil_enabled',lambda:True)())}))"
$Runtime = $RuntimeCheck | ConvertFrom-Json
if (
    $Runtime.implementation -ne "CPython" -or
    $Runtime.version -ne "3.13.14" -or
    $Runtime.architecture -notin @("AMD64", "x86_64") -or
    -not $Runtime.gil_enabled
) {
    throw "Frozen runtime check failed: $RuntimeCheck"
}

& $Python -B (Join-Path $ExecutionRoot "verify_handoff_integrity.py") --package-root $PackageRoot
if ($LASTEXITCODE -ne 0) {
    throw "Original handoff package integrity verification failed."
}

$Stdout = Join-Path $Logs "execution_stdout.log"
$Stderr = Join-Path $Logs "execution_stderr.log"

& $Python -B (Join-Path $ExecutionRoot "cp0_04b_a1_resume.py") --root $ExecutionRoot 1>> $Stdout 2>> $Stderr
$Code = $LASTEXITCODE
Get-Content -LiteralPath $Stdout -Tail 500
if ($Code -ne 0) {
    Write-Error "CP0-04B-A1 did not pass. CP0-04 remains open; CP0-05 remains blocked."
}
exit $Code
