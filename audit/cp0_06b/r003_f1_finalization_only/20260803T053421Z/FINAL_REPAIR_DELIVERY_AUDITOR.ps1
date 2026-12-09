$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$project = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$r003 = Join-Path $project 'execution\cp0_06b\r003'
$repair = Join-Path $project 'execution\cp0_06b\finalization_repairs\r003-f1'
$audit = $PSScriptRoot
$resultPath = Join-Path $audit 'FINAL_REPAIR_DELIVERY_VALIDATION.json'
$failures = @()
$hashCache = @{}

function Add-Failure([string]$Message) { $script:failures += $Message }
function Get-Sha256([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    if (-not $hashCache.ContainsKey($full)) {
        $hashCache[$full] = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    return $hashCache[$full]
}
function Get-TextSha256([string]$Text) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($algorithm.ComputeHash([Text.Encoding]::UTF8.GetBytes($Text)))).Replace('-', '').ToLowerInvariant() }
    finally { $algorithm.Dispose() }
}
function Test-Equal([string]$Name, $Actual, $Expected) {
    if ($Actual -cne $Expected) { Add-Failure "$Name expected=$Expected observed=$Actual" }
}
function Get-OrdinalFiles([string]$Root) {
    $prefix = [IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $rows = @(Get-ChildItem -LiteralPath $Root -Recurse -Force -File | ForEach-Object {
        [pscustomobject]@{ File=$_; Relative=$_.FullName.Substring($prefix.Length).Replace('\','/') }
    })
    [Array]::Sort($rows, [System.Comparison[object]]{param($a,$b)[StringComparer]::Ordinal.Compare([string]$a.Relative,[string]$b.Relative)})
    return $rows
}
function Test-Sidecar([string]$Target) {
    $sidecar = "$Target.sha256"
    if (-not (Test-Path -LiteralPath $sidecar -PathType Leaf)) { Add-Failure "sidecar_missing:$sidecar"; return $false }
    $bytes = [IO.File]::ReadAllBytes($sidecar)
    $text = [Text.Encoding]::ASCII.GetString($bytes)
    $leaf = Split-Path -Leaf $Target
    if ($text -notmatch "^([0-9a-f]{64})  $([regex]::Escape($leaf))`n$") { Add-Failure "sidecar_format:$sidecar"; return $false }
    if ($Matches[1] -cne (Get-Sha256 $Target)) { Add-Failure "sidecar_hash:$sidecar"; return $false }
    return $true
}
function Test-ZipAgainstTree([string]$ZipPath,[string]$Tree,[string]$TopRoot,[string]$Label) {
    $treeFiles = @(Get-OrdinalFiles $Tree)
    $expectedNames = @($treeFiles | ForEach-Object { "$TopRoot/$($_.Relative)" })
    $archive = [IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        $names = @($archive.Entries | ForEach-Object FullName)
        if ($names.Count -ne $treeFiles.Count) { Add-Failure "${Label}:member_count" }
        if (@($names|Select-Object -Unique).Count -ne $names.Count) { Add-Failure "${Label}:duplicates" }
        $roots = @($names|ForEach-Object{($_ -split '/')[0]}|Select-Object -Unique)
        if ($roots.Count -ne 1 -or $roots[0] -cne $TopRoot) { Add-Failure "${Label}:top_root" }
        [string[]]$sorted = @($names); [Array]::Sort($sorted,[StringComparer]::Ordinal)
        for($i=0;$i -lt $names.Count;$i++) {
            if($names[$i] -cne $sorted[$i]) { Add-Failure "${Label}:ordinal_order"; break }
        }
        for($i=0;$i -lt [Math]::Min($archive.Entries.Count,$treeFiles.Count);$i++) {
            $entry=$archive.Entries[$i]
            if($entry.FullName -cne $expectedNames[$i]) { Add-Failure "${Label}:member_mapping:$i" }
            if($entry.FullName.EndsWith('/') -or $entry.FullName.StartsWith('/') -or $entry.FullName.Contains('\') -or $entry.FullName -match '(^|/)\.\.(/|$)') { Add-Failure "${Label}:unsafe_member:$i" }
            if($entry.LastWriteTime.Year -ne 1980 -or $entry.LastWriteTime.Month -ne 1 -or $entry.LastWriteTime.Day -ne 1 -or $entry.LastWriteTime.Hour -ne 0 -or $entry.LastWriteTime.Minute -ne 0 -or $entry.LastWriteTime.Second -ne 0) { Add-Failure "${Label}:timestamp:$i" }
            $mode=($entry.ExternalAttributes -shr 16)-band 0xFFFF
            if($mode -ne 0x81A4) { Add-Failure "${Label}:permissions:$i" }
            $stream=$entry.Open()
            try {$algorithm=[Security.Cryptography.SHA256]::Create();try{$entryHash=([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','').ToLowerInvariant()}finally{$algorithm.Dispose()}}finally{$stream.Dispose()}
            if($entryHash -cne (Get-Sha256 $treeFiles[$i].File.FullName)) { Add-Failure "${Label}:content:$i" }
        }
    } finally { $archive.Dispose() }
    return [ordered]@{zip_path=$ZipPath;zip_bytes=[int64](Get-Item -LiteralPath $ZipPath).Length;zip_sha256=Get-Sha256 $ZipPath;member_count=$names.Count;tree_file_count=$treeFiles.Count;one_top_level_root=($roots.Count-eq1-and$roots[0]-ceq$TopRoot);strict_ordinal_order=($failures-notcontains"${Label}:ordinal_order");crc_and_content_validation=(@($failures|Where-Object{$_-like"${Label}:*"}).Count-eq0)}
}

$pre = Get-Content -LiteralPath (Join-Path $repair 'control\PRE_REPAIR_PROTECTED_MATERIAL_INVENTORY.json') -Raw | ConvertFrom-Json
$protectedFailuresBefore = $failures.Count
$unique = @{}
foreach($group in $pre.groups) {
    $preBy=@{};foreach($row in $group.files){$preBy[[string]$row.relative_path]=$row}
    $postBy=@{}
    if(([string]$group.root_type).StartsWith('directory')) {
        $prefix=[IO.Path]::GetFullPath($group.root_path).TrimEnd('\')+'\'
        foreach($file in Get-ChildItem -LiteralPath $group.root_path -Recurse -Force -File){$rel=$file.FullName.Substring($prefix.Length).Replace('\','/');$postBy[$rel]=$file}
    } else {
        foreach($row in $group.files){if(Test-Path -LiteralPath $row.absolute_path -PathType Leaf){$postBy[[string]$row.relative_path]=Get-Item -LiteralPath $row.absolute_path}}
    }
    foreach($rel in $preBy.Keys){if(-not$postBy.ContainsKey($rel)){Add-Failure "protected:$($group.label):missing:$rel";continue};$file=$postBy[$rel];$hash=Get-Sha256 $file.FullName;$unique[$file.FullName]=$true;if([int64]$file.Length-ne[int64]$preBy[$rel].bytes-or$hash-cne[string]$preBy[$rel].sha256){Add-Failure "protected:$($group.label):identity:$rel"}}
    foreach($rel in $postBy.Keys){if(-not$preBy.ContainsKey($rel)){Add-Failure "protected:$($group.label):unexpected:$rel"}}
}
$protectedPass=($failures.Count-eq$protectedFailuresBefore)

$r003Rows=@(Get-OrdinalFiles $r003)
$r003Identity=@();$r003Bytes=[int64]0
foreach($row in $r003Rows){$r003Bytes+=[int64]$row.File.Length;$r003Identity+='{"bytes":'+$row.File.Length+',"relative_path":"'+$row.Relative+'","sha256":"'+(Get-Sha256 $row.File.FullName)+'"}'}
$r003Digest=Get-TextSha256 ('['+($r003Identity-join',')+']')
Test-Equal 'r003_file_count' $r003Rows.Count 326
Test-Equal 'r003_total_bytes' $r003Bytes 6418439660
Test-Equal 'r003_inventory_sha256' $r003Digest '17967c6a75b47319f34edc0354721906aeecc56c9a436e388bca57f53877f727'
if(Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r004')){Add-Failure 'r004_exists'}

$requiredControls=@('FINALIZATION_REPAIR_STARTED.json','SOURCE_R003_BASELINE_VERIFICATION.json','SOURCE_RETURN_PACKAGE_VERIFICATION.json','FIVE_FILE_CLASSIFICATION.json','FINALIZATION_CONTRACT_CORRECTION.json','STAGING_BYTE_IDENTITY_RESULT.json','CORRECTED_RETURN_ZIP_VALIDATION.json','PROTECTED_SOURCE_PRESERVATION_RESULT.json','FINALIZATION_REPAIR_STATUS.json')
foreach($name in $requiredControls){if(-not(Test-Path -LiteralPath (Join-Path $repair "control\$name") -PathType Leaf)){Add-Failure "required_control_missing:$name"}}
$requiredReports=@('FINALIZATION_DEFECT_SCOPE_REPORT.md','FIVE_FILE_CLASSIFICATION_REPORT.md','SOURCE_R003_IMMUTABILITY_REPORT.md','SOURCE_RETURN_PACKAGE_CLOSURE_REPORT.md','CORRECTED_CONTRACT_REPORT.md','CORRECTED_ZIP_STRUCTURE_REPORT.md','DETERMINISTIC_REPACKAGING_REPORT.md','FINALIZATION_REPAIR_REVIEW_SUMMARY.md')
foreach($name in $requiredReports){if(-not(Test-Path -LiteralPath (Join-Path $repair "reports\$name") -PathType Leaf)){Add-Failure "required_report_missing:$name"}}
$status=Get-Content -LiteralPath (Join-Path $repair 'control\FINALIZATION_REPAIR_STATUS.json') -Raw|ConvertFrom-Json
Test-Equal 'final_status' $status.status 'CP0-06B_R003_F1_FINALIZATION_REMEDIATED_PENDING_CHAT_REVIEW'
foreach($field in @('source_r003_immutable','run_a_unchanged','run_b_unchanged','comparison_unchanged','control_unchanged','original_return_package_unchanged','original_builtin_zip_unchanged','corrected_zip_created','corrected_zip_one_top_level_root','corrected_zip_ordinal_order')){Test-Equal "status_true:$field" $status.$field $true}
foreach($field in @('downstream_authorization','cp0_06b_accepted','cp0_06_frozen','wrapper_invoked','discovery_rerun','preflight_rerun','execute_rerun','materializer_ran','r004_created')){Test-Equal "status_false:$field" $status.$field $false}

$staging=Join-Path $repair 'staging\CP0-06B_r003_Return_To_Chat_r003-f1'
$sourceReturn=Join-Path $r003 'return_to_chat'
$stageFiles=@(Get-OrdinalFiles $staging);$sourceFiles=@(Get-OrdinalFiles $sourceReturn)
Test-Equal 'staging_file_count' $stageFiles.Count 170
Test-Equal 'staging_total_bytes' ([int64](($stageFiles.File|Measure-Object Length -Sum).Sum)) 235680029
for($i=0;$i-lt$stageFiles.Count;$i++){if($stageFiles[$i].Relative-cne$sourceFiles[$i].Relative-or$stageFiles[$i].File.Length-ne$sourceFiles[$i].File.Length-or(Get-Sha256 $stageFiles[$i].File.FullName)-cne(Get-Sha256 $sourceFiles[$i].File.FullName)){Add-Failure "staging_source_identity:$i"}}

$correctedZip=Join-Path $repair 'CP0-06B_r003_Return_To_Chat_r003-f1.zip'
$correctedZipResult=Test-ZipAgainstTree $correctedZip $staging 'CP0-06B_r003_Return_To_Chat_r003-f1' 'corrected_zip'
$correctedSidecarPass=Test-Sidecar $correctedZip
$correctedValidation=Get-Content -LiteralPath (Join-Path $repair 'control\CORRECTED_RETURN_ZIP_VALIDATION.json') -Raw|ConvertFrom-Json
Test-Equal 'corrected_validation_status' $correctedValidation.status 'PASS'
Test-Equal 'corrected_member_count' $correctedZipResult.member_count 170
Test-Equal 'corrected_manifest_entries' $correctedValidation.package_manifest_entry_count 166
Test-Equal 'corrected_sha256sums_entries' $correctedValidation.sha256sums_entry_count 168
Test-Equal 'corrected_implementation_files' $correctedValidation.implementation_file_count 45
Test-Equal 'corrected_three_build_count' @($correctedValidation.builds).Count 3
if(@($correctedValidation.builds.sha256|Select-Object -Unique).Count-ne1-or@($correctedValidation.builds.bytes|Select-Object -Unique).Count-ne1){Add-Failure 'corrected_three_build_identity'}
if(Get-ChildItem -LiteralPath $repair -Recurse -Force|Where-Object{$_.Name-like'*.build1.zip'-or$_.Name-like'*.build2.zip'}){Add-Failure 'rehearsal_zip_remained'}
if(Get-ChildItem -LiteralPath $repair -Recurse -Force|Where-Object{$_.Name-eq'__pycache__'-or$_.Name-like'*.pyc'-or$_.Name-like'*_working.sqlite3'}){Add-Failure 'repair_prohibited_temporary'}

$repairControls=@('REPAIR_PACKAGE_MANIFEST.json','REPAIR_PACKAGE_MANIFEST.json.sha256','REPAIR_SHA256SUMS.txt','REPAIR_SHA256SUMS.txt.sha256')
foreach($name in $repairControls){if(-not(Test-Path -LiteralPath (Join-Path $repair $name)-PathType Leaf)){Add-Failure "repair_control_missing:$name"}}
$repairFiles=@(Get-OrdinalFiles $repair);$repairMap=@{};foreach($row in $repairFiles){$repairMap[$row.Relative]=$row}
$manifestPath=Join-Path $repair 'REPAIR_PACKAGE_MANIFEST.json';$manifest=Get-Content -LiteralPath $manifestPath -Raw|ConvertFrom-Json
$payload=@($repairFiles|Where-Object{$_.Relative-notin$repairControls});Test-Equal 'repair_manifest_entry_count' $manifest.entry_count $payload.Count
for($i=0;$i-lt$payload.Count;$i++){$entry=$manifest.entries[$i];if($entry.path-cne$payload[$i].Relative-or[int64]$entry.bytes-ne[int64]$payload[$i].File.Length-or$entry.sha256-cne(Get-Sha256 $payload[$i].File.FullName)){Add-Failure "repair_manifest_entry:$i"}}
$null=Test-Sidecar $manifestPath
$sumsPath=Join-Path $repair 'REPAIR_SHA256SUMS.txt';$sumLines=@([IO.File]::ReadAllLines($sumsPath)|Where-Object{$_-ne''});$sumFiles=@($repairFiles|Where-Object{$_.Relative-notin@('REPAIR_SHA256SUMS.txt','REPAIR_SHA256SUMS.txt.sha256')});Test-Equal 'repair_sha256sums_count' $sumLines.Count $sumFiles.Count
for($i=0;$i-lt$sumFiles.Count;$i++){if($sumLines[$i]-notmatch'^([0-9a-f]{64})  (.+)$'-or$Matches[2]-cne$sumFiles[$i].Relative-or$Matches[1]-cne(Get-Sha256 $sumFiles[$i].File.FullName)){Add-Failure "repair_sha256sums_entry:$i"}}
$null=Test-Sidecar $sumsPath

$externalResult=Get-Content -LiteralPath (Join-Path $audit 'EXTERNAL_REPAIR_EVIDENCE_VALIDATION.json') -Raw|ConvertFrom-Json
Test-Equal 'external_builder_status' $externalResult.status 'PASS'
$externalZip=[string]$externalResult.zip_path;$externalStage=[string]$externalResult.stage_path
$externalZipResult=Test-ZipAgainstTree $externalZip $externalStage (Split-Path -Leaf $externalStage) 'external_zip'
$externalSidecarPass=Test-Sidecar $externalZip
Test-Equal 'external_three_build_count' @($externalResult.builds).Count 3
if(@($externalResult.builds.sha256|Select-Object -Unique).Count-ne1-or@($externalResult.builds.bytes|Select-Object -Unique).Count-ne1){Add-Failure 'external_three_build_identity'}
$summary=[IO.File]::ReadAllText($externalResult.summary_path)
for($i=1;$i-le38;$i++){if($summary-notmatch"(?m)^$i\."){Add-Failure "summary_field_missing:$i"}}
if($summary-notmatch'CP0-06B_R003_F1_FINALIZATION_REMEDIATED_PENDING_CHAT_REVIEW'){Add-Failure 'summary_status'}
$externalFiles=@(Get-OrdinalFiles $externalStage)
foreach($name in $requiredControls){if(-not($externalFiles.Relative-contains"control/$name")){Add-Failure "external_control_missing:$name"}}
foreach($name in $requiredReports){if(-not($externalFiles.Relative-contains"reports/$name")){Add-Failure "external_report_missing:$name"}}
foreach($name in @('REPAIR_PACKAGE_MANIFEST.json','REPAIR_PACKAGE_MANIFEST.json.sha256','REPAIR_SHA256SUMS.txt','REPAIR_SHA256SUMS.txt.sha256','CP0-06B_r003_Return_To_Chat_r003-f1.zip','CP0-06B_r003_Return_To_Chat_r003-f1.zip.sha256','tools/build_corrected_return_package.py')){if(-not($externalFiles.Relative-contains$name)){Add-Failure "external_required_missing:$name"}}
if($externalFiles.Relative|Where-Object{$_-match'(^|/)(canonical_documents|source_occurrence_ledger|document_lineage_ledger)\.jsonl$'}){Add-Failure 'external_prohibited_corpus'}

$builderPath=Join-Path $repair 'tools\build_corrected_return_package.py';$builderText=[IO.File]::ReadAllText($builderPath)
foreach($term in @('cp0_06b_cli.py','cp0_06b_materialize.py','cp0_06b_discovery.py','cp0_06b_layer1_adapter.py','run_cp0_06b.ps1')){if($builderText.Contains($term)){Add-Failure "builder_prohibited_reference:$term"}}

$finalStatus=if($failures.Count-eq0){'PASS'}else{'FAIL'}
$result=[ordered]@{schema='cp0_06b_r003_f1_final_repair_delivery_validation_v1';captured_utc=[DateTime]::UtcNow.ToString('o');status=$finalStatus;failures=@($failures);repair_root=$repair;source_r003=[ordered]@{path=$r003;file_count=$r003Rows.Count;total_bytes=$r003Bytes;inventory_sha256=$r003Digest;unchanged=($r003Digest-ceq'17967c6a75b47319f34edc0354721906aeecc56c9a436e388bca57f53877f727')};protected_material=[ordered]@{status=if($protectedPass){'PASS'}else{'FAIL'};unique_files_rehashed=$unique.Count};staging=[ordered]@{path=$staging;file_count=$stageFiles.Count;total_bytes=[int64](($stageFiles.File|Measure-Object Length -Sum).Sum);source_byte_identity=(@($failures|Where-Object{$_-like'staging_source_identity:*'}).Count-eq0)};corrected_zip=$correctedZipResult;corrected_zip_sidecar=$correctedSidecarPass;corrected_three_builds_byte_identical=(@($correctedValidation.builds.sha256|Select-Object -Unique).Count-eq1);repair_manifest_entry_count=$manifest.entry_count;repair_sha256sums_entry_count=$sumLines.Count;external_zip=$externalZipResult;external_zip_sidecar=$externalSidecarPass;external_three_builds_byte_identical=(@($externalResult.builds.sha256|Select-Object -Unique).Count-eq1);external_summary_path=[string]$externalResult.summary_path;required_summary_fields_present=(@($failures|Where-Object{$_-like'summary_field_missing:*'}).Count-eq0);wrapper_invoked=$false;discovery_rerun=$false;preflight_rerun=$false;execute_rerun=$false;materializer_ran=$false;r004_absent=(-not(Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r004')));downstream_authorization=$false;final_governance_status=[string]$status.status}
$result|ConvertTo-Json -Depth 10|Set-Content -LiteralPath $resultPath -Encoding utf8
$result|ConvertTo-Json -Depth 6
if($finalStatus-ne'PASS'){exit 2}
