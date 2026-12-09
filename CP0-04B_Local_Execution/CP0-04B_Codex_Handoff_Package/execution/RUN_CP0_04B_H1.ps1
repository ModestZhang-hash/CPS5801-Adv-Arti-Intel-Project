$ErrorActionPreference = "Stop"
$ProjectPython = "D:\WKU_CIS\Advanced Artificial Intelligence\CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package\execution\.venv\Scripts\python.exe"
$ExecutionRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PackageRoot = Split-Path -Parent $ExecutionRoot

if (-not (Test-Path -LiteralPath $ProjectPython -PathType Leaf)) {
    throw "Project-local interpreter is missing: $ProjectPython"
}

$RuntimeCheck = & $ProjectPython -B -c "import json,platform,sys,pyarrow as pa,pyarrow.parquet as pq; print(json.dumps({'executable':sys.executable,'version':platform.python_version(),'architecture':platform.machine(),'gil_enabled':sys._is_gil_enabled(),'pyarrow_version':pa.__version__,'pyarrow_cpp_version':pa.cpp_version}))"
$Runtime = $RuntimeCheck | ConvertFrom-Json
if (
    $Runtime.executable -ne $ProjectPython -or
    $Runtime.version -ne "3.13.14" -or
    $Runtime.architecture -ne "AMD64" -or
    -not $Runtime.gil_enabled -or
    $Runtime.pyarrow_version -ne "25.0.0" -or
    $Runtime.pyarrow_cpp_version -ne "25.0.0"
) {
    throw "Frozen H1 runtime/dependency check failed: $RuntimeCheck"
}

& $ProjectPython -B (Join-Path $ExecutionRoot "verify_handoff_integrity.py") --package-root $PackageRoot
if ($LASTEXITCODE -ne 0) {
    throw "Original handoff integrity verification failed."
}

& $ProjectPython -B -m unittest discover -s (Join-Path $ExecutionRoot "tests") -p "test_cp0_04b_h1_verify.py" -v
if ($LASTEXITCODE -ne 0) {
    throw "CP0-04B-H1 contract tests failed."
}

& $ProjectPython -B (Join-Path $ExecutionRoot "cp0_04b_h1_verify.py") --package-root $PackageRoot
$Code = $LASTEXITCODE
if ($Code -ne 0) {
    Write-Error "CP0-04B-H1 did not pass. Review the H1 status report for the exact stoppage stage."
}
exit $Code
