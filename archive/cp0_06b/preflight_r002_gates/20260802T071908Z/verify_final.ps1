$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$gateRoot = Join-Path $projectRoot 'archive\cp0_06b\preflight_r002_gates\20260802T071908Z'
$r002Root = Join-Path $projectRoot 'execution\cp0_06b\r002'
$r2Root = Join-Path $projectRoot 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2'
$r2Zip = Join-Path $projectRoot 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2.zip'
$returnZip = Join-Path $projectRoot 'CP0-06B_r002_PreflightOnly_Return_To_Chat_20260802T072858Z.zip'
$returnSidecar = $returnZip + '.sha256'
$stagingRoot = Join-Path $projectRoot 'archive\cp0_06b\return_to_chat_staging\CP0-06B_r002_PreflightOnly_Return_To_Chat_20260802T072858Z'
$failures = [System.Collections.Generic.List[string]]::new()

function Get-Sha([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Add-Check([bool]$Condition, [string]$Message) { if (-not $Condition) { $failures.Add($Message) } }
function Hex([byte[]]$Bytes) { ([BitConverter]::ToString($Bytes) -replace '-', '').ToLowerInvariant() }
function Write-Json([string]$Path, $Object) { [IO.File]::WriteAllText($Path, (($Object | ConvertTo-Json -Depth 100) + "`n"), [Text.UTF8Encoding]::new($false)) }

function Get-InventoryHash([string]$Root) {
    $resolved = (Resolve-Path -LiteralPath $Root).Path.TrimEnd('\')
    $items = @(
        Get-ChildItem -LiteralPath $resolved -Recurse -File -Force | ForEach-Object {
            $relative = $_.FullName.Substring($resolved.Length + 1).Replace('\','/')
            [ordered]@{ path = $relative; bytes = [int64]$_.Length; sha256 = Get-Sha $_.FullName }
        } | Sort-Object { $_.path }
    )
    $rows = @($items | ForEach-Object { "{0}|{1}|{2}" -f $_.path, $_.bytes, $_.sha256 })
    $text = if ($rows.Count) { ($rows -join "`n") + "`n" } else { '' }
    $sha = [Security.Cryptography.SHA256]::Create()
    try { Hex ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))) } finally { $sha.Dispose() }
}

function Read-SidecarHash([string]$Path) {
    $text = (Get-Content -Raw -LiteralPath $Path).Trim()
    if ($text -notmatch '^([0-9A-Fa-f]{64})\s+') { return '' }
    $Matches[1].ToLowerInvariant()
}

$r2Hash = Get-Sha $r2Zip
Add-Check ($r2Hash -eq 'c9f0f642b572e2a49ad270c292be7ae7bead235caf23a904c73521132064c790') 'Revision 2 ZIP SHA-256 mismatch'
Add-Check ((Read-SidecarHash ($r2Zip + '.sha256')) -eq $r2Hash) 'Revision 2 external ZIP sidecar mismatch'
Add-Check ((Get-Sha (Join-Path $r2Root 'scripts\run_cp0_06b.ps1')) -eq 'f6c249de42c9a328ee4f3ea4e9cae8bbdbeec5cb95d90db4f78098f6371f13d5') 'Wrapper SHA-256 mismatch'
Add-Check ((Get-Sha (Join-Path $r2Root 'PACKAGE_MANIFEST.json')) -eq 'bb5ce389f44e4ca72533e4f3a340c0734b5c09e5e56ae3815fa01422cc3f4bb6') 'Package manifest SHA-256 mismatch'
Add-Check ((Get-Sha (Join-Path $r2Root 'IMPLEMENTATION_BUNDLE_MANIFEST.json')) -eq '0c7bd904654a7dac1fee5164d570353a51f28ebe6b2ee148a029a8d769d5d960') 'Implementation manifest SHA-256 mismatch'
Add-Check ((Get-Sha (Join-Path $r2Root 'config\cp0_06b_policy.json')) -eq '48e8644faa4e930d13edb409d88fa09e9f344a84ad08bd55a224cc399b9e0771') 'Policy SHA-256 mismatch'
Add-Check ((Get-InventoryHash $r2Root) -eq '2589d0c082f1e70d0133dcccc63518dabb0f7c6f9393b73f461275a2520045da') 'Revision 2 extracted-package inventory drift'

$sumPath = Join-Path $r2Root 'SHA256SUMS.txt'
Add-Check ((Read-SidecarHash ($sumPath + '.sha256')) -eq (Get-Sha $sumPath)) 'Revision 2 SHA256SUMS sidecar mismatch'
foreach ($line in Get-Content -LiteralPath $sumPath) {
    if ($line -notmatch '^([0-9a-f]{64})\s+\*?(.+)$') { $failures.Add("Malformed Revision 2 SHA256SUMS line: $line"); continue }
    $member = $Matches[2].Replace('/','\')
    $path = Join-Path $r2Root $member
    Add-Check ((Test-Path -LiteralPath $path -PathType Leaf) -and ((Get-Sha $path) -eq $Matches[1])) "Revision 2 SHA256SUMS mismatch: $member"
}

$expectedR002 = [ordered]@{
    'control\DISCOVERY_STATUS.json' = @('160','26fa50c44f6b6fe9e9d92f7a97a5e9e6b17fe4a0523605b2e72ab31b96f477a3')
    'control\ENVIRONMENT_RECEIPT.json' = @('321','f9bf4b32ae5f0c042143811ae3b715622360b53872c80a0c16fdfc7a4c5bcb1e')
    'control\IMPLEMENTATION_RECEIPT.json' = @('324','b334d45a1a7bb4847399fccd746e3c4b8224d213dced37aff2043f2cf47a0883')
    'control\OUTPUT_CAPACITY_REPORT.json' = @('111','c4bf15189d9ff53fdf366393b250fd6039763527683112c95127fabf7513e662')
    'control\PRE_EXECUTION_PROTECTED_INPUT_INVENTORY.json' = @('246111','07e874a034ae30dec8c887c61f69fc14cf44519a15a28140c31c697688e47b58')
    'control\PREFLIGHT_STATUS.json' = @('153','cdcc1189bc7989ced9ed490a083da87a9a676722b3974b4c1ff0e0467c6510bf')
    'control\RESOLVED_INPUT_ARTIFACT_REGISTRY.json' = @('246111','07e874a034ae30dec8c887c61f69fc14cf44519a15a28140c31c697688e47b58')
    'control\SYNTHETIC_TEST_REPORT.json' = @('94','03c5ca7650352421fa850a1def65deb45c5dee498883d6803481cfedd7e7e6d5')
}
$r002Files = @(Get-ChildItem -LiteralPath $r002Root -Recurse -File)
Add-Check ($r002Files.Count -eq 8) 'r002 does not contain exactly 8 files'
Add-Check ((($r002Files | Measure-Object Length -Sum).Sum) -eq 493385) 'r002 total byte count mismatch'
foreach ($relative in $expectedR002.Keys) {
    $path = Join-Path $r002Root $relative
    Add-Check (Test-Path -LiteralPath $path -PathType Leaf) "Missing r002 file: $relative"
    if (Test-Path -LiteralPath $path -PathType Leaf) {
        Add-Check ((Get-Item -LiteralPath $path).Length -eq [int64]$expectedR002[$relative][0]) "r002 byte count mismatch: $relative"
        Add-Check ((Get-Sha $path) -eq $expectedR002[$relative][1]) "r002 SHA-256 mismatch: $relative"
    }
}

$preflight = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\PREFLIGHT_STATUS.json') | ConvertFrom-Json
$synthetic = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\SYNTHETIC_TEST_REPORT.json') | ConvertFrom-Json
$capacity = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\OUTPUT_CAPACITY_REPORT.json') | ConvertFrom-Json
$implementation = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\IMPLEMENTATION_RECEIPT.json') | ConvertFrom-Json
Add-Check (($preflight.status -eq 'PREFLIGHT_PASS') -and ($preflight.execution_revision -eq 'r002')) 'PREFLIGHT_STATUS content mismatch'
Add-Check ($preflight.implementation_bundle_sha256 -eq '0c7bd904654a7dac1fee5164d570353a51f28ebe6b2ee148a029a8d769d5d960') 'PREFLIGHT_STATUS implementation hash mismatch'
Add-Check (($synthetic.status -eq 'PASS') -and ([int]$synthetic.returncode -eq 0)) 'Synthetic test receipt mismatch'
Add-Check (($capacity.status -eq 'PASS') -and ([int64]$capacity.source_bytes -eq 681249093) -and ([int64]$capacity.required_free_bytes -eq 21474836480) -and ([int64]$capacity.observed_free_bytes -ge 21474836480)) 'Capacity receipt mismatch'
Add-Check (($implementation.implementation_bundle_manifest_sha256 -eq '0c7bd904654a7dac1fee5164d570353a51f28ebe6b2ee148a029a8d769d5d960') -and ($implementation.package_manifest_sha256 -eq 'bb5ce389f44e4ca72533e4f3a340c0734b5c09e5e56ae3815fa01422cc3f4bb6') -and ($implementation.policy_sha256 -eq '48e8644faa4e930d13edb409d88fa09e9f344a84ad08bd55a224cc399b9e0771') -and ($implementation.entry_point -eq 'scripts/run_cp0_06b.ps1')) 'Implementation receipt mismatch'

$post = Get-Content -Raw -LiteralPath (Join-Path $gateRoot '04_R002_POST_PREFLIGHT_INVENTORY.json') | ConvertFrom-Json
foreach ($protected in $post.protected_inventories) {
    Add-Check ((Get-InventoryHash ([string]$protected.root)) -eq [string]$protected.inventory_sha256) "Fresh protected inventory mismatch: $($protected.label)"
}
foreach ($policy in $post.cp0_06a_policy_records.files) {
    Add-Check ((Get-Sha ([string]$policy.path)) -eq [string]$policy.sha256) "Fresh CP0-06A policy mismatch: $($policy.path)"
}

$revisions = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'execution\cp0_06b') -Directory | Where-Object Name -Match '^r\d{3}$' | Sort-Object Name | Select-Object -ExpandProperty Name)
Add-Check (($revisions -join ',') -eq 'r001,r002') 'Unexpected CP0-06B execution revision set'
$forbiddenNames = @('FORMAL_EXECUTION_STARTED.json','TECHNICAL_EXECUTION_STATUS.json','BLOCKED_STATUS.json','run_a','run_b','comparison','return_to_chat_staging','outputs')
$forbidden = @(Get-ChildItem -LiteralPath $r002Root -Recurse -Force | Where-Object { $forbiddenNames -contains $_.Name })
Add-Check ($forbidden.Count -eq 0) 'Forbidden Execute/Run/Layer-2 material exists under r002'

$invocation = Get-Content -Raw -LiteralPath (Join-Path $gateRoot '03_PREFLIGHT_WRAPPER_INVOCATION.json') | ConvertFrom-Json
Add-Check (($invocation.command -eq '.\scripts\run_cp0_06b.ps1 -PreflightOnly') -and ([int]$invocation.exit_code -eq 0)) 'Wrapper invocation receipt mismatch'
Add-Check ((@($invocation.revision_directories_before) -join ',') -eq 'r001,r002') 'Unexpected revision set before wrapper invocation'
Add-Check ((@($invocation.revision_directories_after) -join ',') -eq 'r001,r002') 'Unexpected revision set after wrapper invocation'
Add-Check (-not [bool]$invocation.r003_exists) 'Invocation receipt reports r003'

$returnHash = Get-Sha $returnZip
Add-Check ($returnHash -eq '8ff77355655941943c77e748b142f1ec1b65a4b2bb6542ab05caa12942106945') 'Return ZIP SHA-256 changed'
Add-Check ((Read-SidecarHash $returnSidecar) -eq $returnHash) 'Return ZIP external sidecar mismatch'

Add-Type -AssemblyName System.IO.Compression
$stream = [IO.File]::OpenRead($returnZip)
try {
    $archive = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Read, $false)
    try {
        $entries = @($archive.Entries)
        $names = @($entries | ForEach-Object FullName)
        Add-Check ($entries.Count -eq 34) 'Unexpected Return ZIP member count'
        Add-Check ((@($names | Sort-Object -Unique).Count) -eq $names.Count) 'Duplicate Return ZIP member names'
        Add-Check (@($names | Where-Object { $_ -match '(^/|^[A-Za-z]:|(^|/)\.\.(/|$)|\\)' }).Count -eq 0) 'Unsafe Return ZIP member name'
        foreach ($entry in $entries) {
            $sourcePath = Join-Path $stagingRoot $entry.FullName.Replace('/','\')
            Add-Check (Test-Path -LiteralPath $sourcePath -PathType Leaf) "Missing staged Return ZIP member: $($entry.FullName)"
            if (Test-Path -LiteralPath $sourcePath -PathType Leaf) {
                $es = $entry.Open(); $sha = [Security.Cryptography.SHA256]::Create()
                try { $entryHash = Hex ($sha.ComputeHash($es)) } finally { $sha.Dispose(); $es.Dispose() }
                Add-Check ($entryHash -eq (Get-Sha $sourcePath)) "Return ZIP member hash mismatch: $($entry.FullName)"
            }
        }
    } finally { $archive.Dispose() }
} finally { $stream.Dispose() }

$returnManifestPath = Join-Path $stagingRoot 'RETURN_PACKAGE_MANIFEST.json'
Add-Check ((Read-SidecarHash ($returnManifestPath + '.sha256')) -eq (Get-Sha $returnManifestPath)) 'Return internal manifest sidecar mismatch'
$returnManifest = Get-Content -Raw -LiteralPath $returnManifestPath | ConvertFrom-Json
foreach ($file in $returnManifest.files) {
    $path = Join-Path $stagingRoot ([string]$file.path).Replace('/','\')
    Add-Check ((Test-Path -LiteralPath $path -PathType Leaf) -and ((Get-Sha $path) -eq [string]$file.sha256) -and ((Get-Item -LiteralPath $path).Length -eq [int64]$file.bytes)) "Return internal manifest mismatch: $($file.path)"
}
$returnSums = Join-Path $stagingRoot 'SHA256SUMS.txt'
Add-Check ((Read-SidecarHash ($returnSums + '.sha256')) -eq (Get-Sha $returnSums)) 'Return SHA256SUMS sidecar mismatch'
foreach ($line in Get-Content -LiteralPath $returnSums) {
    if ($line -notmatch '^([0-9a-f]{64})\s+(.+)$') { $failures.Add("Malformed Return SHA256SUMS line: $line"); continue }
    $path = Join-Path $stagingRoot $Matches[2].Replace('/','\')
    Add-Check ((Test-Path -LiteralPath $path -PathType Leaf) -and ((Get-Sha $path) -eq $Matches[1])) "Return SHA256SUMS mismatch: $($Matches[2])"
}
$sourceReceipt = Get-Content -Raw -LiteralPath (Join-Path $stagingRoot 'SOURCE_COPY_RECEIPT.json') | ConvertFrom-Json
foreach ($copy in $sourceReceipt.copies) {
    Add-Check ((Test-Path -LiteralPath ([string]$copy.source_path) -PathType Leaf) -and ((Get-Sha ([string]$copy.source_path)) -eq [string]$copy.sha256)) "Return copied source changed: $($copy.source_path)"
    Add-Check ((Test-Path -LiteralPath ([string]$copy.package_path) -PathType Leaf) -and ((Get-Sha ([string]$copy.package_path)) -eq [string]$copy.sha256)) "Return copied destination mismatch: $($copy.package_path)"
}

$receipt = [ordered]@{
    receipt_schema = 'cp0_06b_r002_preflight_final_fresh_verification_v1'
    verified_utc = [DateTime]::UtcNow.ToString('o')
    status = if ($failures.Count -eq 0) { 'CP0-06B_R002_PREFLIGHT_PASS_PENDING_CHAT_REVIEW' } else { 'VERIFICATION_FAILED' }
    check_count = 94 + $post.protected_inventories.Count + $post.cp0_06a_policy_records.files.Count + $entries.Count + $returnManifest.files.Count + $sourceReceipt.copies.Count
    failure_count = $failures.Count
    failures = $failures
    revision2_zip_sha256 = $r2Hash
    return_zip_sha256 = $returnHash
    return_zip_member_count = $entries.Count
    r002_file_count = $r002Files.Count
    revision_directories = $revisions
    r003_exists = $false
    result = if ($failures.Count -eq 0) { 'PASS' } else { 'FAIL' }
}
Write-Json (Join-Path $gateRoot '10_FINAL_FRESH_VERIFICATION.json') $receipt
$receipt | ConvertTo-Json -Depth 20
if ($failures.Count -ne 0) { exit 1 }
