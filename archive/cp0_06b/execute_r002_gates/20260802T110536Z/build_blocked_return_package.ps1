$ErrorActionPreference='Stop';Set-StrictMode -Version Latest
$project='D:\WKU_CIS\Advanced Artificial Intelligence';$gate=Join-Path $project 'archive\cp0_06b\execute_r002_gates\20260802T110536Z';$r002=Join-Path $project 'execution\cp0_06b\r002';$r2=Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2'
$baseName='CP0-06B_r002_Execute_Blocked_Return_To_Chat_20260802T111439Z';$stage=Join-Path $project ('archive\cp0_06b\return_to_chat_staging\'+$baseName);$zip=Join-Path $project ($baseName+'.zip');$side=$zip+'.sha256'
function Sha([string]$p){(Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()};function Hex([byte[]]$b){([BitConverter]::ToString($b)-replace '-','').ToLowerInvariant()};function W([string]$p,[string]$t){[IO.Directory]::CreateDirectory((Split-Path -Parent $p))|Out-Null;[IO.File]::WriteAllText($p,$t,[Text.UTF8Encoding]::new($false))};function J([string]$p,$o){W $p (($o|ConvertTo-Json -Depth 100)+"`n")};function Rel([string]$base,[string]$child){$b=[IO.Path]::GetFullPath($base).TrimEnd('\');$c=[IO.Path]::GetFullPath($child);if(-not $c.StartsWith($b+'\',[StringComparison]::OrdinalIgnoreCase)){throw "Outside base: $c"};$c.Substring($b.Length+1)}
if((Test-Path -LiteralPath $stage)-or(Test-Path -LiteralPath $zip)-or(Test-Path -LiteralPath $side)){throw 'Append-only blocked return target already exists'};[IO.Directory]::CreateDirectory($stage)|Out-Null
$copies=[Collections.Generic.List[object]]::new()
function CopyEvidence([string]$src,[string]$rel){$dst=Join-Path $stage $rel.Replace('/','\');[IO.Directory]::CreateDirectory((Split-Path -Parent $dst))|Out-Null;[IO.File]::Copy($src,$dst,$false);$h=Sha $src;if((Sha $dst)-ne $h){throw "Copy hash mismatch: $rel"};$copies.Add([ordered]@{source_path=$src;package_path=$rel.Replace('\','/');bytes=(Get-Item -LiteralPath $src).Length;sha256=$h;copy_verification='BYTE_IDENTICAL'})}

foreach($f in Get-ChildItem -LiteralPath $r002 -Recurse -File|Sort-Object FullName){CopyEvidence $f.FullName ('r002_snapshot/'+(Rel $r002 $f.FullName).Replace('\','/'))}
foreach($name in @('00_PRE_EXECUTE_GATE.json','01_EXECUTE_WRAPPER.stdout.txt','01_EXECUTE_WRAPPER.stderr.txt','01_EXECUTE_WRAPPER_INVOCATION.json','02_POST_EXECUTION_BLOCKED_INVENTORY.json','03_PROTECTED_PRE_POST_EXECUTE_EQUALITY.json','04_BLOCKED_ROOT_CAUSE_DIAGNOSIS.json','05_DOWNSTREAM_NON_EXECUTION_CONFIRMATION.json')){CopyEvidence (Join-Path $gate $name) ('audit/'+$name)}
foreach($name in @('scripts\run_cp0_06b.ps1','scripts\cp0_06b_cli.py','scripts\cp0_06b_core.py','scripts\cp0_06b_materialize.py','config\cp0_06b_policy.json','IMPLEMENTATION_BUNDLE_MANIFEST.json','PACKAGE_MANIFEST.json')){CopyEvidence (Join-Path $r2 $name) ('revision2_diagnostic_context/'+$name.Replace('\','/'))}

$status=[ordered]@{status_schema='cp0_06b_r002_execute_blocked_return_status_v1';status='CP0-06B_R002_EXECUTION_BLOCKED_PENDING_CHAT_REVIEW';execution_revision='r002';outer_hard_stop='BLOCKED_MATERIALIZATION_SUBPROCESS_FAILURE';inner_hard_stop='BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION';execute_invocation_count=1;execute_rerun_authorized=$false;r002_immutable_blocked_history=$true;downstream_authorization=$false;generated_utc=[DateTime]::UtcNow.ToString('o')};J (Join-Path $stage 'STATUS.json') $status
$readme=@'
CP0-06B r002 Execute — Blocked Return-to-Chat Evidence

Status: CP0-06B_R002_EXECUTION_BLOCKED_PENDING_CHAT_REVIEW
Outer Hard Stop: BLOCKED_MATERIALIZATION_SUBPROCESS_FAILURE
Inner Hard Stop: BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION
Exact inner message: missing keys ['dataset_id', 'payload_sha256', 'retrievable_payload', 'snapshot_role']

The single authorized Execute invocation wrote FORMAL_EXECUTION_STARTED.json, began Run A/rgbn,
and stopped during the first accepted real record's schema validation. No canonical Layer-2 record
was emitted. Run B and comparison were not started. The wrapper-generated success Return-to-Chat
package and TECHNICAL_EXECUTION_STATUS.json were not generated.

This external evidence archive contains a byte-identical snapshot of all files written in r002,
including the preserved partial _working.sqlite3, plus pre/post audit receipts and frozen Revision 2
diagnostic source context. It excludes the full accepted Layer-1 source bytes.

r002 is immutable blocked history. Execute must not be rerun. No repair or downstream action is authorized.
'@;W (Join-Path $stage 'README.txt') ($readme.Replace("`r`n","`n").TrimEnd()+"`n")
$summary=@'
CP0-06B r002 formal Execute was invoked exactly once and blocked before any canonical Layer-2 record was emitted.

Command: .\scripts\run_cp0_06b.ps1 -Execute
Start UTC: 2026-08-02T11:10:21.6665297Z
End UTC: 2026-08-02T11:10:22.2119875Z
Exit code: 2

Outer Hard Stop: BLOCKED_MATERIALIZATION_SUBPROCESS_FAILURE
Inner Hard Stop: BLOCKED_SCHEMA_DEVIATION_REQUIRES_CHAT_DECISION
Message: missing keys ['dataset_id', 'payload_sha256', 'retrievable_payload', 'snapshot_role']

Root cause classification: REVISION2_MATERIALIZER_REAL_INPUT_SCHEMA_COMPATIBILITY_DEFECT.
The frozen materializer requires the enriched five-field schema used by its synthetic fixtures,
but the accepted physical CP0-05 rgbn records have layer1_occurrence_key and text. The schema guard
blocked on the first Run A/rgbn record. No Layer-1 corruption or mutation was found.

Run A: BLOCKED_DURING_RGBN_SCHEMA_VALIDATION
Run B: NOT_STARTED
Comparison: NOT_STARTED
TECHNICAL_EXECUTION_STATUS.json: NOT GENERATED
Wrapper success Return-to-Chat ZIP: NOT GENERATED

Protected Revision 1, r001, Revision 2, CP0-05 artifacts, CP0-06A policies, the formal Python
environment, and the original eight r002 controls all remain byte-identical. r003 was not created.
Discovery and PreflightOnly were not rerun. Execute was not rerun. No network, dependency, chunking,
passage-ID, embedding, indexing, retrieval, question-selection, generator, or evaluator action occurred.

r002 is immutable blocked history. A remediation would require separate governing-Chat authorization
for a new append-only implementation package and a new execution revision; no repair is attempted here.
'@;W (Join-Path $stage 'EXECUTION_SUMMARY.txt') ($summary.Replace("`r`n","`n").TrimEnd()+"`n")
$copyReceipt=[ordered]@{receipt_schema='cp0_06b_r002_execute_blocked_source_copy_receipt_v1';generated_utc=[DateTime]::UtcNow.ToString('o');copy_count=$copies.Count;result='PASS';copies=$copies};J (Join-Path $stage 'SOURCE_COPY_RECEIPT.json') $copyReceipt

$excluded=@('PACKAGE_MANIFEST.json','PACKAGE_MANIFEST.json.sha256','SHA256SUMS.txt','SHA256SUMS.txt.sha256');$files=@(Get-ChildItem -LiteralPath $stage -Recurse -File|Where-Object{$excluded -notcontains $_.Name}|ForEach-Object{[ordered]@{path=(Rel $stage $_.FullName).Replace('\','/');bytes=[int64]$_.Length;sha256=Sha $_.FullName}}|Sort-Object{$_.path});$manifest=[ordered]@{manifest_schema='cp0_06b_r002_execute_blocked_return_package_manifest_v1';generated_utc=[DateTime]::UtcNow.ToString('o');status=$status.status;inventory_scope='all files except four self-referential controls';self_referential_control_files=$excluded;file_count=$files.Count;files=$files};$mp=Join-Path $stage 'PACKAGE_MANIFEST.json';J $mp $manifest;$mh=Sha $mp;W ($mp+'.sha256') "$mh  PACKAGE_MANIFEST.json`n"
$sumFiles=@(Get-ChildItem -LiteralPath $stage -Recurse -File|Where-Object{$_.Name -notin @('SHA256SUMS.txt','SHA256SUMS.txt.sha256')}|ForEach-Object{[ordered]@{path=(Rel $stage $_.FullName).Replace('\','/');sha256=Sha $_.FullName}}|Sort-Object{$_.path});$sp=Join-Path $stage 'SHA256SUMS.txt';W $sp ((($sumFiles|ForEach-Object{"$($_.sha256)  $($_.path)"})-join "`n")+"`n");$sh=Sha $sp;W ($sp+'.sha256') "$sh  SHA256SUMS.txt`n"

Add-Type -AssemblyName System.IO.Compression;$fs=[IO.File]::Open($zip,[IO.FileMode]::CreateNew);try{$za=[IO.Compression.ZipArchive]::new($fs,[IO.Compression.ZipArchiveMode]::Create,$false);try{foreach($f in Get-ChildItem -LiteralPath $stage -Recurse -File|Sort-Object{(Rel $stage $_.FullName).Replace('\','/')}){$rel=(Rel $stage $f.FullName).Replace('\','/');$e=$za.CreateEntry($rel,[IO.Compression.CompressionLevel]::Optimal);$e.LastWriteTime=[DateTimeOffset]::new(2020,1,1,0,0,0,[TimeSpan]::Zero);$i=[IO.File]::OpenRead($f.FullName);$o=$e.Open();try{$i.CopyTo($o)}finally{$o.Dispose();$i.Dispose()}}}finally{$za.Dispose()}}finally{$fs.Dispose()}
$zh=Sha $zip;W $side "$zh  $([IO.Path]::GetFileName($zip))`n"
$vs=[IO.File]::OpenRead($zip);try{$vz=[IO.Compression.ZipArchive]::new($vs,[IO.Compression.ZipArchiveMode]::Read,$false);try{$entries=@($vz.Entries);$names=@($entries|ForEach-Object FullName);if(@($names|Sort-Object -Unique).Count-ne$names.Count){throw'Duplicate ZIP names'};if(@($names|Where-Object{$_ -match '(^/|^[A-Za-z]:|(^|/)\.\.(/|$)|\\)'}).Count){throw'Unsafe ZIP name'};foreach($e in $entries){$p=Join-Path $stage $e.FullName.Replace('/','\');if(-not(Test-Path -LiteralPath $p -PathType Leaf)){throw"Missing staged member $($e.FullName)"};$s=$e.Open();$h=[Security.Cryptography.SHA256]::Create();try{$eh=Hex ($h.ComputeHash($s))}finally{$h.Dispose();$s.Dispose()};if($eh-ne(Sha $p)){throw"ZIP hash mismatch $($e.FullName)"}}}finally{$vz.Dispose()}}finally{$vs.Dispose()}
$vr=[ordered]@{receipt_schema='cp0_06b_r002_execute_blocked_return_verification_v1';verified_utc=[DateTime]::UtcNow.ToString('o');status=$status.status;zip_path=$zip;zip_sha256=$zh;sidecar_path=$side;sidecar_matches=((Get-Content -Raw -LiteralPath $side).StartsWith($zh));zip_opens=$true;member_count=$entries.Count;unique_safe_member_names=$true;member_hashes_match_staging=$true;copied_sources_byte_identical=$true;package_manifest_sha256=$mh;sha256sums_sha256=$sh;result='PASS'};J (Join-Path $gate '06_BLOCKED_RETURN_PACKAGE_VERIFICATION.json') $vr
[ordered]@{status=$status.status;zip_path=$zip;zip_sha256=$zh;sidecar_path=$side;member_count=$entries.Count;staging_path=$stage;verification_receipt=Join-Path $gate '06_BLOCKED_RETURN_PACKAGE_VERIFICATION.json'}|ConvertTo-Json -Depth 10
