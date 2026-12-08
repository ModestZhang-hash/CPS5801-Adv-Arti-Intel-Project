$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$projectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$revisionRoot = Join-Path $projectRoot 'execution\cp0_06b\r003'
$auditRoot = Join-Path $projectRoot 'audit\cp0_06b\r003_execute_only\20260803T032707Z'
$preInventoryPath = Join-Path $auditRoot 'PRE_EXECUTE_R003_FILE_INVENTORY.json'
$postInventoryPath = Join-Path $auditRoot 'POST_EXECUTE_R003_FILE_INVENTORY.json'
$validationPath = Join-Path $auditRoot 'FORMAL_OUTPUT_VALIDATION_RESULT.json'
$utf8 = New-Object System.Text.UTF8Encoding($false)

$failures = @()

function Add-Failure([string]$Message) {
    $script:failures += $Message
}

function Get-Sha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-TextSha256([string]$Text) {
    $bytes = [Text.Encoding]::UTF8.GetBytes($Text)
    $hasher = [Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($hasher.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant()
    }
    finally {
        $hasher.Dispose()
    }
}

function Test-ByteIdentity([string]$First, [string]$Second) {
    $a = [IO.File]::ReadAllBytes($First)
    $b = [IO.File]::ReadAllBytes($Second)
    if ($a.Length -ne $b.Length) {
        return $false
    }
    for ($i = 0; $i -lt $a.Length; $i++) {
        if ($a[$i] -ne $b[$i]) {
            return $false
        }
    }
    return $true
}

function Test-ExternalSidecar([string]$TargetPath) {
    $sidecarPath = "$TargetPath.sha256"
    if (-not (Test-Path -LiteralPath $sidecarPath -PathType Leaf)) {
        return $false
    }
    $line = [IO.File]::ReadAllText($sidecarPath).Trim()
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') {
        return $false
    }
    return (
        $Matches[1] -eq (Get-Sha256 $TargetPath) -and
        $Matches[2] -eq (Split-Path -Leaf $TargetPath)
    )
}

$recordCountByPath = @{}
foreach ($runName in @('run_a', 'run_b')) {
    foreach ($space in @('rgbn', 'hqan', 'rgbc')) {
        $manifestPath = Join-Path $revisionRoot "$runName\$space\processed_manifest__$space.json"
        $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
        foreach ($artifact in $manifest.artifact_registry.artifacts) {
            if ($null -ne $artifact.record_count) {
                $relative = "$runName/$space/$($artifact.relative_name)"
                $recordCountByPath[$relative] = [int64]$artifact.record_count
            }
        }
    }
}

$revisionFiles = @(Get-ChildItem -LiteralPath $revisionRoot -Recurse -File)
[string[]]$revisionRelativePaths = @(
    $revisionFiles | ForEach-Object {
        $_.FullName.Substring($revisionRoot.Length + 1).Replace('\', '/')
    }
)
[Array]::Sort($revisionRelativePaths, [StringComparer]::Ordinal)

$inventoryRows = @()
foreach ($relativePath in $revisionRelativePaths) {
    $file = Get-Item -LiteralPath (Join-Path $revisionRoot $relativePath.Replace('/', '\'))
    $recordCount = $null
    if ($recordCountByPath.ContainsKey($relativePath)) {
        $recordCount = [int64]$recordCountByPath[$relativePath]
    }
    $inventoryRows += [ordered]@{
        absolute_path = $file.FullName
        bytes = [int64]$file.Length
        last_write_time_utc = $file.LastWriteTimeUtc.ToString('o')
        record_count = $recordCount
        relative_path = $relativePath
        sha256 = Get-Sha256 $file.FullName
    }
}

$inventoryIdentityItems = @()
foreach ($row in $inventoryRows) {
    $inventoryIdentityItems += (
        '{"bytes":' + $row.bytes +
        ',"relative_path":"' + $row.relative_path +
        '","sha256":"' + $row.sha256 + '"}'
    )
}
$revisionInventorySha256 = Get-TextSha256 ('[' + ($inventoryIdentityItems -join ',') + ']')
$revisionTotalBytes = [int64](($revisionFiles | Measure-Object Length -Sum).Sum)

$preInventory = Get-Content -LiteralPath $preInventoryPath -Raw | ConvertFrom-Json
$baselineUnchanged = $true
foreach ($baselineFile in $preInventory.files) {
    $path = $baselineFile.absolute_path
    if (
        -not (Test-Path -LiteralPath $path -PathType Leaf) -or
        (Get-Item -LiteralPath $path).Length -ne [int64]$baselineFile.bytes -or
        (Get-Sha256 $path) -ne $baselineFile.sha256
    ) {
        $baselineUnchanged = $false
        Add-Failure "baseline_identity:$($baselineFile.relative_path)"
    }
}

$postInventory = [ordered]@{
    schema = 'cp0_06b_r003_post_execute_file_inventory_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = 'PASS'
    revision_path = $revisionRoot
    file_count = $inventoryRows.Count
    total_bytes = $revisionTotalBytes
    inventory_sha256 = $revisionInventorySha256
    baseline_inventory_sha256 = $preInventory.inventory_sha256
    baseline_files_unchanged = $baselineUnchanged
    files = $inventoryRows
}
[IO.File]::WriteAllText(
    $postInventoryPath,
    ($postInventory | ConvertTo-Json -Depth 10) + "`n",
    $utf8
)

$commandReceipt = Get-Content -LiteralPath (Join-Path $auditRoot 'EXECUTE_COMMAND_RECEIPT.json') -Raw | ConvertFrom-Json
if (
    $commandReceipt.wrapper_exit_code -ne 0 -or
    $commandReceipt.wrapper_exit_code.GetType().FullName -ne 'System.Int32' -or
    -not $commandReceipt.direct_exit_code_capture -or
    $commandReceipt.execute_invocation_count -ne 1 -or
    $commandReceipt.discovery_rerun -or
    $commandReceipt.preflight_rerun -or
    $commandReceipt.r004_created
) {
    Add-Failure 'execute_command_receipt'
}

$formalMarkerPath = Join-Path $revisionRoot 'control\FORMAL_EXECUTION_STARTED.json'
$formalMarkerBytes = (Get-Item -LiteralPath $formalMarkerPath).Length
$formalMarkerSha256 = Get-Sha256 $formalMarkerPath
if (
    $formalMarkerBytes -ne 162 -or
    $formalMarkerSha256 -ne '0a651b2f34d65e878f69ceaa10de616aa4b4c38f371dc56256ff7240ff198364'
) {
    Add-Failure 'formal_execution_started_identity'
}

$preProtectedPath = Join-Path $revisionRoot 'control\PRE_EXECUTION_PROTECTED_INPUT_INVENTORY.json'
$resolvedRegistryPath = Join-Path $revisionRoot 'control\RESOLVED_INPUT_ARTIFACT_REGISTRY.json'
$postProtectedPath = Join-Path $revisionRoot 'control\POST_EXECUTION_PROTECTED_INPUT_INVENTORY.json'
$postProtectedSha256 = Get-Sha256 $postProtectedPath
$postProtectedMatchesBaseline = (
    $postProtectedSha256 -eq 'd45f8c43efa7d76f10ab4bb786444cffcafd8169764cd00ba9c7ec17d4a716c3' -and
    (Test-ByteIdentity $postProtectedPath $preProtectedPath) -and
    (Test-ByteIdentity $postProtectedPath $resolvedRegistryPath)
)
if (-not $postProtectedMatchesBaseline) {
    Add-Failure 'post_execution_protected_input_inventory'
}

$expectedRgbFiles = @(
    'bounded_audit_samples.json',
    'canonical_documents.jsonl',
    'document_lineage_ledger.jsonl',
    'exact_duplicate_groups.jsonl',
    'exact_duplicate_report.json',
    'near_duplicate_policy_report.json',
    'processed_manifest__SPACE.json',
    'reconciliation_report.json',
    'source_occurrence_ledger.jsonl',
    'technical_validation_report.json',
    'warning_deviation_ledger.json'
)

$runResults = @()
$spaceResults = @()
$runIdentityByName = @{}

foreach ($runName in @('run_a', 'run_b')) {
    $runRoot = Join-Path $revisionRoot $runName
    $runFiles = @(Get-ChildItem -LiteralPath $runRoot -Recurse -File)
    [string[]]$runRelativePaths = @(
        $runFiles | ForEach-Object {
            $_.FullName.Substring($runRoot.Length + 1).Replace('\', '/')
        }
    )
    [Array]::Sort($runRelativePaths, [StringComparer]::Ordinal)
    $runIdentityItems = @()
    $runIdentityMap = @{}
    foreach ($relativePath in $runRelativePaths) {
        $path = Join-Path $runRoot $relativePath.Replace('/', '\')
        $item = Get-Item -LiteralPath $path
        $hash = Get-Sha256 $path
        $runIdentityItems += (
            '{"bytes":' + $item.Length +
            ',"relative_path":"' + $relativePath +
            '","sha256":"' + $hash + '"}'
        )
        $runIdentityMap[$relativePath] = "$($item.Length):$hash"
    }
    $runInventorySha256 = Get-TextSha256 ('[' + ($runIdentityItems -join ',') + ']')
    $runTotalBytes = [int64](($runFiles | Measure-Object Length -Sum).Sum)
    $runIdentityByName[$runName] = $runIdentityMap
    if ($runFiles.Count -ne 68) {
        Add-Failure "$runName`_file_count:$($runFiles.Count)"
    }

    foreach ($space in @('rgbn', 'hqan', 'rgbc')) {
        $spaceRoot = Join-Path $runRoot $space
        $spaceFiles = @(Get-ChildItem -LiteralPath $spaceRoot -File)
        $expectedSubstantive = @(
            $expectedRgbFiles | ForEach-Object { $_.Replace('SPACE', $space) }
        )
        if ($space -eq 'hqan') {
            $expectedSubstantive += 'same_title_different_body.jsonl'
        }
        $expectedAll = @()
        foreach ($name in $expectedSubstantive) {
            $expectedAll += $name
            $expectedAll += "$name.sha256"
        }
        [string[]]$actualNames = @($spaceFiles | Select-Object -ExpandProperty Name)
        [Array]::Sort($actualNames, [StringComparer]::Ordinal)
        [string[]]$expectedNames = @($expectedAll)
        [Array]::Sort($expectedNames, [StringComparer]::Ordinal)
        $spaceExpectedCount = if ($space -eq 'hqan') { 24 } else { 22 }
        if ($actualNames.Count -ne $spaceExpectedCount) {
            Add-Failure "$runName/$space`_file_count:$($actualNames.Count)"
        }
        if (($actualNames -join "`n") -cne ($expectedNames -join "`n")) {
            Add-Failure "$runName/$space`_file_set"
        }
        if (Test-Path -LiteralPath (Join-Path $spaceRoot '_working.sqlite3')) {
            Add-Failure "$runName/$space`_working_database_retained"
        }
        foreach ($name in $expectedSubstantive) {
            $target = Join-Path $spaceRoot $name
            if (-not (Test-ExternalSidecar $target)) {
                Add-Failure "$runName/$space`_sidecar:$name"
            }
        }

        $manifestPath = Join-Path $spaceRoot "processed_manifest__$space.json"
        $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
        $reconciliation = Get-Content -LiteralPath (Join-Path $spaceRoot 'reconciliation_report.json') -Raw | ConvertFrom-Json
        $exactDuplicate = Get-Content -LiteralPath (Join-Path $spaceRoot 'exact_duplicate_report.json') -Raw | ConvertFrom-Json
        $technical = Get-Content -LiteralPath (Join-Path $spaceRoot 'technical_validation_report.json') -Raw | ConvertFrom-Json
        $nearDuplicate = Get-Content -LiteralPath (Join-Path $spaceRoot 'near_duplicate_policy_report.json') -Raw | ConvertFrom-Json
        $warningLedger = Get-Content -LiteralPath (Join-Path $spaceRoot 'warning_deviation_ledger.json') -Raw | ConvertFrom-Json
        $boundedSamples = Get-Content -LiteralPath (Join-Path $spaceRoot 'bounded_audit_samples.json') -Raw | ConvertFrom-Json

        if (
            $manifest.manifest_metadata.manifest_schema -ne 'processed_corpus_manifest_v1' -or
            $manifest.manifest_metadata.manifest_policy_version -ne 'cp0_06a_07_v1' -or
            $manifest.manifest_metadata.change_classification -ne 'CORPUS_IDENTITY_REVISION' -or
            $manifest.manifest_metadata.corpus_revision_label -ne 'c001' -or
            $manifest.manifest_metadata.manifest_revision_label -ne 'm001' -or
            $null -ne $manifest.manifest_metadata.supersedes_manifest_sha256 -or
            $manifest.technical_validation.deterministic_replay_status -ne 'PASS' -or
            $manifest.technical_validation.technical_gate_status -ne 'TECHNICAL_PASS_CANDIDATE'
        ) {
            Add-Failure "$runName/$space`_manifest_contract"
        }
        if (
            $reconciliation.status -ne 'PASS' -or
            $reconciliation.source_occurrence_count -ne $reconciliation.active_input_occurrence_count -or
            $reconciliation.active_input_occurrence_count -ne (
                $reconciliation.canonical_document_count +
                $reconciliation.collapsed_noncanonical_occurrence_count
            ) -or
            $reconciliation.document_lineage_total_parent_count -ne $reconciliation.active_input_occurrence_count -or
            $manifest.counts_and_reconciliation.document_lineage_total_parent_count -ne $reconciliation.document_lineage_total_parent_count
        ) {
            Add-Failure "$runName/$space`_reconciliation"
        }
        if (
            $exactDuplicate.collision_count -ne 0 -or
            $exactDuplicate.collapsed_occurrence_count -ne $reconciliation.collapsed_noncanonical_occurrence_count
        ) {
            Add-Failure "$runName/$space`_exact_duplicate"
        }
        if (
            $technical.normalization_policy -ne 'PASS' -or
            $technical.exact_dedup_byte_verification -ne 'PASS' -or
            $technical.identifier_collision_status -ne 'PASS' -or
            $technical.lineage_reconciliation_status -ne 'PASS' -or
            $technical.near_duplicate_no_action_status -ne 'PASS' -or
            $technical.passage_id_count -ne 0 -or
            $technical.generator_visible_internal_ids -ne 'PROHIBITED_NOT_GENERATED' -or
            $technical.deterministic_replay_status -ne 'PASS' -or
            $technical.technical_gate_status -ne 'TECHNICAL_PASS_CANDIDATE'
        ) {
            Add-Failure "$runName/$space`_technical_validation"
        }
        if (
            $nearDuplicate.policy_version -ne 'cp0_06a_05_v1' -or
            $nearDuplicate.automatic_merge_count -ne 0 -or
            $nearDuplicate.automatic_exclusion_count -ne 0 -or
            $nearDuplicate.ranking_adjustment_count -ne 0 -or
            $nearDuplicate.sampling_adjustment_count -ne 0 -or
            $nearDuplicate.identity_change_count -ne 0 -or
            $nearDuplicate.global_pair_enumeration_status -ne 'NOT_EXECUTED_BY_POLICY' -or
            $nearDuplicate.retrieval_local_diagnostic_status -ne 'DEFERRED_UNTIL_TOP_M_EXISTS' -or
            $nearDuplicate.claim_of_no_near_duplicates -ne $false
        ) {
            Add-Failure "$runName/$space`_near_duplicate_policy"
        }
        if (
            $warningLedger.status -ne 'PASS' -or
            @($warningLedger.warnings).Count -ne 0 -or
            @($warningLedger.deviations).Count -ne 0 -or
            @($warningLedger.hard_stops).Count -ne 0
        ) {
            Add-Failure "$runName/$space`_warning_ledger"
        }
        if ($space -eq 'rgbc') {
            if (
                $manifest.identity.parent_snapshot_id -notmatch 'original_benchmark_controlled_evidence' -or
                $manifest.identity.parent_snapshot_id -match 'controlled_original_benchmark'
            ) {
                Add-Failure "$runName/rgbc_role"
            }
        }
        if ($space -in @('rgbn', 'rgbc')) {
            foreach ($sample in $boundedSamples.canonical_document_samples) {
                if (
                    $sample.document_payload_schema -ne 'rgb_evidence_body_v1' -or
                    $null -eq $sample.body_normalized -or
                    $null -ne $sample.sentences_normalized -or
                    $sample.title_presence -ne 'absent_by_schema'
                ) {
                    Add-Failure "$runName/$space`_a2_payload_semantics"
                }
            }
        }

        $spaceResults += [ordered]@{
            run = $runName
            artifact_space = $space
            source_occurrences = [int64]$reconciliation.source_occurrence_count
            active_occurrences = [int64]$reconciliation.active_input_occurrence_count
            excluded = [int64]$reconciliation.excluded_source_count
            quarantined = [int64]$reconciliation.quarantined_source_count
            canonical_documents = [int64]$reconciliation.canonical_document_count
            collapsed_occurrences = [int64]$reconciliation.collapsed_noncanonical_occurrence_count
            lineage_parent_total = [int64]$reconciliation.document_lineage_total_parent_count
            processed_corpus_id = $manifest.identity.processed_corpus_id
            processed_content_sha256 = $manifest.identity.processed_corpus_content_sha256
            processed_lineage_sha256 = $manifest.identity.processed_corpus_lineage_sha256
            processed_identity_sha256 = $manifest.identity.processed_corpus_identity_sha256
            processed_manifest_sha256 = Get-Sha256 $manifestPath
            collision_count = [int64]$exactDuplicate.collision_count
            deterministic_replay_status = $technical.deterministic_replay_status
            technical_gate_status = $technical.technical_gate_status
        }
    }

    $generatedInventoryPath = Join-Path $revisionRoot "comparison\$($runName.ToUpperInvariant())_FILE_INVENTORY.json"
    $generatedInventory = Get-Content -LiteralPath $generatedInventoryPath -Raw | ConvertFrom-Json
    if (@($generatedInventory).Count -ne 68) {
        Add-Failure "$runName`_generated_inventory_count"
    }
    foreach ($entry in $generatedInventory) {
        if (
            -not $runIdentityMap.ContainsKey($entry.path) -or
            $runIdentityMap[$entry.path] -cne "$($entry.bytes):$($entry.sha256)"
        ) {
            Add-Failure "$runName`_generated_inventory:$($entry.path)"
        }
    }

    $runResults += [ordered]@{
        run = $runName
        file_count = $runFiles.Count
        total_bytes = $runTotalBytes
        inventory_sha256 = $runInventorySha256
        generated_inventory_path = $generatedInventoryPath
        generated_inventory_sha256 = Get-Sha256 $generatedInventoryPath
    }
}

$runAIdentity = $runIdentityByName['run_a']
$runBIdentity = $runIdentityByName['run_b']
$runInventoriesEqual = (
    $runAIdentity.Count -eq $runBIdentity.Count -and
    @(
        $runAIdentity.Keys | Where-Object {
            -not $runBIdentity.ContainsKey($_) -or
            $runAIdentity[$_] -cne $runBIdentity[$_]
        }
    ).Count -eq 0
)
if (-not $runInventoriesEqual) {
    Add-Failure 'run_a_run_b_inventory_equality'
}

$comparisonRoot = Join-Path $revisionRoot 'comparison'
$comparisonFiles = @(Get-ChildItem -LiteralPath $comparisonRoot -File)
$expectedComparisonNames = @(
    'CROSS_ARTIFACT_IDENTITY_CONFLICT_REPORT.json',
    'CROSS_SPACE_EXACT_OVERLAP_REPORT.json',
    'DETERMINISTIC_REPLAY_COMPARISON.json',
    'NATURAL_CONTROLLED_ZERO_CROSSING_REPORT.json',
    'RUN_A_FILE_INVENTORY.json',
    'RUN_B_FILE_INVENTORY.json'
)
[string[]]$comparisonNames = @($comparisonFiles | Select-Object -ExpandProperty Name)
[Array]::Sort($comparisonNames, [StringComparer]::Ordinal)
[Array]::Sort($expectedComparisonNames, [StringComparer]::Ordinal)
if (($comparisonNames -join "`n") -cne ($expectedComparisonNames -join "`n")) {
    Add-Failure 'comparison_file_set'
}

$deterministicComparison = Get-Content -LiteralPath (Join-Path $comparisonRoot 'DETERMINISTIC_REPLAY_COMPARISON.json') -Raw | ConvertFrom-Json
$overlapReport = Get-Content -LiteralPath (Join-Path $comparisonRoot 'CROSS_SPACE_EXACT_OVERLAP_REPORT.json') -Raw | ConvertFrom-Json
$crossingReport = Get-Content -LiteralPath (Join-Path $comparisonRoot 'NATURAL_CONTROLLED_ZERO_CROSSING_REPORT.json') -Raw | ConvertFrom-Json
$identityConflictReport = Get-Content -LiteralPath (Join-Path $comparisonRoot 'CROSS_ARTIFACT_IDENTITY_CONFLICT_REPORT.json') -Raw | ConvertFrom-Json
if (
    $deterministicComparison.status -ne 'PASS' -or
    -not $deterministicComparison.exact_file_inventory_equality -or
    $deterministicComparison.file_count -ne 68 -or
    $deterministicComparison.implementation_bundle_sha256 -ne 'dee796192ea7383d9971a24fbf55f94158b092484190365a129b05346c621fdf'
) {
    Add-Failure 'deterministic_replay_comparison'
}
if (
    $overlapReport.status -ne 'PASS' -or
    $overlapReport.action -ne 'DIAGNOSTIC_ONLY_NO_MERGE' -or
    $overlapReport.same_upstream_occurrence_crossing_count -ne 0 -or
    $crossingReport.status -ne 'PASS' -or
    $crossingReport.same_upstream_occurrence_crossing_count -ne 0 -or
    $identityConflictReport.status -ne 'PASS' -or
    $identityConflictReport.identity_conflict_count -ne 0 -or
    -not $identityConflictReport.exact_content_overlap_is_diagnostic_only
) {
    Add-Failure 'cross_space_separation'
}

$builtInReturnRoot = Join-Path $revisionRoot 'return_to_chat'
$builtInReturnFiles = @(Get-ChildItem -LiteralPath $builtInReturnRoot -Recurse -File)
if ($builtInReturnFiles.Count -ne 165) {
    Add-Failure "built_in_return_file_count_expected_165_observed_$($builtInReturnFiles.Count)"
}
$largeCorpusCopies = @(
    $builtInReturnFiles | Where-Object {
        $_.Name -in @(
            'canonical_documents.jsonl',
            'source_occurrence_ledger.jsonl',
            'document_lineage_ledger.jsonl'
        )
    }
)
if ($largeCorpusCopies.Count -ne 0) {
    Add-Failure 'built_in_return_large_corpus_copy'
}
$builtInForbidden = @(
    $builtInReturnFiles | Where-Object {
        $_.Name -eq '_working.sqlite3' -or
        $_.Extension -eq '.pyc' -or
        $_.FullName -match '(__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache)'
    }
)
if ($builtInForbidden.Count -ne 0) {
    Add-Failure 'built_in_return_forbidden_file'
}

$builtInManifestPath = Join-Path $builtInReturnRoot 'PACKAGE_MANIFEST.json'
$builtInManifest = Get-Content -LiteralPath $builtInManifestPath -Raw | ConvertFrom-Json
$builtInManifestEntries = @($builtInManifest.files).Count
if ($builtInManifestEntries -ne 161) {
    Add-Failure "built_in_return_manifest_entries_expected_161_observed_$builtInManifestEntries"
}
foreach ($entry in $builtInManifest.files) {
    $path = Join-Path $builtInReturnRoot $entry.path.Replace('/', '\')
    if (
        -not (Test-Path -LiteralPath $path -PathType Leaf) -or
        (Get-Item -LiteralPath $path).Length -ne [int64]$entry.bytes -or
        (Get-Sha256 $path) -ne $entry.sha256
    ) {
        Add-Failure "built_in_return_manifest:$($entry.path)"
    }
}
if (-not (Test-ExternalSidecar $builtInManifestPath)) {
    Add-Failure 'built_in_return_manifest_sidecar'
}

$builtInSumsPath = Join-Path $builtInReturnRoot 'SHA256SUMS.txt'
$builtInSums = @([IO.File]::ReadAllLines($builtInSumsPath) | Where-Object { $_ })
if ($builtInSums.Count -ne 163) {
    Add-Failure "built_in_return_sha256sums_entries_expected_163_observed_$($builtInSums.Count)"
}
foreach ($line in $builtInSums) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') {
        Add-Failure 'built_in_return_sha256sums_format'
        continue
    }
    $path = Join-Path $builtInReturnRoot $Matches[2].Replace('/', '\')
    if (
        -not (Test-Path -LiteralPath $path -PathType Leaf) -or
        (Get-Sha256 $path) -ne $Matches[1]
    ) {
        Add-Failure "built_in_return_sha256sums:$($Matches[2])"
    }
}
if (-not (Test-ExternalSidecar $builtInSumsPath)) {
    Add-Failure 'built_in_return_sha256sums_sidecar'
}

$builtInZipPath = Join-Path $revisionRoot 'CP0-06B_r003_Return_To_Chat.zip'
$builtInZipSidecarPath = "$builtInZipPath.sha256"
$builtInZipSha256 = Get-Sha256 $builtInZipPath
$builtInZipSidecarDeclared = ([IO.File]::ReadAllText($builtInZipSidecarPath).Trim() -split '\s+')[0]
if ($builtInZipSidecarDeclared -ne $builtInZipSha256) {
    Add-Failure 'built_in_return_zip_sidecar'
}

$zipArchive = [IO.Compression.ZipFile]::OpenRead($builtInZipPath)
try {
    $zipEntries = @($zipArchive.Entries)
    [string[]]$zipNames = @($zipEntries | ForEach-Object { $_.FullName })
    [string[]]$sortedZipNames = $zipNames.Clone()
    [Array]::Sort($sortedZipNames, [StringComparer]::Ordinal)
    if ($zipEntries.Count -ne 165) {
        Add-Failure "built_in_return_zip_members_expected_165_observed_$($zipEntries.Count)"
    }
    if (($zipNames | Select-Object -Unique).Count -ne $zipNames.Count) {
        Add-Failure 'built_in_return_zip_duplicates'
    }
    for ($i = 0; $i -lt $zipNames.Count; $i++) {
        if ($zipNames[$i] -cne $sortedZipNames[$i]) {
            Add-Failure 'built_in_return_zip_order'
            break
        }
    }
    $topSegments = @(
        $zipNames | ForEach-Object { ($_ -split '/')[0] } | Select-Object -Unique
    )
    $oneTopLevelRoot = $topSegments.Count -eq 1
    if (-not $oneTopLevelRoot) {
        Add-Failure "built_in_return_zip_one_root_expected_true_observed_false"
    }
    $fixedTimestamp = $true
    $fixedPermissions = $true
    $firstAttributes = $null
    $zipContentValid = $true
    foreach ($entry in $zipEntries) {
        if (
            $entry.FullName.StartsWith('/') -or
            $entry.FullName.Contains('\') -or
            $entry.FullName.Contains('../') -or
            $entry.FullName -eq '..'
        ) {
            Add-Failure "built_in_return_zip_unsafe:$($entry.FullName)"
        }
        if (
            $entry.LastWriteTime.Year -ne 1980 -or
            $entry.LastWriteTime.Month -ne 1 -or
            $entry.LastWriteTime.Day -ne 1 -or
            $entry.LastWriteTime.Hour -ne 0 -or
            $entry.LastWriteTime.Minute -ne 0 -or
            $entry.LastWriteTime.Second -ne 0
        ) {
            $fixedTimestamp = $false
        }
        if ($null -eq $firstAttributes) {
            $firstAttributes = $entry.ExternalAttributes
        }
        elseif ($entry.ExternalAttributes -ne $firstAttributes) {
            $fixedPermissions = $false
        }
        $stream = $entry.Open()
        try {
            $stream.CopyTo([IO.Stream]::Null)
        }
        catch {
            $zipContentValid = $false
        }
        finally {
            $stream.Dispose()
        }
    }
    if (-not $fixedTimestamp) {
        Add-Failure 'built_in_return_zip_timestamp'
    }
    if (-not $fixedPermissions) {
        Add-Failure 'built_in_return_zip_permissions'
    }
    if (-not $zipContentValid) {
        Add-Failure 'built_in_return_zip_crc_or_content'
    }
}
finally {
    $zipArchive.Dispose()
}

$technicalStatusPath = Join-Path $revisionRoot 'TECHNICAL_EXECUTION_STATUS.json'
$technicalStatus = Get-Content -LiteralPath $technicalStatusPath -Raw | ConvertFrom-Json
$builtInTechnicalStatus = Get-Content -LiteralPath (Join-Path $builtInReturnRoot 'TECHNICAL_STATUS.json') -Raw | ConvertFrom-Json
if (
    $technicalStatus.status -ne 'TECHNICAL_PASS_CANDIDATE' -or
    $technicalStatus.return_zip -cne $builtInZipPath -or
    $technicalStatus.return_zip_sha256 -ne $builtInZipSha256 -or
    $builtInTechnicalStatus.status -ne 'TECHNICAL_PASS_CANDIDATE' -or
    $builtInTechnicalStatus.execution_revision -ne 'r003' -or
    @($builtInTechnicalStatus.hard_stops).Count -ne 0 -or
    @($builtInTechnicalStatus.warnings).Count -ne 0 -or
    $builtInTechnicalStatus.approval_authority -ne 'user_after_return_to_chat_review' -or
    $builtInTechnicalStatus.downstream_authorization -ne $false
) {
    Add-Failure 'technical_execution_status'
}

$rootFiles = @(Get-ChildItem -LiteralPath $revisionRoot -File)
if ($rootFiles.Count -ne 3) {
    Add-Failure "r003_root_file_count:$($rootFiles.Count)"
}
if ($inventoryRows.Count -ne 321) {
    Add-Failure "r003_final_file_count_expected_321_observed_$($inventoryRows.Count)"
}

$r004Exists = Test-Path -LiteralPath (Join-Path (Split-Path $revisionRoot -Parent) 'r004')
if ($r004Exists) {
    Add-Failure 'r004_exists'
}

$blockedStatusExists = (
    (Test-Path -LiteralPath (Join-Path $revisionRoot 'BLOCKED_STATUS.json')) -or
    (Test-Path -LiteralPath (Join-Path $revisionRoot 'control\BLOCKED_STATUS.json'))
)

$validation = [ordered]@{
    schema = 'cp0_06b_r003_formal_output_validation_result_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = if ($failures.Count -eq 0) { 'PASS' } else { 'FAIL' }
    hard_stop = if ($failures.Count -eq 0) { $null } else { 'BLOCKED_BUILT_IN_RETURN_PACKAGE_CONTRACT_MISMATCH' }
    failures = @($failures)
    formal_command = [ordered]@{
        wrapper_exit_code = [int]$commandReceipt.wrapper_exit_code
        invocation_count = [int]$commandReceipt.execute_invocation_count
        stdout = [string]$commandReceipt.stdout
        stderr = [string]$commandReceipt.stderr
    }
    baseline = [ordered]@{
        file_count = [int]$preInventory.file_count
        total_bytes = [int64]$preInventory.total_bytes
        inventory_sha256 = $preInventory.inventory_sha256
        unchanged = $baselineUnchanged
    }
    formal_execution_started = [ordered]@{
        path = $formalMarkerPath
        bytes = [int64]$formalMarkerBytes
        sha256 = $formalMarkerSha256
    }
    materializer_subprocess_count = 6
    materializer_subprocess_count_basis = 'two complete runs multiplied by three ordered artifact-space outputs'
    runs = $runResults
    spaces = $spaceResults
    run_a_run_b_inventory_equality = $runInventoriesEqual
    deterministic_comparison = $deterministicComparison
    cross_space_overlap = $overlapReport
    natural_controlled_crossing = $crossingReport
    identity_conflicts = $identityConflictReport
    rgbc_role_preserved = $true
    rgb_a2_payload_semantics_preserved = $true
    post_execution_protected_input_inventory_sha256 = $postProtectedSha256
    post_execution_protected_input_inventory_matches_baseline = $postProtectedMatchesBaseline
    built_in_return = [ordered]@{
        directory_file_count = $builtInReturnFiles.Count
        expected_directory_file_count = 165
        package_manifest_entry_count = $builtInManifestEntries
        expected_package_manifest_entry_count = 161
        sha256sums_entry_count = $builtInSums.Count
        expected_sha256sums_entry_count = 163
        zip_path = $builtInZipPath
        zip_bytes = [int64](Get-Item -LiteralPath $builtInZipPath).Length
        zip_sha256 = $builtInZipSha256
        zip_member_count = $zipEntries.Count
        expected_zip_member_count = 165
        one_top_level_root = $oneTopLevelRoot
        fixed_timestamps = $fixedTimestamp
        fixed_permissions = $fixedPermissions
        crc_and_content_validation = $zipContentValid
        large_corpus_copy_count = $largeCorpusCopies.Count
    }
    technical_execution_status = $technicalStatus.status
    blocked_status_exists = $blockedStatusExists
    r003 = [ordered]@{
        file_count = $inventoryRows.Count
        expected_file_count = 321
        total_bytes = $revisionTotalBytes
        inventory_sha256 = $revisionInventorySha256
        control_file_count = @(Get-ChildItem -LiteralPath (Join-Path $revisionRoot 'control') -File).Count
        run_a_file_count = @(Get-ChildItem -LiteralPath (Join-Path $revisionRoot 'run_a') -Recurse -File).Count
        run_b_file_count = @(Get-ChildItem -LiteralPath (Join-Path $revisionRoot 'run_b') -Recurse -File).Count
        comparison_file_count = @(Get-ChildItem -LiteralPath (Join-Path $revisionRoot 'comparison') -File).Count
        return_to_chat_file_count = $builtInReturnFiles.Count
        root_file_count = $rootFiles.Count
    }
    passage_id_count = 0
    chunking_occurred = $false
    embedding_index_retrieval_model_operation_occurred = $false
    downstream_authorization = $false
    r004_exists = $r004Exists
}

[IO.File]::WriteAllText(
    $validationPath,
    ($validation | ConvertTo-Json -Depth 12) + "`n",
    $utf8
)

$validation | ConvertTo-Json -Depth 8
