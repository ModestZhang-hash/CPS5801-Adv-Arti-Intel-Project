Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$implementation = Join-Path (Split-Path -Parent $PSScriptRoot) 'bootstrap_a003.ps1'
if (-not (Test-Path -LiteralPath $implementation -PathType Leaf)) {
    throw "EXPECTED_MISSING_IMPLEMENTATION:$implementation"
}

. $implementation -LibraryOnly

$accepted = 'torch-2.11.0+cu128-cp313-cp313-win_amd64.whl'
if (-not (Test-AuthorizedTorchWheelName -Filename $accepted)) {
    throw "AUTHORIZED_WHEEL_REJECTED:$accepted"
}

foreach ($rejected in @(
    'torch-2.11.0-cp313-cp313-win_amd64.whl',
    'torch-2.11.0+cpu-cp313-cp313-win_amd64.whl',
    'torch-2.11.0+cu130-cp313-cp313-win_amd64.whl',
    'torch-2.12.0+cu128-cp313-cp313-win_amd64.whl',
    'torch-2.11.0+cu128-cp312-cp312-win_amd64.whl',
    'torchvision-0.26.0+cu128-cp313-cp313-win_amd64.whl',
    'torchaudio-2.11.0+cu128-cp313-cp313-win_amd64.whl'
)) {
    if (Test-AuthorizedTorchWheelName -Filename $rejected) {
        throw "UNAUTHORIZED_WHEEL_ACCEPTED:$rejected"
    }
}

$gpuLine = Get-GpuQueryLine
if ($gpuLine -notmatch 'GPU-0a6abe1a-17f7-d2de-d91c-d4b769bcf0dc') {
    throw "GPU_QUERY_DID_NOT_RETURN_FROZEN_UUID:$gpuLine"
}

Write-Output 'PASS bootstrap wheel contract'
