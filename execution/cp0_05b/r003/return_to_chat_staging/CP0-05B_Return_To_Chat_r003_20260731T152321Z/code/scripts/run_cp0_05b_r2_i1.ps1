param(
    [string]$ProjectRoot = "D:\WKU_CIS\Advanced Artificial Intelligence",
    [switch]$Discover,
    [switch]$PreflightOnly,
    [switch]$Execute
)

$ErrorActionPreference = "Stop"

$ModeCount = (@($Discover, $PreflightOnly, $Execute) | Where-Object { $_ }).Count
if ($ModeCount -ne 1) {
    throw "Specify exactly one mode: -Discover, -PreflightOnly, or -Execute."
}

$PatchRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BasePackageRoot = Join-Path $ProjectRoot "CP0-05B_Codex_Handoff_Package_20260731_r2"
$BaseWrapper = Join-Path $BasePackageRoot "scripts\run_cp0_05b.ps1"
$Verifier = Join-Path $PatchRoot "scripts\verify_patch_context.py"
$PatchedMaterializer = Join-Path $PatchRoot "scripts\cp0_05b_materialize_r2_i1.py"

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
    throw "No local bootstrap Python was found."
}

$BootstrapPython = Find-BootstrapPython -Root $ProjectRoot

if (-not (Test-Path -LiteralPath $BaseWrapper)) {
    throw "The frozen R2 base package is missing: $BasePackageRoot"
}

& $BootstrapPython $Verifier `
    --project-root $ProjectRoot `
    --base-package-root $BasePackageRoot `
    --patch-root $PatchRoot

if ($LASTEXITCODE -ne 0) {
    throw "Patch/base verification failed. Preserve evidence and return BLOCKED."
}

if ($Discover) {
    & $BaseWrapper -ProjectRoot $ProjectRoot -Discover
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $BootstrapPython $Verifier `
        --project-root $ProjectRoot `
        --base-package-root $BasePackageRoot `
        --patch-root $PatchRoot `
        --require-r003
    exit $LASTEXITCODE
}

$LatestConfigPointer = Join-Path $ProjectRoot "execution\cp0_05b\control\LATEST_CONFIG.txt"
if (-not (Test-Path -LiteralPath $LatestConfigPointer)) {
    throw "No generated config exists. Run the patch wrapper with -Discover first."
}
$Config = (Get-Content -LiteralPath $LatestConfigPointer -Raw).Trim()

& $BootstrapPython $Verifier `
    --project-root $ProjectRoot `
    --base-package-root $BasePackageRoot `
    --patch-root $PatchRoot `
    --require-r003

if ($LASTEXITCODE -ne 0) {
    throw "r003 config verification failed."
}

$ConfigObject = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
$Python = $ConfigObject.runtime.python_executable
if (-not (Test-Path -LiteralPath $Python)) {
    throw "The discovered research runtime no longer exists."
}

$Mode = if ($PreflightOnly) { "--preflight-only" } else { "--execute" }

& $Python `
    $PatchedMaterializer `
    --config $Config `
    --package-root $BasePackageRoot `
    --patch-root $PatchRoot `
    $Mode

exit $LASTEXITCODE
