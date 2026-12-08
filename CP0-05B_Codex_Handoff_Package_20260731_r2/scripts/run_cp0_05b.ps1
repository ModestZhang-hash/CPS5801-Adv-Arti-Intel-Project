param(
    [string]$ProjectRoot = "D:\WKU_CIS\Advanced Artificial Intelligence",
    [string]$Config,
    [switch]$Discover,
    [switch]$PreflightOnly,
    [switch]$Execute
)

$ErrorActionPreference = "Stop"

$ModeCount = (@($Discover, $PreflightOnly, $Execute) | Where-Object { $_ }).Count
if ($ModeCount -ne 1) {
    throw "Specify exactly one mode: -Discover, -PreflightOnly, or -Execute."
}

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PackageRoot = Split-Path -Parent $ScriptRoot

function Find-BootstrapPython {
    param([string]$Root)

    $Candidates = New-Object System.Collections.Generic.List[string]

    try {
        $Cmd = Get-Command python.exe -ErrorAction Stop
        $Candidates.Add($Cmd.Source)
    } catch {}

    Get-ChildItem -LiteralPath $Root -Filter python.exe -File -Recurse -ErrorAction SilentlyContinue |
        Sort-Object FullName |
        ForEach-Object { $Candidates.Add($_.FullName) }

    foreach ($Candidate in ($Candidates | Select-Object -Unique)) {
        try {
            & $Candidate -c "import sys; assert sys.version_info >= (3, 9); print(sys.executable)" *> $null
            if ($LASTEXITCODE -eq 0) { return $Candidate }
        } catch {}
    }

    throw "No local Python bootstrap interpreter was found. Codex must return BLOCKED_RUNTIME_ENVIRONMENT_NOT_FOUND; do not ask the user to locate it manually."
}

if ($Discover) {
    $BootstrapPython = Find-BootstrapPython -Root $ProjectRoot
    & $BootstrapPython `
        (Join-Path $ScriptRoot "discover_cp0_05b_inputs.py") `
        --project-root $ProjectRoot `
        --package-root $PackageRoot
    exit $LASTEXITCODE
}

if (-not $Config) {
    $LatestConfigPointer = Join-Path $ProjectRoot "execution\cp0_05b\control\LATEST_CONFIG.txt"
    if (-not (Test-Path -LiteralPath $LatestConfigPointer)) {
        throw "No generated config was found. Run -Discover first. Do not ask the user to provide paths manually."
    }
    $Config = (Get-Content -LiteralPath $LatestConfigPointer -Raw).Trim()
}

if (-not (Test-Path -LiteralPath $Config)) {
    throw "Generated config does not exist: $Config"
}

$ConfigObject = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
$Python = $ConfigObject.runtime.python_executable
if (-not (Test-Path -LiteralPath $Python)) {
    throw "The discovered research runtime no longer exists. Re-run -Discover."
}

$Mode = if ($PreflightOnly) { "--preflight-only" } else { "--execute" }

& $Python `
    (Join-Path $ScriptRoot "cp0_05b_materialize.py") `
    --config $Config `
    --package-root $PackageRoot `
    $Mode

exit $LASTEXITCODE
