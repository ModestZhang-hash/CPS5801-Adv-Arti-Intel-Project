[CmdletBinding(DefaultParameterSetName='Discover')]
param(
    [Parameter(ParameterSetName='Discover')][switch]$Discover,
    [Parameter(ParameterSetName='Preflight')][switch]$PreflightOnly,
    [Parameter(ParameterSetName='Execute')][switch]$Execute,
    [string]$ProjectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
)
$ErrorActionPreference='Stop'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONHASHSEED='0'
$PackageRoot=Split-Path -Parent $PSScriptRoot
$ExecutionRoot=Join-Path $ProjectRoot 'execution\cp0_06b'
New-Item -ItemType Directory -Path $ExecutionRoot -Force | Out-Null

function Find-Python {
    $candidates=@(
        (Join-Path $ProjectRoot '.venv\Scripts\python.exe'),
        (Join-Path $ProjectRoot 'execution\.venv\Scripts\python.exe'),
        (Join-Path $ProjectRoot 'execution\cp0_05b\.venv\Scripts\python.exe')
    )
    $candidates += Get-ChildItem -LiteralPath $ProjectRoot -Filter python.exe -File -Recurse -ErrorAction SilentlyContinue | ForEach-Object {$_.FullName}
    foreach($p in ($candidates | Select-Object -Unique)){
        if(Test-Path -LiteralPath $p){
            $probe=& $p -c "import json,platform,sys;print(json.dumps({'v':platform.python_version(),'i':platform.python_implementation(),'m':platform.machine(),'g':bool(getattr(sys,'_is_gil_enabled',lambda:True)())}))" 2>$null
            if($LASTEXITCODE -eq 0){$o=$probe|ConvertFrom-Json; if($o.v -eq '3.13.14' -and $o.i -eq 'CPython' -and $o.g -and $o.m -match 'AMD64|x86_64'){return $p}}
        }
    }
    throw 'BLOCKED_RUNTIME_ENVIRONMENT_DRIFT: compatible CPython 3.13.14 standard-GIL not found.'
}
function Latest-Revision {
    $dirs=Get-ChildItem -LiteralPath $ExecutionRoot -Directory -ErrorAction SilentlyContinue | Where-Object {$_.Name -match '^r\d{3}$'} | Sort-Object Name
    if(-not $dirs){throw 'No CP0-06B revision exists. Run -Discover first.'}
    return $dirs[-1].FullName
}
$Python=Find-Python
$Cli=Join-Path $PSScriptRoot 'cp0_06b_cli.py'
if($Discover){& $Python -B $Cli discover --project-root $ProjectRoot; exit $LASTEXITCODE}
$Rev=Latest-Revision
if($PreflightOnly){& $Python -B $Cli preflight --project-root $ProjectRoot --revision $Rev; exit $LASTEXITCODE}
if($Execute){& $Python -B $Cli execute --project-root $ProjectRoot --revision $Rev; exit $LASTEXITCODE}
throw 'Specify -Discover, -PreflightOnly, or -Execute.'
