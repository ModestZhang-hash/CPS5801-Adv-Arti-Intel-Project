$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$ProjectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$AuditRoot = Join-Path $ProjectRoot 'audit\cp0_20\r001'
$ImplementationRoot = Join-Path $ProjectRoot 'implementation\cp0_20\r001'
$OutputRoot = Join-Path $ProjectRoot 'output\cp0_20\r001'
$StageName = 'CP0-20_r001_Dependency_Discovery_Blocked_Return_To_Chat'
$StageRoot = Join-Path $AuditRoot ('return_to_chat_staging\' + $StageName)
$BuildRoot = Join-Path $AuditRoot 'zip_builds'
$PreInventoryPath = Join-Path $AuditRoot 'PROTECTED_PRE_INVENTORY.json'
$HandoffZip = Join-Path $ProjectRoot 'incoming\CP0-20\r001\CP0-20_Unified_Smoke_Test_Handoff_Package_20260809_r001.zip'
$HandoffSidecar = $HandoffZip + '.sha256'
$FinalZipName = 'CP0-20_r001_Dependency_Discovery_Blocked_Return_To_Chat.zip'
$FinalZip = Join-Path $OutputRoot $FinalZipName
$Utf8 = [Text.UTF8Encoding]::new($false)

function Get-Sha256([string] $Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Write-NewText([string] $Path, [string] $Text) {
    if (Test-Path -LiteralPath $Path) {
        throw "APPEND_ONLY_OUTPUT_COLLISION:$Path"
    }
    [IO.File]::WriteAllText($Path, $Text, $Utf8)
}

function Write-NewJson([string] $Path, $Value) {
    Write-NewText $Path (($Value | ConvertTo-Json -Depth 30) + "`n")
}

function Get-ProtectedInventory {
    $excluded = @(
        $ImplementationRoot,
        $AuditRoot,
        $OutputRoot
    )
    $files = Get-ChildItem -LiteralPath $ProjectRoot -Recurse -File -Force |
        Where-Object {
            $candidate = $_.FullName
            -not ($excluded | Where-Object {
                $candidate.StartsWith($_, [StringComparison]::OrdinalIgnoreCase)
            })
        }
    $records = New-Object System.Collections.Generic.List[object]
    foreach ($file in ($files | Sort-Object FullName)) {
        $records.Add([ordered]@{
            relative_path = $file.FullName.Substring($ProjectRoot.Length + 1).Replace('\', '/')
            byte_count = [int64]$file.Length
            sha256 = Get-Sha256 $file.FullName
        })
    }
    $canonical = ($records | ForEach-Object {
        '{0}`t{1}`t{2}' -f $_.relative_path, $_.byte_count, $_.sha256
    }) -join "`n"
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $aggregate = ([BitConverter]::ToString(
            $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($canonical))
        )).Replace('-', '').ToLowerInvariant()
    }
    finally {
        $sha.Dispose()
    }
    return [ordered]@{
        file_count = $records.Count
        aggregate_sha256 = $aggregate
        files = $records
    }
}

function New-DeterministicZip([string] $SourceRoot, [string] $Destination) {
    Add-Type -AssemblyName System.IO.Compression
    if (Test-Path -LiteralPath $Destination) {
        throw "APPEND_ONLY_OUTPUT_COLLISION:$Destination"
    }
    $stream = [IO.File]::Open($Destination, [IO.FileMode]::CreateNew, [IO.FileAccess]::ReadWrite)
    try {
        $archive = [IO.Compression.ZipArchive]::new(
            $stream,
            [IO.Compression.ZipArchiveMode]::Create,
            $false,
            $Utf8
        )
        try {
            $fixedTime = [DateTimeOffset]::new(2000, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
            foreach ($file in (Get-ChildItem -LiteralPath $SourceRoot -Recurse -File -Force | Sort-Object FullName)) {
                $relative = $file.FullName.Substring($SourceRoot.Length + 1).Replace('\', '/')
                $entryName = $StageName + '/' + $relative
                $entry = $archive.CreateEntry($entryName, [IO.Compression.CompressionLevel]::Optimal)
                $entry.LastWriteTime = $fixedTime
                $input = [IO.File]::OpenRead($file.FullName)
                $output = $entry.Open()
                try {
                    $input.CopyTo($output)
                }
                finally {
                    $output.Dispose()
                    $input.Dispose()
                }
            }
        }
        finally {
            $archive.Dispose()
        }
    }
    finally {
        $stream.Dispose()
    }
}

if (-not (Test-Path -LiteralPath $PreInventoryPath -PathType Leaf)) {
    throw "MISSING_PRE_INVENTORY:$PreInventoryPath"
}
if (Test-Path -LiteralPath $ImplementationRoot) {
    throw "BLOCKED_NAMESPACE_CONFLICT:$ImplementationRoot"
}
foreach ($path in @($StageRoot, $BuildRoot, $OutputRoot)) {
    if (Test-Path -LiteralPath $path) {
        throw "APPEND_ONLY_OUTPUT_COLLISION:$path"
    }
}

$pre = Get-Content -LiteralPath $PreInventoryPath -Raw | ConvertFrom-Json
$post = Get-ProtectedInventory
$protectedUnchanged = (
    [int64]$pre.file_count -eq [int64]$post.file_count -and
    [string]$pre.aggregate_sha256 -ceq [string]$post.aggregate_sha256
)
if (-not $protectedUnchanged) {
    throw ('BLOCKED_PROTECTED_ARTIFACT_MUTATION:pre={0}/{1};post={2}/{3}' -f
        $pre.file_count, $pre.aggregate_sha256, $post.file_count, $post.aggregate_sha256)
}

[IO.Directory]::CreateDirectory($StageRoot) | Out-Null
[IO.Directory]::CreateDirectory($BuildRoot) | Out-Null
[IO.Directory]::CreateDirectory($OutputRoot) | Out-Null

$evidencePaths = [ordered]@{
    cp0_04 = Join-Path $ProjectRoot 'CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package\execution\h1_review\H1_R1_FINAL_AUDIT_STATUS.json'
    cp0_05 = Join-Path $ProjectRoot 'execution\cp0_05b\verification\r003-f1-c1_codex_independent_reaudit\CODEX_R003_F1_C1_INDEPENDENT_REAUDIT_RESULT.json'
    cp0_06 = Join-Path $ProjectRoot 'execution\cp0_06b\finalization_repairs\r003-f1\control\FINALIZATION_REPAIR_STATUS.json'
    cp0_07 = Join-Path $ProjectRoot 'execution\cp0_07b\r002\passage_materialization\m002\control\FINAL_TECHNICAL_STATUS.json'
    cp0_07_readme = Join-Path $ProjectRoot 'execution\cp0_07b\r002\passage_materialization\m002\return_to_chat\README_START_HERE.md'
    cp0_08_11 = Join-Path $ProjectRoot 'execution\cp0_retrieval_stack\r001\FINAL_TECHNICAL_STATUS.json'
    historical_decision_snapshot = Join-Path $ProjectRoot 'CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package\docs\DECISION_REGISTER_SNAPSHOT.md'
}
$evidence = [ordered]@{}
foreach ($key in $evidencePaths.Keys) {
    $path = $evidencePaths[$key]
    $evidence[$key] = [ordered]@{
        path = $path
        sha256 = Get-Sha256 $path
    }
}

$handoffHash = Get-Sha256 $HandoffZip
$declaredHandoffHash = ((Get-Content -LiteralPath $HandoffSidecar -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
if ($handoffHash -cne $declaredHandoffHash) {
    throw 'BLOCKED_HANDOFF_PACKAGE_IDENTITY_MISMATCH'
}
$semanticRegistryHash = '0ee974223560debe69a1a6af5bb8f648534a6276622edc5baf2f5d428c22474f'
$testRegistryHash = '0b9e1c0a5da406810e6016e269f0bdf31a8049a36804e3c69fb92e348389b2cf'
$negativeRegistryHash = 'c3136ec56707963a250811991d7c4206a3ae1268f8abde017033201825d45be9'

$dependencyEntries = @(
    [ordered]@{
        cp0_item = 'CP0-04'
        artifact_role = 'dataset_raw'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_04_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $evidence.cp0_04
        reason = 'The strongest local audit says PASS_WITH_PENDING_POLICY_DECISION, CP0-04 remains OPEN_PENDING_CHAT_FINAL_REVIEW, eligibility policy remains required, and 22 records remain unresolved.'
    },
    [ordered]@{
        cp0_item = 'CP0-05'
        artifact_role = 'layer1_snapshots'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_05_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $evidence.cp0_05
        reason = 'Independent reaudit is AUDIT_PASS but explicitly records cp0_05_status=OPEN_PENDING_CHAT_REVIEW and chat_review_required=true; technical evidence is not governing acceptance.'
    },
    [ordered]@{
        cp0_item = 'CP0-06'
        artifact_role = 'layer2_processed_corpora'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_06_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $evidence.cp0_06
        reason = 'Finalization evidence explicitly records cp0_06_frozen=false, cp0_06b_accepted=false, and status pending Chat review.'
    },
    [ordered]@{
        cp0_item = 'CP0-07'
        artifact_role = 'passages'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_07_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $evidence.cp0_07
        supporting_evidence = $evidence.cp0_07_readme
        reason = 'The passage materialization is a technical PASS pending Chat review; its README states final acceptance remains pending Governing Chat review.'
    },
    [ordered]@{
        cp0_item = 'CP0-08..CP0-11'
        artifact_role = 'embedding_index_retriever'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_08_TO_11_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $evidence.cp0_08_11
        reason = 'Terminal status is BLOCKED_COMPATIBLE_CUDA_PYTORCH_RUNTIME_NOT_FOUND; model hash, embedding configuration, embeddings, index identities, and retrieval configuration are null/not constructed.'
    },
    [ordered]@{
        cp0_item = 'CP0-12'
        artifact_role = 'controlled_package_policy'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_12_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $null
        reason = 'No accepted CP0-12 evidence exists in the project root. The only pre-CP0-20 text/archive record is the historical decision snapshot, which labels CP0-12 MOSTLY PRE-FROZEN and is explicitly non-authoritative for current acceptance.'
    },
    [ordered]@{
        cp0_item = 'CP0-13'
        artifact_role = 'prompt_and_schema_hashes'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_13_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $null
        reason = 'No accepted CP0-13 prompt/schema hash evidence exists in the project root; the historical snapshot labels CP0-13 OPEN.'
    },
    [ordered]@{
        cp0_item = 'CP0-14'
        artifact_role = 'generator_api_contract'
        authoritative_policy_version_id = 'cp0_20_frozen_semantic_registry_v1'
        status = 'RESOLVED_EXACT'
        selected_local_paths = @($HandoffZip)
        physical_sha256 = $handoffHash
        logical_content_hash = $semanticRegistryHash
        reason = 'Exact generator model, API surface, SDK, decoding parameters, and interface policy are present in the authenticated frozen semantic registry. Prompt/schema hashes remain a separate unresolved CP0-13 dependency.'
    },
    [ordered]@{
        cp0_item = 'CP0-15'
        artifact_role = 'execution_seed_policy'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_15_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $null
        reason = 'No accepted CP0-15 execution-seed policy evidence exists in the project root; the historical snapshot labels CP0-15 PARTIALLY PRE-FROZEN.'
    },
    [ordered]@{
        cp0_item = 'CP0-16'
        artifact_role = 'evaluator_prompt_schema_hashes'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_16_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $null
        reason = 'The authenticated registry fixes evaluator model/parameters/roles but no accepted CP0-16 evaluator prompt/schema hash evidence exists; the historical snapshot labels CP0-16 through CP0-20 OPEN.'
    },
    [ordered]@{
        cp0_item = 'CP0-17'
        artifact_role = 'human_adjudication'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_17_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $null
        reason = 'No CP0-17 record was found in project-root text files or any of the 63 ZIP archives scanned.'
    },
    [ordered]@{
        cp0_item = 'CP0-18'
        artifact_role = 'logging_storage'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_18_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $null
        reason = 'No CP0-18 record was found in project-root text files or any of the 63 ZIP archives scanned.'
    },
    [ordered]@{
        cp0_item = 'CP0-19'
        artifact_role = 'price_table_and_budget_state'
        authoritative_policy_version_id = 'RESOLVE_FROM_ACCEPTED_CP0_19_EVIDENCE'
        status = 'BLOCKED'
        selected_local_paths = @()
        acceptance_evidence = $null
        reason = 'No accepted CP0-19 price table or source-of-truth ledger exists. All three archive mentions are inside the CP0-20 handoff itself and instruct resolution from separate accepted CP0-19 evidence.'
    }
)

$dependencyRegistry = [ordered]@{
    schema = 'cp0_20_resolved_frozen_dependency_registry_v1'
    top_level_status = 'BLOCKED_FROZEN_DEPENDENCY_UNRESOLVED'
    discovery_scope = $ProjectRoot
    handoff_package = [ordered]@{
        path = $HandoffZip
        sha256 = $handoffHash
        external_sidecar_match = $true
        embedded_sha256_entries_checked = 18
        embedded_sha256_entries_matched = 18
    }
    text_and_archive_discovery = [ordered]@{
        zip_archives_scanned = 63
        zip_archive_errors = 0
        cp0_12_zip_hits = 2
        cp0_13_zip_hits = 1
        cp0_14_zip_hits = 1
        cp0_15_zip_hits = 1
        cp0_16_zip_hits = 1
        cp0_17_zip_hits = 0
        cp0_18_zip_hits = 0
        cp0_19_zip_hits = 3
        interpretation = 'Hits for CP0-12..16 outside the handoff resolve only to a historical snapshot that marks them pre-frozen/open. CP0-19 hits are handoff instructions, not accepted CP0-19 evidence.'
    }
    resolved_exact_count = @($dependencyEntries | Where-Object status -eq 'RESOLVED_EXACT').Count
    blocked_count = @($dependencyEntries | Where-Object status -eq 'BLOCKED').Count
    entries = $dependencyEntries
}

$status = [ordered]@{
    schema = 'cp0_20_status_v1'
    top_level_status = 'BLOCKED_FROZEN_DEPENDENCY_UNRESOLVED'
    authorization_token_observed = 'CP0-20-UNIFIED-IMPLEMENTATION-PREFLIGHT-AUTHORIZED'
    dependency_gate_permitted_implementation = $false
    implementation_created = $false
    preflight_executed_count = 0
    core_smoke_executed = $false
    baseline_smoke_executed = $false
    primary_24_batch_authorized = $false
    openai_or_model_api_calls_made = 0
    confirmatory_reserve_opened = $false
    selection_seed_5801_executed = $false
    protected_upstream_mutation = $false
}

$implementationInventory = [ordered]@{
    schema = 'cp0_20_implementation_inventory_v1'
    status = 'NOT_CREATED_DEPENDENCY_GATE_BLOCKED'
    proposed_path = $ImplementationRoot
    exists = $false
    file_count = 0
    aggregate_sha256 = $null
    explanation = 'The handoff forbids implementation namespace construction until every frozen dependency resolves exactly.'
}

$coverage = [ordered]@{
    schema = 'cp0_20_test_coverage_report_v1'
    test_registry_sha256 = $testRegistryHash
    mandatory_test_count = 37
    implemented_handler_count = 0
    missing_handler_count = 37
    result = 'NOT_RUN_DEPENDENCY_GATE_BLOCKED'
    missing_is_implementation_defect = $false
    explanation = 'No implementation was permitted to be constructed; handler coverage was therefore not evaluated as an implementation defect.'
}

$preflight = [ordered]@{
    schema = 'cp0_20_local_preflight_results_v1'
    result = 'NOT_RUN_DEPENDENCY_GATE_BLOCKED'
    preflight_execution_count = 0
    local_test_count = 0
    local_test_passed = 0
    local_test_failed = 0
    implementation_construction_started = $false
}

$negative = [ordered]@{
    schema = 'cp0_20_negative_hard_stop_results_v1'
    negative_fixture_registry_sha256 = $negativeRegistryHash
    required_named_negative_count = 8
    executed_count = 0
    passed_count = 0
    result = 'NOT_RUN_DEPENDENCY_GATE_BLOCKED'
    fixtures = @('N01','N02','N03','N04','N05','N06','N07','N08') | ForEach-Object {
        [ordered]@{ fixture_id = $_; status = 'NOT_RUN_DEPENDENCY_GATE_BLOCKED' }
    }
}

$fixtureManifest = [ordered]@{
    schema = 'cp0_20_fixture_manifest_v1'
    result = 'NO_FIXTURES_CREATED_DEPENDENCY_GATE_BLOCKED'
    synthetic_fixture_count = 0
    real_development_only_fixture_count = 0
    confirmatory_reserve_opened = $false
    benchmark_records_inspected = 0
}

$dispatchProof = [ordered]@{
    schema = 'cp0_20_api_dispatch_guard_proof_v1'
    result = 'ZERO_DISPATCH_PROVEN_FOR_HANDOFF'
    openai_or_model_api_calls_made = 0
    request_dispatch_attempts = @()
    network_research_or_substitution_calls = 0
    api_client_executed = $false
    api_credentials_read = $false
    core_smoke_authorization_active = $false
    baseline_smoke_authorization_active = $false
    explanation = 'Dependency discovery used only local filesystem reads. The implementation and all dispatch-capable code paths were never constructed or executed.'
}

$budgetResults = [ordered]@{
    schema = 'cp0_20_budget_guard_test_results_v1'
    result = 'NOT_RUN_DEPENDENCY_GATE_BLOCKED'
    simulated_ledger_tests_executed = 0
    real_paid_calls = 0
    cp0_19_price_table_resolved = $false
    cp0_19_source_of_truth_ledger_resolved = $false
}

$protectedInventory = [ordered]@{
    schema = 'cp0_20_protected_input_pre_post_inventory_v1'
    scope = 'all pre-existing project files excluding new CP0-20 r001 implementation/audit/output namespaces'
    pre = [ordered]@{
        file_count = [int64]$pre.file_count
        aggregate_sha256 = [string]$pre.aggregate_sha256
        full_inventory_path = $PreInventoryPath
        full_inventory_file_sha256 = Get-Sha256 $PreInventoryPath
    }
    post = [ordered]@{
        file_count = [int64]$post.file_count
        aggregate_sha256 = [string]$post.aggregate_sha256
    }
    unchanged = $protectedUnchanged
    protected_upstream_mutation = $false
}

$futurePlan = @'
# Future Core Smoke Execution Plan — BLOCKED

No CoreSmokeExecute or BaselineSmokeExecute action is authorized by this package.

Before a later implementation attempt, the governing Chat/user must provide accepted local evidence resolving every blocked dependency in `02_RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json`, including exact CP0-04 through CP0-19 artifact identities, CP0-13/CP0-16 prompt and schema hashes, the accepted retrieval stack artifacts, CP0-18 logging schema, and CP0-19 price table plus source-of-truth ledger.

The reserved Core Smoke token printed in the handoff is inactive. A later execution instruction must identify an accepted implementation/preflight revision and supply the exact formal execution authorization required by the frozen budget contract.

This plan does not authorize implementation construction, model/API dispatch, baseline execution, question-selection seed 5801, or the primary 24-question batch.
'@

$deviations = [ordered]@{
    schema = 'cp0_20_deviations_v1'
    deviations = @()
    note = 'Unresolved frozen dependencies are blockers, not deviations or silently substituted configurations.'
}

$summary = @"
# CP0-20 Return-to-Chat Summary

- Top-level status: `BLOCKED_FROZEN_DEPENDENCY_UNRESOLVED`
- Implementation path: `$ImplementationRoot` (not created; dependency gate denied construction)
- Implementation hash/inventory identity: not applicable; file count 0
- Resolved-dependency registry: `02_RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json`
- Local test coverage: 0/37 handlers constructed; local tests not run because the dependency gate blocked before implementation
- Negative Hard-Stop N01-N08: 0/8 executed; not run because the dependency gate blocked before implementation
- OpenAI/model API calls made: 0
- Confirmatory reserve opened: false
- Selection seed 5801 executed: false
- Protected upstream mutation: false
- Protected pre/post inventory: $($pre.file_count) files, aggregate SHA-256 `$($pre.aggregate_sha256)`, unchanged
- CoreSmokeExecute executed: false
- BaselineSmokeExecute executed: false
- PreflightOnly executed: 0 times
- Primary 24-question batch authorization: false

Exact blocker: accepted/frozen dependency evidence cannot resolve CP0-04 through CP0-07 as governingly accepted; CP0-08 through CP0-11 is technically blocked without embedding/index artifacts; accepted CP0-12, CP0-13, CP0-15, CP0-16, CP0-17, CP0-18, and CP0-19 evidence is absent. No value was guessed or substituted.
"@

Write-NewText (Join-Path $StageRoot '00_REQUIRED_SUMMARY.md') ($summary.TrimEnd() + "`n")
Write-NewJson (Join-Path $StageRoot '01_STATUS.json') $status
Write-NewJson (Join-Path $StageRoot '02_RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json') $dependencyRegistry
Write-NewJson (Join-Path $StageRoot '03_IMPLEMENTATION_INVENTORY.json') $implementationInventory
Write-NewText (Join-Path $StageRoot '04_IMPLEMENTATION_SHA256SUMS.txt') "# No implementation files: dependency gate blocked before namespace construction.`n"
Write-NewJson (Join-Path $StageRoot '05_TEST_COVERAGE_REPORT.json') $coverage
Write-NewJson (Join-Path $StageRoot '06_LOCAL_PREFLIGHT_RESULTS.json') $preflight
Write-NewJson (Join-Path $StageRoot '07_NEGATIVE_HARD_STOP_RESULTS.json') $negative
Write-NewJson (Join-Path $StageRoot '08_FIXTURE_MANIFEST.json') $fixtureManifest
Write-NewJson (Join-Path $StageRoot '09_API_DISPATCH_GUARD_PROOF.json') $dispatchProof
Write-NewJson (Join-Path $StageRoot '10_BUDGET_GUARD_TEST_RESULTS.json') $budgetResults
Write-NewJson (Join-Path $StageRoot '11_PROTECTED_INPUT_PRE_POST_INVENTORY.json') $protectedInventory
Write-NewText (Join-Path $StageRoot '12_FUTURE_CORE_SMOKE_EXECUTION_PLAN.md') ($futurePlan.TrimEnd() + "`n")
Write-NewJson (Join-Path $StageRoot '13_DEVIATIONS.json') $deviations

$manifestEntries = @()
foreach ($file in (Get-ChildItem -LiteralPath $StageRoot -File -Force | Sort-Object Name)) {
    $manifestEntries += [ordered]@{
        path = $file.Name
        byte_count = [int64]$file.Length
        sha256 = Get-Sha256 $file.FullName
    }
}
$packageManifest = [ordered]@{
    schema = 'cp0_20_return_to_chat_package_manifest_v1'
    package_id = $StageName
    top_level_status = 'BLOCKED_FROZEN_DEPENDENCY_UNRESOLVED'
    entries = $manifestEntries
}
Write-NewJson (Join-Path $StageRoot 'PACKAGE_MANIFEST.json') $packageManifest

$sumLines = New-Object System.Collections.Generic.List[string]
foreach ($file in (Get-ChildItem -LiteralPath $StageRoot -File -Force | Sort-Object Name)) {
    if ($file.Name -ceq 'SHA256SUMS.txt') { continue }
    $sumLines.Add(('{0}  {1}' -f (Get-Sha256 $file.FullName), $file.Name))
}
Write-NewText (Join-Path $StageRoot 'SHA256SUMS.txt') (($sumLines -join "`n") + "`n")

$builds = @(
    (Join-Path $BuildRoot 'build_1.zip'),
    (Join-Path $BuildRoot 'build_2.zip'),
    (Join-Path $BuildRoot 'build_3.zip')
)
foreach ($build in $builds) {
    New-DeterministicZip $StageRoot $build
}
$buildHashes = @($builds | ForEach-Object { Get-Sha256 $_ })
if (@($buildHashes | Sort-Object -Unique).Count -ne 1) {
    throw ('BLOCKED_NONDETERMINISTIC_PACKAGING:' + ($buildHashes -join ','))
}
[IO.File]::Copy($builds[2], $FinalZip, $false)
$finalHash = Get-Sha256 $FinalZip
if ($finalHash -cne $buildHashes[0]) {
    throw 'BLOCKED_FINAL_ZIP_COPY_IDENTITY_MISMATCH'
}
Write-NewText ($FinalZip + '.sha256') ($finalHash + '  ' + $FinalZipName + "`n")

$verification = [ordered]@{
    schema = 'cp0_20_deterministic_zip_verification_v1'
    stage_file_count = @(Get-ChildItem -LiteralPath $StageRoot -File -Force).Count
    fixed_entry_timestamp = '2000-01-01T00:00:00Z'
    build_sha256 = $buildHashes
    byte_identical = $true
    final_zip_path = $FinalZip
    final_zip_sha256 = $finalHash
    final_zip_bytes = (Get-Item -LiteralPath $FinalZip).Length
}
Write-NewJson (Join-Path $AuditRoot 'DETERMINISTIC_ZIP_VERIFICATION.json') $verification

[pscustomobject]@{
    TopLevelStatus = 'BLOCKED_FROZEN_DEPENDENCY_UNRESOLVED'
    ProtectedFileCount = $post.file_count
    ProtectedAggregateSHA256 = $post.aggregate_sha256
    ProtectedUnchanged = $protectedUnchanged
    ImplementationCreated = $false
    PreflightExecutionCount = 0
    LocalTestsExecuted = 0
    NegativeN01ToN08 = '0/8 NOT_RUN_DEPENDENCY_GATE_BLOCKED'
    OpenAIOrModelApiCallsMade = 0
    ConfirmatoryReserveOpened = $false
    SelectionSeed5801Executed = $false
    FinalZip = $FinalZip
    FinalZipSHA256 = $finalHash
    DeterministicBuilds = ($buildHashes -join ',')
} | Format-List
