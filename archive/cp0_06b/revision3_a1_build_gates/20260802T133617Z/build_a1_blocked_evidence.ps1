$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$project = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$gate = Join-Path $project 'archive\cp0_06b\revision3_a1_build_gates\20260802T133617Z'
$r3 = Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3'
$name = 'CP0-06B_Revision3_A1_Construction_Blocked_Evidence_20260802T140153Z'
$stage = Join-Path $project ('archive\cp0_06b\return_to_chat_staging\' + $name)
$zip = Join-Path $project ($name + '.zip')
$sidecar = $zip + '.sha256'
$summary = Join-Path $project ($name + '_SUMMARY.txt')

function Sha([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Hex([byte[]]$Bytes) { ([BitConverter]::ToString($Bytes) -replace '-', '').ToLowerInvariant() }
function Write-Utf8([string]$Path, [string]$Text) { [IO.Directory]::CreateDirectory((Split-Path -Parent $Path)) | Out-Null; [IO.File]::WriteAllText($Path, $Text, [Text.UTF8Encoding]::new($false)) }
function Write-Json([string]$Path, $Object) { Write-Utf8 $Path (($Object | ConvertTo-Json -Depth 100) + "`n") }
function Relative([string]$Base, [string]$Child) { $b = [IO.Path]::GetFullPath($Base).TrimEnd('\'); $c = [IO.Path]::GetFullPath($Child); $c.Substring($b.Length + 1).Replace('\', '/') }

if ((Test-Path -LiteralPath $stage) -or (Test-Path -LiteralPath $zip) -or (Test-Path -LiteralPath $sidecar) -or (Test-Path -LiteralPath $summary)) { throw 'Append-only blocked-evidence target already exists.' }
if (Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r003')) { throw 'Unauthorized r003 exists.' }
if (Test-Path -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3.zip')) { throw 'Success ZIP unexpectedly exists.' }

$r3Files = @(
    Get-ChildItem -LiteralPath $r3 -Recurse -File -Force |
    Where-Object { $_.FullName -notmatch '(__pycache__|\.pyc$)' } |
    ForEach-Object { [ordered]@{ path = Relative $r3 $_.FullName; bytes = [int64]$_.Length; sha256 = Sha $_.FullName } } |
    Sort-Object { $_.path }
)
$rows = @($r3Files | ForEach-Object { "{0}|{1}|{2}" -f $_.path, $_.bytes, $_.sha256 })
$inventoryText = if ($rows.Count) { ($rows -join "`n") + "`n" } else { '' }
$hasher = [Security.Cryptography.SHA256]::Create()
try { $r3InventoryHash = Hex ($hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($inventoryText))) } finally { $hasher.Dispose() }
$r3Inventory = [ordered]@{ receipt_schema = 'cp0_06b_revision3_a1_incomplete_root_inventory_v1'; captured_utc = [DateTime]::UtcNow.ToString('o'); package_state = 'INCOMPLETE_APPEND_ONLY_CONSTRUCTION_EVIDENCE_NOT_ELIGIBLE_FOR_EXECUTION'; root = $r3; file_count = $r3Files.Count; inventory_sha256 = $r3InventoryHash; files = $r3Files }
Write-Json (Join-Path $gate '03_INCOMPLETE_R3_ROOT_INVENTORY.json') $r3Inventory

$pre = Get-Content -Raw -LiteralPath (Join-Path $gate '00_PROTECTED_PRE_R3_A1_INVENTORY.json') | ConvertFrom-Json
$post = Get-Content -Raw -LiteralPath (Join-Path $gate '02_PROTECTED_POST_R3_A1_BLOCKED_INVENTORY.json') | ConvertFrom-Json
$comparisons = @()
foreach ($before in $pre.inventories) {
    $after = $post.inventories | Where-Object label -eq $before.label
    $comparisons += [ordered]@{ label = $before.label; pre_inventory_sha256 = $before.inventory_sha256; post_inventory_sha256 = $after.inventory_sha256; path_count_equal = ($before.file_count -eq $after.file_count); byte_count_equal = ($before.total_bytes -eq $after.total_bytes); inventory_sha256_equal = ($before.inventory_sha256 -eq $after.inventory_sha256); result = if ($before.inventory_sha256 -eq $after.inventory_sha256) { 'PASS' } else { 'FAIL' } }
}
$preservation = [ordered]@{ result_schema = 'cp0_06b_revision3_a1_protected_materials_comparison_v1'; status = if ($comparisons.result -contains 'FAIL') { 'FAIL' } else { 'PASS' }; protected_group_count = $comparisons.Count; changed_group_count = @($comparisons | Where-Object result -eq 'FAIL').Count; comparisons = $comparisons; r003_exists = Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r003'); success_zip_exists = Test-Path -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3.zip') }
Write-Json (Join-Path $gate '04_PROTECTED_MATERIALS_COMPARISON.json') $preservation
if ($preservation.status -ne 'PASS') { throw 'Protected materials changed.' }

[IO.Directory]::CreateDirectory($stage) | Out-Null
$copyReceipt = [Collections.Generic.List[object]]::new()
function Copy-Evidence([string]$Source, [string]$PackagePath) {
    $destination = Join-Path $stage $PackagePath.Replace('/', '\')
    [IO.Directory]::CreateDirectory((Split-Path -Parent $destination)) | Out-Null
    [IO.File]::Copy($Source, $destination, $false)
    if ((Sha $Source) -ne (Sha $destination)) { throw "Evidence copy mismatch: $PackagePath" }
    $copyReceipt.Add([ordered]@{ source_path = $Source; package_path = $PackagePath; bytes = (Get-Item -LiteralPath $Source).Length; sha256 = Sha $Source; result = 'BYTE_IDENTICAL' })
}

Copy-Evidence (Join-Path $r3 'REVISION3_CONSTRUCTION_BLOCKED_STATUS.json') 'REVISION3_CONSTRUCTION_BLOCKED_STATUS.json'
Copy-Evidence (Join-Path $r3 'reports\CONSTRUCTION_HARD_STOP_REPORT.md') 'reports/CONSTRUCTION_HARD_STOP_REPORT.md'
Copy-Evidence (Join-Path $r3 'reports\REAL_INPUT_SCHEMA_ADAPTER_COMPATIBILITY_RESULT.json') 'reports/REAL_INPUT_SCHEMA_ADAPTER_COMPATIBILITY_RESULT.json'
Copy-Evidence (Join-Path $r3 'reports\PROTECTED_MATERIALS_PRESERVATION_REPORT.md') 'reports/PROTECTED_MATERIALS_PRESERVATION_REPORT.md'
Copy-Evidence (Join-Path $r3 'reports\PROTECTED_MATERIALS_PRESERVATION_RESULT.json') 'reports/PROTECTED_MATERIALS_PRESERVATION_RESULT.json'
foreach ($file in @('00_PROTECTED_PRE_R3_A1_INVENTORY.json', '02_PROTECTED_POST_R3_A1_BLOCKED_INVENTORY.json', '03_INCOMPLETE_R3_ROOT_INVENTORY.json', '04_PROTECTED_MATERIALS_COMPARISON.json')) { Copy-Evidence (Join-Path $gate $file) ('audit/' + $file) }

$readme = @'
CP0-06B Revision 3 A1 Construction Blocked Evidence

Status: IMPLEMENTATION_REMEDIATION_BLOCKED_PENDING_CHAT_DECISION

The complete read-only real-input scan stopped on the first rgbn occurrence. The frozen Prompt
requires the bare RGB text string for both retrievable_payload and payload_sha256. Accepted CP0-05
uses the canonical JSON object {"text": ...} for both. The accepted inventory, lineage, byte count,
generator source, and logical snapshot identity agree with the object rule. Choosing either rule
would violate the other frozen authority, so construction stopped.

No r003, formal Discovery, formal Preflight, formal Execute, Run A, Run B, authoritative Layer-2
artifact, successful Revision 3 ZIP, or execution approval was created.
'@
Write-Utf8 (Join-Path $stage 'README.txt') ($readme.Replace("`r`n", "`n").TrimEnd() + "`n")
Write-Json (Join-Path $stage 'SOURCE_COPY_RECEIPT.json') ([ordered]@{ receipt_schema = 'cp0_06b_revision3_a1_blocked_evidence_copy_v1'; generated_utc = [DateTime]::UtcNow.ToString('o'); copy_count = $copyReceipt.Count; copied_protected_input_files = 0; result = 'PASS'; copies = $copyReceipt })
Write-Json (Join-Path $stage 'TEST_CHECKPOINT.json') ([ordered]@{ status = 'PASS_BEFORE_REAL_INPUT_HARD_STOP'; standalone_preserved_tests = 9; unittest_tests = 85; total_tests = 94; passed = 94; failed = 0; skipped = 0; formal_mode = $false })

$controlNames = @('PACKAGE_MANIFEST.json', 'SHA256SUMS.txt')
$substantive = @(
    Get-ChildItem -LiteralPath $stage -Recurse -File |
    Where-Object { $controlNames -notcontains $_.Name } |
    ForEach-Object { [ordered]@{ path = Relative $stage $_.FullName; bytes = [int64]$_.Length; sha256 = Sha $_.FullName } } |
    Sort-Object { $_.path }
)
Write-Json (Join-Path $stage 'PACKAGE_MANIFEST.json') ([ordered]@{ manifest_schema = 'cp0_06b_revision3_a1_construction_blocked_evidence_manifest_v1'; status = 'IMPLEMENTATION_REMEDIATION_BLOCKED_PENDING_CHAT_DECISION'; files = $substantive; self_reference_exclusion = @('PACKAGE_MANIFEST.json', 'SHA256SUMS.txt') })
$sumFiles = @(
    Get-ChildItem -LiteralPath $stage -Recurse -File |
    Where-Object Name -ne 'SHA256SUMS.txt' |
    ForEach-Object { [ordered]@{ path = Relative $stage $_.FullName; sha256 = Sha $_.FullName } } |
    Sort-Object { $_.path }
)
Write-Utf8 (Join-Path $stage 'SHA256SUMS.txt') ((($sumFiles | ForEach-Object { "$($_.sha256)  $($_.path)" }) -join "`n") + "`n")

Add-Type -AssemblyName System.IO.Compression
$stream = [IO.File]::Open($zip, [IO.FileMode]::CreateNew)
try {
    $archive = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Create, $false)
    try {
        foreach ($file in Get-ChildItem -LiteralPath $stage -Recurse -File | Sort-Object { Relative $stage $_.FullName }) {
            $relative = Relative $stage $file.FullName
            $entry = $archive.CreateEntry($relative, [IO.Compression.CompressionLevel]::Optimal)
            $entry.LastWriteTime = [DateTimeOffset]::new(2020, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
            $input = [IO.File]::OpenRead($file.FullName); $output = $entry.Open()
            try { $input.CopyTo($output) } finally { $output.Dispose(); $input.Dispose() }
        }
    } finally { $archive.Dispose() }
} finally { $stream.Dispose() }
$zipHash = Sha $zip
Write-Utf8 $sidecar "$zipHash  $([IO.Path]::GetFileName($zip))`n"

$verificationStream = [IO.File]::OpenRead($zip)
try {
    $verificationArchive = [IO.Compression.ZipArchive]::new($verificationStream, [IO.Compression.ZipArchiveMode]::Read, $false)
    try {
        $entries = @($verificationArchive.Entries)
        $names = @($entries | ForEach-Object FullName)
        if (@($names | Sort-Object -Unique).Count -ne $names.Count) { throw 'Duplicate ZIP member.' }
        if (@($names | Where-Object { $_ -match '(^/|^[A-Za-z]:|(^|/)\.\.(/|$)|\\)' }).Count) { throw 'Unsafe ZIP member.' }
        foreach ($entry in $entries) {
            $source = Join-Path $stage $entry.FullName.Replace('/', '\')
            $entryStream = $entry.Open(); $entryHasher = [Security.Cryptography.SHA256]::Create()
            try { $entryHash = Hex ($entryHasher.ComputeHash($entryStream)) } finally { $entryHasher.Dispose(); $entryStream.Dispose() }
            if ($entryHash -ne (Sha $source)) { throw "ZIP member mismatch: $($entry.FullName)" }
        }
    } finally { $verificationArchive.Dispose() }
} finally { $verificationStream.Dispose() }

$verification = [ordered]@{ receipt_schema = 'cp0_06b_revision3_a1_blocked_evidence_zip_verification_v1'; verified_utc = [DateTime]::UtcNow.ToString('o'); status = 'IMPLEMENTATION_REMEDIATION_BLOCKED_PENDING_CHAT_DECISION'; zip_path = $zip; zip_sha256 = $zipHash; sidecar_path = $sidecar; member_count = $entries.Count; unique_member_names = $true; unsafe_member_count = 0; member_hashes_match = $true; protected_materials_preserved = $true; r003_exists = $false; success_zip_exists = $false; result = 'PASS' }
Write-Json (Join-Path $gate '05_BLOCKED_EVIDENCE_PACKAGE_VERIFICATION.json') $verification
Write-Utf8 $summary ("Status: IMPLEMENTATION_REMEDIATION_BLOCKED_PENDING_CHAT_DECISION`nHard Stop: BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH`nEvidence ZIP: $zip`nEvidence ZIP SHA-256: $zipHash`nRevision 3 incomplete root: $r3`nProtected materials changed: 0`nr003 created: false`nFormal modes run: false`nLayer-2 generated: false`n")
$verification | ConvertTo-Json -Depth 10
