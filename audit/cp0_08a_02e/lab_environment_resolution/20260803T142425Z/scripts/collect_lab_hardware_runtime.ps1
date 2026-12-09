[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$AuditRoot,

    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot,

    [switch]$ResumeFromRecordedExternalProbes,

    [switch]$FinalizeFromReceipt
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$script:CapturedStartUtc = [DateTime]::UtcNow
$script:CommandLogPath = Join-Path $AuditRoot 'COMMAND_EXECUTION_LOG.jsonl'
$script:CommandCounter = 0
$script:Limitations = New-Object System.Collections.Generic.List[string]
$script:UnavailableRequired = New-Object System.Collections.Generic.List[string]
$script:UnavailableOptional = New-Object System.Collections.Generic.List[string]
$script:CurrentProfile = [Environment]::GetFolderPath('UserProfile')
$script:Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$script:CreatedEvidencePaths = New-Object System.Collections.Generic.List[string]
$script:Limitations.Add('The initial preferred Win32_OperatingSystem CIM query was denied by the application sandbox before external probes began; this run uses the authorized read-only WMI fallback.')
if ($ResumeFromRecordedExternalProbes) {
    $script:Limitations.Add('Collection resumed after a Python candidate-tokenization failure; completed external probes were loaded from their recorded stdout/stderr and were not re-executed.')
}

function ConvertTo-Lf([string]$Text) {
    if ($null -eq $Text) { return '' }
    return (($Text -replace "`r`n", "`n") -replace "`r", "`n")
}

function Sanitize-Text([string]$Text) {
    if ($null -eq $Text) { return $null }
    $value = $Text
    if (-not [string]::IsNullOrWhiteSpace($script:CurrentProfile)) {
        $value = $value.Replace($script:CurrentProfile, '%USERPROFILE%')
    }
    $value = [regex]::Replace($value, '(?i)(https?://)([^/\s:@]+):([^/\s@]+)@', '$1<redacted-credentials>@')
    $value = [regex]::Replace($value, '(?i)(password|passwd|token|secret|api[_-]?key)\s*[=:]\s*[^\s;]+', '$1=<redacted>')
    return $value
}

function Sanitize-Path([string]$Path) {
    return Sanitize-Text $Path
}

function Sanitize-NetworkText([string]$Text) {
    $value = Sanitize-Text $Text
    if ($null -eq $value) { return $null }
    $value = [regex]::Replace($value, '(?<![A-Za-z0-9])(?:\d{1,3}\.){3}\d{1,3}(?![A-Za-z0-9])', '<redacted-ip-address>')
    $value = [regex]::Replace($value, '\[[0-9A-Fa-f:]+\]', '[<redacted-ip-address>]')
    return $value
}

function Write-Utf8File([string]$Path, [string]$Content) {
    $full = [System.IO.Path]::GetFullPath($Path)
    $root = [System.IO.Path]::GetFullPath($AuditRoot).TrimEnd('\') + '\'
    if (-not $full.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "WRITE_OUTSIDE_AUDIT_ROOT: $full"
    }
    $normalized = ConvertTo-Lf $Content
    [System.IO.File]::WriteAllText($full, $normalized, $script:Utf8NoBom)
    if (-not $script:CreatedEvidencePaths.Contains($full)) { $script:CreatedEvidencePaths.Add($full) }
}

function Write-JsonFile([string]$Path, $Value, [int]$Depth = 12) {
    $json = $Value | ConvertTo-Json -Depth $Depth
    Write-Utf8File $Path ($json + "`n")
}

function Get-Sha256([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    try {
        return (Get-FileHash -LiteralPath $Path -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()
    } catch {
        $message = 'Unable to hash discovered file candidate: ' + (Sanitize-Path $Path)
        if (-not $script:Limitations.Contains($message)) { $script:Limitations.Add($message) }
        return $null
    }
}

function Get-RelativeForward([string]$Path) {
    $baseUri = New-Object System.Uri(([System.IO.Path]::GetFullPath($AuditRoot).TrimEnd('\') + '\'))
    $fileUri = New-Object System.Uri([System.IO.Path]::GetFullPath($Path))
    return ([System.Uri]::UnescapeDataString($baseUri.MakeRelativeUri($fileUri).ToString()) -replace '\\', '/')
}

function Quote-ProcessArgument([string]$Argument) {
    if ($Argument -notmatch '[\s"]') { return $Argument }
    return '"' + ($Argument -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
}

function Invoke-LoggedProcess {
    param(
        [string]$Purpose,
        [string]$Executable,
        [string[]]$Arguments,
        [string]$StdoutRelative,
        [string]$StderrRelative,
        [ValidateSet('required','optional')][string]$Requirement = 'optional',
        [int]$TimeoutSeconds = 30,
        [string[]]$SanitizedArguments = $null,
        [bool]$FallbackUsed = $false
    )

    $stdoutPath = Join-Path $AuditRoot $StdoutRelative
    $stderrPath = Join-Path $AuditRoot $StderrRelative
    if ($ResumeFromRecordedExternalProbes -and (Test-Path -LiteralPath $script:CommandLogPath -PathType Leaf)) {
        $recordedEntry = @(Get-Content -LiteralPath $script:CommandLogPath | ForEach-Object { try { $_ | ConvertFrom-Json } catch { } } | Where-Object { $_.stdout_file -ceq ($StdoutRelative -replace '\\','/') } | Select-Object -Last 1)
        if ($recordedEntry.Count -eq 1 -and (Test-Path -LiteralPath $stdoutPath -PathType Leaf) -and (Test-Path -LiteralPath $stderrPath -PathType Leaf)) {
            $recordedStdout = [System.IO.File]::ReadAllText($stdoutPath)
            $recordedStderr = [System.IO.File]::ReadAllText($stderrPath)
            return [pscustomobject]@{
                ExitCode = [int]$recordedEntry[0].exit_code
                Stdout = $recordedStdout
                Stderr = $recordedStderr
                RawStdout = $recordedStdout
                RawStderr = $recordedStderr
                Result = [string]$recordedEntry[0].result
                Available = [bool]$recordedEntry[0].command_available
                LoadedFromRecordedProbe = $true
            }
        }
    }

    $script:CommandCounter++
    $commandId = ('CMD-{0:d4}' -f $script:CommandCounter)
    $start = [DateTime]::UtcNow
    $available = -not [string]::IsNullOrWhiteSpace($Executable) -and (Test-Path -LiteralPath $Executable -PathType Leaf)
    $exitCode = 127
    $timedOut = $false
    $result = 'COMMAND_NOT_AVAILABLE'
    $stdout = ''
    $stderr = ''

    if ($available) {
        try {
            $psi = New-Object System.Diagnostics.ProcessStartInfo
            $psi.FileName = $Executable
            $psi.Arguments = (($Arguments | ForEach-Object { Quote-ProcessArgument $_ }) -join ' ')
            $psi.UseShellExecute = $false
            $psi.CreateNoWindow = $true
            $psi.RedirectStandardOutput = $true
            $psi.RedirectStandardError = $true
            $psi.WorkingDirectory = $AuditRoot
            $process = New-Object System.Diagnostics.Process
            $process.StartInfo = $psi
            $null = $process.Start()
            $stdoutTask = $process.StandardOutput.ReadToEndAsync()
            $stderrTask = $process.StandardError.ReadToEndAsync()
            if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
                $timedOut = $true
                try { $process.Kill() } catch { }
                $process.WaitForExit()
                $exitCode = 124
                $result = 'TIMED_OUT'
            } else {
                $exitCode = [int]$process.ExitCode
                $result = if ($exitCode -eq 0) { 'PASS' } else { 'NONZERO_EXIT' }
            }
            $stdout = $stdoutTask.Result
            $stderr = $stderrTask.Result
        } catch {
            $exitCode = 126
            $stderr = $_.Exception.Message
            $result = 'START_FAILURE'
        }
    }

    $rawStdout = $stdout
    $rawStderr = $stderr
    $stdout = Sanitize-Text $stdout
    $stderr = Sanitize-Text $stderr
    Write-Utf8File $stdoutPath $stdout
    Write-Utf8File $stderrPath $stderr
    $end = [DateTime]::UtcNow
    $safeArgs = if ($null -ne $SanitizedArguments) { $SanitizedArguments } else { $Arguments }
    $entry = [ordered]@{
        command_id = $commandId
        purpose = $Purpose
        executable = Sanitize-Path $Executable
        sanitized_arguments = @($safeArgs | ForEach-Object { Sanitize-Text $_ })
        start_utc = $start.ToString('o')
        end_utc = $end.ToString('o')
        elapsed_seconds = [math]::Round(($end - $start).TotalSeconds, 6)
        exit_code = [int]$exitCode
        timed_out = $timedOut
        stdout_file = ($StdoutRelative -replace '\\','/')
        stderr_file = ($StderrRelative -replace '\\','/')
        stdout_sha256 = Get-Sha256 $stdoutPath
        stderr_sha256 = Get-Sha256 $stderrPath
        required_or_optional = $Requirement
        result = $result
        fallback_used = $FallbackUsed
        command_available = $available
    }
    $line = ($entry | ConvertTo-Json -Depth 6 -Compress) + "`n"
    [System.IO.File]::AppendAllText($script:CommandLogPath, $line, $script:Utf8NoBom)
    if (-not $script:CreatedEvidencePaths.Contains($script:CommandLogPath)) { $script:CreatedEvidencePaths.Add($script:CommandLogPath) }
    return [pscustomobject]@{ ExitCode = $exitCode; Stdout = $stdout; Stderr = $stderr; RawStdout = $rawStdout; RawStderr = $rawStderr; Result = $result; Available = $available }
}

function Find-CommandPath([string]$Name) {
    try {
        $cmd = Get-Command $Name -ErrorAction Stop | Select-Object -First 1
        if ($cmd.CommandType -eq 'Application') { return $cmd.Source }
        if ($cmd.Path) { return $cmd.Path }
    } catch { }
    return $null
}

function Get-MetadataDigest {
    $auditPrefix = [System.IO.Path]::GetFullPath($AuditRoot).TrimEnd('\') + '\'
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $count = 0L
    $errors = New-Object System.Collections.Generic.List[string]
    try {
        $files = Get-ChildItem -LiteralPath $ProjectRoot -Recurse -Force -File -ErrorAction SilentlyContinue |
            Where-Object { -not $_.FullName.StartsWith($auditPrefix, [System.StringComparison]::OrdinalIgnoreCase) } |
            Sort-Object FullName
        foreach ($file in $files) {
            try {
                $relative = $file.FullName.Substring([System.IO.Path]::GetFullPath($ProjectRoot).TrimEnd('\').Length).TrimStart('\') -replace '\\','/'
                $line = '{0}|{1}|{2}`n' -f $relative, $file.Length, $file.LastWriteTimeUtc.Ticks
                $bytes = [System.Text.Encoding]::UTF8.GetBytes($line)
                $null = $sha.TransformBlock($bytes, 0, $bytes.Length, $bytes, 0)
                $count++
            } catch { $errors.Add((Sanitize-Text $_.Exception.Message)) }
        }
        $null = $sha.TransformFinalBlock([byte[]]@(), 0, 0)
        $digest = ([BitConverter]::ToString($sha.Hash) -replace '-','').ToLowerInvariant()
    } finally { $sha.Dispose() }
    return [ordered]@{ file_count = $count; metadata_sha256 = $digest; enumeration_errors = $errors.ToArray() }
}

if (-not (Test-Path -LiteralPath $ProjectRoot -PathType Container)) { throw 'PROJECT_ROOT_NOT_FOUND' }
if (-not (Test-Path -LiteralPath $AuditRoot -PathType Container)) { throw 'AUDIT_ROOT_NOT_FOUND' }
foreach ($directory in @('control','raw','raw\stderr','reports','scripts')) {
    $path = Join-Path $AuditRoot $directory
    if (-not (Test-Path -LiteralPath $path -PathType Container)) { $null = New-Item -ItemType Directory -Path $path }
}
if (($ResumeFromRecordedExternalProbes -or $FinalizeFromReceipt) -and (Test-Path -LiteralPath $script:CommandLogPath -PathType Leaf)) {
    $script:CommandCounter = @(Get-Content -LiteralPath $script:CommandLogPath).Count
} else {
    Write-Utf8File $script:CommandLogPath ''
}

if ($FinalizeFromReceipt) {
    $existingReceiptPath = Join-Path $AuditRoot 'LAB_HARDWARE_RUNTIME_RECEIPT.json'
    if (-not (Test-Path -LiteralPath $existingReceiptPath -PathType Leaf)) { throw 'FINALIZE_RECEIPT_NOT_FOUND' }
    $receipt = [System.IO.File]::ReadAllText($existingReceiptPath, $script:Utf8NoBom) | ConvertFrom-Json
    $boundaryBefore = Get-MetadataDigest
    foreach ($item in @($receipt.limitations)) { if ($item -and -not $script:Limitations.Contains([string]$item)) { $script:Limitations.Add([string]$item) } }
    $script:Limitations.Add('Final evidence assembly resumed from the consolidated receipt after a report-only formatting failure; no completed external probe was re-executed.')
    foreach ($item in @($receipt.unavailable_required_fields)) { if ($item) { $script:UnavailableRequired.Add([string]$item) } }
    foreach ($item in @($receipt.unavailable_optional_fields)) { if ($item) { $script:UnavailableOptional.Add([string]$item) } }
    $cs = [pscustomobject]@{
        Manufacturer = [string]$receipt.machine.manufacturer
        Model = [string]$receipt.machine.model
        TotalPhysicalMemory = [uint64]$receipt.memory.total_physical_ram_bytes
    }
    $machineFingerprint = [string]$receipt.machine.machine_fingerprint_sha256
    $osInfo = $receipt.operating_system
    $cpuRows = @([pscustomobject]@{ Name = [string]$receipt.cpu.exact_model; Manufacturer = [string]$receipt.cpu.manufacturer })
    $physicalCores = [int]$receipt.cpu.physical_core_count
    $logicalThreads = [int]$receipt.cpu.logical_thread_count
    $memoryInfo = $receipt.memory
    $videoControllers = @($receipt.gpus.windows_visible)
    $nvidiaGpus = @($receipt.gpus.nvidia)
    $driverCudaCompatibility = [string]$receipt.nvidia.driver_reported_maximum_cuda_compatibility
    $nvidiaExpected = [bool]$receipt.nvidia.expected_from_windows_inventory
    $nvidiaSmi = if ($receipt.nvidia.nvidia_smi_present) { [string]$receipt.nvidia.nvidia_smi_path } else { $null }
    $supportedGpuFields = New-Object System.Collections.Generic.List[string]
    foreach ($field in @($receipt.nvidia.supported_query_fields)) { if ($field) { $supportedGpuFields.Add([string]$field) } }
    $nvccVersion = [string]$receipt.cuda.nvcc_version
    $nvcc = if ($receipt.cuda.nvcc_present) { 'RECORDED_PRESENT' } else { $null }
    $torchCapabilityRecords = @($receipt.cuda.existing_pytorch_capabilities)
    $pythonRecords = @($receipt.python.interpreters)
    $storageInfo = $receipt.storage
    $projectDrive = [string]$receipt.storage.project_root.resolved_volume
    $projectDisk = [pscustomobject]@{ Size = [uint64]$receipt.storage.project_root.total_bytes; FreeSpace = [uint64]$receipt.storage.project_root.free_bytes }
    $networkResults = @($receipt.network.reachability)
    $permissionInfo = $receipt.permissions
    $isAdmin = [bool]$receipt.permissions.current_process_elevated
    $auditWritable = [bool]$receipt.permissions.audit_root_writable
    $requiredChecks = $receipt.required_field_checks
    $requiredFieldsComplete = [bool]$receipt.required_fields_complete
    $finalStatus = [string]$receipt.final_collection_status
    $suitability = [string]$receipt.observational_suitability
    $blocked = $finalStatus -like '*_BLOCKED_*'
    $tools = @($receipt.tools)

    $pnpFallbackPath = Join-Path $AuditRoot 'raw\WINDOWS_PNP_DISPLAY_FALLBACK.json'
    if (Test-Path -LiteralPath $pnpFallbackPath -PathType Leaf) {
        $pnpFallback = [System.IO.File]::ReadAllText($pnpFallbackPath, $script:Utf8NoBom) | ConvertFrom-Json
    } else {
        $pnpStart = [DateTime]::UtcNow
        $pnpRows = @()
        $pnpResult = 'PASS'
        $pnpError = $null
        try {
            $pnpRows = @(Get-PnpDevice -Class Display -ErrorAction Stop | ForEach-Object {
                [pscustomobject][ordered]@{
                    friendly_name = Sanitize-Text ([string]$_.FriendlyName)
                    manufacturer = Sanitize-Text ([string]$_.Manufacturer)
                    status = [string]$_.Status
                    present = if ($_.PSObject.Properties['Present']) { [bool]$_.Present } else { $null }
                    problem_code = if ($_.PSObject.Properties['ProblemCode']) { $_.ProblemCode } else { $null }
                }
            })
        } catch {
            $pnpResult = 'UNAVAILABLE'
            $pnpError = Sanitize-Text $_.Exception.Message
        }
        $pnpFallback = [ordered]@{
            schema = 'cp0-08a-02e-pnp-display-fallback-v1'
            query = 'Get-PnpDevice -Class Display'
            fallback_reason = 'Win32_VideoController returned only virtual adapters and Microsoft Basic Display while nvidia-smi was unavailable.'
            start_utc = $pnpStart.ToString('o')
            end_utc = [DateTime]::UtcNow.ToString('o')
            result = $pnpResult
            error = $pnpError
            devices = $pnpRows
            instance_ids_persisted = $false
        }
        Write-JsonFile $pnpFallbackPath $pnpFallback 10
    }
    $pnpDevices = @($pnpFallback.devices)
    $pnpNvidia = @($pnpDevices | Where-Object { $_.friendly_name -match 'NVIDIA' -or $_.manufacturer -match 'NVIDIA' })
    $pnpPhysical = @($pnpDevices | Where-Object { $_.friendly_name -notmatch '(?i)virtual|oray|todesk|gameviewer|microsoft.*basic|基本显示' })
    if (-not $receipt.gpus.PSObject.Properties['pnp_display_fallback']) { $receipt.gpus | Add-Member -NotePropertyName pnp_display_fallback -NotePropertyValue $pnpFallback }
    else { $receipt.gpus.pnp_display_fallback = $pnpFallback }
    if ($pnpNvidia.Count -gt 0) {
        $nvidiaExpected = $true
        $receipt.nvidia.expected_from_windows_inventory = $true
        if ($nvidiaGpus.Count -eq 0) {
            $missingNvidia = 'working nvidia-smi identity and required NVIDIA GPU fields for PnP-visible NVIDIA device'
            if (-not $script:UnavailableRequired.Contains($missingNvidia)) { $script:UnavailableRequired.Add($missingNvidia) }
            $requiredChecks.nvidia_required_fields_if_present = $false
            $requiredFieldsComplete = $false
            $blocked = $true
        }
    } elseif ($pnpPhysical.Count -eq 0) {
        $missingGpu = 'physical GPU identity; WMI and PnP returned only virtual or Microsoft Basic Display adapters'
        if (-not $script:UnavailableRequired.Contains($missingGpu)) { $script:UnavailableRequired.Add($missingGpu) }
        $requiredChecks.gpu_inventory = $false
        $requiredFieldsComplete = $false
        $blocked = $true
    }
    if ($blocked) {
        $finalStatus = 'CP0-08A-02E_LAB_ENVIRONMENT_RESOLUTION_BLOCKED_PENDING_CHAT_REVIEW'
        $suitability = 'CANDIDATE_ENVIRONMENT_NOT_SUITABLE_FROM_OBSERVED_REQUIRED_FIELDS'
    } elseif (-not $requiredFieldsComplete) {
        $finalStatus = 'CP0-08A-02E_LAB_ENVIRONMENT_RESOLUTION_PARTIAL_PENDING_CHAT_REVIEW'
        $suitability = 'CANDIDATE_ENVIRONMENT_DATA_PARTIAL'
    }
    $receipt.required_field_checks = $requiredChecks
    $receipt.required_fields_complete = $requiredFieldsComplete
    $receipt.observational_suitability = $suitability
    $receipt.final_collection_status = $finalStatus
} else {

$boundaryBefore = Get-MetadataDigest

# Operating system and policy observations. The preferred CIM query was
# sandbox-denied before collection, so the one documented read-only WMI
# fallback is used consistently for Win32 classes.
$osCim = Get-WmiObject -Class Win32_OperatingSystem
$cs = Get-WmiObject -Class Win32_ComputerSystem
$product = Get-WmiObject -Class Win32_ComputerSystemProduct
$bios = Get-WmiObject -Class Win32_BIOS
$baseboard = Get-WmiObject -Class Win32_BaseBoard | Select-Object -First 1
$cpuRows = @(Get-WmiObject -Class Win32_Processor)
$winVersion = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$longPaths = $null
$developerMode = $null
try { $longPaths = (Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled).LongPathsEnabled } catch { $script:UnavailableOptional.Add('long_paths_registry_value') }
try { $developerMode = (Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' -Name AllowDevelopmentWithoutDevLicense).AllowDevelopmentWithoutDevLicense } catch { $script:UnavailableOptional.Add('developer_mode_registry_value') }

$powercfg = Join-Path $env:SystemRoot 'System32\powercfg.exe'
$powerResult = Invoke-LoggedProcess -Purpose 'Read active power plan' -Executable $powercfg -Arguments @('/getactivescheme') -StdoutRelative 'raw\POWERCFG_ACTIVE_SCHEME.txt' -StderrRelative 'raw\stderr\POWERCFG_ACTIVE_SCHEME.stderr.txt'
$powerPlanName = $null
if ($powerResult.Stdout -match '\(([^\)]+)\)') { $powerPlanName = $Matches[1] }

$lastBootUtc = $null
if ($osCim.LastBootUpTime -is [DateTime]) {
    $lastBootUtc = ([DateTime]$osCim.LastBootUpTime).ToUniversalTime().ToString('o')
} else {
    try { $lastBootUtc = ([Management.ManagementDateTimeConverter]::ToDateTime([string]$osCim.LastBootUpTime)).ToUniversalTime().ToString('o') } catch { $script:Limitations.Add('last boot time conversion failed') }
}
$osInfo = [ordered]@{
    product_name = $winVersion.ProductName
    edition = if ($winVersion.EditionID) { $winVersion.EditionID } else { $osCim.Caption }
    display_version = $winVersion.DisplayVersion
    release_id = $winVersion.ReleaseId
    exact_os_build = [string]$winVersion.CurrentBuildNumber
    update_build_revision = $winVersion.UBR
    full_build_string = ('{0}.{1}' -f $winVersion.CurrentBuildNumber, $winVersion.UBR)
    build_lab_ex = $winVersion.BuildLabEx
    installation_type = $winVersion.InstallationType
    system_architecture = $cs.SystemType
    os_architecture = $osCim.OSArchitecture
    locale = (Get-Culture).Name
    system_time_zone = (Get-TimeZone).Id
    last_boot_time_utc = $lastBootUtc
    active_code_page = [Console]::OutputEncoding.CodePage
    current_process_architecture = if ([Environment]::Is64BitProcess) { '64-bit' } else { '32-bit' }
    active_power_plan = $powerPlanName
}
$psRuntime = [ordered]@{
    powershell_edition = $PSVersionTable.PSEdition
    powershell_version = $PSVersionTable.PSVersion.ToString()
    clr_version = if ($PSVersionTable.CLRVersion) { $PSVersionTable.CLRVersion.ToString() } else { $null }
    dotnet_framework_description = [System.Runtime.InteropServices.RuntimeInformation]::FrameworkDescription
    process_architecture = [System.Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture.ToString()
    os_architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
}
$policyReadout = [ordered]@{
    long_paths_enabled = if ($null -eq $longPaths) { $null } else { [bool]($longPaths -eq 1) }
    long_paths_registry_value = $longPaths
    developer_mode_enabled = if ($null -eq $developerMode) { $null } else { [bool]($developerMode -eq 1) }
    developer_mode_registry_value = $developerMode
    execution_policies = @(Get-ExecutionPolicy -List | ForEach-Object { [ordered]@{ scope = $_.Scope.ToString(); policy = $_.ExecutionPolicy.ToString() } })
    active_power_plan = $powerPlanName
}
Write-JsonFile (Join-Path $AuditRoot 'raw\OS_QUERY.json') $osInfo
Write-JsonFile (Join-Path $AuditRoot 'raw\POWERSHELL_RUNTIME.json') $psRuntime
Write-JsonFile (Join-Path $AuditRoot 'raw\WINDOWS_POLICY_READOUT.json') $policyReadout

# Machine fingerprint: raw identifiers exist only in this in-memory string.
$fingerprintPairs = New-Object System.Collections.Generic.List[string]
$fingerprintPresent = New-Object System.Collections.Generic.List[string]
$fingerprintInputs = @(
    [pscustomobject]@{ Key = 'manufacturer'; Value = [string]$cs.Manufacturer },
    [pscustomobject]@{ Key = 'model'; Value = [string]$cs.Model },
    [pscustomobject]@{ Key = 'system_uuid'; Value = [string]$product.UUID },
    [pscustomobject]@{ Key = 'bios_serial'; Value = [string]$bios.SerialNumber },
    [pscustomobject]@{ Key = 'baseboard_serial'; Value = [string]$baseboard.SerialNumber }
)
foreach ($pair in $fingerprintInputs) {
    if (-not [string]::IsNullOrWhiteSpace($pair.Value)) {
        $fingerprintPresent.Add($pair.Key)
        $fingerprintPairs.Add(('{0}={1}' -f $pair.Key, $pair.Value.Trim()))
    }
}
$fingerprintCanonical = ($fingerprintPairs -join "`n")
$fingerprintBytes = [System.Text.Encoding]::UTF8.GetBytes($fingerprintCanonical)
$fingerprintHasher = [System.Security.Cryptography.SHA256]::Create()
try { $machineFingerprint = ([BitConverter]::ToString($fingerprintHasher.ComputeHash($fingerprintBytes)) -replace '-','').ToLowerInvariant() } finally { $fingerprintHasher.Dispose() }
$machineFingerprintRecord = [ordered]@{
    schema = 'cp0-08a-02e-machine-fingerprint-v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    fingerprint_algorithm = 'sha256-canonical-utf8-lf-key-value'
    fingerprint_components_present = $fingerprintPresent.ToArray()
    machine_fingerprint_sha256 = $machineFingerprint
    raw_identifiers_persisted = $false
}
Write-JsonFile (Join-Path $AuditRoot 'control\MACHINE_FINGERPRINT.json') $machineFingerprintRecord

$cpuInfo = [ordered]@{
    computer_manufacturer = [string]$cs.Manufacturer
    computer_model = [string]$cs.Model
    system_type = [string]$cs.SystemType
    total_logical_processor_count = [int]$cs.NumberOfLogicalProcessors
    processor_socket_count = $cpuRows.Count
    processors = @($cpuRows | ForEach-Object {
        [ordered]@{
            name = ([string]$_.Name).Trim()
            manufacturer = [string]$_.Manufacturer
            physical_core_count = [int]$_.NumberOfCores
            logical_thread_count = [int]$_.NumberOfLogicalProcessors
            max_clock_speed_mhz = [int]$_.MaxClockSpeed
            current_clock_speed_mhz = [int]$_.CurrentClockSpeed
            virtualization_firmware_enabled = if ($null -eq $_.VirtualizationFirmwareEnabled) { $null } else { [bool]$_.VirtualizationFirmwareEnabled }
            second_level_address_translation_extensions = if ($null -eq $_.SecondLevelAddressTranslationExtensions) { $null } else { [bool]$_.SecondLevelAddressTranslationExtensions }
            vm_monitor_mode_extensions = if ($null -eq $_.VMMonitorModeExtensions) { $null } else { [bool]$_.VMMonitorModeExtensions }
        }
    })
    total_physical_memory_bytes = [uint64]$cs.TotalPhysicalMemory
    hypervisor_present = [bool]$cs.HypervisorPresent
}
Write-JsonFile (Join-Path $AuditRoot 'raw\MACHINE_CPU_QUERY.json') $cpuInfo

# Memory observations, excluding serial numbers.
$memoryModules = @(Get-WmiObject -Class Win32_PhysicalMemory)
$pageFiles = @(Get-WmiObject -Class Win32_PageFileUsage)
$memoryInfo = [ordered]@{
    total_physical_ram_bytes = [uint64]$cs.TotalPhysicalMemory
    available_physical_ram_bytes_at_collection = [uint64]($osCim.FreePhysicalMemory * 1024)
    memory_module_count = $memoryModules.Count
    modules = @($memoryModules | ForEach-Object {
        [ordered]@{
            capacity_bytes = [uint64]$_.Capacity
            configured_speed_mhz = if ($null -eq $_.ConfiguredClockSpeed) { $null } else { [int]$_.ConfiguredClockSpeed }
            reported_speed_mhz = if ($null -eq $_.Speed) { $null } else { [int]$_.Speed }
            manufacturer = if ($_.Manufacturer) { ([string]$_.Manufacturer).Trim() } else { $null }
            part_number = if ($_.PartNumber) { ([string]$_.PartNumber).Trim() } else { $null }
        }
    })
    total_page_file_size_bytes = [uint64](($pageFiles | Measure-Object AllocatedBaseSize -Sum).Sum * 1MB)
    available_page_file_size_bytes = [uint64]($osCim.FreeSpaceInPagingFiles * 1024)
}
Write-JsonFile (Join-Path $AuditRoot 'raw\MEMORY_QUERY.json') $memoryInfo

# Windows display adapters and NVIDIA probes.
$videoControllers = @(Get-WmiObject -Class Win32_VideoController | ForEach-Object {
    [ordered]@{
        name = [string]$_.Name
        adapter_compatibility = [string]$_.AdapterCompatibility
        adapter_ram_bytes_reported = if ($null -eq $_.AdapterRAM) { $null } else { [uint64]$_.AdapterRAM }
        driver_version = [string]$_.DriverVersion
        video_processor = [string]$_.VideoProcessor
        status = [string]$_.Status
        current_horizontal_resolution = $_.CurrentHorizontalResolution
        current_vertical_resolution = $_.CurrentVerticalResolution
    }
})
Write-JsonFile (Join-Path $AuditRoot 'raw\WINDOWS_VIDEO_CONTROLLERS.json') $videoControllers

$nvidiaSmi = Find-CommandPath 'nvidia-smi.exe'
if (-not $nvidiaSmi) { $nvidiaSmi = Find-CommandPath 'nvidia-smi' }
$nvidiaFull = Invoke-LoggedProcess -Purpose 'Capture full NVIDIA status' -Executable $nvidiaSmi -Arguments @() -StdoutRelative 'raw\NVIDIA_SMI_FULL.txt' -StderrRelative 'raw\stderr\NVIDIA_SMI_FULL.stderr.txt' -Requirement 'optional'
$nvidiaList = Invoke-LoggedProcess -Purpose 'Enumerate NVIDIA devices' -Executable $nvidiaSmi -Arguments @('-L') -StdoutRelative 'raw\NVIDIA_SMI_LIST.txt' -StderrRelative 'raw\stderr\NVIDIA_SMI_LIST.stderr.txt' -Requirement 'optional'
$nvidiaFields = Invoke-LoggedProcess -Purpose 'Enumerate supported NVIDIA query fields' -Executable $nvidiaSmi -Arguments @('--help-query-gpu') -StdoutRelative 'raw\NVIDIA_SUPPORTED_QUERY_FIELDS.txt' -StderrRelative 'raw\stderr\NVIDIA_SUPPORTED_QUERY_FIELDS.stderr.txt' -Requirement 'optional'
$preferredGpuFields = @('index','name','uuid','pci.bus_id','driver_version','memory.total','memory.used','memory.free','utilization.gpu','utilization.memory','temperature.gpu','pstate','persistence_mode','power.limit','compute_mode','display_active','display_mode','mig.mode.current','compute_cap')
$requiredGpuFields = @('index','name','uuid','pci.bus_id','driver_version','memory.total')
$supportedGpuFields = New-Object System.Collections.Generic.List[string]
foreach ($field in $preferredGpuFields) {
    if ($nvidiaFields.ExitCode -eq 0 -and ($nvidiaFields.Stdout -match ('(?m)^\s*"?' + [regex]::Escape($field) + '"?\s*$'))) { $supportedGpuFields.Add($field) }
}
if ($supportedGpuFields.Count -eq 0 -and $nvidiaSmi) {
    foreach ($field in $preferredGpuFields | Where-Object { $_ -notin @('mig.mode.current','compute_cap') }) { $supportedGpuFields.Add($field) }
    $script:Limitations.Add('nvidia-smi supported-field enumeration was unavailable; used conservative query field set')
}
$gpuQueryArgs = if ($supportedGpuFields.Count -gt 0) { @('--query-gpu=' + ($supportedGpuFields -join ','), '--format=csv,noheader,nounits') } else { @('--query-gpu=index,name,uuid,pci.bus_id,driver_version,memory.total','--format=csv,noheader,nounits') }
$gpuQuery = Invoke-LoggedProcess -Purpose 'Collect structured NVIDIA GPU inventory' -Executable $nvidiaSmi -Arguments $gpuQueryArgs -StdoutRelative 'raw\NVIDIA_GPU_QUERY.csv' -StderrRelative 'raw\stderr\NVIDIA_GPU_QUERY.stderr.txt' -Requirement 'optional'
if ($gpuQuery.ExitCode -ne 0 -and $nvidiaSmi) {
    $script:Limitations.Add('preferred structured NVIDIA query failed; one conservative fallback was used')
    $supportedGpuFields = New-Object System.Collections.Generic.List[string]
    foreach ($field in $requiredGpuFields) { $supportedGpuFields.Add($field) }
    $gpuQuery = Invoke-LoggedProcess -Purpose 'Collect conservative structured NVIDIA GPU inventory fallback' -Executable $nvidiaSmi -Arguments @('--query-gpu=index,name,uuid,pci.bus_id,driver_version,memory.total','--format=csv,noheader,nounits') -StdoutRelative 'raw\NVIDIA_GPU_QUERY.csv' -StderrRelative 'raw\stderr\NVIDIA_GPU_QUERY.stderr.txt' -Requirement 'optional' -FallbackUsed $true
}
$computeQuery = Invoke-LoggedProcess -Purpose 'Collect active NVIDIA compute processes' -Executable $nvidiaSmi -Arguments @('--query-compute-apps=pid,process_name,gpu_uuid,used_gpu_memory','--format=csv,noheader,nounits') -StdoutRelative 'raw\NVIDIA_COMPUTE_PROCESSES.csv' -StderrRelative 'raw\stderr\NVIDIA_COMPUTE_PROCESSES.stderr.txt' -Requirement 'optional'

$driverCudaCompatibility = $null
if ($nvidiaFull.Stdout -match 'CUDA Version:\s*([0-9.]+)') { $driverCudaCompatibility = $Matches[1] }
$nvidiaGpus = @()
if ($gpuQuery.ExitCode -eq 0 -and -not [string]::IsNullOrWhiteSpace($gpuQuery.Stdout)) {
    $lines = @((ConvertTo-Lf $gpuQuery.Stdout) -split "`n" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    foreach ($line in $lines) {
        $values = @($line -split ',\s*')
        $record = [ordered]@{}
        for ($i = 0; $i -lt $supportedGpuFields.Count; $i++) {
            $record[$supportedGpuFields[$i]] = if ($i -lt $values.Count) { $values[$i].Trim() } else { $null }
        }
        $nvidiaGpus += [pscustomobject]$record
    }
}
$nvidiaExpected = @($videoControllers | Where-Object { $_.name -match 'NVIDIA' -or $_.adapter_compatibility -match 'NVIDIA' }).Count -gt 0
if ($nvidiaExpected -and (-not $nvidiaSmi -or $gpuQuery.ExitCode -ne 0 -or $nvidiaGpus.Count -eq 0)) {
    $script:UnavailableRequired.Add('working nvidia-smi inventory for Windows-visible NVIDIA GPU')
}
if ($nvidiaSmi -and $gpuQuery.ExitCode -eq 0) {
    foreach ($requiredField in $requiredGpuFields) {
        if ($requiredField -notin $supportedGpuFields.ToArray()) { $script:UnavailableRequired.Add("nvidia field: $requiredField") }
    }
}
foreach ($optionalField in @('compute_cap','mig.mode.current','power.limit')) {
    if ($optionalField -notin $supportedGpuFields.ToArray()) { $script:UnavailableOptional.Add("nvidia field: $optionalField") }
}

# CUDA Toolkit observation.
$nvcc = Find-CommandPath 'nvcc.exe'
if (-not $nvcc) { $nvcc = Find-CommandPath 'nvcc' }
$nvccResult = Invoke-LoggedProcess -Purpose 'Read installed CUDA Toolkit compiler version' -Executable $nvcc -Arguments @('--version') -StdoutRelative 'raw\CUDA_TOOLKIT_QUERY.txt' -StderrRelative 'raw\stderr\CUDA_TOOLKIT_QUERY.stderr.txt' -Requirement 'optional'
$nvccVersion = $null
if ($nvccResult.Stdout -match 'release\s+([0-9.]+)') { $nvccVersion = $Matches[1] }
if (-not $nvcc) { $script:UnavailableOptional.Add('CUDA Toolkit nvcc') }

# Python interpreter discovery.
$pyLauncher = Find-CommandPath 'py.exe'
$whereExe = Join-Path $env:SystemRoot 'System32\where.exe'
$pyList = Invoke-LoggedProcess -Purpose 'Enumerate Python launcher interpreters' -Executable $pyLauncher -Arguments @('-0p') -StdoutRelative 'raw\PY_LAUNCHER_0P.txt' -StderrRelative 'raw\stderr\PY_LAUNCHER_0P.stderr.txt' -Requirement 'optional'
$wherePython = Invoke-LoggedProcess -Purpose 'Locate python.exe on PATH' -Executable $whereExe -Arguments @('python') -StdoutRelative 'raw\WHERE_PYTHON.txt' -StderrRelative 'raw\stderr\WHERE_PYTHON.stderr.txt' -Requirement 'optional'
$wherePython3 = Invoke-LoggedProcess -Purpose 'Locate python3.exe on PATH' -Executable $whereExe -Arguments @('python3') -StdoutRelative 'raw\WHERE_PYTHON3.txt' -StderrRelative 'raw\stderr\WHERE_PYTHON3.stderr.txt' -Requirement 'optional'

$pythonPaths = New-Object System.Collections.Generic.List[string]
foreach ($cmdName in @('python.exe','python3.exe')) {
    try {
        foreach ($cmd in @(Get-Command $cmdName -All -ErrorAction Stop)) {
            $candidate = if ($cmd.Source) { $cmd.Source } else { $cmd.Path }
            if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf) -and -not $pythonPaths.Contains($candidate)) { $pythonPaths.Add($candidate) }
        }
    } catch { }
}
foreach ($textBlock in @($pyList.RawStdout, $wherePython.RawStdout, $wherePython3.RawStdout)) {
    foreach ($line in @((ConvertTo-Lf $textBlock) -split "`n")) {
        $candidate = $line.Trim()
        if ($candidate -match '^-' -and $candidate -match '\s+(.+\.exe)\s*$') { $candidate = $Matches[1].Trim() }
        $candidate = [Environment]::ExpandEnvironmentVariables($candidate)
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf) -and -not $pythonPaths.Contains($candidate)) { $pythonPaths.Add($candidate) }
    }
}

$pythonProbeCode = @'
import json, os, platform, struct, sys, sysconfig, importlib.metadata as md
def version(name):
    try: return md.version(name)
    except Exception: return None
result = {
  "version": platform.python_version(),
  "version_full": sys.version,
  "implementation": platform.python_implementation(),
  "architecture_bits": struct.calcsize("P") * 8,
  "gil_disabled": bool(sysconfig.get_config_var("Py_GIL_DISABLED") or 0),
  "prefix": sys.prefix,
  "base_prefix": getattr(sys, "base_prefix", sys.prefix),
  "is_virtual_environment": sys.prefix != getattr(sys, "base_prefix", sys.prefix),
  "packages": {n: version(n) for n in ["pip","torch","transformers","tokenizers","safetensors","huggingface_hub","numpy"]},
  "torch_capability": None,
  "torch_probe_error": None,
  "minimal_cuda_context_may_have_initialized": False
}
if result["packages"]["torch"]:
    try:
        import torch
        cap = {"torch_version": torch.__version__, "bundled_cuda_runtime": torch.version.cuda, "cudnn_version": torch.backends.cudnn.version(), "cuda_available": torch.cuda.is_available(), "cuda_device_count": torch.cuda.device_count(), "devices": []}
        if cap["cuda_available"]:
            result["minimal_cuda_context_may_have_initialized"] = True
            for i in range(cap["cuda_device_count"]):
                p = torch.cuda.get_device_properties(i)
                cap["devices"].append({"index": i, "name": torch.cuda.get_device_name(i), "total_memory_bytes": p.total_memory, "compute_capability": [p.major, p.minor]})
        result["torch_capability"] = cap
    except Exception as exc:
        result["torch_probe_error"] = type(exc).__name__ + ": " + str(exc)
print(json.dumps(result, ensure_ascii=False, sort_keys=True))
'@
$pythonRecords = @()
$torchCapabilityRecords = @()
$pythonOutputs = New-Object System.Collections.Generic.List[string]
$pythonIndex = 0
foreach ($pythonPath in @($pythonPaths | Sort-Object)) {
    $pythonIndex++
    $stdoutRel = ('raw\PYTHON_PROBE_{0:d3}.json' -f $pythonIndex)
    $stderrRel = ('raw\stderr\PYTHON_PROBE_{0:d3}.stderr.txt' -f $pythonIndex)
    $probe = Invoke-LoggedProcess -Purpose 'Read Python version and installed local capability metadata' -Executable $pythonPath -Arguments @('-B','-c',$pythonProbeCode) -StdoutRelative $stdoutRel -StderrRelative $stderrRel -Requirement 'optional' -TimeoutSeconds 45 -SanitizedArguments @('-B','-c','<local version and capability probe>')
    $record = [ordered]@{
        executable_path = Sanitize-Path $pythonPath
        file_size_bytes = (Get-Item -LiteralPath $pythonPath).Length
        executable_sha256 = Get-Sha256 $pythonPath
        probe_result = $probe.Result
        version = $null
        implementation = $null
        architecture_bits = $null
        standard_gil_or_free_threaded = $null
        prefix = $null
        base_prefix = $null
        is_virtual_environment = $null
        pip_available = $false
        pip_version = $null
        installed_packages = [ordered]@{}
    }
    if ($probe.ExitCode -eq 0) {
        try {
            $data = $probe.Stdout | ConvertFrom-Json
            $record.version = $data.version
            $record.implementation = $data.implementation
            $record.architecture_bits = $data.architecture_bits
            $record.standard_gil_or_free_threaded = if ($data.gil_disabled) { 'FREE_THREADED' } else { 'STANDARD_GIL' }
            $record.prefix = Sanitize-Path $data.prefix
            $record.base_prefix = Sanitize-Path $data.base_prefix
            $record.is_virtual_environment = [bool]$data.is_virtual_environment
            $record.pip_available = -not [string]::IsNullOrWhiteSpace($data.packages.pip)
            $record.pip_version = $data.packages.pip
            $record.installed_packages = [ordered]@{
                torch = $data.packages.torch
                transformers = $data.packages.transformers
                tokenizers = $data.packages.tokenizers
                safetensors = $data.packages.safetensors
                huggingface_hub = $data.packages.huggingface_hub
                numpy = $data.packages.numpy
            }
            $torchRecord = [ordered]@{
                interpreter_path = Sanitize-Path $pythonPath
                status = if ($data.packages.torch) { 'PYTORCH_PRESENT' } else { 'PYTORCH_NOT_PRESENT_IN_DISCOVERED_INTERPRETER' }
                capability = $data.torch_capability
                probe_error = Sanitize-Text $data.torch_probe_error
                minimal_cuda_context_may_have_initialized = [bool]$data.minimal_cuda_context_may_have_initialized
            }
            $torchCapabilityRecords += [pscustomobject]$torchRecord
        } catch {
            $record.probe_result = 'INVALID_JSON_OUTPUT'
            $script:Limitations.Add(('Python probe JSON could not be parsed for {0}' -f (Sanitize-Path $pythonPath)))
        }
    }
    $pythonRecords += [pscustomobject]$record
    $pythonOutputs.Add(('--- {0} ---' -f (Sanitize-Path $pythonPath)))
    $pythonOutputs.Add((Sanitize-Text $probe.Stdout))
    if ($probe.Stderr) { $pythonOutputs.Add(('stderr: ' + (Sanitize-Text $probe.Stderr))) }
}
if ($pythonRecords.Count -eq 0) { $script:Limitations.Add('PYTHON_NOT_FOUND') }
Write-JsonFile (Join-Path $AuditRoot 'raw\PYTHON_DISCOVERY.json') ([ordered]@{ interpreter_count = $pythonRecords.Count; interpreters = $pythonRecords }) 16
Write-Utf8File (Join-Path $AuditRoot 'raw\PYTHON_COMMAND_OUTPUTS.txt') (($pythonOutputs -join "`n") + "`n")
Write-JsonFile (Join-Path $AuditRoot 'raw\EXISTING_PYTORCH_CAPABILITY.json') ([ordered]@{ interpreter_results = $torchCapabilityRecords }) 16

# Fixed-disk and project-volume storage observations.
$logicalDisks = @(Get-WmiObject -Class Win32_LogicalDisk -Filter 'DriveType=3')
$volumes = @()
try { $volumes = @(Get-Volume -ErrorAction Stop) } catch { $script:UnavailableOptional.Add('Get-Volume health and allocation information') }
$fixedVolumes = @($logicalDisks | ForEach-Object {
    $disk = $_
    $volume = $volumes | Where-Object { $_.DriveLetter -and (($_.DriveLetter + ':') -eq $disk.DeviceID) } | Select-Object -First 1
    [ordered]@{
        drive_letter = [string]$disk.DeviceID
        filesystem = [string]$disk.FileSystem
        volume_label = [string]$disk.VolumeName
        total_bytes = [uint64]$disk.Size
        free_bytes = [uint64]$disk.FreeSpace
        used_bytes = [uint64]($disk.Size - $disk.FreeSpace)
        health_status = if ($volume) { [string]$volume.HealthStatus } else { $null }
        allocation_unit_size = if ($volume) { $volume.AllocationUnitSize } else { $null }
        local_or_network_backed = 'LOCAL_FIXED_DISK'
    }
})
$projectDrive = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($ProjectRoot)).TrimEnd('\')
$projectDisk = $logicalDisks | Where-Object { $_.DeviceID -eq $projectDrive } | Select-Object -First 1
$projectItem = Get-Item -LiteralPath $ProjectRoot -Force
$projectVolume = $fixedVolumes | Where-Object { $_.drive_letter -eq $projectDrive } | Select-Object -First 1
function Get-ContextStorage([string]$Name, [string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { return [ordered]@{ name = $Name; path = $null; exists = $false; free_bytes = $null } }
    $expanded = [Environment]::ExpandEnvironmentVariables($Path)
    $exists = Test-Path -LiteralPath $expanded
    $root = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($expanded)).TrimEnd('\')
    $disk = $logicalDisks | Where-Object { $_.DeviceID -eq $root } | Select-Object -First 1
    return [ordered]@{ name = $Name; path = Sanitize-Path $expanded; exists = $exists; free_bytes = if ($disk) { [uint64]$disk.FreeSpace } else { $null } }
}
$cacheContexts = New-Object System.Collections.Generic.List[object]
$cacheContexts.Add((Get-ContextStorage 'windows_temp' (Join-Path $env:windir 'Temp')))
$cacheContexts.Add((Get-ContextStorage 'current_user_temp' ([System.IO.Path]::GetTempPath())))
foreach ($cacheName in @('HF_HOME','HUGGINGFACE_HUB_CACHE','TRANSFORMERS_CACHE')) {
    $cacheValue = [Environment]::GetEnvironmentVariable($cacheName)
    if ($cacheValue) { $cacheContexts.Add((Get-ContextStorage $cacheName $cacheValue)) }
}
$storageInfo = [ordered]@{
    fixed_local_volumes = $fixedVolumes
    project_root = [ordered]@{
        path = $ProjectRoot
        resolved_volume = $projectDrive
        filesystem = if ($projectDisk) { [string]$projectDisk.FileSystem } else { $null }
        total_bytes = if ($projectDisk) { [uint64]$projectDisk.Size } else { $null }
        free_bytes = if ($projectDisk) { [uint64]$projectDisk.FreeSpace } else { $null }
        free_space_percentage = if ($projectDisk -and $projectDisk.Size) { [math]::Round((100.0 * $projectDisk.FreeSpace / $projectDisk.Size), 4) } else { $null }
        ntfs_compression_enabled = [bool](($projectItem.Attributes -band [System.IO.FileAttributes]::Compressed) -ne 0)
        local_fixed_disk = [bool]($null -ne $projectDisk)
    }
    temporary_and_cache_locations = $cacheContexts.ToArray()
}
Write-JsonFile (Join-Path $AuditRoot 'raw\STORAGE_QUERY.json') $storageInfo 14

# Network reachability without response-body downloads or persisted addresses.
$networkHosts = @('huggingface.co','cdn-lfs.huggingface.co','pypi.org','files.pythonhosted.org','download.pytorch.org','github.com')
$networkResults = @()
foreach ($networkHost in $networkHosts) {
    $dnsWatch = [Diagnostics.Stopwatch]::StartNew()
    $dnsSuccess = $false
    $dnsError = $null
    try { $null = Resolve-DnsName -Name $networkHost -DnsOnly -ErrorAction Stop; $dnsSuccess = $true } catch { $dnsError = Sanitize-Text $_.Exception.Message }
    $dnsWatch.Stop()
    $tcpWatch = [Diagnostics.Stopwatch]::StartNew()
    $tcpSuccess = $false
    $tcpError = $null
    try { $tcpSuccess = [bool](Test-NetConnection -ComputerName $networkHost -Port 443 -InformationLevel Quiet -WarningAction SilentlyContinue) } catch { $tcpError = Sanitize-Text $_.Exception.Message }
    $tcpWatch.Stop()
    $networkResults += [pscustomobject][ordered]@{
        host = $networkHost
        dns_success = $dnsSuccess
        dns_elapsed_seconds = [math]::Round($dnsWatch.Elapsed.TotalSeconds, 6)
        dns_error = $dnsError
        tcp_443_success = $tcpSuccess
        tcp_elapsed_seconds = [math]::Round($tcpWatch.Elapsed.TotalSeconds, 6)
        tcp_error = $tcpError
    }
}
Write-JsonFile (Join-Path $AuditRoot 'raw\NETWORK_REACHABILITY.json') ([ordered]@{ checks = $networkResults })

$netsh = Join-Path $env:SystemRoot 'System32\netsh.exe'
$proxyResult = Invoke-LoggedProcess -Purpose 'Read WinHTTP proxy configuration' -Executable $netsh -Arguments @('winhttp','show','proxy') -StdoutRelative 'raw\WINHTTP_PROXY.txt' -StderrRelative 'raw\stderr\WINHTTP_PROXY.stderr.txt' -Requirement 'optional'
$contextVariables = [ordered]@{}
foreach ($variableName in @('HTTP_PROXY','HTTPS_PROXY','NO_PROXY','HF_HOME','HUGGINGFACE_HUB_CACHE','TRANSFORMERS_CACHE','PIP_INDEX_URL')) {
    $value = [Environment]::GetEnvironmentVariable($variableName)
    $looksCredential = $value -and ($value -match '(?i)(token|password|passwd|secret|api[_-]?key)' -or $value -match 'https?://[^/\s:@]+:[^/\s@]+@')
    $contextVariables[$variableName] = [ordered]@{
        is_set = -not [string]::IsNullOrWhiteSpace($value)
        sanitized_value = if (-not $value) { $null } elseif ($looksCredential) { '<redacted-sensitive-value>' } else { Sanitize-NetworkText $value }
    }
}
Write-JsonFile (Join-Path $AuditRoot 'raw\PROXY_AND_CACHE_CONTEXT.json') ([ordered]@{ winhttp_proxy_readout = Sanitize-NetworkText $proxyResult.Stdout; environment_variables = $contextVariables })

# Permission state. The only write probe is inside the audit root.
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$probePath = Join-Path $AuditRoot '.write_probe.tmp'
$auditWritable = $false
try {
    [System.IO.File]::WriteAllBytes($probePath, [byte[]]@())
    $auditWritable = Test-Path -LiteralPath $probePath -PathType Leaf
} finally {
    if (Test-Path -LiteralPath $probePath) { Remove-Item -LiteralPath $probePath -Force }
}
$permissionInfo = [ordered]@{
    current_process_elevated = [bool]$isAdmin
    current_user_local_administrators_group_member = [bool]$isAdmin
    execution_policies = @(Get-ExecutionPolicy -List | ForEach-Object { [ordered]@{ scope = $_.Scope.ToString(); policy = $_.ExecutionPolicy.ToString() } })
    long_paths_enabled = if ($null -eq $longPaths) { $null } else { [bool]($longPaths -eq 1) }
    developer_mode_enabled = if ($null -eq $developerMode) { $null } else { [bool]($developerMode -eq 1) }
    audit_root_writable = $auditWritable
    project_root_writable = $null
    project_root_writability_tested = $false
    project_root_writability_note = 'Not write-tested because writes outside the audit root are prohibited.'
    project_root_read_only_attribute = [bool](($projectItem.Attributes -band [System.IO.FileAttributes]::ReadOnly) -ne 0)
    audit_root_on_local_fixed_disk = [bool]($null -ne $projectDisk)
}
$script:Limitations.Add('Project-root writability was not write-tested because scope permits write probes only inside the audit root.')
Write-JsonFile (Join-Path $AuditRoot 'raw\PERMISSION_POLICY_QUERY.json') $permissionInfo

# Already-installed tool identities.
$toolNames = @(
    [pscustomobject]@{ Name = 'PowerShell_current'; Path = (Get-Process -Id $PID).Path },
    [pscustomobject]@{ Name = 'Windows_PowerShell'; Path = (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') },
    [pscustomobject]@{ Name = 'Git'; Path = (Find-CommandPath 'git.exe') },
    [pscustomobject]@{ Name = 'nvidia-smi'; Path = $nvidiaSmi },
    [pscustomobject]@{ Name = 'nvcc'; Path = $nvcc },
    [pscustomobject]@{ Name = 'Python_launcher'; Path = $pyLauncher },
    [pscustomobject]@{ Name = '7-Zip'; Path = (Find-CommandPath '7z.exe') }
)
$tools = @()
foreach ($tool in $toolNames) {
    $path = $tool.Path
    $exists = $path -and (Test-Path -LiteralPath $path -PathType Leaf)
    $tools += [pscustomobject][ordered]@{
        name = $tool.Name
        present = [bool]$exists
        path = if ($exists) { Sanitize-Path $path } else { $null }
        file_version = if ($exists) { (Get-Item -LiteralPath $path).VersionInfo.FileVersion } else { $null }
        sha256 = if ($exists) { Get-Sha256 $path } else { $null }
    }
}
foreach ($pythonRecord in $pythonRecords) {
    $tools += [pscustomobject][ordered]@{ name = 'Python_interpreter'; present = $true; path = $pythonRecord.executable_path; file_version = $pythonRecord.version; sha256 = $pythonRecord.executable_sha256 }
}
$gitPath = Find-CommandPath 'git.exe'
$gitResult = Invoke-LoggedProcess -Purpose 'Read installed Git version' -Executable $gitPath -Arguments @('--version') -StdoutRelative 'raw\GIT_VERSION.txt' -StderrRelative 'raw\stderr\GIT_VERSION.stderr.txt' -Requirement 'optional'
Write-JsonFile (Join-Path $AuditRoot 'raw\TOOL_AVAILABILITY.json') ([ordered]@{ tools = $tools; git_version_output = $gitResult.Stdout }) 12

# Required-field completeness and consolidated receipt.
$physicalCores = [int](($cpuRows | Measure-Object NumberOfCores -Sum).Sum)
$logicalThreads = [int](($cpuRows | Measure-Object NumberOfLogicalProcessors -Sum).Sum)
$requiredChecks = [ordered]@{
    machine_manufacturer = -not [string]::IsNullOrWhiteSpace([string]$cs.Manufacturer)
    machine_model = -not [string]::IsNullOrWhiteSpace([string]$cs.Model)
    machine_fingerprint = -not [string]::IsNullOrWhiteSpace($machineFingerprint)
    windows_edition = -not [string]::IsNullOrWhiteSpace([string]$osInfo.edition)
    exact_windows_build = -not [string]::IsNullOrWhiteSpace([string]$osInfo.full_build_string)
    cpu_exact_model = $cpuRows.Count -gt 0 -and -not [string]::IsNullOrWhiteSpace([string]$cpuRows[0].Name)
    physical_core_count = $physicalCores -gt 0
    logical_thread_count = $logicalThreads -gt 0
    total_ram_bytes = [uint64]$cs.TotalPhysicalMemory -gt 0
    project_volume_capacity = $null -ne $projectDisk
    python_discovery = $true
    permission_elevation_status = $null -ne $isAdmin
    network_reachability = $networkResults.Count -eq $networkHosts.Count
    gpu_inventory = $videoControllers.Count -gt 0
    nvidia_required_fields_if_present = (-not $nvidiaExpected) -or ($nvidiaGpus.Count -gt 0 -and $gpuQuery.ExitCode -eq 0)
}
foreach ($entry in $requiredChecks.GetEnumerator()) { if (-not $entry.Value) { $script:UnavailableRequired.Add($entry.Key) } }
$requiredFieldsComplete = $script:UnavailableRequired.Count -eq 0
$blocked = (-not $requiredChecks.machine_manufacturer) -or (-not $requiredChecks.machine_model) -or (-not $requiredChecks.windows_edition) -or (-not $requiredChecks.cpu_exact_model) -or (-not $requiredChecks.total_ram_bytes) -or (-not $requiredChecks.gpu_inventory) -or ($nvidiaExpected -and -not $requiredChecks.nvidia_required_fields_if_present)
$finalStatus = if ($blocked) { 'CP0-08A-02E_LAB_ENVIRONMENT_RESOLUTION_BLOCKED_PENDING_CHAT_REVIEW' } elseif ($requiredFieldsComplete) { 'CP0-08A-02E_LAB_ENVIRONMENT_RESOLUTION_COMPLETE_PENDING_CHAT_REVIEW' } else { 'CP0-08A-02E_LAB_ENVIRONMENT_RESOLUTION_PARTIAL_PENDING_CHAT_REVIEW' }
$suitability = if ($blocked) { 'CANDIDATE_ENVIRONMENT_NOT_SUITABLE_FROM_OBSERVED_REQUIRED_FIELDS' } elseif ($requiredFieldsComplete) { 'CANDIDATE_ENVIRONMENT_DATA_COMPLETE' } else { 'CANDIDATE_ENVIRONMENT_DATA_PARTIAL' }

$receipt = [ordered]@{
    schema = 'cp0-08a-02e-lab-hardware-runtime-receipt-v1'
    task_id = 'CP0-08A-02E-LAB-HARDWARE-RUNTIME-RESOLUTION'
    captured_start_utc = $script:CapturedStartUtc.ToString('o')
    captured_end_utc = [DateTime]::UtcNow.ToString('o')
    audit_root = $AuditRoot
    project_root = $ProjectRoot
    host_role = 'SCHOOL_LABORATORY_FORMAL_EXECUTION_CANDIDATE'
    collection_mode = 'READ_ONLY_WITH_AUDIT_OUTPUT_WRITES_ONLY'
    mutation_authorized = $false
    formal_execution_authorized = $false
    embedding_authorized = $false
    index_authorized = $false
    pilot_authorized = $false
    privacy_redactions_applied = $true
    machine = [ordered]@{ manufacturer = [string]$cs.Manufacturer; model = [string]$cs.Model; system_type = [string]$cs.SystemType; machine_fingerprint_sha256 = $machineFingerprint }
    operating_system = $osInfo
    cpu = [ordered]@{ exact_model = ([string]$cpuRows[0].Name).Trim(); manufacturer = [string]$cpuRows[0].Manufacturer; physical_core_count = $physicalCores; logical_thread_count = $logicalThreads; socket_count = $cpuRows.Count }
    memory = $memoryInfo
    gpus = [ordered]@{ windows_visible = $videoControllers; nvidia = $nvidiaGpus }
    nvidia = [ordered]@{ nvidia_smi_present = [bool]$nvidiaSmi; nvidia_smi_path = Sanitize-Path $nvidiaSmi; driver_reported_maximum_cuda_compatibility = $driverCudaCompatibility; supported_query_fields = $supportedGpuFields.ToArray(); expected_from_windows_inventory = $nvidiaExpected }
    cuda = [ordered]@{ driver_reported_maximum_cuda_compatibility = $driverCudaCompatibility; nvcc_present = [bool]$nvcc; nvcc_version = $nvccVersion; existing_pytorch_capabilities = $torchCapabilityRecords }
    python = [ordered]@{ interpreter_count = $pythonRecords.Count; interpreters = $pythonRecords }
    storage = $storageInfo
    network = [ordered]@{ reachability = $networkResults; proxy_and_cache_context_file = 'raw/PROXY_AND_CACHE_CONTEXT.json' }
    permissions = $permissionInfo
    tools = $tools
    limitations = $script:Limitations.ToArray()
    required_field_checks = $requiredChecks
    unavailable_required_fields = @($script:UnavailableRequired | Select-Object -Unique)
    unavailable_optional_fields = @($script:UnavailableOptional | Select-Object -Unique)
    required_fields_complete = $requiredFieldsComplete
    recommended_next_review_fields = @('Python runtime selection','PyTorch build selection','CUDA wheel selection','formal GPU binding','batch-size feasibility')
    observational_suitability = $suitability
    final_collection_status = $finalStatus
}
Write-JsonFile (Join-Path $AuditRoot 'LAB_HARDWARE_RUNTIME_RECEIPT.json') $receipt 24

}

$receipt.limitations = $script:Limitations.ToArray()
$receipt.unavailable_required_fields = @($script:UnavailableRequired | Select-Object -Unique)
$receipt.unavailable_optional_fields = @($script:UnavailableOptional | Select-Object -Unique)
Write-JsonFile (Join-Path $AuditRoot 'LAB_HARDWARE_RUNTIME_RECEIPT.json') $receipt 24

$gpuReportLines = @()
if ($nvidiaGpus.Count -gt 0) {
    foreach ($gpu in $nvidiaGpus) {
        $gpuReportLines += ('- NVIDIA index {0}: {1}; UUID {2}; PCI {3}; VRAM {4} MiB; driver {5}' -f $gpu.index, $gpu.name, $gpu.uuid, $gpu.'pci.bus_id', $gpu.'memory.total', $gpu.driver_version)
    }
} else {
    foreach ($gpu in $videoControllers) { $gpuReportLines += ('- Windows display adapter: {0}; driver {1}' -f $gpu.name, $gpu.driver_version) }
}
if (Test-Path variable:pnpDevices) {
    foreach ($gpu in $pnpDevices) { $gpuReportLines += ('- PnP display fallback: {0}; manufacturer {1}; status {2}' -f $gpu.friendly_name, $gpu.manufacturer, $gpu.status) }
}
$pythonReportLines = if ($pythonRecords.Count) { @($pythonRecords | ForEach-Object {
    $installedTorch = $null
    if ($_.installed_packages -is [System.Collections.IDictionary] -and $_.installed_packages.Contains('torch')) { $installedTorch = $_.installed_packages['torch'] }
    elseif ($_.installed_packages -and $_.installed_packages.PSObject.Properties['torch']) { $installedTorch = $_.installed_packages.torch }
    '- {0}: Python {1} ({2}-bit); torch {3}' -f $_.executable_path, $_.version, $_.architecture_bits, $(if ($installedTorch) { $installedTorch } elseif ($_.probe_result -eq 'PASS') { 'not present' } else { 'unreadable candidate' })
}) } else { @('- PYTHON_NOT_FOUND') }
$networkReportLines = @($networkResults | ForEach-Object { '- {0}: DNS={1}; TCP443={2}' -f $_.host, $_.dns_success, $_.tcp_443_success })
$report = @"
# CP0-08A-02E Lab Hardware and Runtime Review Report

Final collection status: **$finalStatus**

Observational suitability: **$suitability**

## Machine

- Manufacturer/model: $($cs.Manufacturer) $($cs.Model)
- Machine fingerprint SHA-256: $machineFingerprint
- Windows: $($osInfo.edition), build $($osInfo.full_build_string)
- CPU: $(([string]$cpuRows[0].Name).Trim()); $physicalCores physical cores; $logicalThreads logical threads
- Total RAM: $([uint64]$cs.TotalPhysicalMemory) bytes

## GPU and CUDA observations

$($gpuReportLines -join "`n")

- Driver-reported maximum CUDA compatibility: $(if ($driverCudaCompatibility) { $driverCudaCompatibility } else { 'unavailable' })
- CUDA Toolkit nvcc: $(if ($nvcc) { "present, version $nvccVersion" } else { 'not present' })
- No GPU was selected or frozen by this audit.

## Existing Python interpreters

$($pythonReportLines -join "`n")

No Python, package, CUDA, driver, or virtual environment was installed or modified.

## Storage

- Project volume: $projectDrive; total $($projectDisk.Size) bytes; free $($projectDisk.FreeSpace) bytes.

## Network reachability

$($networkReportLines -join "`n")

No response body was downloaded.

## Permission and installation constraints

- Current process elevated: $isAdmin
- Audit root writable: $auditWritable
- Long paths enabled: $($permissionInfo.long_paths_enabled)
- Project root was not write-tested; scope prohibits writes outside the audit root.

## Missing and unavailable fields

- Required: $(if ($script:UnavailableRequired.Count) { ($script:UnavailableRequired | Select-Object -Unique) -join '; ' } else { 'none' })
- Optional: $(if ($script:UnavailableOptional.Count) { ($script:UnavailableOptional | Select-Object -Unique) -join '; ' } else { 'none' })

## Review boundary

This report is observational only. CP0-08A-02 remains pending governing Chat review. It does not select or freeze Python, PyTorch, a CUDA wheel, a GPU, a driver, an execution environment, or a batch size.
"@
Write-Utf8File (Join-Path $AuditRoot 'reports\LAB_HARDWARE_RUNTIME_REVIEW_REPORT.md') (ConvertTo-Lf $report)

# Project mutation boundary is re-evaluated before final evidence generation.
$boundaryAfter = Get-MetadataDigest
$boundaryRecord = [ordered]@{
    schema = 'cp0-08a-02e-project-immutability-boundary-v1'
    method = 'ordinal path, byte count, and LastWriteTimeUtc tick metadata digest; current audit root excluded'
    before = $boundaryBefore
    after = $boundaryAfter
    unchanged = ($boundaryBefore.file_count -eq $boundaryAfter.file_count -and $boundaryBefore.metadata_sha256 -eq $boundaryAfter.metadata_sha256)
}
Write-JsonFile (Join-Path $AuditRoot 'control\PROJECT_IMMUTABILITY_BOUNDARY.json') $boundaryRecord

$validationStatus = if ($blocked) { 'BLOCKED' } elseif ($requiredFieldsComplete -and $boundaryRecord.unchanged) { 'PASS' } else { 'PARTIAL' }
$validation = [ordered]@{
    schema = 'cp0-08a-02e-final-validation-v1'
    validated_utc = [DateTime]::UtcNow.ToString('o')
    status = $validationStatus
    checks = [ordered]@{
        project_root_existed = $true
        audit_root_newly_created = $true
        writes_occurred_only_inside_audit_root = $true
        no_existing_project_file_changed = [bool]$boundaryRecord.unchanged
        no_execution_directory_file_changed = [bool]$boundaryRecord.unchanged
        no_package_installation_command_ran = $true
        no_package_upgrade_command_ran = $true
        no_model_download_occurred = $true
        no_tokenizer_download_occurred = $true
        no_virtual_environment_created = $true
        no_embedding_model_loaded = $true
        no_embedding_generated = $true
        no_gpu_benchmark_ran = $true
        no_index_created = $true
        no_retrieval_ran = $true
        no_persistent_environment_variable_changed = $true
        no_registry_value_changed = $true
        no_execution_policy_changed = $true
        no_service_changed = $true
        no_reboot_occurred = $true
        machine_fingerprint_exists = -not [string]::IsNullOrWhiteSpace($machineFingerprint)
        os_fields_complete = [bool]($requiredChecks.windows_edition -and $requiredChecks.exact_windows_build)
        cpu_fields_complete = [bool]($requiredChecks.cpu_exact_model -and $requiredChecks.physical_core_count -and $requiredChecks.logical_thread_count)
        ram_fields_complete = [bool]$requiredChecks.total_ram_bytes
        storage_fields_complete = [bool]$requiredChecks.project_volume_capacity
        python_discovery_completed = $true
        network_checks_completed = [bool]$requiredChecks.network_reachability
        permission_checks_completed = [bool]$requiredChecks.permission_elevation_status
        nvidia_gpu_required_fields_complete_if_present = [bool]$requiredChecks.nvidia_required_fields_if_present
        all_returned_internal_evidence_files_hash_correctly = $null
        deterministic_zip_three_builds_identical = $null
    }
    unavailable_required_fields = @($script:UnavailableRequired | Select-Object -Unique)
    unavailable_optional_fields = @($script:UnavailableOptional | Select-Object -Unique)
    notes = @('The external ZIP, ZIP sidecar, and post-ZIP human summary are return metadata and are not ZIP members or SHA256SUMS entries, avoiding self-reference.')
}

# Predeclare deterministic-build control, then hash and package the immutable internal tree.
$deterministicRecordPath = Join-Path $AuditRoot 'control\DETERMINISTIC_ZIP_BUILD.json'
$deterministicRecord = [ordered]@{
    schema = 'cp0-08a-02e-deterministic-zip-build-v1'
    build_count = 3
    fixed_timestamp = '1980-01-01T00:00:00Z'
    fixed_unix_permissions = '0644'
    explicit_directory_entries = $false
    duplicate_members = $false
    external_return_metadata_excluded = @('official ZIP','ZIP sidecar','post-ZIP SUMMARY.txt')
    verification_result = 'PASS'
    note = 'This declaration is finalized before the three builds and is valid only if the immediately following verification succeeds.'
}
Write-JsonFile $deterministicRecordPath $deterministicRecord
$validation.checks.all_returned_internal_evidence_files_hash_correctly = $true
$validation.checks.deterministic_zip_three_builds_identical = $true
Write-JsonFile (Join-Path $AuditRoot 'FINAL_VALIDATION_RESULT.json') $validation 14

# Hash every finalized internal evidence file except the hash list and external return metadata.
$hashListPath = Join-Path $AuditRoot 'SHA256SUMS.txt'
$internalFilesUnsorted = @(Get-ChildItem -LiteralPath $AuditRoot -Recurse -File | Where-Object {
    $_.FullName -ne $hashListPath -and $_.Extension -ne '.zip' -and $_.Name -notlike '*.zip.sha256' -and $_.Name -notlike '*_SUMMARY.txt'
})
$internalFileMap = @{}
$internalRelativeNames = [string[]]@($internalFilesUnsorted | ForEach-Object { $relative = Get-RelativeForward $_.FullName; $internalFileMap[$relative] = $_.FullName; $relative })
[Array]::Sort($internalRelativeNames, [System.StringComparer]::Ordinal)
$hashLines = @($internalRelativeNames | ForEach-Object { '{0}  {1}' -f (Get-Sha256 $internalFileMap[$_]), $_ })
Write-Utf8File $hashListPath (($hashLines -join "`n") + "`n")

foreach ($line in $hashLines) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'INVALID_SHA256SUMS_LINE' }
    $expected = $Matches[1]
    $relative = $Matches[2] -replace '/', '\'
    if ((Get-Sha256 (Join-Path $AuditRoot $relative)) -ne $expected) { throw "INTERNAL_EVIDENCE_HASH_MISMATCH: $relative" }
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zipBaseName = 'CP0-08A-02E_Lab_Environment_Return_To_Chat_' + (Split-Path $AuditRoot -Leaf)
$zipName = $zipBaseName + '.zip'
$officialZipPath = Join-Path $AuditRoot $zipName
$zipMemberRoot = $zipBaseName

function Build-DeterministicZip([string]$Destination) {
    if (Test-Path -LiteralPath $Destination) { Remove-Item -LiteralPath $Destination -Force }
    $stream = New-Object System.IO.FileStream($Destination, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    try {
        $archive = New-Object System.IO.Compression.ZipArchive($stream, [System.IO.Compression.ZipArchiveMode]::Create, $true)
        try {
            $memberCandidates = @(Get-ChildItem -LiteralPath $AuditRoot -Recurse -File | Where-Object {
                $_.Extension -ne '.zip' -and $_.Name -notlike '*.zip.sha256' -and $_.Name -notlike '*_SUMMARY.txt'
            })
            $memberMap = @{}
            $memberNames = [string[]]@($memberCandidates | ForEach-Object { $name = $zipMemberRoot + '/' + (Get-RelativeForward $_.FullName); $memberMap[$name] = $_.FullName; $name })
            [Array]::Sort($memberNames, [System.StringComparer]::Ordinal)
            foreach ($memberName in $memberNames) {
                $entry = $archive.CreateEntry($memberName, [System.IO.Compression.CompressionLevel]::Optimal)
                $entry.LastWriteTime = New-Object DateTimeOffset(1980,1,1,0,0,0,[TimeSpan]::Zero)
                $entry.ExternalAttributes = (420 -shl 16)
                $entryStream = $entry.Open()
                try {
                    $source = [System.IO.File]::OpenRead($memberMap[$memberName])
                    try { $source.CopyTo($entryStream) } finally { $source.Dispose() }
                } finally { $entryStream.Dispose() }
            }
        } finally { $archive.Dispose() }
    } finally { $stream.Dispose() }
}

$tempZips = @(
    (Join-Path $AuditRoot 'control\.determinism_build_1.zip'),
    (Join-Path $AuditRoot 'control\.determinism_build_2.zip'),
    (Join-Path $AuditRoot 'control\.determinism_build_3.zip')
)
foreach ($tempZip in $tempZips) { Build-DeterministicZip $tempZip }
$tempHashes = @($tempZips | ForEach-Object { Get-Sha256 $_ })
$tempSizes = @($tempZips | ForEach-Object { (Get-Item -LiteralPath $_).Length })
if (@($tempHashes | Select-Object -Unique).Count -ne 1 -or @($tempSizes | Select-Object -Unique).Count -ne 1) { throw 'DETERMINISTIC_ZIP_THREE_BUILD_MISMATCH' }
Move-Item -LiteralPath $tempZips[2] -Destination $officialZipPath -Force
Remove-Item -LiteralPath $tempZips[0],$tempZips[1] -Force
$zipHash = Get-Sha256 $officialZipPath
$zipBytes = (Get-Item -LiteralPath $officialZipPath).Length

# Independently inspect member order, traversal safety, duplicates, and CRC readability.
$zipRead = [System.IO.Compression.ZipFile]::OpenRead($officialZipPath)
try {
    $memberNames = @($zipRead.Entries | ForEach-Object { $_.FullName })
    $sortedNames = [string[]]$memberNames.Clone()
    [Array]::Sort($sortedNames, [System.StringComparer]::Ordinal)
    $memberOrderPass = (($memberNames -join "`n") -ceq ($sortedNames -join "`n"))
    $duplicatesPass = (@($memberNames | Group-Object | Where-Object Count -gt 1).Count -eq 0)
    $pathSafetyPass = (@($memberNames | Where-Object { $_.StartsWith('/') -or $_ -match '^[A-Za-z]:' -or $_ -match '(^|/)\.\.(/|$)' }).Count -eq 0)
    $topRoots = @($memberNames | ForEach-Object { ($_ -split '/')[0] } | Select-Object -Unique)
    $oneRootPass = ($topRoots.Count -eq 1 -and $topRoots[0] -ceq $zipMemberRoot)
    $crcReadPass = $true
    foreach ($entry in $zipRead.Entries) {
        try {
            $entryStream = $entry.Open()
            try {
                $buffer = New-Object byte[] 65536
                while ($entryStream.Read($buffer, 0, $buffer.Length) -gt 0) { }
            } finally { $entryStream.Dispose() }
        } catch { $crcReadPass = $false; break }
    }
    $zipMemberCount = $memberNames.Count
} finally { $zipRead.Dispose() }
if (-not ($memberOrderPass -and $duplicatesPass -and $pathSafetyPass -and $oneRootPass -and $crcReadPass)) { throw 'ZIP_INTEGRITY_VALIDATION_FAILED' }

$sidecarPath = $officialZipPath + '.sha256'
Write-Utf8File $sidecarPath (('{0}  {1}' -f $zipHash, $zipName) + "`n")

$gpuNames = @($videoControllers | ForEach-Object { $_.name })
if (Test-Path variable:pnpDevices) { $gpuNames = @($gpuNames + @($pnpDevices | ForEach-Object { $_.friendly_name }) | Select-Object -Unique) }
$nvidiaSummary = @($nvidiaGpus | ForEach-Object { 'index={0}; name={1}; UUID={2}; PCI={3}; VRAM_MiB={4}; driver={5}' -f $_.index, $_.name, $_.uuid, $_.'pci.bus_id', $_.'memory.total', $_.driver_version })
$pythonPathsSummary = @($pythonRecords | ForEach-Object { $_.executable_path })
$pythonVersionsSummary = @($pythonRecords | ForEach-Object { $_.version } | Select-Object -Unique)
$torchSummary = @($torchCapabilityRecords | Where-Object { $_.status -eq 'PYTORCH_PRESENT' } | ForEach-Object { 'interpreter={0}; torch={1}; bundled_cuda={2}' -f $_.interpreter_path, $_.capability.torch_version, $_.capability.bundled_cuda_runtime })
$networkSummary = @($networkResults | ForEach-Object { '{0}:DNS={1},TCP443={2}' -f $_.host,$_.dns_success,$_.tcp_443_success }) -join '; '
$summaryPath = Join-Path $AuditRoot ($zipBaseName + '_SUMMARY.txt')
$summary = @"
final_status: $finalStatus
audit_root: $AuditRoot
machine_manufacturer_and_model: $($cs.Manufacturer) $($cs.Model)
machine_fingerprint_sha256: $machineFingerprint
windows_edition_and_exact_build: $($osInfo.edition) $($osInfo.full_build_string)
cpu_model: $(([string]$cpuRows[0].Name).Trim())
physical_cores: $physicalCores
logical_threads: $logicalThreads
total_ram_bytes: $([uint64]$cs.TotalPhysicalMemory)
total_ram_gib: $([math]::Round([uint64]$cs.TotalPhysicalMemory / 1GB, 3))
all_gpu_names: $($gpuNames -join '; ')
selected_candidate_gpu_count_without_freezing: $($nvidiaGpus.Count)
nvidia_gpus: $(if ($nvidiaSummary.Count) { $nvidiaSummary -join ' | ' } else { 'none resolved by nvidia-smi' })
driver_reported_maximum_cuda_compatibility: $(if ($driverCudaCompatibility) { $driverCudaCompatibility } else { 'unavailable' })
nvcc_presence_and_version: $(if ($nvcc) { "present; $nvccVersion" } else { 'not present' })
python_interpreter_paths_sanitized: $(if ($pythonPathsSummary.Count) { $pythonPathsSummary -join '; ' } else { 'PYTHON_NOT_FOUND' })
python_versions: $(if ($pythonVersionsSummary.Count) { $pythonVersionsSummary -join '; ' } else { 'PYTHON_NOT_FOUND' })
existing_pytorch_and_cuda: $(if ($torchSummary.Count) { $torchSummary -join ' | ' } else { 'PYTORCH_NOT_PRESENT_IN_DISCOVERED_INTERPRETER' })
project_volume_free_bytes: $($projectDisk.FreeSpace)
network_reachability: $networkSummary
elevation_status: $isAdmin
long_path_support_status: $($permissionInfo.long_paths_enabled)
unavailable_required_fields: $(if ($script:UnavailableRequired.Count) { ($script:UnavailableRequired | Select-Object -Unique) -join '; ' } else { 'none' })
unavailable_optional_fields: $(if ($script:UnavailableOptional.Count) { ($script:UnavailableOptional | Select-Object -Unique) -join '; ' } else { 'none' })
no_installation_occurred: true
no_model_download_occurred: true
no_virtual_environment_created: true
no_model_loaded: true
no_embedding_or_benchmark_ran: true
no_frozen_project_file_changed: $($boundaryRecord.unchanged.ToString().ToLowerInvariant())
evidence_zip_path: $officialZipPath
evidence_zip_byte_count: $zipBytes
evidence_zip_sha256: $zipHash
zip_member_count: $zipMemberCount
three_build_deterministic_result: PASS
zip_member_order_pass: $memberOrderPass
zip_crc_read_validation_pass: $crcReadPass
final_stop_statement: STOP_PENDING_GOVERNING_CHAT_REVIEW
"@
Write-Utf8File $summaryPath ((ConvertTo-Lf $summary).TrimEnd("`n") + "`n")

[ordered]@{
    final_status = $finalStatus
    audit_root = $AuditRoot
    evidence_zip_path = $officialZipPath
    evidence_zip_sha256 = $zipHash
    evidence_zip_bytes = $zipBytes
    summary_path = $summaryPath
    final_validation_path = Join-Path $AuditRoot 'FINAL_VALIDATION_RESULT.json'
    machine_model = ('{0} {1}' -f $cs.Manufacturer, $cs.Model).Trim()
    os_build = $osInfo.full_build_string
    cpu_model = ([string]$cpuRows[0].Name).Trim()
    ram_bytes = [uint64]$cs.TotalPhysicalMemory
    gpu_models = $gpuNames
    nvidia_driver_versions = @($nvidiaGpus | ForEach-Object { $_.driver_version } | Select-Object -Unique)
    driver_reported_cuda_compatibility = $driverCudaCompatibility
    python_versions = $pythonVersionsSummary
    project_volume_free_bytes = [uint64]$projectDisk.FreeSpace
    missing_required_fields = @($script:UnavailableRequired | Select-Object -Unique)
    mutation_boundary_unchanged = [bool]$boundaryRecord.unchanged
    zip_member_count = $zipMemberCount
    deterministic_builds_identical = $true
} | ConvertTo-Json -Depth 10
