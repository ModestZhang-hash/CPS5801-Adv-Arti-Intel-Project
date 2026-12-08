$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$project = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$gate = Join-Path $project 'archive\cp0_06b\execute_r002_gates\20260802T110536Z'
$r2 = Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2'
$r2Zip = $r2 + '.zip'
$r002 = Join-Path $project 'execution\cp0_06b\r002'
$pythonEnv = Join-Path $project 'CP0-04B_Local_Execution\CP0-04B_Codex_Handoff_Package\execution\.venv'
$python = Join-Path $pythonEnv 'Scripts\python.exe'
$cp005 = Join-Path $project 'execution\cp0_05b\finalization_repairs\r003-f1-c1\staging\artifacts'
$failures = [Collections.Generic.List[string]]::new()

function Sha([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Hex([byte[]]$Bytes) { ([BitConverter]::ToString($Bytes) -replace '-', '').ToLowerInvariant() }
function Check([bool]$Condition, [string]$Message) { if (-not $Condition) { $failures.Add($Message) } }
function WriteJson([string]$Path, $Object) { [IO.Directory]::CreateDirectory((Split-Path -Parent $Path)) | Out-Null; [IO.File]::WriteAllText($Path,(($Object|ConvertTo-Json -Depth 100)+"`n"),[Text.UTF8Encoding]::new($false)) }
function SidecarHash([string]$Path) { $t=(Get-Content -Raw -LiteralPath $Path).Trim(); if($t -match '^([0-9A-Fa-f]{64})\s+'){return $Matches[1].ToLowerInvariant()}; return '' }

function Inventory([string]$Root,[string]$Label) {
    $base=(Resolve-Path -LiteralPath $Root).Path.TrimEnd('\')
    $files=@(Get-ChildItem -LiteralPath $base -Recurse -File -Force | ForEach-Object {
        [ordered]@{path=$_.FullName.Substring($base.Length+1).Replace('\','/');bytes=[int64]$_.Length;sha256=Sha $_.FullName}
    } | Sort-Object {$_.path})
    $rows=@($files|ForEach-Object{"{0}|{1}|{2}"-f $_.path,$_.bytes,$_.sha256})
    $text=if($rows.Count){($rows-join "`n")+"`n"}else{''}
    $h=[Security.Cryptography.SHA256]::Create();try{$digest=Hex ($h.ComputeHash([Text.Encoding]::UTF8.GetBytes($text)))}finally{$h.Dispose()}
    [int64]$bytes=0;foreach($f in $files){$bytes += [int64]$f.bytes}
    [ordered]@{label=$Label;root=$base;file_count=$files.Count;total_bytes=$bytes;inventory_algorithm='sha256_utf8_sorted_relative_path_pipe_bytes_pipe_sha256_lf';inventory_sha256=$digest;files=$files}
}

$expectedR002=[ordered]@{
 'control/DISCOVERY_STATUS.json'=@(160,'26fa50c44f6b6fe9e9d92f7a97a5e9e6b17fe4a0523605b2e72ab31b96f477a3');
 'control/ENVIRONMENT_RECEIPT.json'=@(321,'f9bf4b32ae5f0c042143811ae3b715622360b53872c80a0c16fdfc7a4c5bcb1e');
 'control/IMPLEMENTATION_RECEIPT.json'=@(324,'b334d45a1a7bb4847399fccd746e3c4b8224d213dced37aff2043f2cf47a0883');
 'control/OUTPUT_CAPACITY_REPORT.json'=@(111,'c4bf15189d9ff53fdf366393b250fd6039763527683112c95127fabf7513e662');
 'control/PRE_EXECUTION_PROTECTED_INPUT_INVENTORY.json'=@(246111,'07e874a034ae30dec8c887c61f69fc14cf44519a15a28140c31c697688e47b58');
 'control/PREFLIGHT_STATUS.json'=@(153,'cdcc1189bc7989ced9ed490a083da87a9a676722b3974b4c1ff0e0467c6510bf');
 'control/RESOLVED_INPUT_ARTIFACT_REGISTRY.json'=@(246111,'07e874a034ae30dec8c887c61f69fc14cf44519a15a28140c31c697688e47b58');
 'control/SYNTHETIC_TEST_REPORT.json'=@(94,'03c5ca7650352421fa850a1def65deb45c5dee498883d6803481cfedd7e7e6d5')
}

$revisions=@(Get-ChildItem -LiteralPath (Join-Path $project 'execution\cp0_06b') -Directory|Where-Object Name -Match '^r\d{3}$'|Sort-Object Name|Select-Object -ExpandProperty Name)
Check (($revisions-join ',') -eq 'r001,r002') 'BLOCKED_UNEXPECTED_CP0_06B_REVISION_AFTER_ACCEPTED_R002'

$r002Inventory=Inventory $r002 'cp0_06b_execution_r002_pre_execute'
Check ($r002Inventory.file_count -eq 8) 'BLOCKED_R002_STATE_DRIFT_BEFORE_EXECUTE: file count'
Check ($r002Inventory.total_bytes -eq 493385) 'BLOCKED_R002_STATE_DRIFT_BEFORE_EXECUTE: byte count'
Check ($r002Inventory.inventory_sha256 -eq '47860784f549fb7e62bcf9930d72410ad3a1958c17d190eea3f67773d7ad3810') 'BLOCKED_R002_STATE_DRIFT_BEFORE_EXECUTE: inventory hash'
foreach($f in $r002Inventory.files){
    Check ($expectedR002.Contains([string]$f.path)) "BLOCKED_R002_STATE_DRIFT_BEFORE_EXECUTE: unexpected $($f.path)"
    if($expectedR002.Contains([string]$f.path)){Check ([int64]$f.bytes -eq [int64]$expectedR002[[string]$f.path][0]) "r002 bytes $($f.path)";Check ([string]$f.sha256 -eq [string]$expectedR002[[string]$f.path][1]) "r002 hash $($f.path)"}
}
$forbidden=@('FORMAL_EXECUTION_STARTED.json','POST_EXECUTION_PROTECTED_INPUT_INVENTORY.json','TECHNICAL_EXECUTION_STATUS.json','BLOCKED_STATUS.json','run_a','run_b','comparison','return_to_chat','CP0-06B_r002_Return_To_Chat.zip','CP0-06B_r002_Return_To_Chat.zip.sha256')
$forbiddenFound=@(Get-ChildItem -LiteralPath $r002 -Recurse -Force|Where-Object{$forbidden -contains $_.Name}|Select-Object -ExpandProperty FullName)
Check ($forbiddenFound.Count -eq 0) 'BLOCKED_R002_NOT_CLEAN_FOR_FIRST_FORMAL_EXECUTION'

$preflight=Get-Content -Raw -LiteralPath (Join-Path $r002 'control\PREFLIGHT_STATUS.json')|ConvertFrom-Json
Check (($preflight.status -eq 'PREFLIGHT_PASS') -and ($preflight.execution_revision -eq 'r002')) 'BLOCKED_PREFLIGHT_NOT_PASSED'
Check ($preflight.implementation_bundle_sha256 -eq '0c7bd904654a7dac1fee5164d570353a51f28ebe6b2ee148a029a8d769d5d960') 'BLOCKED_IMPLEMENTATION_BUNDLE_DRIFT'

$zipHash=Sha $r2Zip
Check ($zipHash -eq 'c9f0f642b572e2a49ad270c292be7ae7bead235caf23a904c73521132064c790') 'BLOCKED_REVISION2_PACKAGE_DRIFT_BEFORE_EXECUTE: ZIP'
Check ((SidecarHash ($r2Zip+'.sha256')) -eq $zipHash) 'BLOCKED_REVISION2_PACKAGE_DRIFT_BEFORE_EXECUTE: ZIP sidecar'
Check ((Sha (Join-Path $r2 'PACKAGE_MANIFEST.json')) -eq 'bb5ce389f44e4ca72533e4f3a340c0734b5c09e5e56ae3815fa01422cc3f4bb6') 'Package manifest hash'
Check ((Sha (Join-Path $r2 'IMPLEMENTATION_BUNDLE_MANIFEST.json')) -eq '0c7bd904654a7dac1fee5164d570353a51f28ebe6b2ee148a029a8d769d5d960') 'Implementation manifest hash'
Check ((Sha (Join-Path $r2 'scripts\run_cp0_06b.ps1')) -eq 'f6c249de42c9a328ee4f3ea4e9cae8bbdbeec5cb95d90db4f78098f6371f13d5') 'Wrapper hash'
Check ((Sha (Join-Path $r2 'config\cp0_06b_policy.json')) -eq '48e8644faa4e930d13edb409d88fa09e9f344a84ad08bd55a224cc399b9e0771') 'Policy hash'
foreach($side in @('PACKAGE_MANIFEST.json','SHA256SUMS.txt')){Check ((SidecarHash (Join-Path $r2 ($side+'.sha256'))) -eq (Sha (Join-Path $r2 $side))) "$side sidecar"}
foreach($manifestName in @('PACKAGE_MANIFEST.json','IMPLEMENTATION_BUNDLE_MANIFEST.json')){
 $m=Get-Content -Raw -LiteralPath (Join-Path $r2 $manifestName)|ConvertFrom-Json
 foreach($x in $m.files){$p=Join-Path $r2 ([string]$x.path).Replace('/','\');Check ((Test-Path -LiteralPath $p -PathType Leaf) -and ((Get-Item -LiteralPath $p).Length -eq [int64]$x.bytes) -and ((Sha $p) -eq [string]$x.sha256)) "$manifestName entry $($x.path)"}
}
foreach($line in Get-Content -LiteralPath (Join-Path $r2 'SHA256SUMS.txt')){if($line -notmatch '^([0-9a-f]{64})\s+\*?(.+)$'){$failures.Add("Malformed SHA256SUMS: $line");continue};$p=Join-Path $r2 $Matches[2].Replace('/','\');Check ((Test-Path -LiteralPath $p -PathType Leaf) -and ((Sha $p) -eq $Matches[1])) "SHA256SUMS $($Matches[2])"}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$za=[IO.Compression.ZipFile]::OpenRead($r2Zip)
try{
 $entries=@($za.Entries);$names=@($entries|ForEach-Object FullName);$prefix='CP0-06B_Codex_Handoff_and_Implementation_Package_20260801_r2/'
 Check ($entries.Count -eq 41) 'Revision 2 ZIP member count'
 Check (@($names|Sort-Object -Unique).Count -eq $names.Count) 'Revision 2 ZIP duplicate member'
 Check (@($names|Where-Object{$_ -notlike "$prefix*" -or $_ -match '(^/|^[A-Za-z]:|(^|/)\.\.(/|$)|\\)'}).Count -eq 0) 'Revision 2 ZIP root/safety'
 foreach($e in $entries){$rel=$e.FullName.Substring($prefix.Length).Replace('/','\');$p=Join-Path $r2 $rel;Check (Test-Path -LiteralPath $p -PathType Leaf) "ZIP extracted member $rel";if(Test-Path -LiteralPath $p -PathType Leaf){$s=$e.Open();$h=[Security.Cryptography.SHA256]::Create();try{$eh=Hex ($h.ComputeHash($s))}finally{$h.Dispose();$s.Dispose()};Check ($eh -eq (Sha $p)) "ZIP/extracted byte mismatch $rel"}}
}finally{$za.Dispose()}

$packageInventory=Inventory $r2 'cp0_06b_package_revision2'
Check ($packageInventory.file_count -eq 41) 'Revision 2 extracted file count'
Check ($packageInventory.inventory_sha256 -eq '2589d0c082f1e70d0133dcccc63518dabb0f7c6f9393b73f461275a2520045da') 'Revision 2 extracted inventory hash'

Check ((Test-Path -LiteralPath $python -PathType Leaf) -and ((Sha $python) -eq 'b70275ad94210fce7548761143be5e177769721045e287bb6c80aac3f928c65b')) 'BLOCKED_FORMAL_WINDOWS_RUNTIME_DRIFT_BEFORE_EXECUTE: executable'
$oldPdbc=$env:PYTHONDONTWRITEBYTECODE;$env:PYTHONDONTWRITEBYTECODE='1'
try{$runtimeJson=& $python -B -c "import json,platform,sys;print(json.dumps({'version':platform.python_version(),'implementation':platform.python_implementation(),'machine':platform.machine(),'platform':platform.system(),'bits':64 if sys.maxsize>2**32 else 32,'gil':bool(getattr(sys,'_is_gil_enabled',lambda:True)())},sort_keys=True))";$runtime=$runtimeJson|ConvertFrom-Json}finally{$env:PYTHONDONTWRITEBYTECODE=$oldPdbc}
Check (($runtime.version -eq '3.13.14') -and ($runtime.implementation -eq 'CPython') -and ($runtime.machine.ToLowerInvariant() -in @('amd64','x86_64')) -and ($runtime.platform -eq 'Windows') -and ([int]$runtime.bits -eq 64) -and [bool]$runtime.gil) 'BLOCKED_FORMAL_WINDOWS_RUNTIME_DRIFT_BEFORE_EXECUTE: metadata'
$pythonInventory=Inventory $pythonEnv 'formal_python_environment'
Check ($pythonInventory.inventory_sha256 -eq 'c2391b7a3b8ebdf6b3f596c3b169ec3831fbf065259b30417086e207057afcd2') 'BLOCKED_FORMAL_WINDOWS_RUNTIME_DRIFT_BEFORE_EXECUTE: environment inventory'

$wrapper=Join-Path $r2 'scripts\run_cp0_06b.ps1'
$zone=Test-Path -LiteralPath ($wrapper+':Zone.Identifier')
$policy=Get-ExecutionPolicy
$signature=(Get-AuthenticodeSignature -LiteralPath $wrapper).Status.ToString()
Check (-not $zone) 'BLOCKED_EXECUTE_WRAPPER_TRUST_OR_EXECUTION_POLICY: Zone.Identifier'
Check ($policy -notin @('Restricted','AllSigned')) 'BLOCKED_EXECUTE_WRAPPER_TRUST_OR_EXECUTION_POLICY: policy'

$reg=Get-Content -Raw -LiteralPath (Join-Path $r002 'control\RESOLVED_INPUT_ARTIFACT_REGISTRY.json')|ConvertFrom-Json
Check ($reg.registry_schema -eq 'cp0_06b_resolved_input_registry_v2') 'Resolved registry schema'
Check (@($reg.entries).Count -eq 3) 'Resolved registry entry count'
$protected=@()
foreach($e in $reg.entries){
 $locator=[string]$e.selected_runtime_locator
 Check (Test-Path -LiteralPath $locator -PathType Leaf) "Missing runtime locator $($e.artifact_space)"
 if(Test-Path -LiteralPath $locator -PathType Leaf){Check ((Get-Item -LiteralPath $locator).Length -eq [int64]$e.source_units_byte_count) "Runtime locator bytes $($e.artifact_space)";Check ((Sha $locator) -eq [string]$e.physical_source_units_file_sha256) "Runtime locator hash $($e.artifact_space)"}
 foreach($pf in $e.protected_files){
  $p=[string]$pf.path;$sp=[string]$pf.sidecar_path;$row=[ordered]@{artifact_space=[string]$e.artifact_space;logical_role=[string]$pf.logical_role;path=$p;expected_bytes=[int64]$pf.byte_count;expected_sha256=[string]$pf.sha256;sidecar_path=$sp;expected_sidecar_bytes=[int64]$pf.sidecar_byte_count;expected_sidecar_sha256=[string]$pf.sidecar_sha256;exists=(Test-Path -LiteralPath $p -PathType Leaf);sidecar_exists=(Test-Path -LiteralPath $sp -PathType Leaf)}
  if($row.exists){$row.actual_bytes=(Get-Item -LiteralPath $p).Length;$row.actual_sha256=Sha $p;Check ($row.actual_bytes -eq $row.expected_bytes -and $row.actual_sha256 -eq $row.expected_sha256) "Protected file mismatch $($e.artifact_space)/$($pf.logical_role)"}
  else{$failures.Add("Protected file missing $($e.artifact_space)/$($pf.logical_role)")}
  if($row.sidecar_exists){$row.actual_sidecar_bytes=(Get-Item -LiteralPath $sp).Length;$row.actual_sidecar_sha256=Sha $sp;Check ($row.actual_sidecar_bytes -eq $row.expected_sidecar_bytes -and $row.actual_sidecar_sha256 -eq $row.expected_sidecar_sha256) "Protected sidecar mismatch $($e.artifact_space)/$($pf.logical_role)"}
  else{$failures.Add("Protected sidecar missing $($e.artifact_space)/$($pf.logical_role)")}
  $protected += $row
 }
}

$free=[IO.DriveInfo]::new('D').AvailableFreeSpace
Check ($free -ge 21474836480) 'BLOCKED_INSUFFICIENT_OUTPUT_CAPACITY_BEFORE_EXECUTE'
Check ((Sha (Join-Path $project 'CP0-06B_r002_PreflightOnly_Return_To_Chat_20260802T072858Z.zip')) -eq '8ff77355655941943c77e748b142f1ec1b65a4b2bb6542ab05caa12942106945') 'Accepted Preflight Return ZIP'
Check ((Sha (Join-Path $project 'CP0-06B_r002_Discovery_Only_Return_To_Chat_20260802T062852Z.zip')) -eq '27e1ae18f00551cfdfe2e59b0ec90c40098d29cc9e2ec87530984a756c268114') 'Accepted Discovery Return ZIP'

$protectedInventories=@(
 Inventory (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801') 'cp0_06b_package_revision1';
 Inventory (Join-Path $project 'execution\cp0_06b\r001') 'cp0_06b_execution_r001';
 $packageInventory;
 $r002Inventory;
 Inventory $cp005 'accepted_cp0_05_r003_f1_c1_artifacts';
 $pythonInventory
)
$expectedInventory=[ordered]@{cp0_06b_package_revision1='53daf1aa67e93daa525d12595356c61b0959818df0cf6d6a3b2eecaa9a1c6b18';cp0_06b_execution_r001='907cf49f95c483d45df8e8f2d7d2ea2c632ab5b6d57ce5f1d87e2feac28c0f83';cp0_06b_package_revision2='2589d0c082f1e70d0133dcccc63518dabb0f7c6f9393b73f461275a2520045da';cp0_06b_execution_r002_pre_execute='47860784f549fb7e62bcf9930d72410ad3a1958c17d190eea3f67773d7ad3810';accepted_cp0_05_r003_f1_c1_artifacts='96fe3e0fcda0dfb79f846165ae80953c2abedc73b14c0628bf6fcd73888ffd1a';formal_python_environment='c2391b7a3b8ebdf6b3f596c3b169ec3831fbf065259b30417086e207057afcd2'}
foreach($i in $protectedInventories){Check ($i.inventory_sha256 -eq $expectedInventory[[string]$i.label]) "Protected pre-inventory drift $($i.label)"}

$policyPaths=@((Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801\docs\FROZEN_DECISION_REGISTER.md'),(Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260801\config\cp0_06b_policy.json'),(Join-Path $r2 'docs\FROZEN_DECISION_REGISTER.md'),(Join-Path $r2 'config\cp0_06b_policy.json'))
$policyFiles=@($policyPaths|ForEach-Object{[ordered]@{path=$_;bytes=(Get-Item -LiteralPath $_).Length;sha256=Sha $_}})
$policyRows=@($policyFiles|ForEach-Object{"{0}|{1}|{2}"-f $_.path,$_.bytes,$_.sha256}|Sort-Object);$policyText=($policyRows-join "`n")+"`n";$ph=[Security.Cryptography.SHA256]::Create();try{$policyInventory=Hex ($ph.ComputeHash([Text.Encoding]::UTF8.GetBytes($policyText)))}finally{$ph.Dispose()};Check ($policyInventory -eq '997208c4e78f992e19737e358ea01a95f5faf1b5c165c741e6db4d34d3d9c773') 'CP0-06A policy inventory drift'

$receipt=[ordered]@{receipt_schema='cp0_06b_r002_pre_execute_gate_v1';captured_utc=[DateTime]::UtcNow.ToString('o');status=if($failures.Count){'BLOCKED'}else{'PASS'};failure_count=$failures.Count;failures=$failures;revision2=[ordered]@{zip_path=$r2Zip;zip_sha256=$zipHash;zip_member_count=41;extracted_path=$r2;extracted_inventory_sha256=$packageInventory.inventory_sha256;wrapper_path=$wrapper;wrapper_sha256=Sha $wrapper;policy_sha256=Sha (Join-Path $r2 'config\cp0_06b_policy.json');package_manifest_sha256=Sha (Join-Path $r2 'PACKAGE_MANIFEST.json');implementation_manifest_sha256=Sha (Join-Path $r2 'IMPLEMENTATION_BUNDLE_MANIFEST.json')};trust=[ordered]@{zone_identifier_present=$zone;execution_policy=[string]$policy;authenticode_status=$signature};runtime=[ordered]@{executable=$python;executable_sha256=Sha $python;metadata=$runtime;environment_inventory_sha256=$pythonInventory.inventory_sha256};r002=$r002Inventory;revision_directories=$revisions;r003_exists=$false;free_disk_bytes_immediately_before_gate=[int64]$free;required_free_bytes=[int64]21474836480;protected_file_verification=$protected;protected_inventories=$protectedInventories;cp0_06a_policy=[ordered]@{inventory_sha256=$policyInventory;files=$policyFiles};forbidden_pre_execute_items=$forbiddenFound;authorized_command='.\scripts\run_cp0_06b.ps1 -Execute';result=if($failures.Count){'FAIL'}else{'PASS'}}
WriteJson (Join-Path $gate '00_PRE_EXECUTE_GATE.json') $receipt
$receipt|ConvertTo-Json -Depth 8
if($failures.Count){exit 1}
