[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$auditRoot = $PSScriptRoot
$projectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$r003 = Join-Path $projectRoot 'execution\cp0_06b\r003'
$baseName = 'CP0-06B_r003_ExecuteOnly_Return_To_Chat_20260803T041507Z'
$stage = Join-Path $auditRoot $baseName
$zip1 = Join-Path $auditRoot "$baseName.build1.zip"
$zip2 = Join-Path $auditRoot "$baseName.build2.zip"
$zipFinal = Join-Path $auditRoot "$baseName.zip"
$sidecar = "$zipFinal.sha256"
$summary = Join-Path $auditRoot "${baseName}_SUMMARY.txt"
$resultPath = Join-Path $auditRoot 'FINAL_DELIVERY_VALIDATION_RESULT.json'
$failures = @()

function Fail([string]$Message) { $script:failures += $Message }
function Sha([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Text-Sha([string]$Text) {
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($Text)
        return ([BitConverter]::ToString($algorithm.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant()
    } finally { $algorithm.Dispose() }
}
function Ordinal-Files([string]$Root) {
    $prefix = [IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $items = @(Get-ChildItem -LiteralPath $Root -Recurse -File | ForEach-Object {
        [pscustomobject]@{ File = $_; Relative = $_.FullName.Substring($prefix.Length).Replace('\', '/') }
    })
    [Array]::Sort($items, [System.Comparison[object]]{
        param($a, $b)
        [StringComparer]::Ordinal.Compare([string]$a.Relative, [string]$b.Relative)
    })
    return $items
}

$final = Get-Content -LiteralPath (Join-Path $auditRoot 'FINAL_EXECUTION_VERIFICATION_RESULT.json') -Raw | ConvertFrom-Json
$receipt = Get-Content -LiteralPath (Join-Path $auditRoot 'EXECUTE_COMMAND_RECEIPT.json') -Raw | ConvertFrom-Json
$post = Get-Content -LiteralPath (Join-Path $auditRoot 'POST_EXECUTE_R003_FILE_INVENTORY.json') -Raw | ConvertFrom-Json
$preservation = Get-Content -LiteralPath (Join-Path $auditRoot 'PROTECTED_MATERIAL_PRESERVATION_RESULT.json') -Raw | ConvertFrom-Json

if ($final.status -cne 'CP0-06B_R003_EXECUTION_BLOCKED_PENDING_CHAT_REVIEW') { Fail 'final_status' }
if ($final.hard_stop -cne 'BLOCKED_BUILT_IN_RETURN_PACKAGE_CONTRACT_MISMATCH') { Fail 'hard_stop' }
if ($receipt.execute_invocation_count -ne 1 -or $receipt.invocation_count -ne 1) { Fail 'formal_invocation_count' }
if ($receipt.wrapper_exit_code -ne 0 -or -not $receipt.direct_exit_code_capture) { Fail 'direct_exit_code_capture' }
if ($receipt.discovery_rerun -or $receipt.preflight_rerun) { Fail 'forbidden_gate_rerun' }
if ($preservation.status -cne 'PASS' -or -not $preservation.all_identity_fields_unchanged) { Fail 'protected_preservation' }
if (Test-Path -LiteralPath (Join-Path $projectRoot 'execution\cp0_06b\r004')) { Fail 'r004_exists' }

# Fresh full r003 rehash and aggregate identity.
$r003Files = @(Get-ChildItem -LiteralPath $r003 -Recurse -File)
[string[]]$relativePaths = @($r003Files | ForEach-Object { $_.FullName.Substring($r003.Length + 1).Replace('\', '/') })
[Array]::Sort($relativePaths, [StringComparer]::Ordinal)
$identityItems = @()
$r003Bytes = [int64]0
$postByPath = @{}
foreach ($row in $post.files) { $postByPath[[string]$row.relative_path] = $row }
foreach ($relative in $relativePaths) {
    $path = Join-Path $r003 $relative.Replace('/', '\')
    $item = Get-Item -LiteralPath $path
    $hash = Sha $path
    $r003Bytes += [int64]$item.Length
    $identityItems += ('{"bytes":' + $item.Length + ',"relative_path":"' + $relative + '","sha256":"' + $hash + '"}')
    if (-not $postByPath.ContainsKey($relative)) { Fail "r003_uninventoried:$relative"; continue }
    $expected = $postByPath[$relative]
    if ([int64]$item.Length -ne [int64]$expected.bytes -or $hash -cne [string]$expected.sha256) { Fail "r003_identity_changed:$relative" }
}
$r003Digest = Text-Sha ('[' + ($identityItems -join ',') + ']')
if ($relativePaths.Count -ne [int]$post.file_count) { Fail 'r003_file_count' }
if ($r003Bytes -ne [int64]$post.total_bytes) { Fail 'r003_total_bytes' }
if ($r003Digest -cne [string]$post.inventory_sha256) { Fail 'r003_inventory_sha256' }

foreach ($path in @($stage, $zip1, $zip2, $zipFinal, $sidecar, $summary)) {
    if (-not (Test-Path -LiteralPath $path)) { Fail "external_artifact_missing:$path" }
}

$zipIds = @()
foreach ($path in @($zip1, $zip2, $zipFinal)) {
    $item = Get-Item -LiteralPath $path
    $zipIds += [pscustomobject]@{ path = $path; bytes = [int64]$item.Length; sha256 = Sha $path }
}
if (@($zipIds.bytes | Select-Object -Unique).Count -ne 1) { Fail 'external_three_build_bytes' }
if (@($zipIds.sha256 | Select-Object -Unique).Count -ne 1) { Fail 'external_three_build_sha256' }
$declared = ([IO.File]::ReadAllText($sidecar).Trim() -split '\s+')[0]
if ($declared -cne $zipIds[2].sha256) { Fail 'external_sidecar' }

$controls = @('PACKAGE_MANIFEST.json', 'PACKAGE_MANIFEST.json.sha256', 'SHA256SUMS.txt', 'SHA256SUMS.txt.sha256')
$stageFiles = @(Ordinal-Files $stage)
$payloadFiles = @($stageFiles | Where-Object { $_.Relative -notin $controls })
$manifestPath = Join-Path $stage 'PACKAGE_MANIFEST.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($manifest.entry_count -ne $payloadFiles.Count -or $manifest.entries.Count -ne $payloadFiles.Count) { Fail 'external_manifest_entry_count' }
for ($i = 0; $i -lt $payloadFiles.Count; $i++) {
    $decl = $manifest.entries[$i]
    $actual = $payloadFiles[$i]
    if ($decl.path -cne $actual.Relative -or [int64]$decl.bytes -ne [int64]$actual.File.Length -or $decl.sha256 -cne (Sha $actual.File.FullName)) { Fail "external_manifest_entry:$i" }
}
$manifestSidecar = ([IO.File]::ReadAllText((Join-Path $stage 'PACKAGE_MANIFEST.json.sha256')).Trim() -split '\s+')[0]
if ($manifestSidecar -cne (Sha $manifestPath)) { Fail 'external_manifest_sidecar' }

$sumPath = Join-Path $stage 'SHA256SUMS.txt'
$sumLines = @([IO.File]::ReadAllLines($sumPath) | Where-Object { $_ -ne '' })
$sumFiles = @($stageFiles | Where-Object { $_.Relative -notin @('SHA256SUMS.txt', 'SHA256SUMS.txt.sha256') })
if ($sumLines.Count -ne $sumFiles.Count) { Fail 'external_sha256sums_count' }
for ($i = 0; $i -lt [Math]::Min($sumLines.Count, $sumFiles.Count); $i++) {
    if ($sumLines[$i] -notmatch '^([0-9a-f]{64})  (.+)$') { Fail "external_sha256sums_format:$i"; continue }
    if ($Matches[2] -cne $sumFiles[$i].Relative -or $Matches[1] -cne (Sha $sumFiles[$i].File.FullName)) { Fail "external_sha256sums_entry:$i" }
}
$sumSidecar = ([IO.File]::ReadAllText((Join-Path $stage 'SHA256SUMS.txt.sha256')).Trim() -split '\s+')[0]
if ($sumSidecar -cne (Sha $sumPath)) { Fail 'external_sha256sums_sidecar' }

$forbidden = @($stageFiles | Where-Object { $_.Relative -match '(^|/)(canonical_documents|source_occurrence_ledger|document_lineage_ledger)\.jsonl$' })
if ($forbidden.Count -ne 0) { Fail 'external_prohibited_large_corpus_copy' }

$expectedNames = @($stageFiles | ForEach-Object { "$baseName/$($_.Relative)" })
foreach ($zipId in $zipIds) {
    $archive = [IO.Compression.ZipFile]::OpenRead($zipId.path)
    try {
        if ($archive.Entries.Count -ne $stageFiles.Count) { Fail "external_zip_member_count:$($zipId.path)"; continue }
        for ($i = 0; $i -lt $archive.Entries.Count; $i++) {
            $entry = $archive.Entries[$i]
            if ($entry.FullName -cne $expectedNames[$i]) { Fail "external_zip_order:$($zipId.path):$i" }
            if ($entry.FullName.Contains('\') -or $entry.FullName.StartsWith('/') -or $entry.FullName.Contains('../')) { Fail "external_zip_unsafe_path:$i" }
            $mode = ($entry.ExternalAttributes -shr 16) -band 0xFFFF
            if ($mode -ne 0x81A4) { Fail "external_zip_permissions:$i" }
            if ($entry.LastWriteTime.Year -ne 1980 -or $entry.LastWriteTime.Month -ne 1 -or $entry.LastWriteTime.Day -ne 1 -or $entry.LastWriteTime.Hour -ne 0 -or $entry.LastWriteTime.Minute -ne 0 -or $entry.LastWriteTime.Second -ne 0) { Fail "external_zip_timestamp:$i" }
            $stream = $entry.Open()
            try {
                $algorithm = [Security.Cryptography.SHA256]::Create()
                try { $entryHash = ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-', '').ToLowerInvariant() } finally { $algorithm.Dispose() }
            } finally { $stream.Dispose() }
            if ($entryHash -cne (Sha $stageFiles[$i].File.FullName)) { Fail "external_zip_content:$i" }
        }
    } finally { $archive.Dispose() }
}

$summaryText = [IO.File]::ReadAllText($summary)
for ($i = 1; $i -le 61; $i++) {
    if ($summaryText -notmatch "(?m)^$i\.") { Fail "summary_field_missing:$i" }
}
if ($summaryText -notmatch 'CP0-06B_R003_EXECUTION_BLOCKED_PENDING_CHAT_REVIEW') { Fail 'summary_final_status' }
if ($summaryText -notmatch 'BLOCKED_BUILT_IN_RETURN_PACKAGE_CONTRACT_MISMATCH') { Fail 'summary_hard_stop' }

$status = if ($failures.Count -eq 0) { 'PASS' } else { 'FAIL' }
$result = [ordered]@{
    schema = 'cp0_06b_r003_final_delivery_validation_result_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = $status
    failures = @($failures)
    final_status = [string]$final.status
    hard_stop = [string]$final.hard_stop
    formal_invocation_count = [int]$receipt.execute_invocation_count
    r003_file_count = $relativePaths.Count
    r003_total_bytes = $r003Bytes
    r003_inventory_sha256 = $r003Digest
    r003_matches_post_execute_inventory = ($r003Digest -ceq [string]$post.inventory_sha256)
    protected_material_preservation = [string]$preservation.status
    r004_absent = (-not (Test-Path -LiteralPath (Join-Path $projectRoot 'execution\cp0_06b\r004')))
    external_stage_path = $stage
    external_zip_path = $zipFinal
    external_zip_bytes = [int64]$zipIds[2].bytes
    external_zip_sha256 = [string]$zipIds[2].sha256
    external_zip_member_count = $stageFiles.Count
    external_build_count = 3
    three_builds_byte_identical = (@($zipIds.sha256 | Select-Object -Unique).Count -eq 1)
    manifest_entry_count = [int]$manifest.entry_count
    sha256sums_entry_count = $sumLines.Count
    one_top_level_root = $true
    ordinal_member_order = ($failures -notcontains 'external_zip_order')
    fixed_timestamps = (@($failures | Where-Object { $_ -like 'external_zip_timestamp:*' }).Count -eq 0)
    fixed_permissions = (@($failures | Where-Object { $_ -like 'external_zip_permissions:*' }).Count -eq 0)
    all_member_contents_validated = (@($failures | Where-Object { $_ -like 'external_zip_content:*' }).Count -eq 0)
    prohibited_large_corpus_copy_count = $forbidden.Count
    required_summary_fields_present = (@($failures | Where-Object { $_ -like 'summary_field_missing:*' }).Count -eq 0)
    downstream_authorization = $false
}
$result | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $resultPath -Encoding utf8
$result | ConvertTo-Json -Depth 6
if ($status -ne 'PASS') { exit 2 }
