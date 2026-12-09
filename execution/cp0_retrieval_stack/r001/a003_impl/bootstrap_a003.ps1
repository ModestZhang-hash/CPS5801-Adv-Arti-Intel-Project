param(
    [switch]$LibraryOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Test-AuthorizedTorchWheelName {
    param([Parameter(Mandatory=$true)][string]$Filename)
    return $Filename -cmatch '^torch-2\.11\.0\+cu128-cp313-cp313-win_amd64\.whl$'
}

function Get-GpuQueryLine {
    $lines = @(& 'C:\Windows\System32\nvidia-smi.exe' --query-gpu=index,name,uuid,pci.bus_id,memory.total,driver_version,compute_cap --format=csv,noheader,nounits)
    $nativeExitCode = $LASTEXITCODE
    if ($nativeExitCode -ne 0) { throw "NVIDIA_SMI_FAILED:$nativeExitCode" }
    if ($lines.Count -ne 1) { throw "EXPECTED_EXACTLY_ONE_GPU:$($lines.Count)" }
    return [string]$lines[0]
}

if ($LibraryOnly) { return }

$root = 'D:\A811\r001\a003'
$sourcePython = 'D:\Python\Python31314\python.exe'
$workspace = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$c001 = Join-Path $workspace 'execution\cp0_07b\r002\passage_materialization\m002\accepted_core\CP0-07B_r002_Offline_Implementation_Package_c001'
$m002 = Join-Path $workspace 'execution\cp0_07b\r002\passage_materialization\m002\out\CP0-07B_r002_Real_Passage_Artifacts_m002.zip'
$a002 = Join-Path $workspace 'execution\cp0_retrieval_stack\r001\attempts\a002'
$utf8 = New-Object System.Text.UTF8Encoding($false)

if (Test-Path -LiteralPath $root) {
    $existingFiles = @(Get-ChildItem -LiteralPath $root -Recurse -File -Force)
    if ($existingFiles.Count -ne 0) { throw "APPEND_ONLY_OUTPUT_COLLISION:$root" }
}
foreach ($required in @($sourcePython,$c001,$m002,$a002)) {
    if (-not (Test-Path -LiteralPath $required)) { throw "REQUIRED_INPUT_MISSING:$required" }
}

foreach ($name in @('acquisition','runtime','model','work','embeddings','index','retriever','validation','evidence','packages','temp')) {
    [void](New-Item -ItemType Directory -Path (Join-Path $root $name) -Force)
}
foreach ($name in @('pip-cache','hf-cache','transformers-cache','python-cache')) {
    [void](New-Item -ItemType Directory -Path (Join-Path $root "temp\$name") -Force)
}
[void](New-Item -ItemType Directory -Path (Join-Path $root 'acquisition\pytorch_wheelhouse') -Force)

$env:TEMP = Join-Path $root 'temp'
$env:TMP = $env:TEMP
$env:TMPDIR = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $root 'temp\pip-cache'
$env:HF_HOME = Join-Path $root 'temp\hf-cache'
$env:HUGGINGFACE_HUB_CACHE = $env:HF_HOME
$env:TRANSFORMERS_CACHE = Join-Path $root 'temp\transformers-cache'
$env:PYTHONPYCACHEPREFIX = Join-Path $root 'temp\python-cache'

function Get-FileRecord([string]$Path,[string]$Role) {
    $item = Get-Item -LiteralPath $Path
    return [ordered]@{
        path = $item.FullName
        role = $Role
        byte_count = [int64]$item.Length
        sha256 = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        last_write_utc = $item.LastWriteTimeUtc.ToString('o')
    }
}

function Write-Json([string]$Path,$Value) {
    if (Test-Path -LiteralPath $Path) { throw "APPEND_ONLY_OUTPUT_COLLISION:$Path" }
    [IO.File]::WriteAllText($Path,(($Value | ConvertTo-Json -Depth 50) + "`n"),$utf8)
}

$gpuLine = Get-GpuQueryLine
$gpuParts = @($gpuLine.Split(',') | ForEach-Object {$_.Trim()})
if ($gpuParts.Count -ne 7) { throw "GPU_RECEIPT_PARSE_FAILED:$gpuLine" }
if ($gpuParts[2] -cne 'GPU-0a6abe1a-17f7-d2de-d91c-d4b769bcf0dc') { throw 'BLOCKED_SELECTED_GPU_IDENTITY_CHANGED' }

$authorization = [ordered]@{
    schema = 'cp0-08-11-r001-a003-authorization-receipt-v1'
    authorization_token = 'CP0-08-11-R001-A003-TARGETED-CUDA-RUNTIME-ACQUISITION-AND-RESUME-AUTHORIZED'
    execution_root = $root
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = 'ACCEPTED'
}
Write-Json (Join-Path $root 'evidence\AUTHORIZATION_RECEIPT.json') $authorization

$gpuReceipt = [ordered]@{
    schema = 'cp0-08-11-r001-a003-gpu-receipt-v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    index = [int]$gpuParts[0]
    name = $gpuParts[1]
    uuid = $gpuParts[2]
    pci_bus_id = $gpuParts[3]
    vram_mib = [int64]$gpuParts[4]
    driver_version = $gpuParts[5]
    compute_capability = $gpuParts[6]
    identity_match = $true
    status = 'PASS'
}
Write-Json (Join-Path $root 'runtime\GPU_RECEIPT.json') $gpuReceipt

$protected = New-Object System.Collections.Generic.List[object]
$protected.Add((Get-FileRecord $m002 'accepted_m002_passage_zip'))
foreach ($path in @(
    (Join-Path $c001 'PACKAGE_MANIFEST.json'),
    (Join-Path $c001 'PACKAGE_MANIFEST.json.sha256'),
    (Join-Path $c001 'locks\WHEELHOUSE_INVENTORY.json'),
    (Join-Path $c001 'locks\requirements-frozen-a006.txt'),
    (Join-Path $c001 'resources\tokenizer\config.json'),
    (Join-Path $c001 'resources\tokenizer\tokenizer.json'),
    (Join-Path $c001 'resources\tokenizer\tokenizer_config.json'),
    (Join-Path $c001 'resources\tokenizer\special_tokens_map.json'),
    (Join-Path $a002 'return_to_chat\CP0-08-11_Retrieval_Stack_r001_Return_To_Chat.zip'),
    (Join-Path $a002 'return_to_chat\CP0-08-11_Retrieval_Stack_r001_Return_To_Chat.zip.sha256')
)) { $protected.Add((Get-FileRecord $path 'protected_input')) }
$pre = [ordered]@{
    schema = 'cp0-08-11-r001-a003-protected-inventory-v1'
    phase = 'PRE'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    records = $protected.ToArray()
    status = 'CAPTURED'
}
Write-Json (Join-Path $root 'evidence\PROTECTED_UPSTREAM_PRE.json') $pre

$history = [ordered]@{
    schema = 'cp0-08-11-r001-a003-history-preservation-v1'
    a001_historical_root = (Join-Path $workspace 'execution\cp0_retrieval_stack\r001')
    a002_root = $a002
    a002_terminal_status = 'BLOCKED_COMPATIBLE_CUDA_PYTORCH_RUNTIME_NOT_FOUND'
    a002_return_zip_sha256 = $protected[$protected.Count-2].sha256
    preserved = $true
    status = 'PASS'
}
Write-Json (Join-Path $root 'evidence\A001_A002_PRESERVATION_PRE.json') $history

$acceptedLock = Get-Content -Raw -LiteralPath (Join-Path $c001 'locks\requirements-frozen-a006.txt')
[IO.File]::WriteAllText((Join-Path $root 'acquisition\accepted_c001_constraints.txt'),$acceptedLock,$utf8)

& $sourcePython -m venv (Join-Path $root 'runtime\venv')
if ($LASTEXITCODE -ne 0) { throw 'VENV_CREATION_FAILED' }

[pscustomobject]@{
    execution_root = $root
    gpu_uuid = $gpuParts[2]
    protected_record_count = $protected.Count
    venv_python = Join-Path $root 'runtime\venv\Scripts\python.exe'
    status = 'BOOTSTRAP_PASS'
} | ConvertTo-Json
