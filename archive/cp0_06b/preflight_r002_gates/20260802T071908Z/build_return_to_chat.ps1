$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$gateRoot = Join-Path $projectRoot 'archive\cp0_06b\preflight_r002_gates\20260802T071908Z'
$priorGateRoot = Join-Path $projectRoot 'archive\cp0_06b\pre_r002_gates\20260802T061916Z'
$r002Root = Join-Path $projectRoot 'execution\cp0_06b\r002'
$revisionsRoot = Join-Path $projectRoot 'execution\cp0_06b'
$r2Root = Join-Path $projectRoot 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2'
$r2Zip = Join-Path $projectRoot 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2.zip'
$preInventoryPath = Join-Path $gateRoot '01_PROTECTED_INVENTORY_PRE_PREFLIGHT.json'

function Get-Sha256([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Convert-BytesToLowerHex([byte[]]$Bytes) {
    ([BitConverter]::ToString($Bytes) -replace '-', '').ToLowerInvariant()
}

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    [System.IO.File]::WriteAllText($Path, $Text, [System.Text.UTF8Encoding]::new($false))
}

function Write-Json([string]$Path, $Value) {
    Write-Utf8NoBom $Path (($Value | ConvertTo-Json -Depth 100) + "`n")
}

function Get-RelativePathCompat([string]$BasePath, [string]$ChildPath) {
    $base = [System.IO.Path]::GetFullPath($BasePath).TrimEnd('\')
    $child = [System.IO.Path]::GetFullPath($ChildPath)
    if (-not $child.StartsWith($base + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Path is outside base path: $child"
    }
    $child.Substring($base.Length + 1)
}

function Get-Inventory([string]$Root, [string]$Label) {
    $resolvedRoot = (Resolve-Path -LiteralPath $Root).Path
    $files = @(
        Get-ChildItem -LiteralPath $resolvedRoot -Recurse -File -Force |
            ForEach-Object {
                $relative = (Get-RelativePathCompat $resolvedRoot $_.FullName).Replace('\', '/')
                [ordered]@{
                    path = $relative
                    bytes = [int64]$_.Length
                    sha256 = Get-Sha256 $_.FullName
                }
            } |
            Sort-Object { $_.path }
    )
    $inventoryText = (($files | ForEach-Object { "{0}|{1}|{2}" -f $_.path, $_.bytes, $_.sha256 }) -join "`n")
    if ($files.Count -gt 0) { $inventoryText += "`n" }
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try {
        $inventoryHash = Convert-BytesToLowerHex ($hasher.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($inventoryText)))
    } finally {
        $hasher.Dispose()
    }
    [int64]$totalBytes = 0
    foreach ($file in $files) { $totalBytes += [int64]$file['bytes'] }
    [ordered]@{
        label = $Label
        root = $resolvedRoot
        file_count = $files.Count
        total_bytes = $totalBytes
        inventory_algorithm = 'sha256_utf8_sorted_relative_path_pipe_bytes_pipe_sha256_lf'
        inventory_sha256 = $inventoryHash
        files = $files
    }
}

function Assert-Equal($Actual, $Expected, [string]$Message) {
    if ($Actual -ne $Expected) {
        throw "$Message (actual=$Actual expected=$Expected)"
    }
}

function Copy-Evidence([string]$Source, [string]$Destination, [System.Collections.Generic.List[object]]$Receipts) {
    $destinationParent = Split-Path -Parent $Destination
    [System.IO.Directory]::CreateDirectory($destinationParent) | Out-Null
    [System.IO.File]::Copy($Source, $Destination, $false)
    $sourceHash = Get-Sha256 $Source
    $destinationHash = Get-Sha256 $Destination
    Assert-Equal $destinationHash $sourceHash "Copied evidence hash mismatch: $Destination"
    $Receipts.Add([ordered]@{
        source_path = (Resolve-Path -LiteralPath $Source).Path
        package_path = $Destination
        bytes = (Get-Item -LiteralPath $Source).Length
        sha256 = $sourceHash
        copy_verification = 'BYTE_IDENTICAL'
    })
}

$pre = Get-Content -Raw -LiteralPath $preInventoryPath | ConvertFrom-Json
$postInventories = @()
foreach ($preItem in $pre.inventories) {
    if ([string]$preItem.root -eq $r002Root) { continue }
    $postItem = Get-Inventory ([string]$preItem.root) ([string]$preItem.label)
    Assert-Equal $postItem.file_count ([int]$preItem.file_count) "Protected file count changed: $($preItem.label)"
    Assert-Equal $postItem.total_bytes ([int64]$preItem.total_bytes) "Protected byte count changed: $($preItem.label)"
    Assert-Equal $postItem.inventory_sha256 ([string]$preItem.inventory_sha256) "Protected inventory changed: $($preItem.label)"
    $postInventories += $postItem
}

$r002Post = Get-Inventory $r002Root 'cp0_06b_execution_r002'
Assert-Equal $r002Post.file_count 8 'Unexpected r002 post-Preflight file count'
Assert-Equal $r002Post.total_bytes 493385 'Unexpected r002 post-Preflight total bytes'

$expectedR002 = [ordered]@{
    'control/DISCOVERY_STATUS.json' = @('160', '26fa50c44f6b6fe9e9d92f7a97a5e9e6b17fe4a0523605b2e72ab31b96f477a3')
    'control/ENVIRONMENT_RECEIPT.json' = @('321', 'f9bf4b32ae5f0c042143811ae3b715622360b53872c80a0c16fdfc7a4c5bcb1e')
    'control/IMPLEMENTATION_RECEIPT.json' = @('324', 'b334d45a1a7bb4847399fccd746e3c4b8224d213dced37aff2043f2cf47a0883')
    'control/OUTPUT_CAPACITY_REPORT.json' = @('111', 'c4bf15189d9ff53fdf366393b250fd6039763527683112c95127fabf7513e662')
    'control/PRE_EXECUTION_PROTECTED_INPUT_INVENTORY.json' = @('246111', '07e874a034ae30dec8c887c61f69fc14cf44519a15a28140c31c697688e47b58')
    'control/PREFLIGHT_STATUS.json' = @('153', 'cdcc1189bc7989ced9ed490a083da87a9a676722b3974b4c1ff0e0467c6510bf')
    'control/RESOLVED_INPUT_ARTIFACT_REGISTRY.json' = @('246111', '07e874a034ae30dec8c887c61f69fc14cf44519a15a28140c31c697688e47b58')
    'control/SYNTHETIC_TEST_REPORT.json' = @('94', '03c5ca7650352421fa850a1def65deb45c5dee498883d6803481cfedd7e7e6d5')
}
foreach ($entry in $r002Post.files) {
    if (-not $expectedR002.Contains([string]$entry.path)) { throw "Unexpected r002 file: $($entry.path)" }
    Assert-Equal ([string]$entry.bytes) $expectedR002[[string]$entry.path][0] "r002 byte mismatch: $($entry.path)"
    Assert-Equal ([string]$entry.sha256) $expectedR002[[string]$entry.path][1] "r002 hash mismatch: $($entry.path)"
}

$policyFilesPost = @()
foreach ($prePolicy in $pre.cp0_06a_policy_records.files) {
    $item = Get-Item -LiteralPath ([string]$prePolicy.path)
    $hash = Get-Sha256 $item.FullName
    Assert-Equal $item.Length ([int64]$prePolicy.bytes) "CP0-06A policy byte count changed: $($item.FullName)"
    Assert-Equal $hash ([string]$prePolicy.sha256) "CP0-06A policy hash changed: $($item.FullName)"
    $policyFilesPost += [ordered]@{ path = $item.FullName; bytes = [int64]$item.Length; sha256 = $hash }
}
$policyRows = @($policyFilesPost | ForEach-Object { "{0}|{1}|{2}" -f $_.path, $_.bytes, $_.sha256 } | Sort-Object)
$policyText = ($policyRows -join "`n") + "`n"
$policyHasher = [System.Security.Cryptography.SHA256]::Create()
try {
    $policyHash = Convert-BytesToLowerHex ($policyHasher.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($policyText)))
} finally { $policyHasher.Dispose() }
Assert-Equal $policyHash ([string]$pre.cp0_06a_policy_records.inventory_sha256) 'CP0-06A policy inventory changed'

$revisions = @(Get-ChildItem -LiteralPath $revisionsRoot -Directory | Where-Object Name -Match '^r\d{3}$' | Sort-Object Name | Select-Object -ExpandProperty Name)
Assert-Equal ($revisions -join ',') 'r001,r002' 'Unexpected CP0-06B revision set after Preflight'

$postInventoryReceipt = [ordered]@{
    receipt_schema = 'cp0_06b_r002_post_preflight_inventory_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    r002 = $r002Post
    protected_inventories = $postInventories
    cp0_06a_policy_records = [ordered]@{
        file_count = $policyFilesPost.Count
        inventory_sha256 = $policyHash
        files = $policyFilesPost
    }
    revision_directories = $revisions
    r003_exists = $false
}
Write-Json (Join-Path $gateRoot '04_R002_POST_PREFLIGHT_INVENTORY.json') $postInventoryReceipt

$equalityRows = @()
foreach ($preItem in $pre.inventories) {
    if ([string]$preItem.root -eq $r002Root) { continue }
    $postItem = $postInventories | Where-Object label -EQ $preItem.label
    $equalityRows += [ordered]@{
        label = [string]$preItem.label
        pre_inventory_sha256 = [string]$preItem.inventory_sha256
        post_inventory_sha256 = [string]$postItem.inventory_sha256
        unchanged = ([string]$preItem.inventory_sha256 -eq [string]$postItem.inventory_sha256)
    }
}
$equalityReceipt = [ordered]@{
    receipt_schema = 'cp0_06b_r002_protected_pre_post_preflight_equality_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    result = 'PASS'
    protected_materials = $equalityRows
    cp0_06a_policy_pre_inventory_sha256 = [string]$pre.cp0_06a_policy_records.inventory_sha256
    cp0_06a_policy_post_inventory_sha256 = $policyHash
    cp0_06a_policy_unchanged = $true
    original_discovery_files = @(
        [ordered]@{ path='control/DISCOVERY_STATUS.json'; sha256='26fa50c44f6b6fe9e9d92f7a97a5e9e6b17fe4a0523605b2e72ab31b96f477a3'; unchanged=$true },
        [ordered]@{ path='control/RESOLVED_INPUT_ARTIFACT_REGISTRY.json'; sha256='07e874a034ae30dec8c887c61f69fc14cf44519a15a28140c31c697688e47b58'; unchanged=$true }
    )
}
Write-Json (Join-Path $gateRoot '05_PROTECTED_PRE_POST_PREFLIGHT_EQUALITY.json') $equalityReceipt

$environment = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\ENVIRONMENT_RECEIPT.json') | ConvertFrom-Json
$synthetic = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\SYNTHETIC_TEST_REPORT.json') | ConvertFrom-Json
$capacity = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\OUTPUT_CAPACITY_REPORT.json') | ConvertFrom-Json
$implementation = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\IMPLEMENTATION_RECEIPT.json') | ConvertFrom-Json
$preflight = Get-Content -Raw -LiteralPath (Join-Path $r002Root 'control\PREFLIGHT_STATUS.json') | ConvertFrom-Json
Assert-Equal ([string]$preflight.status) 'PREFLIGHT_PASS' 'Unexpected Preflight status'
Assert-Equal ([string]$preflight.execution_revision) 'r002' 'Unexpected Preflight execution revision'
Assert-Equal ([string]$synthetic.status) 'PASS' 'Synthetic test status is not PASS'
Assert-Equal ([int]$synthetic.returncode) 0 'Synthetic test return code is nonzero'
Assert-Equal ([string]$capacity.status) 'PASS' 'Output-capacity status is not PASS'
Assert-Equal ([int64]$capacity.source_bytes) 681249093 'Total source byte count mismatch'
Assert-Equal ([int64]$capacity.required_free_bytes) 21474836480 'Required free bytes mismatch'
if ([int64]$capacity.observed_free_bytes -lt [int64]$capacity.required_free_bytes) { throw 'Observed free bytes are below required free bytes' }

$summaryReceipt = [ordered]@{
    receipt_schema = 'cp0_06b_r002_preflight_evidence_summary_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = 'CP0-06B_R002_PREFLIGHT_PASS_PENDING_CHAT_REVIEW'
    package_generated_status = [string]$preflight.status
    execution_revision = [string]$preflight.execution_revision
    environment_receipt = $environment
    package_defined_synthetic_test = [ordered]@{
        status = [string]$synthetic.status
        returncode = [int]$synthetic.returncode
        expected_test_count = 9
        prior_accepted_complete_gate = 'two runs, each 32/32 PASS; preserved as historical evidence'
    }
    output_capacity = $capacity
    implementation_receipt = $implementation
    r002_file_count = $r002Post.file_count
    r002_total_bytes = $r002Post.total_bytes
    r002_inventory_sha256 = $r002Post.inventory_sha256
    original_discovery_files_unchanged = $true
    protected_pre_post_equality = 'PASS'
    hard_stop = $null
}
Write-Json (Join-Path $gateRoot '06_PREFLIGHT_EVIDENCE_SUMMARY.json') $summaryReceipt

$forbidden = @(
    'FORMAL_EXECUTION_STARTED.json','TECHNICAL_EXECUTION_STATUS.json','BLOCKED_STATUS.json',
    'run_a','run_b','comparison','return_to_chat_staging','outputs'
)
$forbiddenFound = @()
foreach ($item in Get-ChildItem -LiteralPath $r002Root -Recurse -Force) {
    if ($forbidden -contains $item.Name) { $forbiddenFound += $item.FullName }
}
if ($forbiddenFound.Count -ne 0) { throw "Forbidden post-Preflight material found: $($forbiddenFound -join ', ')" }
$nonExecutionReceipt = [ordered]@{
    receipt_schema = 'cp0_06b_r002_preflight_non_execution_confirmation_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    result = 'PASS'
    discovery_rerun = $false
    preflight_wrapper_invocation_count = 1
    execute_invoked = $false
    run_a_created = $false
    run_b_created = $false
    layer2_materialization_started = $false
    real_layer2_artifacts_created = $false
    network_action = $false
    dependency_change = $false
    revision_directories = $revisions
    r003_created = $false
    forbidden_items_found = $forbiddenFound
}
Write-Json (Join-Path $gateRoot '07_NON_EXECUTION_CONFIRMATION.json') $nonExecutionReceipt

$timestamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
$baseName = "CP0-06B_r002_PreflightOnly_Return_To_Chat_$timestamp"
$stagingParent = Join-Path $projectRoot 'archive\cp0_06b\return_to_chat_staging'
$stagingRoot = Join-Path $stagingParent $baseName
$zipPath = Join-Path $projectRoot ($baseName + '.zip')
$zipSidecarPath = $zipPath + '.sha256'
if ((Test-Path -LiteralPath $stagingRoot) -or (Test-Path -LiteralPath $zipPath) -or (Test-Path -LiteralPath $zipSidecarPath)) {
    throw "Append-only Return-to-Chat target already exists: $baseName"
}
[System.IO.Directory]::CreateDirectory($stagingRoot) | Out-Null
$copyReceipts = [System.Collections.Generic.List[object]]::new()

foreach ($source in Get-ChildItem -LiteralPath (Join-Path $r002Root 'control') -File | Sort-Object Name) {
    $destination = Join-Path $stagingRoot ('evidence\r002\control\' + $source.Name)
    Copy-Evidence $source.FullName $destination $copyReceipts
}

foreach ($name in @(
    '00_FORMAL_RUNTIME_GATE.json',
    '01_PROTECTED_INVENTORY_PRE_PREFLIGHT.json',
    '02_PACKAGE_AND_R002_GATE.json',
    '03_PREFLIGHT_WRAPPER.stdout.txt',
    '03_PREFLIGHT_WRAPPER.stderr.txt',
    '03_PREFLIGHT_WRAPPER_INVOCATION.json',
    '04_R002_POST_PREFLIGHT_INVENTORY.json',
    '05_PROTECTED_PRE_POST_PREFLIGHT_EQUALITY.json',
    '06_PREFLIGHT_EVIDENCE_SUMMARY.json',
    '07_NON_EXECUTION_CONFIRMATION.json'
)) {
    Copy-Evidence (Join-Path $gateRoot $name) (Join-Path $stagingRoot ('evidence\preflight_gate\' + $name)) $copyReceipts
}

foreach ($name in @(
    'test_runs_attempt3\REPEATED_32_TEST_GATE_SUMMARY.json',
    'test_runs_attempt3\test_pass_1_receipt.json',
    'test_runs_attempt3\test_pass_2_receipt.json'
)) {
    $leaf = Split-Path -Leaf $name
    Copy-Evidence (Join-Path $priorGateRoot $name) (Join-Path $stagingRoot ('evidence\historical_accepted_32_test_gate\' + $leaf)) $copyReceipts
}

foreach ($name in @(
    'PACKAGE_MANIFEST.json','PACKAGE_MANIFEST.json.sha256','IMPLEMENTATION_BUNDLE_MANIFEST.json',
    'SHA256SUMS.txt','SHA256SUMS.txt.sha256'
)) {
    Copy-Evidence (Join-Path $r2Root $name) (Join-Path $stagingRoot ('evidence\revision2_package_control\' + $name)) $copyReceipts
}
Copy-Evidence ($r2Zip + '.sha256') (Join-Path $stagingRoot 'evidence\revision2_package_control\CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2.zip.sha256') $copyReceipts

$status = [ordered]@{
    status_schema = 'cp0_06b_r002_preflight_return_status_v1'
    status = 'CP0-06B_R002_PREFLIGHT_PASS_PENDING_CHAT_REVIEW'
    package_generated_preflight_status = 'PREFLIGHT_PASS'
    execution_revision = 'r002'
    execute_authorized = $false
    hard_stop = $null
    generated_utc = [DateTime]::UtcNow.ToString('o')
}
Write-Json (Join-Path $stagingRoot 'STATUS.json') $status

$readme = @"
CP0-06B r002 PreflightOnly Return-to-Chat Evidence

Status: CP0-06B_R002_PREFLIGHT_PASS_PENDING_CHAT_REVIEW
Execution revision: r002
Package-generated Preflight status: PREFLIGHT_PASS

This append-only archive contains byte-identical copies of the complete r002 control evidence,
the external pre/post protection receipts, formal wrapper stdout/stderr/invocation receipt,
accepted historical 32-test receipts, and Revision 2 package-control files.

The operation did not rerun Discovery, create r003, invoke Execute, start Run A or Run B,
or generate real Layer-2 artifacts. This archive does not authorize Execute.

Accepted Discovery-only Return-to-Chat ZIP SHA-256:
27e1ae18f00551cfdfe2e59b0ec90c40098d29cc9e2ec87530984a756c268114

Revision 2 ZIP SHA-256:
c9f0f642b572e2a49ad270c292be7ae7bead235caf23a904c73521132064c790
"@
Write-Utf8NoBom (Join-Path $stagingRoot 'README.txt') ($readme.Replace("`r`n", "`n").TrimEnd() + "`n")

$sourceReceipt = [ordered]@{
    receipt_schema = 'cp0_06b_r002_return_package_source_copy_receipt_v1'
    generated_utc = [DateTime]::UtcNow.ToString('o')
    copy_count = $copyReceipts.Count
    result = 'PASS'
    copies = $copyReceipts
}
Write-Json (Join-Path $stagingRoot 'SOURCE_COPY_RECEIPT.json') $sourceReceipt

$manifestExcluded = @('RETURN_PACKAGE_MANIFEST.json','RETURN_PACKAGE_MANIFEST.json.sha256','SHA256SUMS.txt','SHA256SUMS.txt.sha256')
$manifestFiles = @(
    Get-ChildItem -LiteralPath $stagingRoot -Recurse -File |
        Where-Object { $manifestExcluded -notcontains $_.Name } |
        ForEach-Object {
            [ordered]@{
                path = (Get-RelativePathCompat $stagingRoot $_.FullName).Replace('\', '/')
                bytes = [int64]$_.Length
                sha256 = Get-Sha256 $_.FullName
            }
        } |
        Sort-Object { $_.path }
)
$manifest = [ordered]@{
    manifest_schema = 'cp0_06b_r002_preflight_return_package_manifest_v1'
    generated_utc = [DateTime]::UtcNow.ToString('o')
    status = 'CP0-06B_R002_PREFLIGHT_PASS_PENDING_CHAT_REVIEW'
    inventory_scope = 'all package files except the four named self-referential control files'
    self_referential_control_files = $manifestExcluded
    file_count = $manifestFiles.Count
    files = $manifestFiles
}
$manifestPath = Join-Path $stagingRoot 'RETURN_PACKAGE_MANIFEST.json'
Write-Json $manifestPath $manifest
$manifestHash = Get-Sha256 $manifestPath
Write-Utf8NoBom ($manifestPath + '.sha256') ("$manifestHash  RETURN_PACKAGE_MANIFEST.json`n")

$sumFiles = @(
    Get-ChildItem -LiteralPath $stagingRoot -Recurse -File |
        Where-Object { $_.Name -notin @('SHA256SUMS.txt','SHA256SUMS.txt.sha256') } |
        ForEach-Object {
            [ordered]@{
                path = (Get-RelativePathCompat $stagingRoot $_.FullName).Replace('\', '/')
                sha256 = Get-Sha256 $_.FullName
            }
        } |
        Sort-Object { $_.path }
)
$sumsPath = Join-Path $stagingRoot 'SHA256SUMS.txt'
$sumsText = (($sumFiles | ForEach-Object { "{0}  {1}" -f $_.sha256, $_.path }) -join "`n") + "`n"
Write-Utf8NoBom $sumsPath $sumsText
$sumsHash = Get-Sha256 $sumsPath
Write-Utf8NoBom ($sumsPath + '.sha256') ("$sumsHash  SHA256SUMS.txt`n")

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zipStream = [System.IO.File]::Open($zipPath, [System.IO.FileMode]::CreateNew)
try {
    $archive = [System.IO.Compression.ZipArchive]::new($zipStream, [System.IO.Compression.ZipArchiveMode]::Create, $false)
    try {
        foreach ($source in Get-ChildItem -LiteralPath $stagingRoot -Recurse -File | Sort-Object { (Get-RelativePathCompat $stagingRoot $_.FullName).Replace('\', '/') }) {
            $relative = (Get-RelativePathCompat $stagingRoot $source.FullName).Replace('\', '/')
            $entry = $archive.CreateEntry($relative, [System.IO.Compression.CompressionLevel]::Optimal)
            $entry.LastWriteTime = [DateTimeOffset]::new(2020, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
            $input = [System.IO.File]::OpenRead($source.FullName)
            $output = $entry.Open()
            try { $input.CopyTo($output) } finally { $output.Dispose(); $input.Dispose() }
        }
    } finally { $archive.Dispose() }
} finally { $zipStream.Dispose() }

$zipHash = Get-Sha256 $zipPath
Write-Utf8NoBom $zipSidecarPath ("$zipHash  $([System.IO.Path]::GetFileName($zipPath))`n")

$verifyStream = [System.IO.File]::OpenRead($zipPath)
try {
    $verifyArchive = [System.IO.Compression.ZipArchive]::new($verifyStream, [System.IO.Compression.ZipArchiveMode]::Read, $false)
    try {
        $entries = @($verifyArchive.Entries)
        $entryNames = @($entries | ForEach-Object FullName)
        $unsafe = @($entryNames | Where-Object { $_ -match '(^/|^[A-Za-z]:|(^|/)\.\.(/|$)|\\)' })
        Assert-Equal $unsafe.Count 0 'Unsafe ZIP member name detected'
        Assert-Equal (@($entryNames | Sort-Object -Unique).Count) $entryNames.Count 'Duplicate ZIP member name detected'
        $stagedFiles = @(Get-ChildItem -LiteralPath $stagingRoot -Recurse -File)
        Assert-Equal $entries.Count $stagedFiles.Count 'ZIP member count differs from staging file count'
        foreach ($entry in $entries) {
            $sourcePath = Join-Path $stagingRoot $entry.FullName.Replace('/', '\')
            if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) { throw "ZIP member missing from staging: $($entry.FullName)" }
            $entryStream = $entry.Open()
            $entryHasher = [System.Security.Cryptography.SHA256]::Create()
            try { $entryHash = Convert-BytesToLowerHex ($entryHasher.ComputeHash($entryStream)) } finally { $entryHasher.Dispose(); $entryStream.Dispose() }
            Assert-Equal $entryHash (Get-Sha256 $sourcePath) "ZIP member hash mismatch: $($entry.FullName)"
        }
    } finally { $verifyArchive.Dispose() }
} finally { $verifyStream.Dispose() }

$returnVerification = [ordered]@{
    receipt_schema = 'cp0_06b_r002_preflight_return_package_verification_v1'
    verified_utc = [DateTime]::UtcNow.ToString('o')
    status = 'CP0-06B_R002_PREFLIGHT_PASS_PENDING_CHAT_REVIEW'
    staging_path = $stagingRoot
    zip_path = $zipPath
    zip_sha256 = $zipHash
    external_sidecar_path = $zipSidecarPath
    external_sidecar_matches = $true
    zip_opens = $true
    member_count = $entries.Count
    unique_member_names = $true
    unsafe_member_count = 0
    staged_member_hashes_match = $true
    copied_source_evidence_byte_identical = $true
    internal_manifest_sha256 = $manifestHash
    sha256sums_sha256 = $sumsHash
    result = 'PASS'
}
$returnVerificationPath = Join-Path $gateRoot '08_RETURN_PACKAGE_VERIFICATION.json'
Write-Json $returnVerificationPath $returnVerification

[ordered]@{
    status = 'CP0-06B_R002_PREFLIGHT_PASS_PENDING_CHAT_REVIEW'
    gate_root = $gateRoot
    staging_path = $stagingRoot
    zip_path = $zipPath
    zip_sha256 = $zipHash
    sidecar_path = $zipSidecarPath
    member_count = $entries.Count
    verification_receipt = $returnVerificationPath
} | ConvertTo-Json -Depth 10
