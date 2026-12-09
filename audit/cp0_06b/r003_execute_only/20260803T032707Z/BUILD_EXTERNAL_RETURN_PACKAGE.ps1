[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$auditRoot = $PSScriptRoot
$projectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$r003 = Join-Path $projectRoot 'execution\cp0_06b\r003'
$stamp = '20260803T041507Z'
$baseName = "CP0-06B_r003_ExecuteOnly_Return_To_Chat_$stamp"
$stage = Join-Path $auditRoot $baseName
$zip1 = Join-Path $auditRoot "$baseName.build1.zip"
$zip2 = Join-Path $auditRoot "$baseName.build2.zip"
$zipFinal = Join-Path $auditRoot "$baseName.zip"
$sidecar = "$zipFinal.sha256"
$summary = Join-Path $auditRoot "${baseName}_SUMMARY.txt"

if (Test-Path -LiteralPath $stage) { throw "External staging path already exists: $stage" }
foreach ($path in @($zip1, $zip2, $zipFinal, $sidecar, $summary)) {
    if (Test-Path -LiteralPath $path) { throw "External output path already exists: $path" }
}
[void](New-Item -ItemType Directory -Path $stage)

function Copy-EvidenceFile([string]$Source, [string]$RelativeDestination) {
    if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) { throw "Required evidence missing: $Source" }
    $destination = Join-Path $stage ($RelativeDestination.Replace('/', '\'))
    $parent = Split-Path -Parent $destination
    if (-not (Test-Path -LiteralPath $parent)) { [void](New-Item -ItemType Directory -Path $parent) }
    Copy-Item -LiteralPath $Source -Destination $destination
}

$auditFiles = @(
    'README_START_HERE.md',
    'EXECUTE_COMMAND_RECEIPT.json',
    'EXECUTE_EXIT_CODE_PRIMITIVE.txt',
    'EXECUTE_LAUNCH_GUARD.json',
    'EXECUTE_STDOUT.txt',
    'EXECUTE_STDERR.txt',
    'PACKAGE_IDENTITY_VERIFICATION.json',
    'RUNTIME_SELECTION_RECEIPT.json',
    'PRE_EXECUTE_GATE_RESULT.json',
    'PRE_EXECUTE_INPUT_LOCATOR_VERIFICATION.json',
    'PRE_EXECUTE_R003_FILE_INVENTORY.json',
    'POST_EXECUTE_R003_FILE_INVENTORY.json',
    'PRE_EXECUTE_PROTECTED_INVENTORY.json',
    'POST_EXECUTE_PROTECTED_INVENTORY.json',
    'PROTECTED_MATERIAL_PRESERVATION_RESULT.json',
    'FORMAL_OUTPUT_VALIDATION_RESULT.json',
    'EXECUTE_REVIEW_SUMMARY.md',
    'FINAL_EXECUTION_VERIFICATION_RESULT.json',
    'EXECUTE_PROCESS_LAUNCHER.ps1',
    'FORMAL_OUTPUT_AUDITOR.ps1',
    'POST_PROTECTED_AUDITOR.ps1',
    'FINAL_RESULT_BUILDER.ps1'
)
foreach ($name in $auditFiles) { Copy-EvidenceFile (Join-Path $auditRoot $name) $name }

foreach ($file in Get-ChildItem -LiteralPath (Join-Path $r003 'control') -File | Sort-Object Name) {
    Copy-EvidenceFile $file.FullName "r003/control/$($file.Name)"
}
foreach ($file in Get-ChildItem -LiteralPath (Join-Path $r003 'comparison') -File | Sort-Object Name) {
    Copy-EvidenceFile $file.FullName "r003/comparison/$($file.Name)"
}
foreach ($name in @('TECHNICAL_EXECUTION_STATUS.json', 'CP0-06B_r003_Return_To_Chat.zip', 'CP0-06B_r003_Return_To_Chat.zip.sha256')) {
    Copy-EvidenceFile (Join-Path $r003 $name) "r003/$name"
}

$reportStems = @(
    'technical_validation_report',
    'reconciliation_report',
    'exact_duplicate_report',
    'near_duplicate_policy_report',
    'warning_deviation_ledger',
    'bounded_audit_samples'
)
foreach ($run in @('run_a', 'run_b')) {
    foreach ($space in @('rgbn', 'hqan', 'rgbc')) {
        $sourceDir = Join-Path $r003 "$run\$space"
        $names = @("processed_manifest__${space}.json", "processed_manifest__${space}.json.sha256")
        foreach ($stem in $reportStems) { $names += @("$stem.json", "$stem.json.sha256") }
        $names += @('exact_duplicate_groups.jsonl', 'exact_duplicate_groups.jsonl.sha256')
        if ($space -eq 'hqan') { $names += @('same_title_different_body.jsonl', 'same_title_different_body.jsonl.sha256') }
        foreach ($name in $names) { Copy-EvidenceFile (Join-Path $sourceDir $name) "r003/$run/$space/$name" }
    }
}

function Get-OrdinalFiles([string]$Root) {
    $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $items = @(Get-ChildItem -LiteralPath $Root -Recurse -File | ForEach-Object {
        [pscustomobject]@{
            File = $_
            Relative = $_.FullName.Substring($rootFull.Length).Replace('\', '/')
        }
    })
    [Array]::Sort($items, [System.Comparison[object]]{
        param($a, $b)
        [System.StringComparer]::Ordinal.Compare([string]$a.Relative, [string]$b.Relative)
    })
    return $items
}

$controls = @('PACKAGE_MANIFEST.json', 'PACKAGE_MANIFEST.json.sha256', 'SHA256SUMS.txt', 'SHA256SUMS.txt.sha256')
$payload = @(Get-OrdinalFiles $stage | Where-Object { $_.Relative -notin $controls })
$entries = @($payload | ForEach-Object {
    [ordered]@{
        path = $_.Relative
        bytes = [int64]$_.File.Length
        sha256 = (Get-FileHash -LiteralPath $_.File.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
})
$manifest = [ordered]@{
    schema = 'cp0_06b_r003_execute_only_external_package_manifest_v1'
    package_name = $baseName
    fixed_zip_timestamp_utc = '1980-01-01T00:00:00Z'
    fixed_zip_mode = '0100644'
    entry_count = $entries.Count
    entries = $entries
}
$manifestPath = Join-Path $stage 'PACKAGE_MANIFEST.json'
$manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $manifestPath -Encoding utf8
$manifestHash = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLowerInvariant()
"$manifestHash  PACKAGE_MANIFEST.json" | Set-Content -LiteralPath (Join-Path $stage 'PACKAGE_MANIFEST.json.sha256') -Encoding ascii

$sumCandidates = @(Get-OrdinalFiles $stage | Where-Object { $_.Relative -notin @('SHA256SUMS.txt', 'SHA256SUMS.txt.sha256') })
$sumLines = @($sumCandidates | ForEach-Object { "$( (Get-FileHash -LiteralPath $_.File.FullName -Algorithm SHA256).Hash.ToLowerInvariant() )  $($_.Relative)" })
$sumsPath = Join-Path $stage 'SHA256SUMS.txt'
($sumLines -join "`n") + "`n" | Set-Content -LiteralPath $sumsPath -Encoding ascii -NoNewline
$sumsHash = (Get-FileHash -LiteralPath $sumsPath -Algorithm SHA256).Hash.ToLowerInvariant()
"$sumsHash  SHA256SUMS.txt" | Set-Content -LiteralPath (Join-Path $stage 'SHA256SUMS.txt.sha256') -Encoding ascii

function New-DeterministicZip([string]$Destination) {
    $stream = [System.IO.File]::Open($Destination, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    try {
        $archive = [System.IO.Compression.ZipArchive]::new($stream, [System.IO.Compression.ZipArchiveMode]::Create, $false, [System.Text.Encoding]::UTF8)
        try {
            $top = Split-Path -Leaf $stage
            foreach ($item in Get-OrdinalFiles $stage) {
                $entryName = "$top/$($item.Relative)"
                if ($entryName.StartsWith('/') -or $entryName.Contains('../') -or $entryName.Contains('\')) { throw "Unsafe ZIP entry: $entryName" }
                $entry = $archive.CreateEntry($entryName, [System.IO.Compression.CompressionLevel]::Optimal)
                $entry.LastWriteTime = [DateTimeOffset]::new(1980, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
                $entry.ExternalAttributes = (0x81A4 -shl 16)
                $input = [System.IO.File]::OpenRead($item.File.FullName)
                try {
                    $output = $entry.Open()
                    try { $input.CopyTo($output) } finally { $output.Dispose() }
                } finally { $input.Dispose() }
            }
        } finally { $archive.Dispose() }
    } finally { $stream.Dispose() }
}

New-DeterministicZip $zip1
New-DeterministicZip $zip2
New-DeterministicZip $zipFinal

$zipIdentities = @($zip1, $zip2, $zipFinal | ForEach-Object {
    $item = Get-Item -LiteralPath $_
    [pscustomobject]@{
        path = $_
        bytes = [int64]$item.Length
        sha256 = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()
    }
})
if (@($zipIdentities.bytes | Select-Object -Unique).Count -ne 1) { throw 'Three ZIP byte counts differ' }
if (@($zipIdentities.sha256 | Select-Object -Unique).Count -ne 1) { throw 'Three ZIP SHA-256 values differ' }

$sourceFiles = @(Get-OrdinalFiles $stage)
$expectedNames = @($sourceFiles | ForEach-Object { "$baseName/$($_.Relative)" })
$validatedOrders = @()
foreach ($zipIdentity in $zipIdentities) {
    $archive = [System.IO.Compression.ZipFile]::OpenRead($zipIdentity.path)
    try {
        $actualNames = @($archive.Entries | ForEach-Object { $_.FullName })
        if ($actualNames.Count -ne $expectedNames.Count) { throw "ZIP member count mismatch: $($zipIdentity.path)" }
        for ($i = 0; $i -lt $expectedNames.Count; $i++) {
            if ($actualNames[$i] -cne $expectedNames[$i]) { throw "ZIP member order mismatch at $i in $($zipIdentity.path)" }
            $entry = $archive.Entries[$i]
            $sourceHash = (Get-FileHash -LiteralPath $sourceFiles[$i].File.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            $entryStream = $entry.Open()
            try {
                $algorithm = [System.Security.Cryptography.SHA256]::Create()
                try { $entryHash = ([BitConverter]::ToString($algorithm.ComputeHash($entryStream))).Replace('-', '').ToLowerInvariant() } finally { $algorithm.Dispose() }
            } finally { $entryStream.Dispose() }
            if ($entryHash -cne $sourceHash) { throw "ZIP content mismatch: $($entry.FullName)" }
            $entryTime = $entry.LastWriteTime
            if ($entryTime.Year -ne 1980 -or $entryTime.Month -ne 1 -or $entryTime.Day -ne 1 -or $entryTime.Hour -ne 0 -or $entryTime.Minute -ne 0 -or $entryTime.Second -ne 0) { throw "ZIP timestamp mismatch: $($entry.FullName)" }
        }
        $validatedOrders += ,$actualNames
    } finally { $archive.Dispose() }
}

$finalHash = $zipIdentities[2].sha256
"$finalHash  $baseName.zip" | Set-Content -LiteralPath $sidecar -Encoding ascii

$package = Get-Content -LiteralPath (Join-Path $auditRoot 'PACKAGE_IDENTITY_VERIFICATION.json') -Raw | ConvertFrom-Json
$gate = Get-Content -LiteralPath (Join-Path $auditRoot 'PRE_EXECUTE_GATE_RESULT.json') -Raw | ConvertFrom-Json
$pre = Get-Content -LiteralPath (Join-Path $auditRoot 'PRE_EXECUTE_R003_FILE_INVENTORY.json') -Raw | ConvertFrom-Json
$post = Get-Content -LiteralPath (Join-Path $auditRoot 'POST_EXECUTE_R003_FILE_INVENTORY.json') -Raw | ConvertFrom-Json
$runtime = Get-Content -LiteralPath (Join-Path $auditRoot 'RUNTIME_SELECTION_RECEIPT.json') -Raw | ConvertFrom-Json
$receipt = Get-Content -LiteralPath (Join-Path $auditRoot 'EXECUTE_COMMAND_RECEIPT.json') -Raw | ConvertFrom-Json
$formal = Get-Content -LiteralPath (Join-Path $auditRoot 'FORMAL_OUTPUT_VALIDATION_RESULT.json') -Raw | ConvertFrom-Json
$preservation = Get-Content -LiteralPath (Join-Path $auditRoot 'PROTECTED_MATERIAL_PRESERVATION_RESULT.json') -Raw | ConvertFrom-Json

$spaceText = @()
foreach ($spaceName in @('rgbn', 'hqan', 'rgbc')) {
    $spaceText += "SPACE $spaceName"
    foreach ($runName in @('run_a', 'run_b')) {
        $s = $formal.spaces | Where-Object { $_.artifact_space -eq $spaceName -and $_.run -eq $runName }
        $spaceText += "${runName}: source=$($s.source_occurrences); active=$($s.active_occurrences); excluded=$($s.excluded); quarantined=$($s.quarantined); canonical=$($s.canonical_documents); collapsed=$($s.collapsed_occurrences); lineage_parent_total=$($s.lineage_parent_total); processed_corpus_id=$($s.processed_corpus_id); content_sha256=$($s.processed_content_sha256); lineage_sha256=$($s.processed_lineage_sha256); identity_sha256=$($s.processed_identity_sha256); manifest_sha256=$($s.processed_manifest_sha256); collisions=$($s.collision_count); deterministic_replay=$($s.deterministic_replay_status)"
    }
}

$summaryLines = @(
    'CP0-06B r003 EXECUTE-ONLY REQUIRED SUMMARY',
    'This is a pending-review evidence report, not CP0-06B PASS or approval.',
    '',
    "1. accepted package root: $($package.package_root)",
    "2. accepted package ZIP: $($package.zip_path)",
    "3. calculated package ZIP SHA-256: $($package.zip_sha256)",
    "4. package-integrity result: $($package.status)",
    "5. r003 baseline: files=$($pre.file_count); bytes=$($pre.total_bytes); inventory_sha256=$($pre.inventory_sha256)",
    "6. all nine baseline files unchanged: $($formal.baseline.unchanged)",
    "7. r003 was latest revision: $($gate.r003_latest)",
    "8. r004 absent: $(-not $formal.r004_exists)",
    "9. free disk immediately before Execute: $($gate.current_free_bytes)",
    "10. exact formal command: $($receipt.exact_command)",
    "11. invocation count: $($receipt.invocation_count)",
    "12. child PowerShell executable: $($receipt.child_powershell_path)",
    "13. start UTC: $($receipt.start_utc)",
    "14. end UTC: $($receipt.end_utc)",
    "15. elapsed seconds: $($receipt.elapsed_seconds)",
    "16. directly captured integer wrapper exit code: $($receipt.wrapper_exit_code)",
    "17. stdout: $($receipt.stdout.Trim())",
    "18. stderr: $($receipt.stderr)",
    "19. selected Python path: $($runtime.selected_python_path)",
    "20. Python executable SHA-256: $($runtime.selected_python_sha256)",
    "21. runtime: version=$($runtime.version); implementation=$($runtime.implementation); machine=$($runtime.machine); platform=$($runtime.platform); GIL=$($runtime.gil_enabled); bytecode_disabled=$($runtime.python_dont_write_bytecode); dependency_state=$($runtime.dependency_state); packages=$((@($runtime.installed_packages|ForEach-Object{"$($_.name)==$($_.version)"})) -join ',')",
    "22. FORMAL_EXECUTION_STARTED: bytes=$($formal.formal_execution_started.bytes); sha256=$($formal.formal_execution_started.sha256)",
    "23. materializer subprocess count: $($formal.materializer_subprocess_count)",
    "24. Run A: files=$($formal.runs[0].file_count); bytes=$($formal.runs[0].total_bytes)",
    "25. Run B: files=$($formal.runs[1].file_count); bytes=$($formal.runs[1].total_bytes)",
    "26. Run A inventory SHA-256: $($formal.runs[0].inventory_sha256)",
    "27. Run B inventory SHA-256: $($formal.runs[1].inventory_sha256)",
    "28. deterministic comparison: status=$($formal.deterministic_comparison.status); file_count=$($formal.deterministic_comparison.file_count)",
    "29. rgbn fields:`n$($spaceText[1])`n$($spaceText[2])",
    "30. hqan fields:`n$($spaceText[4])`n$($spaceText[5])",
    "31. rgbc fields:`n$($spaceText[7])`n$($spaceText[8])",
    "32. rgbc role remained original_benchmark_controlled_evidence: $($formal.rgbc_role_preserved)",
    "33. RGB A2 payload semantics preserved: $($formal.rgb_a2_payload_semantics_preserved)",
    "34. cross-space exact payload overlaps: rgbn/rgbc=$($formal.cross_space_overlap.rgbn_rgbc_exact_payload_overlap_count); rgbn/hqan=$($formal.cross_space_overlap.rgbn_hqan_exact_payload_overlap_count); rgbc/hqan=$($formal.cross_space_overlap.rgbc_hqan_exact_payload_overlap_count)",
    "35. same-upstream natural/controlled crossing count: $($formal.natural_controlled_crossing.same_upstream_occurrence_crossing_count)",
    "36. identity conflict count: $($formal.identity_conflicts.identity_conflict_count)",
    "37. post-execution protected-input inventory SHA-256: $($formal.post_execution_protected_input_inventory_sha256)",
    "38. equals pre-execution baseline: $($formal.post_execution_protected_input_inventory_matches_baseline)",
    "39. built-in Return ZIP path: $($formal.built_in_return.zip_path)",
    "40. built-in Return ZIP SHA-256: $($formal.built_in_return.zip_sha256)",
    "41. built-in Return ZIP member count: $($formal.built_in_return.zip_member_count) (required $($formal.built_in_return.expected_zip_member_count))",
    "42. built-in package-manifest entry count: $($formal.built_in_return.package_manifest_entry_count) (required $($formal.built_in_return.expected_package_manifest_entry_count))",
    "43. built-in SHA256SUMS entry count: $($formal.built_in_return.sha256sums_entry_count) (required $($formal.built_in_return.expected_sha256sums_entry_count))",
    "44. TECHNICAL_EXECUTION_STATUS: $($formal.technical_execution_status)",
    "45. r003 final file count: $($post.file_count) (required 321)",
    "46. r003 final total bytes: $($post.total_bytes)",
    "47. r003 final inventory SHA-256: $($post.inventory_sha256)",
    "48. protected-material preservation: $($preservation.status); groups=$($preservation.protected_group_count); files=$($preservation.protected_file_count_post)",
    "49. Discovery was not rerun: $(-not $receipt.discovery_rerun)",
    "50. Preflight was not rerun: $(-not $receipt.preflight_rerun)",
    "51. Execute invoked exactly once: $($receipt.execute_invocation_count -eq 1)",
    "52. no r004 exists: $(-not $formal.r004_exists)",
    "53. no chunking occurred: $(-not $formal.chunking_occurred)",
    "54. no passage IDs generated: $($formal.passage_id_count -eq 0)",
    "55. no embedding/index/retrieval/model operation occurred: $(-not $formal.embedding_index_retrieval_model_operation_occurred)",
    "56. downstream authorization remains false: $(-not $formal.downstream_authorization)",
    "57. preserved Discovery qualification: $((@($receipt.historical_discovery_qualification)) -join '; ')",
    "58. external Return-to-Chat ZIP path: $zipFinal",
    "59. external Return ZIP SHA-256: $finalHash",
    "60. external Return ZIP deterministic-build result: PASS; three identical builds; bytes=$($zipIdentities[2].bytes); members=$($expectedNames.Count); identical member order; independently content-validated",
    '61. final status: CP0-06B_R003_EXECUTION_BLOCKED_PENDING_CHAT_REVIEW',
    '',
    'Hard Stop: BLOCKED_BUILT_IN_RETURN_PACKAGE_CONTRACT_MISMATCH',
    "Exact failures: $((@($formal.failures)) -join '; ')"
)
($summaryLines -join "`r`n") + "`r`n" | Set-Content -LiteralPath $summary -Encoding utf8 -NoNewline

[ordered]@{
    schema = 'cp0_06b_r003_external_return_package_build_result_v1'
    status = 'PASS'
    stage_path = $stage
    final_zip_path = $zipFinal
    final_zip_bytes = [int64]$zipIdentities[2].bytes
    final_zip_sha256 = $finalHash
    member_count = $expectedNames.Count
    source_file_count = $sourceFiles.Count
    build_count = 3
    all_build_bytes_identical = $true
    all_build_sha256_identical = $true
    all_member_counts_identical = $true
    all_member_orders_identical = $true
    all_member_contents_validated = $true
    one_top_level_root = $true
    fixed_timestamps = $true
    fixed_permissions = $true
    prohibited_large_corpus_copies = 0
    sidecar_path = $sidecar
    summary_path = $summary
} | ConvertTo-Json -Depth 5
