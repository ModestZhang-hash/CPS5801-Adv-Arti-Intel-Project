$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$project = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$r003 = Join-Path $project 'execution\cp0_06b\r003'
$audit = $PSScriptRoot
$repairRoot = Join-Path $project 'execution\cp0_06b\finalization_repairs\r003-f1'
$preInventoryPath = Join-Path $audit 'PRE_REPAIR_PROTECTED_MATERIAL_INVENTORY.json'
$priorFormalPath = Join-Path $project 'audit\cp0_06b\r003_execute_only\20260803T032707Z\FORMAL_OUTPUT_VALIDATION_RESULT.json'
$resultPath = Join-Path $audit 'SOURCE_PRE_REPAIR_GATE_RESULT.json'
$failures = @()

function Add-Failure([string]$Message) { $script:failures += $Message }
function Get-Sha256([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Test-Equal([string]$Name, $Actual, $Expected) {
    if ($Actual -cne $Expected) { Add-Failure "$Name expected=$Expected observed=$Actual" }
}
function Get-Group($Inventory, [string]$Label) { $Inventory.groups | Where-Object label -eq $Label }
function Get-RowMap($Group) {
    $map = @{}
    foreach ($row in $Group.files) { $map[[string]$row.relative_path] = $row }
    return $map
}
function Get-TextSha256([string]$Text) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($Text)
        return ([BitConverter]::ToString($algorithm.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant()
    } finally { $algorithm.Dispose() }
}

$inventory = Get-Content -LiteralPath $preInventoryPath -Raw | ConvertFrom-Json
$formal = Get-Content -LiteralPath $priorFormalPath -Raw | ConvertFrom-Json
$r003Group = Get-Group $inventory 'source_r003'
$runAGroup = Get-Group $inventory 'source_run_a'
$runBGroup = Get-Group $inventory 'source_run_b'
$returnGroup = Get-Group $inventory 'source_return_to_chat'
$r003Map = Get-RowMap $r003Group
$returnMap = Get-RowMap $returnGroup

Test-Equal 'r003_file_count' $r003Group.file_count 326
Test-Equal 'r003_total_bytes' $r003Group.total_bytes 6418439660
Test-Equal 'r003_inventory_sha256' $r003Group.inventory_sha256 '17967c6a75b47319f34edc0354721906aeecc56c9a436e388bca57f53877f727'
Test-Equal 'run_a_file_count' $runAGroup.file_count 68
Test-Equal 'run_a_total_bytes' $runAGroup.total_bytes 3072098877
Test-Equal 'run_a_inventory_sha256' $runAGroup.inventory_sha256 '89962e20371797181f0253786e4c00551357015c784d77803b7e39d012e7bc3b'
Test-Equal 'run_b_file_count' $runBGroup.file_count 68
Test-Equal 'run_b_total_bytes' $runBGroup.total_bytes 3072098877
Test-Equal 'run_b_inventory_sha256' $runBGroup.inventory_sha256 '89962e20371797181f0253786e4c00551357015c784d77803b7e39d012e7bc3b'

$expectedFormalFailures = @(
    'built_in_return_file_count_expected_165_observed_170',
    'built_in_return_manifest_entries_expected_161_observed_166',
    'built_in_return_sha256sums_entries_expected_163_observed_168',
    'built_in_return_zip_members_expected_165_observed_170',
    'built_in_return_zip_order',
    'built_in_return_zip_one_root_expected_true_observed_false',
    'r003_final_file_count_expected_321_observed_326'
)
if (@($formal.failures).Count -ne $expectedFormalFailures.Count) { Add-Failure 'formal_defect_count_not_exact' }
foreach ($expectedFailure in $expectedFormalFailures) {
    if ($expectedFailure -notin @($formal.failures)) { Add-Failure "formal_defect_missing:$expectedFailure" }
}
foreach ($observedFailure in @($formal.failures)) {
    if ($observedFailure -notin $expectedFormalFailures) { Add-Failure "formal_unexplained_defect:$observedFailure" }
}
Test-Equal 'formal_hard_stop' $formal.hard_stop 'BLOCKED_BUILT_IN_RETURN_PACKAGE_CONTRACT_MISMATCH'
Test-Equal 'formal_baseline_unchanged' $formal.baseline.unchanged $true
Test-Equal 'deterministic_status' $formal.deterministic_comparison.status 'PASS'
Test-Equal 'deterministic_file_count' $formal.deterministic_comparison.file_count 68
Test-Equal 'deterministic_inventory_equality' $formal.run_a_run_b_inventory_equality $true
Test-Equal 'rgbc_role_preserved' $formal.rgbc_role_preserved $true
Test-Equal 'rgb_a2_payload_semantics_preserved' $formal.rgb_a2_payload_semantics_preserved $true
Test-Equal 'rgbn_rgbc_overlap' $formal.cross_space_overlap.rgbn_rgbc_exact_payload_overlap_count 2
Test-Equal 'rgbn_hqan_overlap' $formal.cross_space_overlap.rgbn_hqan_exact_payload_overlap_count 0
Test-Equal 'rgbc_hqan_overlap' $formal.cross_space_overlap.rgbc_hqan_exact_payload_overlap_count 0
Test-Equal 'cross_space_action' $formal.cross_space_overlap.action 'DIAGNOSTIC_ONLY_NO_MERGE'
Test-Equal 'natural_controlled_crossing' $formal.natural_controlled_crossing.same_upstream_occurrence_crossing_count 0
Test-Equal 'identity_conflict_count' $formal.identity_conflicts.identity_conflict_count 0

$expectedSpaces = [ordered]@{
    rgbn = [ordered]@{ source=10732; active=10732; excluded=0; quarantined=0; canonical=9589; collapsed=1143; lineage=10732; id='pc-rgbn-6c31ba050bb9d202b20e87c27b543d7c454e21634f3ea893ac5167b23cdb2079'; content='9a3dd0cedeb9fdfa1dbb27d8998b219368015f9fb62c1f5861d633ba6b47721d'; lineage_sha='f402c4cbea31798bf2b0d2405d36e15a17a03b5632e33f7b243a26125d5cadb8'; identity='6c31ba050bb9d202b20e87c27b543d7c454e21634f3ea893ac5167b23cdb2079'; manifest='11cb6074b7d670b6758ce7752cc08210de391fed9c6b00db120f025e793c04d4' }
    hqan = [ordered]@{ source=899667; active=899667; excluded=0; quarantined=0; canonical=482021; collapsed=417646; lineage=899667; id='pc-hqan-1c4ed5f785224068d6b9b66c1f3864a8b6fd10d0af67b76bbcf3068b6d7b8b5e'; content='19be499c2c842911da8bdab9d378527a034a8faf3b9952703856934ff11089ed'; lineage_sha='ab5c7a6321a839f0163b2c4329d33a2888b3335bd21d5d8e201c0c1074d38bf5'; identity='1c4ed5f785224068d6b9b66c1f3864a8b6fd10d0af67b76bbcf3068b6d7b8b5e'; manifest='35d01547483cfce30465df4a80f04a74159630fa2522f9ade9d427a37c4dc419' }
    rgbc = [ordered]@{ source=395; active=395; excluded=0; quarantined=0; canonical=394; collapsed=1; lineage=395; id='pc-rgbc-e10873759a3339f45c9fae89b37786d87d0c9730c712440b4839b2c9f25394ed'; content='ac3811ef3bdf90087614fb64efc57044b4e39c44030b3fcacb95bd5990571fb3'; lineage_sha='a83843d3292ca9af8b1b4d6a8b37cfb6a6a90b07bba84270ee92887a6c2c4151'; identity='e10873759a3339f45c9fae89b37786d87d0c9730c712440b4839b2c9f25394ed'; manifest='4edba28e7b55aa653e8b58a95c36b62390d9971132293137b20d1123c4ae1264' }
}
foreach ($run in @('run_a', 'run_b')) {
    foreach ($space in @('rgbn', 'hqan', 'rgbc')) {
        $row = $formal.spaces | Where-Object { $_.run -eq $run -and $_.artifact_space -eq $space }
        $expected = $expectedSpaces[$space]
        Test-Equal "$run/$space source" $row.source_occurrences $expected.source
        Test-Equal "$run/$space active" $row.active_occurrences $expected.active
        Test-Equal "$run/$space excluded" $row.excluded $expected.excluded
        Test-Equal "$run/$space quarantined" $row.quarantined $expected.quarantined
        Test-Equal "$run/$space canonical" $row.canonical_documents $expected.canonical
        Test-Equal "$run/$space collapsed" $row.collapsed_occurrences $expected.collapsed
        Test-Equal "$run/$space lineage" $row.lineage_parent_total $expected.lineage
        Test-Equal "$run/$space corpus_id" $row.processed_corpus_id $expected.id
        Test-Equal "$run/$space content" $row.processed_content_sha256 $expected.content
        Test-Equal "$run/$space lineage_sha" $row.processed_lineage_sha256 $expected.lineage_sha
        Test-Equal "$run/$space identity" $row.processed_identity_sha256 $expected.identity
        Test-Equal "$run/$space manifest" $row.processed_manifest_sha256 $expected.manifest
        Test-Equal "$run/$space collision" $row.collision_count 0
        Test-Equal "$run/$space replay" $row.deterministic_replay_status 'PASS'
    }
}

$markerPath = Join-Path $r003 'control\FORMAL_EXECUTION_STARTED.json'
Test-Equal 'formal_marker_bytes' (Get-Item -LiteralPath $markerPath).Length 162
Test-Equal 'formal_marker_sha256' (Get-Sha256 $markerPath) '0a651b2f34d65e878f69ceaa10de616aa4b4c38f371dc56256ff7240ff198364'
$technicalStatus = Get-Content -LiteralPath (Join-Path $r003 'TECHNICAL_EXECUTION_STATUS.json') -Raw | ConvertFrom-Json
Test-Equal 'technical_execution_status' $technicalStatus.status 'TECHNICAL_PASS_CANDIDATE'

$nineBaselinePath = Join-Path $project 'audit\cp0_06b\r003_execute_only\20260803T032707Z\PRE_EXECUTE_R003_FILE_INVENTORY.json'
$nineBaseline = Get-Content -LiteralPath $nineBaselinePath -Raw | ConvertFrom-Json
Test-Equal 'nine_file_baseline_count' $nineBaseline.file_count 9
Test-Equal 'nine_file_inventory_sha256' $nineBaseline.inventory_sha256 '5096d6669ff118babbafa964d1704cc48cb65e574349622813f6d104b9bb4599'
foreach ($baselineFile in $nineBaseline.files) {
    $path = [string]$baselineFile.relative_path
    if (-not $r003Map.ContainsKey($path)) { Add-Failure "nine_file_missing:$path"; continue }
    Test-Equal "nine_file_bytes:$path" $r003Map[$path].bytes $baselineFile.bytes
    Test-Equal "nine_file_sha256:$path" $r003Map[$path].sha256 $baselineFile.sha256
}
$nineHash = [string]$nineBaseline.inventory_sha256
foreach ($path in @(
    'control/PRE_EXECUTION_PROTECTED_INPUT_INVENTORY.json',
    'control/POST_EXECUTION_PROTECTED_INPUT_INVENTORY.json',
    'control/RESOLVED_INPUT_ARTIFACT_REGISTRY.json'
)) {
    Test-Equal "protected_input_sha256:$path" $r003Map[$path].sha256 'd45f8c43efa7d76f10ab4bb786444cffcafd8169764cd00ba9c7ec17d4a716c3'
}

Test-Equal 'return_file_count' $returnGroup.file_count 170
Test-Equal 'return_total_bytes' $returnGroup.total_bytes 235680029
$implementationCount = @($returnGroup.files | Where-Object { [string]$_.relative_path -like 'implementation/*' }).Count
Test-Equal 'implementation_file_count' $implementationCount 45

$rootControls = [ordered]@{
    'PACKAGE_MANIFEST.json' = @(24350, '0b0b450cd23f1fe60cdb0b436fd4775f327b84590397a000464294cfb88b9514')
    'PACKAGE_MANIFEST.json.sha256' = @(88, '27dc9971b9cccbdc9ec6f2d511f7415af977f1990f5f24af36eed0cbe0792f80')
    'SHA256SUMS.txt' = @(18970, '97eac366357aa57993a73a7fb237937750ee03b951d90a8c748af51dc33826f1')
    'SHA256SUMS.txt.sha256' = @(81, '975f19146f95692511083bb5e3c2b0788eee4d6cb39beeced4831d42c3a7909b')
    'README_START_HERE.md' = @(237, '1d4b4d375e10b1465cde737ef153daa0bb5a2e4e755968743e3b78a0ebd40798')
    'TECHNICAL_EXECUTION_REPORT.md' = @(342, 'ba771cbb4bbebad91cab023ba3fb08324881729abc37e50faa584ab9407c228c')
    'TECHNICAL_STATUS.json' = @(184, 'e546078c0e0322cef3244b2628b02873313f4243d0322cef2767fe2bfb2763ed')
    'WARNING_DEVIATION_HARD_STOP_LEDGER.json' = @(63, '1c491902cf8755d901192ec2f0d80710bc15826f02d11b8066b48f95bb72d68d')
}
foreach ($path in $rootControls.Keys) {
    if (-not $returnMap.ContainsKey($path)) { Add-Failure "return_control_missing:$path"; continue }
    Test-Equal "return_control_bytes:$path" $returnMap[$path].bytes $rootControls[$path][0]
    Test-Equal "return_control_sha256:$path" $returnMap[$path].sha256 $rootControls[$path][1]
}
$returnStatus = Get-Content -LiteralPath (Join-Path $r003 'return_to_chat\TECHNICAL_STATUS.json') -Raw | ConvertFrom-Json
Test-Equal 'return_status' $returnStatus.status 'TECHNICAL_PASS_CANDIDATE'
Test-Equal 'return_downstream_authorization' $returnStatus.downstream_authorization $false
Test-Equal 'return_hard_stop_count' @($returnStatus.hard_stops).Count 0
Test-Equal 'return_warning_count' @($returnStatus.warnings).Count 0

$manifestPath = Join-Path $r003 'return_to_chat\PACKAGE_MANIFEST.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
Test-Equal 'manifest_entry_count' @($manifest.files).Count 166
$manifestSeen = @{}
foreach ($entry in $manifest.files) {
    $path = [string]$entry.path
    if ($manifestSeen.ContainsKey($path)) { Add-Failure "manifest_duplicate:$path" }
    $manifestSeen[$path] = $true
    if ($path.Contains('\') -or $path.StartsWith('/') -or $path -match '(^|/)\.\.(/|$)' -or [IO.Path]::IsPathRooted($path)) { Add-Failure "manifest_unsafe:$path" }
    if (-not $returnMap.ContainsKey($path)) { Add-Failure "manifest_missing_target:$path"; continue }
    Test-Equal "manifest_bytes:$path" $returnMap[$path].bytes $entry.bytes
    Test-Equal "manifest_sha256:$path" $returnMap[$path].sha256 $entry.sha256
}
$manifestSidecarText = [IO.File]::ReadAllText("$manifestPath.sha256")
if ($manifestSidecarText -notmatch '^([0-9a-f]{64})  PACKAGE_MANIFEST\.json\r?\n?$') { Add-Failure 'manifest_sidecar_format' }
elseif ($Matches[1] -cne (Get-Sha256 $manifestPath)) { Add-Failure 'manifest_sidecar_hash' }

$sumsPath = Join-Path $r003 'return_to_chat\SHA256SUMS.txt'
$sumLines = @([IO.File]::ReadAllLines($sumsPath) | Where-Object { $_ -ne '' })
Test-Equal 'sha256sums_entry_count' $sumLines.Count 168
$sumSeen = @{}
foreach ($line in $sumLines) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { Add-Failure 'sha256sums_format'; continue }
    $hash = $Matches[1]; $path = $Matches[2]
    if ($sumSeen.ContainsKey($path)) { Add-Failure "sha256sums_duplicate:$path" }
    $sumSeen[$path] = $true
    if (-not $returnMap.ContainsKey($path)) { Add-Failure "sha256sums_missing_target:$path"; continue }
    Test-Equal "sha256sums_hash:$path" $returnMap[$path].sha256 $hash
}
$sumsSidecarText = [IO.File]::ReadAllText("$sumsPath.sha256")
if ($sumsSidecarText -notmatch '^([0-9a-f]{64})  SHA256SUMS\.txt\r?\n?$') { Add-Failure 'sha256sums_sidecar_format' }
elseif ($Matches[1] -cne (Get-Sha256 $sumsPath)) { Add-Failure 'sha256sums_sidecar_hash' }

$five = [ordered]@{
    'implementation/docs/superpowers/plans/2026-08-02-cp0-06b-discovery-identity-remediation.md' = @('403d88f2a9fca4bbc4dce63e9135343fd1dadb7c5325a917ce8b1aa65cb1a080', 'CONSTRUCTION_PLAN_RECORD')
    'implementation/docs/superpowers/plans/2026-08-02-cp0-06b-r3-a2-adapter.md' = @('e5af710fd1c754ee31b07e4fea64ddf3d92f102e34576935a809557c78e2e2fe', 'CONSTRUCTION_PLAN_RECORD')
    'implementation/docs/superpowers/specs/2026-08-02-cp0-06b-discovery-identity-remediation-design.md' = @('2b7e2a5afab40411753a4e85234304c7e1aa471ac09394b5f2d81ff4b1307dc5', 'CONSTRUCTION_DESIGN_RECORD')
    'implementation/scripts/cp0_06b_r3_package_validation.py' = @('b3df784eb4d983eb8f9286009d8a77990e24cf1931c54b276cf7d5e8322ddce6', 'PACKAGE_CONSTRUCTION_ONLY_VALIDATION_TOOL')
    'implementation/tests/r3_test_support.py' = @('4fa84e0480fcd91d7ababb4a47053ee1f24a7b7ad198dd38e8d2cb200f2d3d8f', 'TEST_SUPPORT_HELPER')
}
$fiveRows = @()
foreach ($path in $five.Keys) {
    if (-not $returnMap.ContainsKey($path)) { Add-Failure "classified_file_missing:$path"; continue }
    Test-Equal "classified_file_sha256:$path" $returnMap[$path].sha256 $five[$path][0]
    $fiveRows += [ordered]@{
        relative_path = $path
        bytes = [int64]$returnMap[$path].bytes
        sha256 = [string]$returnMap[$path].sha256
        classification = $five[$path][1]
        authoritative_layer2_corpus = $false
        run_data_identity_input = $false
        changes_processed_corpus_identity = $false
        downstream_authority = $false
    }
}

$builtinZipPath = Join-Path $r003 'CP0-06B_r003_Return_To_Chat.zip'
$builtinZip = Get-Item -LiteralPath $builtinZipPath
Test-Equal 'builtin_zip_bytes' $builtinZip.Length 37779214
Test-Equal 'builtin_zip_sha256' (Get-Sha256 $builtinZipPath) '9bc8072fc1a5cb3dbf6fd58eebcbd7841ed1a0bbc00dc8d0bb73a415033cf0ef'
$builtinSidecarText = [IO.File]::ReadAllText("$builtinZipPath.sha256")
if ($builtinSidecarText -notmatch '^([0-9a-f]{64})  CP0-06B_r003_Return_To_Chat\.zip\r?\n?$') { Add-Failure 'builtin_zip_sidecar_format' }
elseif ($Matches[1] -cne (Get-Sha256 $builtinZipPath)) { Add-Failure 'builtin_zip_sidecar_hash' }

$archive = [IO.Compression.ZipFile]::OpenRead($builtinZipPath)
try {
    $names = @($archive.Entries | ForEach-Object { $_.FullName })
    Test-Equal 'builtin_zip_member_count' $names.Count 170
    if (@($names | Select-Object -Unique).Count -ne $names.Count) { Add-Failure 'builtin_zip_duplicate_members' }
    $topRoots = @($names | ForEach-Object { ($_ -split '/')[0] } | Select-Object -Unique)
    [string[]]$sortedNames = @($names)
    [Array]::Sort($sortedNames, [StringComparer]::Ordinal)
    $ordinal = $true
    for ($i = 0; $i -lt $names.Count; $i++) { if ($names[$i] -cne $sortedNames[$i]) { $ordinal = $false; break } }
    if ($topRoots.Count -eq 1) { Add-Failure 'builtin_zip_topology_defect_not_reproduced' }
    if ($ordinal) { Add-Failure 'builtin_zip_order_defect_not_reproduced' }
    foreach ($entry in $archive.Entries) {
        $path = $entry.FullName
        if ($path.EndsWith('/')) { Add-Failure "builtin_zip_directory_member:$path"; continue }
        if ($path.StartsWith('/') -or $path.Contains('\') -or $path -match '(^|/)\.\.(/|$)') { Add-Failure "builtin_zip_unsafe_member:$path" }
        if (-not $returnMap.ContainsKey($path)) { Add-Failure "builtin_zip_extra_member:$path"; continue }
        Test-Equal "builtin_zip_bytes:$path" ([int64]$entry.Length) ([int64]$returnMap[$path].bytes)
        $stream = $entry.Open()
        try {
            $algorithm = [Security.Cryptography.SHA256]::Create()
            try { $entryHash = ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-', '').ToLowerInvariant() }
            finally { $algorithm.Dispose() }
        } finally { $stream.Dispose() }
        Test-Equal "builtin_zip_content:$path" $entryHash $returnMap[$path].sha256
    }
} finally { $archive.Dispose() }

$packageExternal = Get-Group $inventory 'accepted_package_revision_3_a2_external_files'
$acceptedZip = $packageExternal.files | Where-Object { [string]$_.relative_path -eq 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3_a2.zip' }
Test-Equal 'accepted_package_zip_sha256' $acceptedZip.sha256 'e6c74b9be559c50c11c72ca71788559859fb95fbcd1c5f6e499bc3a40ac7b5ed'
if (Test-Path -LiteralPath $repairRoot) { Add-Failure 'repair_root_exists' }
if (Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r004')) { Add-Failure 'r004_exists' }

$status = if ($failures.Count -eq 0) { 'PASS' } else { 'FAIL' }
$result = [ordered]@{
    schema = 'cp0_06b_r003_f1_source_pre_repair_gate_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = $status
    hard_stop = if ($status -eq 'PASS') { $null } else { 'BLOCKED_R003_SOURCE_BASELINE_DRIFT_BEFORE_FINALIZATION_REPAIR' }
    failures = @($failures)
    source_r003 = [ordered]@{ path=$r003; file_count=$r003Group.file_count; total_bytes=$r003Group.total_bytes; inventory_sha256=$r003Group.inventory_sha256 }
    run_a = [ordered]@{ file_count=$runAGroup.file_count; total_bytes=$runAGroup.total_bytes; inventory_sha256=$runAGroup.inventory_sha256 }
    run_b = [ordered]@{ file_count=$runBGroup.file_count; total_bytes=$runBGroup.total_bytes; inventory_sha256=$runBGroup.inventory_sha256 }
    nine_file_inventory_sha256 = $nineHash
    deterministic_replay = $formal.deterministic_comparison
    spaces = @($formal.spaces)
    cross_space = $formal.cross_space_overlap
    natural_controlled_crossing = $formal.natural_controlled_crossing
    identity_conflicts = $formal.identity_conflicts
    source_return_package = [ordered]@{
        path = Join-Path $r003 'return_to_chat'
        file_count = $returnGroup.file_count
        total_bytes = $returnGroup.total_bytes
        inventory_sha256 = $returnGroup.inventory_sha256
        manifest_entry_count = @($manifest.files).Count
        manifest_sha256 = Get-Sha256 $manifestPath
        sha256sums_entry_count = $sumLines.Count
        sha256sums_sha256 = Get-Sha256 $sumsPath
        implementation_file_count = $implementationCount
    }
    five_file_classification = @($fiveRows)
    builtin_zip = [ordered]@{
        path = $builtinZipPath
        bytes = [int64]$builtinZip.Length
        sha256 = Get-Sha256 $builtinZipPath
        member_count = $names.Count
        top_level_root_count = $topRoots.Count
        one_top_level_root = ($topRoots.Count -eq 1)
        strict_ordinal_member_order = $ordinal
        crc_and_source_content_closure = (@($failures | Where-Object { $_ -like 'builtin_zip_*' -and $_ -notin @('builtin_zip_topology_defect_not_reproduced', 'builtin_zip_order_defect_not_reproduced') }).Count -eq 0)
    }
    corrected_contract = [ordered]@{ return_files=170; manifest_entries=166; sha256sums_entries=168; implementation_files=45; preserved_r003_files=326 }
    prior_erroneous_contract = [ordered]@{ return_files=165; manifest_entries=161; sha256sums_entries=163; implementation_files=40; r003_files=321 }
    exact_count_delta = 5
    documented_defect_exactly_reproduced = ($status -eq 'PASS')
    repair_root_exists = Test-Path -LiteralPath $repairRoot
    r004_exists = Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r004')
}
$result | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $resultPath -Encoding utf8
$result | Select-Object status,hard_stop,failures,documented_defect_exactly_reproduced | ConvertTo-Json -Depth 8
if ($status -ne 'PASS') { exit 2 }
