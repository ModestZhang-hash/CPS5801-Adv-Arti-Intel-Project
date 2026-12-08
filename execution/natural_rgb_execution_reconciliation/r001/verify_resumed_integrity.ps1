Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ExecutionRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence\execution\natural_rgb_execution_reconciliation\r001'
$prePath = Join-Path $ExecutionRoot 'PRE_PROTECTED_FILE_INVENTORY.json'
$oldPostPath = Join-Path $ExecutionRoot 'POST_PROTECTED_FILE_INVENTORY.json'
$oldComparisonPath = Join-Path $ExecutionRoot 'PROTECTED_FILE_COMPARISON.json'
$newPostPath = Join-Path $ExecutionRoot 'RESUME_POST_PROTECTED_FILE_INVENTORY.json'
$newComparisonPath = Join-Path $ExecutionRoot 'CORRECTED_PROTECTED_FILE_COMPARISON.json'
$diagnosticPath = Join-Path $ExecutionRoot 'TIMESTAMP_COMPARISON_DIAGNOSIS.json'
foreach ($path in @($newPostPath, $newComparisonPath, $diagnosticPath)) {
    if (Test-Path -LiteralPath $path) { throw "APPEND_ONLY_COLLISION:$path" }
}
$expectedEvidence = @{
    $prePath = '849bdde31310663f0214f1b49e8a68c71c043257b31aad0eb84b5971457021ce'
    $oldPostPath = '3b0646e8471b87e20ba3caff11419366d8c3df66a2122b62f2f8ba97ac946409'
    $oldComparisonPath = '3233b801d2b842bb49df77ed70437958f4e3929302c84273eed808e1840eea7e'
}
foreach ($path in $expectedEvidence.Keys) {
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $expectedEvidence[$path]) {
        throw "ORIGINAL_EVIDENCE_DRIFT:$path"
    }
}
$pre = Get-Content -LiteralPath $prePath -Raw | ConvertFrom-Json -DateKind String
$oldPost = Get-Content -LiteralPath $oldPostPath -Raw | ConvertFrom-Json -DateKind String
$byPath = @{}
foreach ($record in $pre.files) { $byPath[$record.path] = $record }
$historicalDifferences = @($oldPost.files | Where-Object {
    $a = $byPath[$_.path]
    $a.sha256 -cne $_.sha256 -or $a.byte_count -ne $_.byte_count -or $a.modified_utc -cne $_.modified_utc
})
if ($historicalDifferences.Count) { throw 'ACTUAL_HISTORICAL_DRIFT' }
$postRecords = [Collections.Generic.List[object]]::new()
$differences = [Collections.Generic.List[object]]::new()
$missing = [Collections.Generic.List[string]]::new()
$index = 0
foreach ($record in $pre.files) {
    $index++
    if (-not (Test-Path -LiteralPath $record.path -PathType Leaf)) {
        $missing.Add($record.path)
        continue
    }
    $before = Get-Item -LiteralPath $record.path -Force
    $size = $before.Length
    $mtime = $before.LastWriteTimeUtc.ToString('o')
    $hash = (Get-FileHash -LiteralPath $record.path -Algorithm SHA256).Hash.ToLowerInvariant()
    $after = Get-Item -LiteralPath $record.path -Force
    $postRecords.Add([ordered]@{root=$record.root;path=$record.path;byte_count=$size;modified_utc=$mtime;sha256=$hash})
    if ($hash -cne $record.sha256 -or $size -ne $record.byte_count -or $mtime -cne $record.modified_utc -or $after.Length -ne $size -or $after.LastWriteTimeUtc.ToString('o') -cne $mtime) {
        $differences.Add([ordered]@{path=$record.path;expected_sha256=$record.sha256;actual_sha256=$hash;expected_modified_utc=$record.modified_utc;actual_modified_utc=$mtime;expected_size=$record.byte_count;actual_size=$size})
    }
    if (($index % 5000) -eq 0) { Write-Output "RESUME_HASH_PROGRESS $index/$($pre.file_count)" }
}
$added = [Collections.Generic.List[string]]::new()
foreach ($root in $pre.protected_roots) {
    foreach ($file in Get-ChildItem -LiteralPath $root.path -Recurse -File -Force) {
        $excluded = $false
        foreach ($authorized in $pre.authorized_new_roots) {
            if ($file.FullName.StartsWith($authorized + '\', [StringComparison]::OrdinalIgnoreCase)) { $excluded = $true; break }
        }
        if (-not $excluded -and -not $byPath.ContainsKey($file.FullName)) { $added.Add($file.FullName) }
    }
}
$post = [ordered]@{schema='natural_rgb_execution_reconciliation_protected_inventory_v1';inventory_kind='RESUME_POST';captured_utc=[DateTime]::UtcNow.ToString('o');protected_roots=$pre.protected_roots;authorized_new_roots=$pre.authorized_new_roots;file_count=$postRecords.Count;files=$postRecords.ToArray()}
$comparison = [ordered]@{schema='natural_rgb_execution_reconciliation_protected_comparison_v1';status=if($differences.Count -eq 0 -and $missing.Count -eq 0 -and $added.Count -eq 0){'PASS'}else{'BLOCKED_FROZEN_IDENTITY_MISMATCH'};supersedes_interpretation_only=$oldComparisonPath;original_evidence_preserved=$true;parser_correction='ConvertFrom-Json -DateKind String';historical_actual_difference_count=$historicalDifferences.Count;pre_record_count=$pre.file_count;post_record_count=$postRecords.Count;changed_count=$differences.Count;missing_count=$missing.Count;added_outside_authorized_roots_count=$added.Count;changed=$differences.ToArray();missing=$missing.ToArray();added_outside_authorized_roots=$added.ToArray();original_evidence_sha256=$expectedEvidence;compared_utc=[DateTime]::UtcNow.ToString('o')}
$diagnosis = [ordered]@{schema='timestamp_comparison_diagnosis_v1';root_cause='PowerShell 7.6.4 ConvertFrom-Json automatically parsed ISO strings into DateTime; [string] emitted a culture-formatted display value, falsely differing from the live ISO string.';old_reported_changed_count=54541;actual_historical_hash_mismatch_count=0;actual_historical_size_mismatch_count=0;actual_historical_timestamp_mismatch_count=0;red_regression='Default conversion failed exact literal round-trip';green_regression='DateKind String preserved exact literal and detected a 100ns timestamp change';original_evidence_preserved=$true;repair_scope='New correction records only; no source or original evidence rewritten'}
$utf8 = [Text.UTF8Encoding]::new($false)
foreach ($entry in @(@($newPostPath,$post),@($newComparisonPath,$comparison),@($diagnosticPath,$diagnosis))) {
    [IO.File]::WriteAllText($entry[0], (($entry[1] | ConvertTo-Json -Depth 12 -Compress) + "`n"), $utf8)
}
[ordered]@{status=$comparison.status;pre_count=$pre.file_count;post_count=$postRecords.Count;changed=$differences.Count;missing=$missing.Count;added=$added.Count;historical_actual_differences=$historicalDifferences.Count;original_evidence_preserved=$true} | ConvertTo-Json
if ($comparison.status -ne 'PASS') { exit 2 }
