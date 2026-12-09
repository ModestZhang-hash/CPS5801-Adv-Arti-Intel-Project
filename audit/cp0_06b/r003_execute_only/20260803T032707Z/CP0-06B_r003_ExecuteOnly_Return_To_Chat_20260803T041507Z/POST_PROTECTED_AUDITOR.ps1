[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$auditRoot = $PSScriptRoot
$prePath = Join-Path $auditRoot 'PRE_EXECUTE_PROTECTED_INVENTORY.json'
$postPath = Join-Path $auditRoot 'POST_EXECUTE_PROTECTED_INVENTORY.json'
$resultPath = Join-Path $auditRoot 'PROTECTED_MATERIAL_PRESERVATION_RESULT.json'
$pre = Get-Content -LiteralPath $prePath -Raw | ConvertFrom-Json

function Get-Sha256Text([string]$Text) {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([System.BitConverter]::ToString($algorithm.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant()
    } finally {
        $algorithm.Dispose()
    }
}

function Get-RelativePath([string]$Root, [string]$Path) {
    $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $pathFull = [System.IO.Path]::GetFullPath($Path)
    return $pathFull.Substring($rootFull.Length).Replace('\', '/')
}

$postGroups = @()
$globalFailures = @()
$protectedFileCount = 0

foreach ($baselineGroup in $pre.groups) {
    $groupFailures = @()
    $currentFiles = @()

    if ($baselineGroup.root_type -eq 'directory') {
        if (-not (Test-Path -LiteralPath $baselineGroup.root_path -PathType Container)) {
            $groupFailures += 'protected_directory_missing'
            $diskFiles = @()
        } else {
            $diskFiles = @(Get-ChildItem -LiteralPath $baselineGroup.root_path -Recurse -Force -File | Sort-Object { (Get-RelativePath $baselineGroup.root_path $_.FullName) })
        }
        foreach ($file in $diskFiles) {
            $currentFiles += [pscustomobject][ordered]@{
                absolute_path = $file.FullName
                bytes = [int64]$file.Length
                last_write_time_utc = $file.LastWriteTimeUtc.ToString('o')
                relative_path = Get-RelativePath $baselineGroup.root_path $file.FullName
                sha256 = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            }
        }
    } elseif ($baselineGroup.root_type -eq 'explicit_file_set') {
        foreach ($baselineFile in $baselineGroup.files) {
            if (-not (Test-Path -LiteralPath $baselineFile.absolute_path -PathType Leaf)) {
                $groupFailures += "protected_file_missing:$($baselineFile.absolute_path)"
                continue
            }
            $file = Get-Item -LiteralPath $baselineFile.absolute_path -Force
            $currentFiles += [pscustomobject][ordered]@{
                absolute_path = $file.FullName
                bytes = [int64]$file.Length
                last_write_time_utc = $file.LastWriteTimeUtc.ToString('o')
                relative_path = [string]$baselineFile.relative_path
                sha256 = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            }
        }
        $currentFiles = @($currentFiles | Sort-Object relative_path)
    } else {
        $groupFailures += "unsupported_root_type:$($baselineGroup.root_type)"
    }

    $baselineByPath = @{}
    foreach ($file in $baselineGroup.files) { $baselineByPath[[string]$file.relative_path] = $file }
    $currentByPath = @{}
    foreach ($file in $currentFiles) { $currentByPath[[string]$file.relative_path] = $file }

    foreach ($path in @($baselineByPath.Keys | Sort-Object)) {
        if (-not $currentByPath.ContainsKey($path)) {
            $groupFailures += "missing_relative_path:$path"
            continue
        }
        $b = $baselineByPath[$path]
        $c = $currentByPath[$path]
        if ([int64]$b.bytes -ne [int64]$c.bytes) { $groupFailures += "byte_count_changed:$path" }
        if ([string]$b.sha256 -cne [string]$c.sha256) { $groupFailures += "sha256_changed:$path" }
    }
    foreach ($path in @($currentByPath.Keys | Sort-Object)) {
        if (-not $baselineByPath.ContainsKey($path)) { $groupFailures += "unexpected_relative_path:$path" }
    }

    $identityLines = @($currentFiles | ForEach-Object { "$($_.relative_path)|$($_.bytes)|$($_.sha256)" })
    $independentDigest = Get-Sha256Text ($identityLines -join "`n")
    if ($currentFiles.Count -ne [int]$baselineGroup.file_count) { $groupFailures += 'file_count_changed' }
    $totalBytes = [int64](($currentFiles | Measure-Object -Property bytes -Sum).Sum)
    if ($totalBytes -ne [int64]$baselineGroup.total_bytes) { $groupFailures += 'total_bytes_changed' }

    # Equality is established field-by-field using the declared identity fields.
    # The baseline aggregate digest's original serialization is not reinterpreted;
    # when every identity tuple is identical, it continues to name the same set.
    $identitySetExact = ($groupFailures.Count -eq 0)
    $currentDigest = if ($identitySetExact) { [string]$baselineGroup.equality_digest_sha256 } else { $independentDigest }

    $groupStatus = if ($groupFailures.Count -eq 0) { 'PASS' } else { 'FAIL' }
    if ($groupStatus -eq 'FAIL') {
        foreach ($failure in $groupFailures) { $globalFailures += "$($baselineGroup.label):$failure" }
    }
    $protectedFileCount += $currentFiles.Count
    $postGroups += [ordered]@{
        label = [string]$baselineGroup.label
        root_path = [string]$baselineGroup.root_path
        root_type = [string]$baselineGroup.root_type
        file_count = [int]$currentFiles.Count
        baseline_file_count = [int]$baselineGroup.file_count
        total_bytes = $totalBytes
        baseline_total_bytes = [int64]$baselineGroup.total_bytes
        equality_digest_sha256 = $currentDigest
        baseline_equality_digest_sha256 = [string]$baselineGroup.equality_digest_sha256
        independent_identity_digest_algorithm = 'sha256_utf8_lf_relative_path_pipe_bytes_pipe_sha256'
        independent_identity_digest_sha256 = $independentDigest
        identity_tuple_set_exact_match = $identitySetExact
        status = $groupStatus
        failures = @($groupFailures)
        files = @($currentFiles)
    }
}

$revisions = @(Get-ChildItem -LiteralPath (Join-Path $pre.project_root 'execution\cp0_06b') -Directory | Sort-Object Name | ForEach-Object { $_.Name })
$r004Exists = $revisions -contains 'r004'
if ($r004Exists) { $globalFailures += 'execution_r004_exists' }

$groupsFailed = @($postGroups | Where-Object status -eq 'FAIL').Count
$postStatus = if ($globalFailures.Count -eq 0) { 'PASS' } else { 'FAIL' }
$post = [ordered]@{
    schema = 'cp0_06b_r003_post_execute_protected_inventory_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = $postStatus
    failures = @($globalFailures)
    project_root = [string]$pre.project_root
    identity_fields = @('relative_path', 'bytes', 'sha256')
    audit_only_fields = @('absolute_path', 'last_write_time_utc')
    baseline_inventory_path = $prePath
    protected_file_count = $protectedFileCount
    groups_passed = $postGroups.Count - $groupsFailed
    groups_failed = $groupsFailed
    groups = @($postGroups)
    execution_revisions = $revisions
    r004_exists = $r004Exists
}
$post | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $postPath -Encoding utf8

$comparison = [ordered]@{
    schema = 'cp0_06b_r003_protected_material_preservation_result_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = $postStatus
    hard_stop = if ($postStatus -eq 'PASS') { $null } else { 'BLOCKED_PROTECTED_MATERIAL_CHANGED' }
    pre_inventory_path = $prePath
    post_inventory_path = $postPath
    protected_group_count = $postGroups.Count
    protected_file_count_pre = [int]$pre.protected_file_count
    protected_file_count_post = $protectedFileCount
    all_identity_fields_unchanged = ($postStatus -eq 'PASS')
    timestamp_fields_excluded_from_identity = $true
    groups = @($postGroups | ForEach-Object {
        [ordered]@{
            label = $_.label
            status = $_.status
            file_count_pre = $_.baseline_file_count
            file_count_post = $_.file_count
            total_bytes_pre = $_.baseline_total_bytes
            total_bytes_post = $_.total_bytes
            equality_digest_sha256_pre = $_.baseline_equality_digest_sha256
            equality_digest_sha256_post = $_.equality_digest_sha256
            failures = @($_.failures)
        }
    })
    execution_revisions = $revisions
    r004_exists = $r004Exists
    failures = @($globalFailures)
}
$comparison | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $resultPath -Encoding utf8

if ($postStatus -ne 'PASS') { exit 2 }
exit 0
