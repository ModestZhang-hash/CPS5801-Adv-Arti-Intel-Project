Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$zipName = 'CP0-08-11_Retrieval_Stack_r001_Return_To_Chat.zip'
$zipPath = Join-Path $PSScriptRoot $zipName
$sidecarPath = $zipPath + '.sha256'
$manifestPath = Join-Path $PSScriptRoot 'RETURN_PACKAGE_MANIFEST.json'
$sumsPath = Join-Path $PSScriptRoot 'SHA256SUMS'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

foreach ($path in @($zipPath, $sidecarPath, $manifestPath, $sumsPath)) {
    if (Test-Path -LiteralPath $path) { throw "APPEND_ONLY_OUTPUT_COLLISION:$path" }
}

$payload = New-Object System.Collections.Generic.List[string]
foreach ($relative in @('README_START_HERE.md','FINAL_TECHNICAL_STATUS.json','TECHNICAL_EXECUTION_REPORT.md','R001_CHANGE_LOG.jsonl')) { $payload.Add($relative) }
foreach ($directory in @('evidence','runtime','model','validation')) {
    foreach ($file in @(Get-ChildItem -LiteralPath (Join-Path $root $directory) -File -Recurse | Sort-Object FullName)) {
        $payload.Add($file.FullName.Substring($root.Length + 1).Replace('\','/'))
    }
}
$payload = @($payload | Sort-Object -Unique)
$entries = New-Object System.Collections.Generic.List[object]
foreach ($relative in $payload) {
    $fullPath = Join-Path $root $relative.Replace('/','\')
    $item = Get-Item -LiteralPath $fullPath
    $entries.Add([ordered]@{path=$relative;byte_count=[int64]$item.Length;sha256=(Get-FileHash -LiteralPath $fullPath -Algorithm SHA256).Hash.ToLowerInvariant()})
}
$manifest = [ordered]@{schema='cp0-08-11-r001-return-package-manifest-v1';attempt='a002';terminal_status='BLOCKED_COMPATIBLE_CUDA_PYTORCH_RUNTIME_NOT_FOUND';deterministic_member_timestamp='1980-01-01T00:00:00Z';payload_member_count=$entries.Count;payload=$entries.ToArray()}
[IO.File]::WriteAllText($manifestPath,(($manifest|ConvertTo-Json -Depth 20)+"`n"),$utf8NoBom)
$sumLines = New-Object System.Collections.Generic.List[string]
foreach($entry in $entries){$sumLines.Add($entry.sha256+'  '+$entry.path)}
$sumLines.Add(((Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLowerInvariant())+'  RETURN_PACKAGE_MANIFEST.json')
[IO.File]::WriteAllText($sumsPath,(($sumLines-join "`n")+"`n"),$utf8NoBom)

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$stream=[IO.File]::Open($zipPath,[IO.FileMode]::CreateNew,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
try {
    $archive=New-Object IO.Compression.ZipArchive($stream,[IO.Compression.ZipArchiveMode]::Create,$true)
    try {
        foreach($relative in @($payload+'RETURN_PACKAGE_MANIFEST.json'+'SHA256SUMS')) {
            if($relative-eq'RETURN_PACKAGE_MANIFEST.json'){$fullPath=$manifestPath}elseif($relative-eq'SHA256SUMS'){$fullPath=$sumsPath}else{$fullPath=Join-Path $root $relative.Replace('/','\')}
            $entry=$archive.CreateEntry($relative.Replace('\','/'),[IO.Compression.CompressionLevel]::Optimal)
            $entry.LastWriteTime=[DateTimeOffset]::Parse('1980-01-01T00:00:00+00:00')
            $input=[IO.File]::OpenRead($fullPath)
            try{$output=$entry.Open();try{$input.CopyTo($output)}finally{$output.Dispose()}}finally{$input.Dispose()}
        }
    } finally {$archive.Dispose()}
} finally {$stream.Dispose()}
$zipHash=(Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
[IO.File]::WriteAllText($sidecarPath,($zipHash+'  '+$zipName+"`n"),$utf8NoBom)
[pscustomobject]@{zip_path=$zipPath;zip_byte_count=(Get-Item -LiteralPath $zipPath).Length;zip_sha256=$zipHash;sidecar_path=$sidecarPath;payload_member_count=$entries.Count;total_zip_member_count=$entries.Count+2}|ConvertTo-Json

