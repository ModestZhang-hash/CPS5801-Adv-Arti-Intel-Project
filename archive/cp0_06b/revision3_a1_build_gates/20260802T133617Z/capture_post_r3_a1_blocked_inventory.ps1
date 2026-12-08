$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$project = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$gate = Join-Path $project 'archive\cp0_06b\revision3_a1_build_gates\20260802T133617Z'

function Get-Sha256([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Convert-ToHex([byte[]]$Bytes) {
    ([BitConverter]::ToString($Bytes) -replace '-', '').ToLowerInvariant()
}

function Get-InventoryDigest([object[]]$Files) {
    $rows = @($Files | ForEach-Object { "{0}|{1}|{2}" -f $_.path, $_.bytes, $_.sha256 })
    $text = if ($rows.Count) { ($rows -join "`n") + "`n" } else { '' }
    $hasher = [Security.Cryptography.SHA256]::Create()
    try { Convert-ToHex ($hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))) }
    finally { $hasher.Dispose() }
}

function Get-DirectoryInventory([string]$Root, [string]$Label) {
    $base = (Resolve-Path -LiteralPath $Root).Path.TrimEnd('\')
    $files = @(
        Get-ChildItem -LiteralPath $base -Recurse -File -Force |
        ForEach-Object {
            [ordered]@{
                path = $_.FullName.Substring($base.Length + 1).Replace('\', '/')
                bytes = [int64]$_.Length
                sha256 = Get-Sha256 $_.FullName
            }
        } | Sort-Object { $_.path }
    )
    [int64]$total = 0
    foreach ($file in $files) { $total += [int64]$file.bytes }
    [ordered]@{
        label = $Label
        root = $base
        kind = 'directory'
        file_count = $files.Count
        total_bytes = $total
        inventory_algorithm = 'sha256_utf8_sorted_relative_path_pipe_bytes_pipe_sha256_lf'
        inventory_sha256 = Get-InventoryDigest $files
        files = $files
    }
}

function Get-FileSetInventory([string[]]$Paths, [string]$Label) {
    $files = @(
        foreach ($path in $Paths) {
            $item = Get-Item -LiteralPath $path -Force
            [ordered]@{
                path = $item.FullName.Substring($project.Length + 1).Replace('\', '/')
                bytes = [int64]$item.Length
                sha256 = Get-Sha256 $item.FullName
            }
        }
    ) | Sort-Object { $_.path }
    [int64]$total = 0
    foreach ($file in $files) { $total += [int64]$file.bytes }
    [ordered]@{
        label = $Label
        root = $project
        kind = 'explicit_file_set'
        file_count = $files.Count
        total_bytes = $total
        inventory_algorithm = 'sha256_utf8_sorted_relative_path_pipe_bytes_pipe_sha256_lf'
        inventory_sha256 = Get-InventoryDigest $files
        files = $files
    }
}

$inventories = @(
    Get-DirectoryInventory (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801') 'cp0_06b_package_revision1'
    Get-DirectoryInventory (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2') 'cp0_06b_package_revision2'
    Get-DirectoryInventory (Join-Path $project 'execution\cp0_06b\r001') 'cp0_06b_execution_r001'
    Get-DirectoryInventory (Join-Path $project 'execution\cp0_06b\r002') 'cp0_06b_execution_r002_blocked'
    Get-DirectoryInventory (Join-Path $project 'execution\cp0_05b\finalization_repairs\r003-f1-c1\staging\artifacts') 'accepted_cp0_05_r003_f1_c1_artifacts'
    Get-DirectoryInventory (Join-Path $project 'archive\cp0_06b\revision3_build_gates\20260802T125649Z') 'previous_r3_blocked_construction_gate'
    Get-DirectoryInventory (Join-Path $project 'archive\cp0_06b\return_to_chat_staging\CP0-06B_Revision3_Construction_Blocked_Evidence_20260802T125917Z') 'previous_r3_blocked_return_staging'
    Get-FileSetInventory @(
        (Join-Path $project 'REVISION3_CONSTRUCTION_BLOCKED_STATUS.json'),
        (Join-Path $project 'CP0-06B_Revision3_Construction_Blocked_Evidence_20260802T125917Z.zip'),
        (Join-Path $project 'CP0-06B_Revision3_Construction_Blocked_Evidence_20260802T125917Z.zip.sha256'),
        (Join-Path $project 'CP0-06B_Revision3_Construction_Blocked_Evidence_20260802T125917Z_SUMMARY.txt')
    ) 'previous_r3_blocked_root_evidence'
    Get-FileSetInventory @(
        (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801\config\cp0_06b_policy.json'),
        (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801\docs\FROZEN_DECISION_REGISTER.md'),
        (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2\config\cp0_06b_policy.json'),
        (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2\docs\FROZEN_DECISION_REGISTER.md')
    ) 'relevant_cp0_06a_policy_and_decision_records'
)

$expected = [ordered]@{
    cp0_06b_package_revision1 = '53daf1aa67e93daa525d12595356c61b0959818df0cf6d6a3b2eecaa9a1c6b18'
    cp0_06b_package_revision2 = '2589d0c082f1e70d0133dcccc63518dabb0f7c6f9393b73f461275a2520045da'
    cp0_06b_execution_r001 = '907cf49f95c483d45df8e8f2d7d2ea2c632ab5b6d57ce5f1d87e2feac28c0f83'
    cp0_06b_execution_r002_blocked = 'a80c9e1c4b97d26335023fae14bcb158aa45f3f7308342c741865243a93f4625'
    accepted_cp0_05_r003_f1_c1_artifacts = '96fe3e0fcda0dfb79f846165ae80953c2abedc73b14c0628bf6fcd73888ffd1a'
}

$failures = @()
foreach ($inventory in $inventories) {
    if ($expected.Contains([string]$inventory.label) -and $inventory.inventory_sha256 -ne $expected[[string]$inventory.label]) {
        $failures += "$($inventory.label): $($inventory.inventory_sha256) != $($expected[[string]$inventory.label])"
    }
}

$revisionDirectories = @(
    Get-ChildItem -LiteralPath (Join-Path $project 'execution\cp0_06b') -Directory |
    Where-Object Name -Match '^r\d{3}$' |
    Sort-Object Name |
    Select-Object -ExpandProperty Name
)
if (($revisionDirectories -join ',') -ne 'r001,r002') {
    $failures += "execution revision set: $($revisionDirectories -join ',')"
}

$receipt = [ordered]@{
    receipt_schema = 'cp0_06b_revision3_a1_protected_post_blocked_inventory_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = if ($failures.Count) { 'FAIL' } else { 'PASS' }
    inventories = $inventories
    revision_directories = $revisionDirectories
    r003_exists = Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r003')
    revision3_root_exists = Test-Path -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3')
    revision3_zip_exists = Test-Path -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3.zip')
    revision3_sidecar_exists = Test-Path -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3.zip.sha256')
    failure_count = $failures.Count
    failures = $failures
}

$output = Join-Path $gate '02_PROTECTED_POST_R3_A1_BLOCKED_INVENTORY.json'
[IO.File]::WriteAllText($output, (($receipt | ConvertTo-Json -Depth 100) + "`n"), [Text.UTF8Encoding]::new($false))
$receipt | Select-Object receipt_schema, captured_utc, status, revision_directories, r003_exists, revision3_root_exists, revision3_zip_exists, revision3_sidecar_exists, failure_count, failures | ConvertTo-Json -Depth 10
if ($failures.Count) { exit 1 }
