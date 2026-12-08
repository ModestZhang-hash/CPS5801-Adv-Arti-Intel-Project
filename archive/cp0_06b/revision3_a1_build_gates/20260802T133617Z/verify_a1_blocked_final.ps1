$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$project = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$gate = Join-Path $project 'archive\cp0_06b\revision3_a1_build_gates\20260802T133617Z'
$stage = Join-Path $project 'archive\cp0_06b\return_to_chat_staging\CP0-06B_Revision3_A1_Construction_Blocked_Evidence_20260802T140153Z'
$zip = Join-Path $project 'CP0-06B_Revision3_A1_Construction_Blocked_Evidence_20260802T140153Z.zip'
$sidecar = $zip + '.sha256'
function Sha([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Hex([byte[]]$Bytes) { ([BitConverter]::ToString($Bytes) -replace '-', '').ToLowerInvariant() }
$checks = [Collections.Generic.List[object]]::new()
function Check([string]$Name, [bool]$Pass, [string]$Detail) { $checks.Add([ordered]@{ check = $Name; pass = $Pass; detail = $Detail }); if (-not $Pass) { throw "$Name failed: $Detail" } }

$pre = Get-Content -Raw -LiteralPath (Join-Path $gate '00_PROTECTED_PRE_R3_A1_INVENTORY.json') | ConvertFrom-Json
foreach ($inventory in $pre.inventories) {
    $actual = @()
    if ($inventory.kind -eq 'directory') {
        $base = $inventory.root.TrimEnd('\')
        $actual = @(Get-ChildItem -LiteralPath $base -Recurse -File -Force | ForEach-Object { [ordered]@{ path = $_.FullName.Substring($base.Length + 1).Replace('\', '/'); bytes = [int64]$_.Length; sha256 = Sha $_.FullName } } | Sort-Object { $_.path })
    } else {
        $actual = @($inventory.files | ForEach-Object { $path = Join-Path $inventory.root $_.path.Replace('/', '\'); $item = Get-Item -LiteralPath $path; [ordered]@{ path = $_.path; bytes = [int64]$item.Length; sha256 = Sha $path } } | Sort-Object { $_.path })
    }
    $rows = @($actual | ForEach-Object { "{0}|{1}|{2}" -f $_.path, $_.bytes, $_.sha256 })
    $text = if ($rows.Count) { ($rows -join "`n") + "`n" } else { '' }
    $hasher = [Security.Cryptography.SHA256]::Create()
    try { $digest = Hex ($hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))) } finally { $hasher.Dispose() }
    Check ("protected_" + $inventory.label) ($digest -eq $inventory.inventory_sha256) $digest
}

$status = Get-Content -Raw -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3\REVISION3_CONSTRUCTION_BLOCKED_STATUS.json') | ConvertFrom-Json
Check 'blocked_status' ($status.status -eq 'IMPLEMENTATION_REMEDIATION_BLOCKED_PENDING_CHAT_DECISION') $status.status
Check 'internal_hard_stop' ($status.internal_hard_stop -eq 'BLOCKED_LAYER1_PAYLOAD_HASH_MISMATCH') $status.internal_hard_stop
Check 'r003_absent' (-not (Test-Path -LiteralPath (Join-Path $project 'execution\cp0_06b\r003'))) 'absent'
Check 'success_zip_absent' (-not (Test-Path -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3.zip'))) 'absent'
Check 'success_sidecar_absent' (-not (Test-Path -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3.zip.sha256'))) 'absent'
$caches = @(Get-ChildItem -LiteralPath (Join-Path $project 'CP0-06B_Codex_Handoff_and_Implementation_Package_20260802_r3') -Recurse -Force | Where-Object { $_.Name -eq '__pycache__' -or $_.Extension -eq '.pyc' })
Check 'r3_cache_absent' ($caches.Count -eq 0) ("count=" + $caches.Count)

$zipHash = Sha $zip
$declared = ((Get-Content -Raw -LiteralPath $sidecar).Trim().Split()[0]).ToLowerInvariant()
Check 'zip_sidecar_match' ($zipHash -eq $declared) $zipHash
$manifest = Get-Content -Raw -LiteralPath (Join-Path $stage 'PACKAGE_MANIFEST.json') | ConvertFrom-Json
foreach ($file in $manifest.files) {
    $path = Join-Path $stage $file.path.Replace('/', '\')
    Check ('manifest_' + $file.path) ((Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path).Length -eq $file.bytes) -and ((Sha $path) -eq $file.sha256)) $file.sha256
}
foreach ($line in Get-Content -LiteralPath (Join-Path $stage 'SHA256SUMS.txt')) {
    $parts = $line -split '  ', 2
    $path = Join-Path $stage $parts[1].Replace('/', '\')
    Check ('sums_' + $parts[1]) ((Test-Path -LiteralPath $path) -and ((Sha $path) -eq $parts[0])) $parts[0]
}

Add-Type -AssemblyName System.IO.Compression
$stream = [IO.File]::OpenRead($zip)
try {
    $archive = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Read, $false)
    try {
        $entries = @($archive.Entries)
        $names = @($entries | ForEach-Object FullName)
        Check 'zip_unique_names' (@($names | Sort-Object -Unique).Count -eq $names.Count) ("members=" + $names.Count)
        Check 'zip_safe_names' (@($names | Where-Object { $_ -match '(^/|^[A-Za-z]:|(^|/)\.\.(/|$)|\\)' }).Count -eq 0) 'unsafe=0'
        foreach ($entry in $entries) {
            $path = Join-Path $stage $entry.FullName.Replace('/', '\')
            $entryStream = $entry.Open(); $entryHasher = [Security.Cryptography.SHA256]::Create()
            try { $entryHash = Hex ($entryHasher.ComputeHash($entryStream)) } finally { $entryHasher.Dispose(); $entryStream.Dispose() }
            Check ('zip_member_' + $entry.FullName) ($entryHash -eq (Sha $path)) $entryHash
        }
    } finally { $archive.Dispose() }
} finally { $stream.Dispose() }
$stored = Get-Content -Raw -LiteralPath (Join-Path $gate '05_BLOCKED_EVIDENCE_PACKAGE_VERIFICATION.json') | ConvertFrom-Json
Check 'stored_verification_hash' ($stored.zip_sha256 -eq $zipHash) $stored.zip_sha256
[ordered]@{ status = 'PASS'; final_status = $status.status; hard_stop = $status.internal_hard_stop; check_count = $checks.Count; failure_count = @($checks | Where-Object { -not $_.pass }).Count; evidence_zip = $zip; evidence_zip_sha256 = $zipHash; member_count = $entries.Count; protected_group_count = $pre.inventories.Count; r003_exists = $false; success_r3_zip_exists = $false } | ConvertTo-Json -Depth 10
