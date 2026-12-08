Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$executionRoot = Join-Path $projectRoot 'execution\cp0_20\full_preflight\r001'
$prePath = Join-Path $executionRoot 'control\PRE_PROTECTED_FILE_INVENTORY.json'
$postPath = Join-Path $executionRoot 'control\POST_PROTECTED_FILE_INVENTORY.json'
$comparisonPath = Join-Path $executionRoot 'control\PROTECTED_FILE_COMPARISON.json'
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Get-Sha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Write-CanonicalJson([string]$Path, $Value) {
    $bytes = $utf8.GetBytes((($Value | ConvertTo-Json -Depth 30 -Compress) + "`n"))
    [IO.File]::WriteAllBytes($Path, $bytes)
    $hash = Get-Sha256 $Path
    [IO.File]::WriteAllText(($Path + '.sha256'), ($hash + '  ' + [IO.Path]::GetFileName($Path) + "`n"), $utf8)
}

$pre = Get-Content -LiteralPath $prePath -Raw | ConvertFrom-Json
$authorized = @($pre.authorized_new_roots | ForEach-Object { [IO.Path]::GetFullPath([string]$_).TrimEnd('\') })
$postFiles = New-Object Collections.Generic.List[object]
$changed = New-Object Collections.Generic.List[object]
$missing = New-Object Collections.Generic.List[object]
$preSet = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)

$index = 0
foreach ($record in @($pre.files)) {
    $index++
    $path = [string]$record.path
    [void]$preSet.Add($path)
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        $missing.Add([ordered]@{ path = $path; expected_sha256 = [string]$record.sha256 })
        continue
    }
    $item = Get-Item -LiteralPath $path -Force
    $hash = Get-Sha256 $path
    $postFiles.Add([ordered]@{
        root = [string]$record.root
        path = $path
        byte_count = [int64]$item.Length
        sha256 = $hash
    })
    if ([int64]$item.Length -ne [int64]$record.byte_count -or $hash -ne [string]$record.sha256) {
        $changed.Add([ordered]@{
            path = $path
            pre_byte_count = [int64]$record.byte_count
            post_byte_count = [int64]$item.Length
            pre_sha256 = [string]$record.sha256
            post_sha256 = $hash
        })
    }
    if (($index % 5000) -eq 0) { Write-Output ("POST_HASH_PROGRESS {0}/{1}" -f $index, @($pre.files).Count) }
}

$added = New-Object Collections.Generic.List[object]
foreach ($rootRecord in @($pre.protected_roots)) {
    $root = [IO.Path]::GetFullPath([string]$rootRecord.path).TrimEnd('\')
    foreach ($file in @(Get-ChildItem -LiteralPath $root -Recurse -File -Force)) {
        $full = [IO.Path]::GetFullPath($file.FullName)
        $excluded = $false
        foreach ($newRoot in $authorized) {
            if ($full.Equals($newRoot, [StringComparison]::OrdinalIgnoreCase) -or $full.StartsWith($newRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
                $excluded = $true
                break
            }
        }
        if (-not $excluded -and -not $preSet.Contains($full)) {
            $added.Add([ordered]@{
                path = $full
                byte_count = [int64]$file.Length
                sha256 = Get-Sha256 $full
            })
        }
    }
}

$post = [ordered]@{
    schema = 'cp0_20_full_preflight_protected_file_inventory_v1'
    inventory_kind = 'POST'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    protected_roots = $pre.protected_roots
    authorized_new_roots = $pre.authorized_new_roots
    file_count = $postFiles.Count
    files = $postFiles.ToArray()
}
$comparison = [ordered]@{
    schema = 'cp0_20_full_preflight_protected_file_comparison_v1'
    compared_utc = [DateTime]::UtcNow.ToString('o')
    pre_inventory_sha256 = Get-Sha256 $prePath
    pre_record_count = @($pre.files).Count
    post_record_count = $postFiles.Count
    changed_count = $changed.Count
    missing_count = $missing.Count
    added_outside_authorized_roots_count = $added.Count
    protected_upstream_mutation = ($changed.Count -ne 0 -or $missing.Count -ne 0 -or $added.Count -ne 0)
    status = if ($changed.Count -eq 0 -and $missing.Count -eq 0 -and $added.Count -eq 0) { 'PASS' } else { 'BLOCKED_PROTECTED_UPSTREAM_MUTATION' }
    changed = $changed.ToArray()
    missing = $missing.ToArray()
    added_outside_authorized_roots = $added.ToArray()
}

Write-CanonicalJson $postPath $post
Write-CanonicalJson $comparisonPath $comparison
Write-Output ($comparison | ConvertTo-Json -Compress)
if ($comparison.status -ne 'PASS') { exit 2 }
