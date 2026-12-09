param(
    [Parameter(Mandatory = $true)]
    [string]$StagingDirectory,

    [Parameter(Mandatory = $true)]
    [string[]]$OutputZipPaths
)

$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$stage = (Get-Item -LiteralPath $StagingDirectory).FullName.TrimEnd('\')
$topLevel = Split-Path -Leaf $stage
$fixedTimestamp = [DateTimeOffset]::new(1980, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
$unixRegularFile0644 = [int]-2119958528

$relativePaths = [string[]]@(
    Get-ChildItem -LiteralPath $stage -Recurse -File |
        ForEach-Object {
            $_.FullName.Substring($stage.Length + 1).Replace('\', '/')
        }
)
[Array]::Sort($relativePaths, [StringComparer]::Ordinal)

if (($relativePaths | Select-Object -Unique).Count -ne $relativePaths.Count) {
    throw 'Duplicate staged relative path.'
}

foreach ($relativePath in $relativePaths) {
    if (
        $relativePath.StartsWith('/') -or
        $relativePath.Contains('../') -or
        $relativePath -eq '..' -or
        $relativePath.Contains('\')
    ) {
        throw "Unsafe staged relative path: $relativePath"
    }
}

foreach ($outputZipPath in $OutputZipPaths) {
    if (Test-Path -LiteralPath $outputZipPath) {
        throw "Output already exists: $outputZipPath"
    }

    $stream = [IO.File]::Open(
        $outputZipPath,
        [IO.FileMode]::CreateNew,
        [IO.FileAccess]::ReadWrite,
        [IO.FileShare]::None
    )
    try {
        $archive = [IO.Compression.ZipArchive]::new(
            $stream,
            [IO.Compression.ZipArchiveMode]::Create,
            $false
        )
        try {
            foreach ($relativePath in $relativePaths) {
                $sourcePath = Join-Path $stage $relativePath.Replace('/', '\')
                $entryName = "$topLevel/$relativePath"
                $entry = $archive.CreateEntry(
                    $entryName,
                    [IO.Compression.CompressionLevel]::Optimal
                )
                $entry.LastWriteTime = $fixedTimestamp
                $entry.ExternalAttributes = $unixRegularFile0644

                $entryStream = $entry.Open()
                try {
                    $sourceStream = [IO.File]::OpenRead($sourcePath)
                    try {
                        $sourceStream.CopyTo($entryStream)
                    }
                    finally {
                        $sourceStream.Dispose()
                    }
                }
                finally {
                    $entryStream.Dispose()
                }
            }
        }
        finally {
            $archive.Dispose()
        }
    }
    finally {
        $stream.Dispose()
    }
}

$results = foreach ($outputZipPath in $OutputZipPaths) {
    $item = Get-Item -LiteralPath $outputZipPath
    [ordered]@{
        path = $item.FullName
        bytes = [int64]$item.Length
        sha256 = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
}

[ordered]@{
    schema = 'cp0_06b_r003_preflight_return_zip_build_result_v1'
    stage = $stage
    staged_file_count = $relativePaths.Count
    fixed_timestamp = $fixedTimestamp.ToString('o')
    fixed_unix_mode = '0100644'
    builds = @($results)
} | ConvertTo-Json -Depth 5
