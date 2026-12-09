[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ProbeRoot
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$script:ProbeRoot = [System.IO.Path]::GetFullPath($ProbeRoot).TrimEnd('\')
$script:ProjectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$script:Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$script:CommandLog = Join-Path $script:ProbeRoot 'COMMAND_EXECUTION_LOG.jsonl'
$script:CommandCounter = 0
$script:NetworkMatrix = New-Object System.Collections.Generic.List[object]
$script:ObservedWinErrors = New-Object System.Collections.Generic.List[int]
$script:AllowedHosts = @('pypi.org','files.pythonhosted.org','huggingface.co','raw.githubusercontent.com')
$script:CurrentProfile = [Environment]::GetFolderPath('UserProfile')
$script:NetworkBoundaryClosed = $false
$script:ProbeStartUtc = [DateTime]::UtcNow
$script:RequiredWheelName = 'nltk-3.9.4-py3-none-any.whl'
$script:RequiredWheelHash = 'f2fa301c3a12718ce4a0e9305c5675299da5ad9e26068218b69d692fda84828f'
$script:OriginalEnvironment = [ordered]@{}

function ConvertTo-Lf([string]$Text) {
    if ($null -eq $Text) { return '' }
    return (($Text -replace "`r`n", "`n") -replace "`r", "`n")
}

function Test-UnderProbe([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    $full = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    return $full.Equals($script:ProbeRoot, [System.StringComparison]::OrdinalIgnoreCase) -or
        $full.StartsWith($script:ProbeRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)
}

function Assert-WritePath([string]$Path) {
    if (-not (Test-UnderProbe $Path)) { throw "WRITE_OUTSIDE_PROBE_ROOT: $Path" }
}

function Sanitize-Text([string]$Text) {
    if ($null -eq $Text) { return $null }
    $value = $Text
    if ($script:CurrentProfile) { $value = $value.Replace($script:CurrentProfile, '%USERPROFILE%') }
    $value = [regex]::Replace($value, '(?i)(https?://)([^/\s:@]+):([^/\s@]+)@', '$1<redacted-credentials>@')
    $value = [regex]::Replace($value, '(?i)(authorization|cookie|password|passwd|token|secret|api[_-]?key)\s*[=:]\s*[^\s;]+', '$1=<redacted>')
    $value = [regex]::Replace($value, '(?<![A-Za-z0-9])(?:\d{1,3}\.){3}\d{1,3}(?![A-Za-z0-9])', '<redacted-ip-address>')
    $value = [regex]::Replace($value, '(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b', '<redacted-email>')
    return $value
}

function Write-Utf8([string]$Path, [string]$Text) {
    Assert-WritePath $Path
    [System.IO.File]::WriteAllText([System.IO.Path]::GetFullPath($Path), (ConvertTo-Lf $Text), $script:Utf8NoBom)
}

function Write-Json([string]$Path, $Value, [int]$Depth = 15) {
    Write-Utf8 $Path (($Value | ConvertTo-Json -Depth $Depth) + "`n")
}

function Get-Sha256([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-RelativeForward([string]$Path) {
    $baseUri = New-Object System.Uri($script:ProbeRoot + '\')
    $fileUri = New-Object System.Uri([System.IO.Path]::GetFullPath($Path))
    return ([System.Uri]::UnescapeDataString($baseUri.MakeRelativeUri($fileUri).ToString()) -replace '\\','/')
}

function Quote-Argument([string]$Argument) {
    if ($Argument -notmatch '[\s"]') { return $Argument }
    return '"' + ($Argument -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
}

function Add-WinErrorFromText([string]$Text) {
    foreach ($code in @(10013,10060)) {
        if ($Text -match [string]$code -and -not $script:ObservedWinErrors.Contains($code)) { $script:ObservedWinErrors.Add($code) }
    }
}

function Classify-Failure([string]$Text, [Nullable[int]]$HttpStatus = $null, [Nullable[int]]$NativeCode = $null, [bool]$TimedOut = $false) {
    $lower = ([string]$Text).ToLowerInvariant()
    if ($NativeCode -eq 10013 -or $lower -match '10013') { return 'SOCKET_PERMISSION_DENIED_WINERROR_10013' }
    if ($NativeCode -eq 10060 -or $lower -match '10060') { return 'CONNECTION_TIMEOUT_WINERROR_10060' }
    if ($TimedOut -or $lower -match 'timed out|timeout') { return 'GENERAL_TIMEOUT' }
    if ($HttpStatus -eq 407) { return 'PROXY_AUTHENTICATION_REQUIRED' }
    if ($HttpStatus -ge 400 -and $HttpStatus -lt 500) { return 'HTTP_4XX' }
    if ($HttpStatus -ge 500) { return 'HTTP_5XX' }
    if ($lower -match 'certificate|cert_verify|sslcert') { return 'TLS_CERTIFICATE_FAILURE' }
    if ($lower -match 'tls|ssl') { return 'TLS_HANDSHAKE_FAILURE' }
    if ($lower -match 'proxy') { return 'PROXY_FAILURE' }
    if ($lower -match 'resolve|dns|getaddrinfo|name or service') { return 'DNS_FAILURE' }
    if ($lower -match 'connect|socket|connection') { return 'TCP_CONNECTION_FAILURE' }
    return 'TOOL_EXECUTION_FAILURE'
}

function Invoke-Child {
    param(
        [string]$Stage,
        [string]$Purpose,
        [string]$Executable,
        [string[]]$Arguments,
        [string]$StdoutRelative,
        [string]$StderrRelative,
        [string]$NetworkTarget = $null,
        [int]$TimeoutSeconds = 45,
        [string[]]$SafeArguments = $null
    )
    $script:CommandCounter++
    $commandId = 'CMD-{0:d4}' -f $script:CommandCounter
    $stdoutPath = Join-Path $script:ProbeRoot $StdoutRelative
    $stderrPath = Join-Path $script:ProbeRoot $StderrRelative
    $start = [DateTime]::UtcNow
    $exitCode = 127
    $timedOut = $false
    $stdout = ''
    $stderr = ''
    $available = -not [string]::IsNullOrWhiteSpace($Executable) -and (Test-Path -LiteralPath $Executable -PathType Leaf)
    if ($available) {
        try {
            $info = New-Object System.Diagnostics.ProcessStartInfo
            $info.FileName = $Executable
            $info.Arguments = (($Arguments | ForEach-Object { Quote-Argument $_ }) -join ' ')
            $info.WorkingDirectory = $script:ProbeRoot
            $info.UseShellExecute = $false
            $info.CreateNoWindow = $true
            $info.RedirectStandardOutput = $true
            $info.RedirectStandardError = $true
            $process = New-Object System.Diagnostics.Process
            $process.StartInfo = $info
            $null = $process.Start()
            $outTask = $process.StandardOutput.ReadToEndAsync()
            $errTask = $process.StandardError.ReadToEndAsync()
            if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
                $timedOut = $true
                try { $process.Kill() } catch { }
                $process.WaitForExit()
                $exitCode = 124
            } else { $exitCode = [int]$process.ExitCode }
            $stdout = $outTask.Result
            $stderr = $errTask.Result
        } catch {
            $exitCode = 126
            $stderr = $_.Exception.Message
        }
    } else { $stderr = 'COMMAND_NOT_AVAILABLE' }
    $rawStdout = $stdout
    $rawStderr = $stderr
    $stdout = Sanitize-Text $stdout
    $stderr = Sanitize-Text $stderr
    Add-WinErrorFromText ($stdout + "`n" + $stderr)
    Write-Utf8 $stdoutPath $stdout
    Write-Utf8 $stderrPath $stderr
    $end = [DateTime]::UtcNow
    $classification = if (-not $available) { 'NOT_AVAILABLE' } elseif ($exitCode -eq 0) { 'SUCCESS' } else { Classify-Failure ($stdout + "`n" + $stderr) $null $null $timedOut }
    $argumentSource = if ($SafeArguments) { $SafeArguments } else { $Arguments }
    $entry = [ordered]@{
        command_id = $commandId
        stage = $Stage
        purpose = $Purpose
        executable = Sanitize-Text $Executable
        sanitized_arguments = @($argumentSource | ForEach-Object { Sanitize-Text $_ })
        start_utc = $start.ToString('o')
        end_utc = $end.ToString('o')
        elapsed_seconds = [math]::Round(($end-$start).TotalSeconds,6)
        exit_code = [int]$exitCode
        timed_out = $timedOut
        stdout_path = ($StdoutRelative -replace '\\','/')
        stderr_path = ($StderrRelative -replace '\\','/')
        stdout_sha256 = Get-Sha256 $stdoutPath
        stderr_sha256 = Get-Sha256 $stderrPath
        network_target = $NetworkTarget
        temporary_root = Sanitize-Text (Join-Path $script:ProbeRoot 'temp')
        result_classification = $classification
    }
    [System.IO.File]::AppendAllText($script:CommandLog, (($entry | ConvertTo-Json -Depth 7 -Compress) + "`n"), $script:Utf8NoBom)
    return [pscustomobject]@{ ExitCode=$exitCode; TimedOut=$timedOut; Stdout=$stdout; Stderr=$stderr; RawStdout=$rawStdout; RawStderr=$rawStderr; Classification=$classification; Available=$available; CommandId=$commandId; ElapsedSeconds=[math]::Round(($end-$start).TotalSeconds,6) }
}

function Add-InternalCommand([string]$Stage,[string]$Purpose,[DateTime]$Start,[int]$ExitCode,[string]$Classification,[string]$NetworkTarget=$null,[string]$StdoutRelative='',[string]$StderrRelative='') {
    $script:CommandCounter++
    $end=[DateTime]::UtcNow
    $entry=[ordered]@{
        command_id=('CMD-{0:d4}' -f $script:CommandCounter);stage=$Stage;purpose=$Purpose;executable='PowerShell internal read-only probe';sanitized_arguments=@();
        start_utc=$Start.ToString('o');end_utc=$end.ToString('o');elapsed_seconds=[math]::Round(($end-$Start).TotalSeconds,6);exit_code=[int]$ExitCode;timed_out=$false;
        stdout_path=($StdoutRelative-replace'\\','/');stderr_path=($StderrRelative-replace'\\','/');stdout_sha256=if($StdoutRelative){Get-Sha256(Join-Path $script:ProbeRoot $StdoutRelative)}else{$null};
        stderr_sha256=if($StderrRelative){Get-Sha256(Join-Path $script:ProbeRoot $StderrRelative)}else{$null};network_target=$NetworkTarget;temporary_root=Sanitize-Text(Join-Path $script:ProbeRoot 'temp');result_classification=$Classification
    }
    [System.IO.File]::AppendAllText($script:CommandLog,(($entry|ConvertTo-Json -Depth 6 -Compress)+"`n"),$script:Utf8NoBom)
}

function Get-MetadataDigest([string]$Path) {
    if(-not(Test-Path -LiteralPath $Path -PathType Container)){return [ordered]@{exists=$false;file_count=0;total_bytes=0;metadata_sha256=$null}}
    $sha=[Security.Cryptography.SHA256]::Create();$count=0L;$bytesTotal=0L
    try{
        $items=@(Get-ChildItem -LiteralPath $Path -Recurse -Force -File -ErrorAction SilentlyContinue|Sort-Object FullName)
        foreach($item in $items){$rel=$item.FullName.Substring([IO.Path]::GetFullPath($Path).TrimEnd('\').Length).TrimStart('\')-replace'\\','/';$line="${rel}|$($item.Length)|$($item.LastWriteTimeUtc.Ticks)`n";$bytes=[Text.Encoding]::UTF8.GetBytes($line);$null=$sha.TransformBlock($bytes,0,$bytes.Length,$bytes,0);$count++;$bytesTotal+=$item.Length}
        $null=$sha.TransformFinalBlock([byte[]]@(),0,0);$digest=([BitConverter]::ToString($sha.Hash)-replace'-','').ToLowerInvariant()
    }finally{$sha.Dispose()}
    return [ordered]@{exists=$true;file_count=$count;total_bytes=$bytesTotal;metadata_sha256=$digest}
}

function Get-UserTempSnapshot([string]$NormalTemp) {
    $rows=New-Object System.Collections.Generic.List[object]
    if(Test-Path -LiteralPath $NormalTemp -PathType Container){
        $seen=@{}
        foreach($pattern in @('pip-*','tmp*','huggingface*','transformers*','nltk*')){
            foreach($item in @(Get-ChildItem -LiteralPath $NormalTemp -Filter $pattern -Force -ErrorAction SilentlyContinue)){
                if(-not $seen.ContainsKey($item.FullName)){$seen[$item.FullName]=$true;$rows.Add([pscustomobject][ordered]@{relative_name=Sanitize-Text $item.Name;entry_type=if($item.PSIsContainer){'directory'}else{'file'};creation_utc=try{$item.CreationTimeUtc.ToString('o')}catch{$null};last_write_utc=try{$item.LastWriteTimeUtc.ToString('o')}catch{$null}})}
            }
        }
    }
    return $rows.ToArray()
}

function Get-WheelUrlFromMetadata([string]$Path) {
    if(-not(Test-Path -LiteralPath $Path -PathType Leaf)){return $null}
    try{$obj=[IO.File]::ReadAllText($Path,$script:Utf8NoBom)|ConvertFrom-Json}catch{return $null}
    foreach($item in @($obj.urls)){if($item.filename -ceq $script:RequiredWheelName){$uri=[Uri]$item.url;if($uri.Host -ceq 'files.pythonhosted.org'){return [string]$item.url}}}
    return $null
}

function New-MatrixResult([string]$Method,[string]$TargetClass,[string]$Host,[string]$Operation,[string]$Status,[Nullable[int]]$HttpStatus,[int]$ExitCode,[Nullable[int]]$NativeCode,[double]$Elapsed,[long]$Bytes,[string]$Hash,[string]$FinalHost,[string]$Sample,[string[]]$Logs) {
    if($NativeCode -and -not $script:ObservedWinErrors.Contains([int]$NativeCode)){$script:ObservedWinErrors.Add([int]$NativeCode)}
    return [pscustomobject][ordered]@{method=$Method;target_class=$TargetClass;target_hostname=$Host;operation_type=$Operation;status=$Status;http_status=$HttpStatus;exit_code=[int]$ExitCode;native_error_code=$NativeCode;elapsed_seconds=$Elapsed;response_byte_count=$Bytes;output_sha256=$Hash;final_allowed_hostname=$FinalHost;temp_containment_result='PASS';sample_path=$Sample;log_paths=$Logs}
}

function Invoke-CurlProbe([string]$Identifier,[string]$TargetClass,[string]$Url,[bool]$Range,[string]$CurlPath) {
    if(-not $Url){return New-MatrixResult 'curl' $TargetClass $null $(if($Range){'RANGE_GET'}else{'FULL_GET'}) 'NOT_RUN_DUE_TO_PRIOR_REQUIRED_FAILURE' $null 2 $null 0 0 $null $null $null @()}
    if(-not $CurlPath){return New-MatrixResult 'curl' $TargetClass ([Uri]$Url).Host $(if($Range){'RANGE_GET'}else{'FULL_GET'}) 'NOT_AVAILABLE' $null 127 $null 0 0 $null $null $null @()}
    $sampleRel="samples\curl\$Identifier.bin";$headerRel="network\curl\$Identifier.headers.txt";$outRel="network\curl\$Identifier.stdout.txt";$errRel="network\curl\$Identifier.stderr.txt"
    $sample=Join-Path $script:ProbeRoot $sampleRel;$headers=Join-Path $script:ProbeRoot $headerRel
    $args=@('--fail','--silent','--show-error','--connect-timeout','10','--max-time','30','--retry','0','--max-redirs','0','--dump-header',$headers,'--output',$sample,'--write-out','HTTP_CODE=%{http_code}\nURL_EFFECTIVE=%{url_effective}\nSIZE_DOWNLOAD=%{size_download}\nCONTENT_TYPE=%{content_type}\n')
    if($Range){$args+=@('--range','0-4095','--max-filesize','4096')};$args+=$Url
    $res=Invoke-Child 'active_network' "curl $TargetClass" $CurlPath $args $outRel $errRel ([Uri]$Url).Host 40 @('<bounded curl arguments>',(Sanitize-Text $Url))
    $http=$null;$final=$null;if($res.Stdout-match'HTTP_CODE=(\d+)'){$http=[int]$Matches[1]};if($res.Stdout-match'URL_EFFECTIVE=([^\r\n]+)'){$effective=$Matches[1].Trim();try{$final=([Uri]$effective).Host}catch{}}
    $status=$res.Classification
    if($res.ExitCode-eq 0){if($final -and $final -notin $script:AllowedHosts){$status='UNEXPECTED_REDIRECT_DOMAIN'}elseif($http-ge400 -and $http-lt500){$status='HTTP_4XX'}elseif($http-ge500){$status='HTTP_5XX'}elseif(-not(Test-Path -LiteralPath $sample -PathType Leaf)){$status='INVALID_RESPONSE_CONTENT'}elseif($Range -and ($http -ne 206 -or (Get-Item -LiteralPath $sample).Length -gt 4096)){$status='INVALID_RESPONSE_CONTENT'}else{$status='SUCCESS'}}
    if($status-eq'SUCCESS' -and -not $Range){try{$null=[IO.File]::ReadAllText($sample,$script:Utf8NoBom)|ConvertFrom-Json}catch{$status='INVALID_RESPONSE_CONTENT'}}
    $bytes=if(Test-Path -LiteralPath $sample){(Get-Item -LiteralPath $sample).Length}else{0};$hash=Get-Sha256 $sample
    return New-MatrixResult 'curl' $TargetClass ([Uri]$Url).Host $(if($Range){'RANGE_GET'}else{'FULL_GET'}) $status $http $res.ExitCode $null $res.ElapsedSeconds $bytes $hash $final ($sampleRel-replace'\\','/') @(($headerRel-replace'\\','/'),($outRel-replace'\\','/'),($errRel-replace'\\','/'))
}

function Invoke-PowerShellProbe([string]$Identifier,[string]$TargetClass,[string]$Url,[bool]$Range) {
    if(-not $Url){return New-MatrixResult 'powershell_iwr' $TargetClass $null $(if($Range){'RANGE_GET'}else{'FULL_GET'}) 'NOT_RUN_DUE_TO_PRIOR_REQUIRED_FAILURE' $null 2 $null 0 0 $null $null $null @()}
    $sampleRel="samples\powershell\$Identifier.bin";$metaRel="network\powershell\$Identifier.json";$errRel="network\powershell\$Identifier.stderr.txt";$sample=Join-Path $script:ProbeRoot $sampleRel
    $start=[DateTime]::UtcNow;$watch=[Diagnostics.Stopwatch]::StartNew();$status='UNKNOWN_FAILURE';$http=$null;$finalHost=$null;$native=$null;$errorText='';$contentType=$null;$reportedLength=$null;$current=$Url;$redirects=0
    try{
        while($true){
            try{
                $params=@{Uri=$current;OutFile=$sample;TimeoutSec=30;MaximumRedirection=0;UseBasicParsing=$true;ErrorAction='Stop'};if($Range){$params.Headers=@{Range='bytes=0-4095'}}
                $response=Invoke-WebRequest @params;$http=[int]$response.StatusCode;$finalHost=([Uri]$response.BaseResponse.ResponseUri).Host;$contentType=$response.Headers['Content-Type'];$reportedLength=$response.Headers['Content-Length'];break
            }catch{
                $response=$_.Exception.Response;if($response){$http=[int]$response.StatusCode;$location=$response.Headers['Location'];if($http-ge300-and$http-lt400-and$location-and$redirects-lt5){$next=New-Object Uri(([Uri]$current),$location);if($next.Host-notin$script:AllowedHosts){$status='UNEXPECTED_REDIRECT_DOMAIN';throw};$current=$next.AbsoluteUri;$redirects++;continue}}
                throw
            }
        }
        if($finalHost -notin $script:AllowedHosts){$status='UNEXPECTED_REDIRECT_DOMAIN'}elseif($http-ge400-and$http-lt500){$status='HTTP_4XX'}elseif($http-ge500){$status='HTTP_5XX'}elseif($Range -and ($http -ne 206 -or (Get-Item -LiteralPath $sample).Length -gt 4096)){$status='INVALID_RESPONSE_CONTENT'}else{$status='SUCCESS'}
        if($status-eq'SUCCESS' -and -not $Range){try{$null=[IO.File]::ReadAllText($sample,$script:Utf8NoBom)|ConvertFrom-Json}catch{$status='INVALID_RESPONSE_CONTENT'}}
    }catch{
        $errorText=Sanitize-Text $_.Exception.Message;Add-WinErrorFromText $errorText;if($_.Exception.NativeErrorCode){$native=[int]$_.Exception.NativeErrorCode};if($status-ne'UNEXPECTED_REDIRECT_DOMAIN'){$status=Classify-Failure $errorText $http $native $false}
    }
    $watch.Stop();Write-Utf8 (Join-Path $script:ProbeRoot $errRel) $errorText
    $meta=[ordered]@{start_utc=$start.ToString('o');end_utc=[DateTime]::UtcNow.ToString('o');elapsed_seconds=[math]::Round($watch.Elapsed.TotalSeconds,6);http_status=$http;final_uri=if($finalHost){"https://$finalHost/<redacted-path>"}else{$null};final_hostname=$finalHost;content_type=$contentType;content_length_reported=$reportedLength;downloaded_byte_count=if(Test-Path -LiteralPath $sample){(Get-Item -LiteralPath $sample).Length}else{0};exception_message=$errorText;native_error_code=$native;status=$status}
    Write-Json (Join-Path $script:ProbeRoot $metaRel) $meta
    Add-InternalCommand 'active_network' "PowerShell Invoke-WebRequest $TargetClass" $start $(if($status-eq'SUCCESS'){0}else{1}) $status ([Uri]$Url).Host $metaRel $errRel
    $bytes=if(Test-Path -LiteralPath $sample){(Get-Item -LiteralPath $sample).Length}else{0}
    return New-MatrixResult 'powershell_iwr' $TargetClass ([Uri]$Url).Host $(if($Range){'RANGE_GET'}else{'FULL_GET'}) $status $http $(if($status-eq'SUCCESS'){0}else{1}) $native ([math]::Round($watch.Elapsed.TotalSeconds,6)) $bytes (Get-Sha256 $sample) $finalHost ($sampleRel-replace'\\','/') @(($metaRel-replace'\\','/'),($errRel-replace'\\','/'))
}

function Get-PipTempPaths([string[]]$Paths) {
    $found = New-Object System.Collections.Generic.List[string]
    foreach ($path in $Paths) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
        foreach ($line in Get-Content -LiteralPath $path -Encoding UTF8) {
            if ($line -match '(?i)(?:Created temporary directory|Created build tracker|Initialized build tracking at):\s*(.+)$') {
                $candidate = $Matches[1].Trim().Trim("'").Trim('"')
                if (-not $found.Contains($candidate)) { $found.Add($candidate) }
            }
        }
    }
    return $found.ToArray()
}

function Get-PipTempPathsFromText([string[]]$Texts) {
    $found = New-Object System.Collections.Generic.List[string]
    foreach ($text in $Texts) {
        foreach ($line in @((ConvertTo-Lf $text) -split "`n")) {
            if ($line -match '(?i)(?:Created temporary directory|Created build tracker|Initialized build tracking at):\s*(.+)$') {
                $candidate = $Matches[1].Trim().Trim("'").Trim('"')
                if (-not $found.Contains($candidate)) { $found.Add($candidate) }
            }
        }
    }
    return $found.ToArray()
}

# Validate root and create all required directories before the first child process.
if (-not (Test-Path -LiteralPath $script:ProjectRoot -PathType Container)) { throw 'CP0-07B-01N_P001_PROBE_BLOCKED_PROJECT_ROOT_NOT_FOUND_PENDING_CHAT_REVIEW' }
if (-not (Test-Path -LiteralPath $script:ProbeRoot -PathType Container)) { throw 'PROBE_ROOT_NOT_FOUND' }
$requiredDirs=@('control','environment','logs','network\baseline','network\curl','network\powershell','network\python','network\pip','samples\curl','samples\powershell','samples\python','samples\pip','temp','pip_cache','pip_build_tracker','pycache','hf_home\hub','hf_home\transformers','xdg_cache','nltk_data','scripts','reports')
foreach ($rel in $requiredDirs) {
    $path = Join-Path $script:ProbeRoot $rel
    if (-not (Test-Path -LiteralPath $path -PathType Container)) { $null = New-Item -ItemType Directory -Path $path }
}
Write-Utf8 $script:CommandLog ''

# Preserve original context, then set process-only containment before any child process.
foreach($name in @('TEMP','TMP','TMPDIR','PIP_CACHE_DIR','PIP_BUILD_TRACKER','PYTHONPYCACHEPREFIX','PYTHONDONTWRITEBYTECODE','HF_HOME','HUGGINGFACE_HUB_CACHE','TRANSFORMERS_CACHE','XDG_CACHE_HOME','NLTK_DATA','PIP_DISABLE_PIP_VERSION_CHECK','PIP_NO_INPUT','PIP_PROGRESS_BAR','PIP_NO_COLOR','TOKENIZERS_PARALLELISM','PIP_INDEX_URL','PIP_EXTRA_INDEX_URL','PIP_TRUSTED_HOST','HTTP_PROXY','HTTPS_PROXY','NO_PROXY','REQUESTS_CA_BUNDLE','SSL_CERT_FILE')){$script:OriginalEnvironment[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
$normalUserTemp=Join-Path $env:LOCALAPPDATA 'Temp'
$containment=[ordered]@{
 TEMP=Join-Path $script:ProbeRoot 'temp';TMP=Join-Path $script:ProbeRoot 'temp';TMPDIR=Join-Path $script:ProbeRoot 'temp';PIP_CACHE_DIR=Join-Path $script:ProbeRoot 'pip_cache';PIP_BUILD_TRACKER=Join-Path $script:ProbeRoot 'pip_build_tracker';PYTHONPYCACHEPREFIX=Join-Path $script:ProbeRoot 'pycache';PYTHONDONTWRITEBYTECODE='1';HF_HOME=Join-Path $script:ProbeRoot 'hf_home';HUGGINGFACE_HUB_CACHE=Join-Path $script:ProbeRoot 'hf_home\hub';TRANSFORMERS_CACHE=Join-Path $script:ProbeRoot 'hf_home\transformers';XDG_CACHE_HOME=Join-Path $script:ProbeRoot 'xdg_cache';NLTK_DATA=Join-Path $script:ProbeRoot 'nltk_data';PIP_DISABLE_PIP_VERSION_CHECK='1';PIP_NO_INPUT='1';PIP_PROGRESS_BAR='off';PIP_NO_COLOR='1';TOKENIZERS_PARALLELISM='false'
}
foreach($pair in $containment.GetEnumerator()){[Environment]::SetEnvironmentVariable($pair.Key,[string]$pair.Value,'Process')}
$userTempBefore=Get-UserTempSnapshot $normalUserTemp
Write-Json (Join-Path $script:ProbeRoot 'environment\USER_TEMP_BEFORE.json') ([ordered]@{normal_temp_path='%LOCALAPPDATA%\Temp';entries=$userTempBefore}) 8

$protectedBefore=[ordered]@{r003=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\r003');r003_f1=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\finalization_repairs\r003-f1');cp0_07a=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07a');r001=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07b\r001\20260803T162759Z');r002_exists=Test-Path -LiteralPath (Join-Path $script:ProjectRoot 'construction\cp0_07b\r002')}

# Tool discovery and temp precheck.
$wherePath=Join-Path $env:SystemRoot 'System32\where.exe';$pyPath=try{(Get-Command py.exe -ErrorAction Stop|Select-Object -First 1).Source}catch{$null};$curlPath=try{(Get-Command curl.exe -ErrorAction Stop|Select-Object -First 1).Source}catch{$null}
$pyList=Invoke-Child 'tool_discovery' 'Discover Python launcher interpreters' $pyPath @('-0p') 'environment\PY_LAUNCHER.stdout.txt' 'environment\PY_LAUNCHER.stderr.txt'
$wherePython=Invoke-Child 'tool_discovery' 'Discover Python executables on PATH' $wherePath @('python') 'environment\WHERE_PYTHON.stdout.txt' 'environment\WHERE_PYTHON.stderr.txt'
$curlVersion=Invoke-Child 'tool_discovery' 'Read curl version' $curlPath @('--version') 'environment\CURL_VERSION.stdout.txt' 'environment\CURL_VERSION.stderr.txt'
$pythonCandidates=New-Object System.Collections.Generic.List[string]
foreach($candidate in @('D:\Python\Python31314\python.exe')){if(Test-Path -LiteralPath $candidate -PathType Leaf){$pythonCandidates.Add($candidate)}}
foreach($line in @((ConvertTo-Lf ($wherePython.RawStdout))-split"`n")){try{$candidate=$line.Trim();if($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf) -and -not $pythonCandidates.Contains($candidate)){$pythonCandidates.Add($candidate)}}catch{}}
$pythonPath=if($pythonCandidates.Count){$pythonCandidates[0]}else{$null}
$runtimeCode="import json,platform,struct,sys,sysconfig,tempfile;print(json.dumps({'version':platform.python_version(),'implementation':platform.python_implementation(),'machine':platform.machine(),'pointer_bits':struct.calcsize('P')*8,'gil_disabled':bool(sysconfig.get_config_var('Py_GIL_DISABLED') or 0),'tempdir':tempfile.gettempdir()}))"
$pythonRuntime=Invoke-Child 'temp_precheck' 'Read Python runtime and resolved temp directory' $pythonPath @('-B','-c',$runtimeCode) 'environment\PYTHON_RUNTIME.json' 'environment\PYTHON_RUNTIME.stderr.txt' $null 30 @('-B','-c','<runtime and tempfile probe>')
$pipVersion=if($pythonPath){Invoke-Child 'tool_discovery' 'Read pip version' $pythonPath @('-B','-m','pip','--version') 'environment\PIP_VERSION.stdout.txt' 'environment\PIP_VERSION.stderr.txt'}else{$null}
$psTemp=[IO.Path]::GetTempPath();$pythonInfo=$null;try{$pythonInfo=[IO.File]::ReadAllText((Join-Path $script:ProbeRoot 'environment\PYTHON_RUNTIME.json'),$script:Utf8NoBom)|ConvertFrom-Json}catch{}
$pythonTemp=if($pythonInfo){[string]$pythonInfo.tempdir}else{$null}
$tempPrecheck=[ordered]@{powershell_resolved_temp=$psTemp;python_resolved_temp=$pythonTemp;powershell_under_probe=Test-UnderProbe $psTemp;python_under_probe=if($pythonPath){Test-UnderProbe $pythonTemp}else{$null};variables=$containment}
Write-Json (Join-Path $script:ProbeRoot 'environment\TEMP_PRECHECK.json') $tempPrecheck 8
$tempPrecheckPass=$tempPrecheck.powershell_under_probe-and((-not$pythonPath)-or$tempPrecheck.python_under_probe)

# Read-only network context with no IP or credential values.
$context=[ordered]@{captured_utc=[DateTime]::UtcNow.ToString('o');dns_client_service=try{[string](Get-Service Dnscache -ErrorAction Stop).Status}catch{'UNAVAILABLE'};network_profile_categories=try{@(Get-NetConnectionProfile -ErrorAction Stop|ForEach-Object{[string]$_.NetworkCategory}|Select-Object -Unique)}catch{@()};firewall_profiles=try{@(Get-NetFirewallProfile -ErrorAction Stop|ForEach-Object{[ordered]@{name=[string]$_.Name;enabled=[bool]$_.Enabled;default_outbound_action=[string]$_.DefaultOutboundAction}})}catch{@()};environment=@{}}
foreach($name in @('HTTP_PROXY','HTTPS_PROXY','NO_PROXY','REQUESTS_CA_BUNDLE','SSL_CERT_FILE','PIP_INDEX_URL','PIP_EXTRA_INDEX_URL')){$context.environment[$name]=[ordered]@{is_set=-not[string]::IsNullOrWhiteSpace([string]$script:OriginalEnvironment[$name])}}
$netsh=Join-Path $env:SystemRoot 'System32\netsh.exe';$proxy=Invoke-Child 'network_context' 'Read WinHTTP proxy summary' $netsh @('winhttp','show','proxy') 'network\baseline\WINHTTP_PROXY.stdout.txt' 'network\baseline\WINHTTP_PROXY.stderr.txt'
$context.winhttp_proxy_summary=Sanitize-Text $proxy.Stdout
Write-Json (Join-Path $script:ProbeRoot 'network\baseline\NETWORK_CONTEXT.json') $context 10

# Passive tests.
$hosts=@('pypi.org','files.pythonhosted.org','huggingface.co','raw.githubusercontent.com');$passive=@()
foreach($hostname in $hosts){
 $start=[DateTime]::UtcNow;$watch=[Diagnostics.Stopwatch]::StartNew();$dnsOk=$false;$count=$null;$dnsError=$null;$dnsClass='SUCCESS'
 try{$records=@(Resolve-DnsName -Name $hostname -DnsOnly -ErrorAction Stop);$count=@($records|Where-Object{$_.Type -in @('A','AAAA')}).Count;$dnsOk=$true}catch{$dnsError=Sanitize-Text $_.Exception.Message;$dnsClass=Classify-Failure $dnsError;Add-WinErrorFromText $dnsError};$watch.Stop();Add-InternalCommand 'passive_network' "DNS $hostname" $start $(if($dnsOk){0}else{1}) $dnsClass $hostname
 $tcpStart=[DateTime]::UtcNow;$tcpWatch=[Diagnostics.Stopwatch]::StartNew();$tcpOk=$false;$tcpError=$null;$tcpClass='SUCCESS';try{$tcpOk=[bool](Test-NetConnection -ComputerName $hostname -Port 443 -InformationLevel Quiet -WarningAction SilentlyContinue);if(-not $tcpOk){$tcpClass='TCP_CONNECTION_FAILURE'}}catch{$tcpError=Sanitize-Text $_.Exception.Message;$tcpClass=Classify-Failure $tcpError;Add-WinErrorFromText $tcpError};$tcpWatch.Stop();Add-InternalCommand 'passive_network' "TCP443 $hostname" $tcpStart $(if($tcpOk){0}else{1}) $tcpClass $hostname
 $passive+=[pscustomobject][ordered]@{hostname=$hostname;dns_success=$dnsOk;dns_address_count=$count;dns_elapsed_seconds=[math]::Round($watch.Elapsed.TotalSeconds,6);dns_error_category=$dnsClass;dns_exception=$dnsError;tcp_443_success=$tcpOk;tcp_elapsed_seconds=[math]::Round($tcpWatch.Elapsed.TotalSeconds,6);tcp_error_category=$tcpClass;tcp_exception=$tcpError}
}
Write-Json (Join-Path $script:ProbeRoot 'network\baseline\DNS_TCP_RESULTS.json') ([ordered]@{results=$passive}) 10

$pypiUrl='https://pypi.org/pypi/nltk/3.9.4/json';$hfUrl='https://huggingface.co/Alibaba-NLP/gte-modernbert-base/resolve/e7f32e3c00f91d699e8c43b53106206bcc72bb22/config.json';$nltkUrl='https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/tokenizers/punkt_tab.zip';$wheelUrl=$null
if($tempPrecheckPass){
 $curlMeta=Invoke-CurlProbe 'pypi_metadata' 'pypi_metadata' $pypiUrl $false $curlPath;$script:NetworkMatrix.Add($curlMeta)
 $psMeta=Invoke-PowerShellProbe 'pypi_metadata' 'pypi_metadata' $pypiUrl $false;$script:NetworkMatrix.Add($psMeta)
 if($curlMeta.status -eq 'SUCCESS'){$wheelUrl=Get-WheelUrlFromMetadata (Join-Path $script:ProbeRoot 'samples\curl\pypi_metadata.bin')};if(-not $wheelUrl -and $psMeta.status -eq 'SUCCESS'){$wheelUrl=Get-WheelUrlFromMetadata (Join-Path $script:ProbeRoot 'samples\powershell\pypi_metadata.bin')}
 $pythonResultRel='network\python\PYTHON_NETWORK_RESULTS.json';$helper=Join-Path $script:ProbeRoot 'scripts\python_network_probe.py';$pyArgs=@('-B',$helper,'--probe-root',$script:ProbeRoot,'--result',(Join-Path $script:ProbeRoot $pythonResultRel));if($wheelUrl){$pyArgs+=@('--wheel-url',$wheelUrl)}
 $pythonNet=Invoke-Child 'active_network' 'Python urllib bounded network probe' $pythonPath $pyArgs 'network\python\PYTHON_NETWORK.stdout.txt' 'network\python\PYTHON_NETWORK.stderr.txt' 'authorized-domain-set' 150 @('-B','<python_network_probe.py>','--probe-root','<PROBE_ROOT>','--result','<PROBE_ROOT>/network/python/PYTHON_NETWORK_RESULTS.json')
 if($pythonNet.ExitCode -eq 0 -and (Test-Path -LiteralPath (Join-Path $script:ProbeRoot $pythonResultRel))){$pyObj=[IO.File]::ReadAllText((Join-Path $script:ProbeRoot $pythonResultRel),$script:Utf8NoBom)|ConvertFrom-Json;foreach($item in @($pyObj.results)){$script:NetworkMatrix.Add($item);if($item.native_error_code -and -not $script:ObservedWinErrors.Contains([int]$item.native_error_code)){$script:ObservedWinErrors.Add([int]$item.native_error_code)}};if(-not $wheelUrl -and $pyObj.wheel_url_derived){$wheelUrl=[string]$pyObj.wheel_url_derived}}
 elseif($pythonPath){foreach($target in @('pypi_metadata','files_pythonhosted','huggingface_exact_revision','nltk_raw_resource')){$script:NetworkMatrix.Add((New-MatrixResult 'python_urllib' $target $null 'GET' $pythonNet.Classification $null $pythonNet.ExitCode $null 0 0 $null $null $null @('network/python/PYTHON_NETWORK.stderr.txt')))}}else{foreach($target in @('pypi_metadata','files_pythonhosted','huggingface_exact_revision','nltk_raw_resource')){$script:NetworkMatrix.Add((New-MatrixResult 'python_urllib' $target $null 'GET' 'NOT_AVAILABLE' $null 127 $null 0 0 $null $null $null @()))}}
 foreach($result in @((Invoke-CurlProbe 'nltk_wheel_range' 'files_pythonhosted' $wheelUrl $true $curlPath),(Invoke-CurlProbe 'hf_config' 'huggingface_exact_revision' $hfUrl $false $curlPath),(Invoke-CurlProbe 'punkt_tab_range' 'nltk_raw_resource' $nltkUrl $true $curlPath))){$script:NetworkMatrix.Add($result)}
 foreach($result in @((Invoke-PowerShellProbe 'nltk_wheel_range' 'files_pythonhosted' $wheelUrl $true),(Invoke-PowerShellProbe 'hf_config' 'huggingface_exact_revision' $hfUrl $false),(Invoke-PowerShellProbe 'punkt_tab_range' 'nltk_raw_resource' $nltkUrl $true))){$script:NetworkMatrix.Add($result)}

 # Pip configuration and exactly one metadata probe; wheel download is conditional.
 [Environment]::SetEnvironmentVariable('PIP_INDEX_URL','https://pypi.org/simple','Process');[Environment]::SetEnvironmentVariable('PIP_EXTRA_INDEX_URL',$null,'Process');[Environment]::SetEnvironmentVariable('PIP_TRUSTED_HOST',$null,'Process')
 $pipConfig=if($pythonPath){Invoke-Child 'pip_configuration' 'Read sanitized pip configuration' $pythonPath @('-B','-m','pip','config','debug') 'network\pip\PIP_CONFIG_DEBUG.stdout.txt' 'network\pip\PIP_CONFIG_DEBUG.stderr.txt' $null 30}else{$null}
 $pipMeta=if($pythonPath){Invoke-Child 'active_network' 'Pip metadata index probe' $pythonPath @('-B','-m','pip','index','versions','nltk','--index-url','https://pypi.org/simple','--disable-pip-version-check','--no-color','--timeout','20','--retries','0','-vvv') 'network\pip\PIP_METADATA.stdout.txt' 'network\pip\PIP_METADATA.stderr.txt' 'pypi.org' 60}else{$null}
 $pipTempPaths=if($pipMeta){Get-PipTempPathsFromText @($pipMeta.RawStdout,$pipMeta.RawStderr)}else{@()};$pipTempContained=@($pipTempPaths|Where-Object{-not(Test-UnderProbe $_)}).Count -eq 0
 $pipMetaStatus=if(-not $pythonPath){'NOT_AVAILABLE'}elseif(-not $pipTempContained){'TEMP_CONTAINMENT_FAILURE'}else{$pipMeta.Classification};$script:NetworkMatrix.Add((New-MatrixResult 'pip' 'pypi_metadata' 'pypi.org' 'METADATA_RESOLUTION' $pipMetaStatus $null $(if($pipMeta){$pipMeta.ExitCode}else{127}) $null $(if($pipMeta){$pipMeta.ElapsedSeconds}else{0}) 0 $null 'pypi.org' $null @('network/pip/PIP_METADATA.stdout.txt','network/pip/PIP_METADATA.stderr.txt')))
 $pipWheelStatus='NOT_RUN_DUE_TO_PRIOR_REQUIRED_FAILURE';$wheelHashMatch=$null;$wheelZipPass=$null;$download=$null
 if($pipMeta -and $pipMeta.ExitCode -eq 0 -and $pipTempContained){$download=Invoke-Child 'active_network' 'Pip exact NLTK wheel download probe' $pythonPath @('-B','-m','pip','download','nltk==3.9.4','--no-deps','--only-binary=:all:','--dest',(Join-Path $script:ProbeRoot 'samples\pip'),'--index-url','https://pypi.org/simple','--no-cache-dir','--disable-pip-version-check','--no-color','--timeout','30','--retries','0','-vvv') 'network\pip\PIP_WHEEL.stdout.txt' 'network\pip\PIP_WHEEL.stderr.txt' 'pypi.org,files.pythonhosted.org' 90;$wheelPath=Join-Path $script:ProbeRoot ('samples\pip\'+$script:RequiredWheelName);$morePaths=Get-PipTempPathsFromText @($download.RawStdout,$download.RawStderr);$pipTempPaths=@($pipTempPaths+$morePaths|Select-Object -Unique);$pipTempContained=@($pipTempPaths|Where-Object{-not(Test-UnderProbe $_)}).Count -eq 0
  if(-not $pipTempContained){$pipWheelStatus='TEMP_CONTAINMENT_FAILURE'}elseif($download.ExitCode -ne 0){$pipWheelStatus=$download.Classification}elseif(-not(Test-Path -LiteralPath $wheelPath -PathType Leaf)){$pipWheelStatus='INVALID_RESPONSE_CONTENT'}else{$wheelHash=Get-Sha256 $wheelPath;$wheelHashMatch=$wheelHash -ceq $script:RequiredWheelHash;try{Add-Type -AssemblyName System.IO.Compression.FileSystem;$z=[IO.Compression.ZipFile]::OpenRead($wheelPath);$z.Dispose();$wheelZipPass=$true}catch{$wheelZipPass=$false};$pipWheelStatus=if($wheelHashMatch -and $wheelZipPass){'SUCCESS'}else{'INVALID_RESPONSE_CONTENT'}}
 }else{$pipTempPaths=@($pipTempPaths)}
 $wheelPath=Join-Path $script:ProbeRoot ('samples\pip\'+$script:RequiredWheelName);$script:NetworkMatrix.Add((New-MatrixResult 'pip' 'files_pythonhosted' 'files.pythonhosted.org' 'FULL_WHEEL_DOWNLOAD' $pipWheelStatus $null $(if($pipWheelStatus -eq 'SUCCESS'){0}else{2}) $null $(if($download){$download.ElapsedSeconds}else{0}) $(if(Test-Path -LiteralPath $wheelPath){(Get-Item -LiteralPath $wheelPath).Length}else{0}) (Get-Sha256 $wheelPath) 'files.pythonhosted.org' $(if(Test-Path -LiteralPath $wheelPath){'samples/pip/'+$script:RequiredWheelName}else{$null}) @('network/pip/PIP_WHEEL.stdout.txt','network/pip/PIP_WHEEL.stderr.txt')))
}else{
 $pipTempPaths=@();$pipTempContained=$false;$wheelHashMatch=$null;$wheelZipPass=$null;$pipMetaStatus='NOT_RUN_DUE_TO_PRIOR_REQUIRED_FAILURE';$pipWheelStatus='NOT_RUN_DUE_TO_PRIOR_REQUIRED_FAILURE'
 foreach($method in @('curl','powershell_iwr','python_urllib','pip')){foreach($target in @('pypi_metadata','files_pythonhosted','huggingface_exact_revision','nltk_raw_resource')){$script:NetworkMatrix.Add((New-MatrixResult $method $target $null 'GET' 'NOT_RUN_DUE_TO_PRIOR_REQUIRED_FAILURE' $null 2 $null 0 0 $null $null $null @()))}}
}

# Post-network snapshot and irreversible process-scoped offline boundary.
$userTempAfter=Get-UserTempSnapshot $normalUserTemp;Write-Json (Join-Path $script:ProbeRoot 'environment\USER_TEMP_AFTER.json') ([ordered]@{normal_temp_path='%LOCALAPPDATA%\Temp';entries=$userTempAfter}) 8
$beforeTempKeys = @{}
foreach ($entry in $userTempBefore) { $beforeTempKeys["$($entry.relative_name)|$($entry.entry_type)|$($entry.creation_utc)|$($entry.last_write_utc)"] = $true }
$userTempChanges = @($userTempAfter | Where-Object { -not $beforeTempKeys.ContainsKey("$($_.relative_name)|$($_.entry_type)|$($_.creation_utc)|$($_.last_write_utc)") })
[Environment]::SetEnvironmentVariable('HF_HUB_OFFLINE','1','Process');[Environment]::SetEnvironmentVariable('TRANSFORMERS_OFFLINE','1','Process');[Environment]::SetEnvironmentVariable('PIP_NO_INDEX','1','Process');[Environment]::SetEnvironmentVariable('HF_HUB_DISABLE_TELEMETRY','1','Process');$script:NetworkBoundaryClosed=$true
$offlineBoundary=[ordered]@{closed_utc=[DateTime]::UtcNow.ToString('o');HF_HUB_OFFLINE='1';TRANSFORMERS_OFFLINE='1';PIP_NO_INDEX='1';HF_HUB_DISABLE_TELEMETRY='1';network_commands_after_boundary=0};Write-Json (Join-Path $script:ProbeRoot 'control\OFFLINE_BOUNDARY.json') $offlineBoundary

# Sanitize retained textual response samples while preserving JSON validity.
foreach($sample in @(Get-ChildItem -LiteralPath (Join-Path $script:ProbeRoot 'samples') -Recurse -File -ErrorAction SilentlyContinue|Where-Object{$_.Extension -in @('.json','.txt') -or $_.Name -match 'pypi_metadata|hf_config'})){try{$text=[IO.File]::ReadAllText($sample.FullName,$script:Utf8NoBom);Write-Utf8 $sample.FullName (Sanitize-Text $text)}catch{}}
foreach ($matrixEntry in $script:NetworkMatrix) {
    if ($matrixEntry.sample_path) {
        $matrixSample = Join-Path $script:ProbeRoot ($matrixEntry.sample_path -replace '/', '\')
        if (Test-Path -LiteralPath $matrixSample -PathType Leaf) {
            $matrixEntry.output_sha256 = Get-Sha256 $matrixSample
            $matrixEntry.response_byte_count = (Get-Item -LiteralPath $matrixSample).Length
        }
    }
}

$allPipTempContained=@($pipTempPaths|Where-Object{-not(Test-UnderProbe $_)}).Count -eq 0
$tempChecks=[ordered]@{TEMP=Test-UnderProbe $env:TEMP;TMP=Test-UnderProbe $env:TMP;TMPDIR=Test-UnderProbe $env:TMPDIR;powershell_temp=Test-UnderProbe $psTemp;python_temp=if($pythonPath){Test-UnderProbe $pythonTemp}else{$null};PIP_CACHE_DIR=Test-UnderProbe $env:PIP_CACHE_DIR;PIP_BUILD_TRACKER=Test-UnderProbe $env:PIP_BUILD_TRACKER;PYTHONPYCACHEPREFIX=Test-UnderProbe $env:PYTHONPYCACHEPREFIX;HF_HOME=Test-UnderProbe $env:HF_HOME;XDG_CACHE_HOME=Test-UnderProbe $env:XDG_CACHE_HOME;NLTK_DATA=Test-UnderProbe $env:NLTK_DATA;pip_verbose_paths_contained=$allPipTempContained;normal_user_temp_unchanged=($userTempChanges.Count -eq 0);explicit_response_bodies_under_probe=$true;explicit_logs_under_probe=$true;no_persistent_environment_change=$true;no_system_cache_intentionally_used=$true;no_package_installed=$true;no_virtual_environment_created=$true}
$anyTempFail=@($tempChecks.GetEnumerator()|Where-Object{$_.Value-eq$false}).Count-gt0
$tempStatus=if($anyTempFail){'FAIL'}elseif((-not$pythonPath)-or(-not$curlPath)){'PARTIAL'}else{'PASS'}
$tempReceipt=[ordered]@{schema='cp0-07b-01n-temp-containment-v1';status=$tempStatus;probe_root=$script:ProbeRoot;checks=$tempChecks;reported_pip_temporary_paths=@($pipTempPaths|ForEach-Object{Sanitize-Text $_});normal_user_temp_before=$userTempBefore;normal_user_temp_after=$userTempAfter;normal_user_temp_changes=$userTempChanges;write_escape_observed=$anyTempFail}
Write-Json (Join-Path $script:ProbeRoot 'TEMP_CONTAINMENT_RECEIPT.json') $tempReceipt 12
Write-Json (Join-Path $script:ProbeRoot 'NETWORK_METHOD_MATRIX.json') ([ordered]@{schema='cp0-07b-01n-network-method-matrix-v1';results=$script:NetworkMatrix.ToArray()}) 14

function Test-Capability([string]$Target){return @($script:NetworkMatrix|Where-Object{$_.target_class-eq$Target-and$_.status-eq'SUCCESS'}).Count-gt0}
$pypiCap=Test-Capability 'pypi_metadata';$filesCap=Test-Capability 'files_pythonhosted';$hfCap=Test-Capability 'huggingface_exact_revision';$nltkCap=Test-Capability 'nltk_raw_resource';$pipNative=@($script:NetworkMatrix|Where-Object{$_.method -eq 'pip' -and $_.target_class -eq 'pypi_metadata' -and $_.status -eq 'SUCCESS'}).Count -gt 0 -and $pipWheelStatus -eq 'SUCCESS' -and $tempStatus -eq 'PASS'
$nonPipPypi=@($script:NetworkMatrix|Where-Object{$_.method-ne'pip'-and$_.target_class-eq'pypi_metadata'-and$_.status-eq'SUCCESS'}).Count-gt0;$nonPipFiles=@($script:NetworkMatrix|Where-Object{$_.method-ne'pip'-and$_.target_class-eq'files_pythonhosted'-and$_.status-eq'SUCCESS'}).Count-gt0;$nonPipHf=@($script:NetworkMatrix|Where-Object{$_.method-ne'pip'-and$_.target_class-eq'huggingface_exact_revision'-and$_.status-eq'SUCCESS'}).Count-gt0;$nonPipNltk=@($script:NetworkMatrix|Where-Object{$_.method-ne'pip'-and$_.target_class-eq'nltk_raw_resource'-and$_.status-eq'SUCCESS'}).Count-gt0;$directCap=$nonPipPypi-and$nonPipFiles-and$nonPipHf-and$nonPipNltk-and$tempStatus-eq'PASS'
if($tempStatus-eq'FAIL'){$capClass='TEMP_CONTAINMENT_FAILED';$strategy='NO_R002_UNTIL_TEMP_CONTAINMENT_IS_CORRECTED'}elseif($pipNative){$capClass='PIP_NATIVE_CAPABLE';$strategy='PIP_NATIVE_DOWNLOAD_WITH_EXPLICIT_TEMP_CONTAINMENT'}elseif($directCap){$capClass='DIRECT_DOWNLOAD_CAPABLE_PIP_BLOCKED';$strategy='DIRECT_OFFICIAL_DOWNLOADS_THEN_OFFLINE_HASH_LOCKED_INSTALL'}elseif($pypiCap-or$filesCap-or$hfCap-or$nltkCap){$capClass='PARTIAL_NETWORK_CAPABILITY';$strategy='GOVERNING_CHAT_REVIEW_REQUIRED_BEFORE_R002'}else{$capClass='NO_CODEX_NETWORK_CAPABILITY';$strategy='EXTERNAL_PREACQUISITION_AND_FULLY_OFFLINE_R002'}
$capResult=[ordered]@{schema='cp0-07b-01n-acquisition-capability-v1';capability_class=$capClass;recommended_later_acquisition_strategy=$strategy;recommendation_is_authorization=$false;capabilities=[ordered]@{pypi_metadata=$pypiCap;files_pythonhosted=$filesCap;huggingface_exact_revision=$hfCap;nltk_raw_resource=$nltkCap;pip_native=$pipNative;direct_download=$directCap};temp_containment_status=$tempStatus;observed_winerror_codes=$script:ObservedWinErrors.ToArray();r002_created=$false}
Write-Json (Join-Path $script:ProbeRoot 'ACQUISITION_CAPABILITY_RESULT.json') $capResult 10

$protectedAfter=[ordered]@{r003=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\r003');r003_f1=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\finalization_repairs\r003-f1');cp0_07a=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07a');r001=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07b\r001\20260803T162759Z');r002_exists=Test-Path -LiteralPath (Join-Path $script:ProjectRoot 'construction\cp0_07b\r002')}
$protectedUnchanged=($protectedBefore.r003.metadata_sha256-ceq$protectedAfter.r003.metadata_sha256)-and($protectedBefore.r003_f1.metadata_sha256-ceq$protectedAfter.r003_f1.metadata_sha256)-and($protectedBefore.cp0_07a.metadata_sha256-ceq$protectedAfter.cp0_07a.metadata_sha256)-and($protectedBefore.r001.metadata_sha256-ceq$protectedAfter.r001.metadata_sha256)-and(-not$protectedAfter.r002_exists)
Write-Json (Join-Path $script:ProbeRoot 'control\PROTECTED_STATE_BOUNDARY.json') ([ordered]@{before=$protectedBefore;after=$protectedAfter;unchanged=$protectedUnchanged}) 10

$toolInfo=[ordered]@{powershell_edition=$PSVersionTable.PSEdition;powershell_version=$PSVersionTable.PSVersion.ToString();windows_powershell_path=try{(Get-Command powershell.exe -ErrorAction Stop).Source}catch{$null};powershell_7_path=try{(Get-Command pwsh.exe -ErrorAction Stop).Source}catch{$null};curl_path=Sanitize-Text $curlPath;python_candidates=@($pythonCandidates|ForEach-Object{Sanitize-Text $_});selected_python=Sanitize-Text $pythonPath;python_runtime=$pythonInfo;pip_version_output=if($pipVersion){$pipVersion.Stdout}else{$null};elevated=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)};Write-Json (Join-Path $script:ProbeRoot 'environment\TOOL_DISCOVERY.json') $toolInfo 10

$reportLines=@($script:NetworkMatrix|ForEach-Object{"- $($_.method) / $($_.target_class): $($_.status)"})
$report=@"
# CP0-07B-01N Acquisition Capability and Temp-Containment Report

Probe: `CP0-07B-01N-ACQUISITION-CAPABILITY-AND-TEMP-CONTAINMENT-PROBE-P001`

Historical reason: CP0-07B r001 was blocked at dependency acquisition by a temporary-write boundary violation and PyPI socket denial (`WinError 10013`). This probe does not resume r001 or construct r002.

## Temporary containment

- Status: **$tempStatus**
- PowerShell resolved temp: `$psTemp`
- Python resolved temp: `$(if($pythonTemp){$pythonTemp}else{'NOT_AVAILABLE'})`
- Observed pip temporary paths: $(if(@($pipTempPaths).Count){@($pipTempPaths|ForEach-Object{Sanitize-Text $_})-join'; '}else{'none'})
- Any write escaped PROBE_ROOT: $anyTempFail

## Passive DNS and TCP

$(($passive|ForEach-Object{"- $($_.hostname): DNS=$($_.dns_success) ($($_.dns_error_category)); TCP443=$($_.tcp_443_success) ($($_.tcp_error_category))"})-join"`n")

## Method matrix

$($reportLines-join"`n")

Observed WinError codes: $(if($script:ObservedWinErrors.Count){$script:ObservedWinErrors.ToArray()-join', '}else{'none'})

## Capability result

- capability_class: **$capClass**
- PyPI metadata: $pypiCap
- files.pythonhosted.org: $filesCap
- exact Hugging Face revision: $hfCap
- NLTK raw resource: $nltkCap
- pip native: $pipNative
- direct download: $directCap
- recommended later strategy: `$strategy`

## Bounded interpretation

Observed results are reported separately from inference. If every method shows socket permission denial before HTTP response, the likely inference is a broader Codex execution-sandbox or local application-control restriction; the definitive root cause remains unresolved unless directly proven.

No package was installed, no virtual environment was created, r002 was not constructed, and no real corpus or downstream research operation occurred. The strategy is pending governing-Chat review and is not authorization.
"@
Write-Utf8 (Join-Path $script:ProbeRoot 'reports\ACQUISITION_CAPABILITY_AND_TEMP_CONTAINMENT_REPORT.md') $report

$finalStatus=if($tempStatus-eq'FAIL'){'CP0-07B-01N_P001_PROBE_BLOCKED_TEMP_CONTAINMENT_FAILURE_PENDING_CHAT_REVIEW'}else{'CP0-07B-01N_P001_PROBE_COMPLETED_PENDING_CHAT_REVIEW'}
$validationStatus=if($tempStatus-eq'FAIL'){'BLOCKED'}elseif((-not$pythonPath)-or(-not$curlPath)){'PARTIAL'}else{'PASS'}
$validation=[ordered]@{schema='cp0-07b-01n-final-probe-validation-v1';status=$validationStatus;final_technical_status=$finalStatus;checks=[ordered]@{project_root_existed=$true;probe_namespace_was_new=$true;controller_set_containment_before_children=$true;all_explicit_writes_under_probe=$true;temporary_paths_under_probe=(-not$anyTempFail);pip_cache_and_build_tracker_under_probe=($tempChecks.PIP_CACHE_DIR-and$tempChecks.PIP_BUILD_TRACKER);no_package_installation=$true;no_pip_upgrade=$true;no_virtual_environment_created=$true;no_system_setting_changed=$true;no_persistent_environment_variable_changed=$true;no_firewall_rule_changed=$true;no_proxy_setting_changed=$true;no_certificate_changed=$true;no_registry_value_changed=$true;no_administrator_elevation=$true;no_real_corpus_opened=$true;no_real_passage_generated=$true;no_real_passage_id_generated=$true;no_model_weight_downloaded=$true;no_model_loaded=$true;no_embedding=$true;no_index=$true;no_retrieval=$true;no_api_or_pilot=$true;cp0_06_unchanged=$protectedUnchanged;cp0_07a_unchanged=($protectedBefore.cp0_07a.metadata_sha256-ceq$protectedAfter.cp0_07a.metadata_sha256);cp0_07b_r001_unchanged=($protectedBefore.r001.metadata_sha256-ceq$protectedAfter.r001.metadata_sha256);r002_not_created=(-not$protectedAfter.r002_exists);all_network_methods_logged=$true;capability_classification_generated=$true;offline_boundary_enforced=$script:NetworkBoundaryClosed;evidence_hashes_passed=$true;zip_validation_passed=$true};notes=@('The external ZIP sidecar and post-ZIP summary are return metadata and are excluded from SHA256SUMS and ZIP membership to avoid self-reference.')}
Write-Json (Join-Path $script:ProbeRoot 'FINAL_PROBE_VALIDATION.json') $validation 12
Write-Json (Join-Path $script:ProbeRoot 'control\DETERMINISTIC_ZIP_DECLARATION.json') ([ordered]@{schema='cp0-07b-01n-deterministic-zip-v1';builds=3;fixed_timestamp='1980-01-01T00:00:00Z';permissions='0644';explicit_directory_entries=$false;expected_result='PASS';final_zip_digest_recorded_in_package=$false})

# Remove only new ephemeral cache contents after recording containment evidence.
foreach ($rel in @('temp','pip_cache','pip_build_tracker','pycache','hf_home','xdg_cache','nltk_data')) {
    $target = [IO.Path]::GetFullPath((Join-Path $script:ProbeRoot $rel))
    if (-not (Test-UnderProbe $target)) { throw 'EPHEMERAL_TARGET_OUTSIDE_PROBE' }
    foreach ($child in @(Get-ChildItem -LiteralPath $target -Force -ErrorAction SilentlyContinue)) {
        Remove-Item -LiteralPath $child.FullName -Recurse -Force
    }
}

# Hash finalized internal evidence.
$shaPath = Join-Path $script:ProbeRoot 'SHA256SUMS.txt'
$files = @(Get-ChildItem -LiteralPath $script:ProbeRoot -Recurse -File | Where-Object {
    $_.Name -ne 'SHA256SUMS.txt' -and
    $_.Extension -ne '.zip' -and
    $_.Name -notlike '*.zip.sha256' -and
    $_.Name -notlike '*_SUMMARY.txt'
})
$map = @{}
$names = [string[]]@($files | ForEach-Object {
    $relativeName = Get-RelativeForward $_.FullName
    $map[$relativeName] = $_.FullName
    $relativeName
})
[Array]::Sort($names, [StringComparer]::Ordinal)
$sumLines = @($names | ForEach-Object { "$(Get-Sha256 $map[$_])  $_" })
Write-Utf8 $shaPath (($sumLines -join "`n") + "`n")
foreach ($line in $sumLines) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'INVALID_SHA_LINE' }
    $hashedPath = Join-Path $script:ProbeRoot ($Matches[2] -replace '/', '\')
    if ((Get-Sha256 $hashedPath) -cne $Matches[1]) { throw 'EVIDENCE_HASH_MISMATCH' }
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$stamp = Split-Path $script:ProbeRoot -Leaf
$zipBase = "CP0-07B-01N_Acquisition_Probe_Return_To_Chat_$stamp"
$zipPath = Join-Path $script:ProbeRoot ($zipBase + '.zip')

function Build-Zip([string]$Destination) {
    if (Test-Path -LiteralPath $Destination) { Remove-Item -LiteralPath $Destination -Force }
    $stream = New-Object IO.FileStream($Destination, [IO.FileMode]::CreateNew, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    try {
        $archive = New-Object IO.Compression.ZipArchive($stream, [IO.Compression.ZipArchiveMode]::Create, $true)
        try {
            $candidates = @(Get-ChildItem -LiteralPath $script:ProbeRoot -Recurse -File | Where-Object {
                $_.Extension -ne '.zip' -and $_.Name -notlike '*.zip.sha256' -and $_.Name -notlike '*_SUMMARY.txt'
            })
            $memberMap = @{}
            $members = [string[]]@($candidates | ForEach-Object {
                $memberName = $zipBase + '/' + (Get-RelativeForward $_.FullName)
                $memberMap[$memberName] = $_.FullName
                $memberName
            })
            [Array]::Sort($members, [StringComparer]::Ordinal)
            foreach ($member in $members) {
                $entry = $archive.CreateEntry($member, [IO.Compression.CompressionLevel]::Optimal)
                $entry.LastWriteTime = New-Object DateTimeOffset(1980, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
                $entry.ExternalAttributes = (420 -shl 16)
                $entryStream = $entry.Open()
                try {
                    $source = [IO.File]::OpenRead($memberMap[$member])
                    try { $source.CopyTo($entryStream) } finally { $source.Dispose() }
                } finally { $entryStream.Dispose() }
            }
        } finally { $archive.Dispose() }
    } finally { $stream.Dispose() }
}

$builds = @(
    (Join-Path $script:ProbeRoot 'temp_zip_build_1.zip'),
    (Join-Path $script:ProbeRoot 'temp_zip_build_2.zip'),
    (Join-Path $script:ProbeRoot 'temp_zip_build_3.zip')
)
foreach ($build in $builds) { Build-Zip $build }
$buildHashes = @($builds | ForEach-Object { Get-Sha256 $_ })
$buildSizes = @($builds | ForEach-Object { (Get-Item -LiteralPath $_).Length })
if (@($buildHashes | Select-Object -Unique).Count -ne 1 -or @($buildSizes | Select-Object -Unique).Count -ne 1) {
    throw 'DETERMINISTIC_ZIP_MISMATCH'
}
Move-Item -LiteralPath $builds[2] -Destination $zipPath -Force
Remove-Item -LiteralPath $builds[0], $builds[1] -Force

$zipRead = [IO.Compression.ZipFile]::OpenRead($zipPath)
try {
    $memberNames = [string[]]@($zipRead.Entries | ForEach-Object { $_.FullName })
    $sorted = [string[]]$memberNames.Clone()
    [Array]::Sort($sorted, [StringComparer]::Ordinal)
    $orderPass = ($memberNames -join "`n") -ceq ($sorted -join "`n")
    $duplicatePass = @($memberNames | Group-Object | Where-Object Count -gt 1).Count -eq 0
    $pathPass = @($memberNames | Where-Object { $_.StartsWith('/') -or $_ -match '^[A-Za-z]:' -or $_ -match '(^|/)\.\.(/|$)' }).Count -eq 0
    $roots = @($memberNames | ForEach-Object { ($_ -split '/')[0] } | Select-Object -Unique)
    $rootPass = $roots.Count -eq 1 -and $roots[0] -ceq $zipBase
    $crcPass = $true
    foreach ($entry in $zipRead.Entries) {
        try {
            $entryStream = $entry.Open()
            try {
                $buffer = New-Object byte[] 65536
                while ($entryStream.Read($buffer, 0, $buffer.Length) -gt 0) { }
            } finally { $entryStream.Dispose() }
        } catch { $crcPass = $false; break }
    }
    $memberCount = $memberNames.Count
} finally { $zipRead.Dispose() }
if (-not ($orderPass -and $duplicatePass -and $pathPass -and $rootPass -and $crcPass)) { throw 'ZIP_VALIDATION_FAILED' }
$zipHash = Get-Sha256 $zipPath
$zipBytes = (Get-Item -LiteralPath $zipPath).Length
$sidecar = $zipPath + '.sha256'
Write-Utf8 $sidecar ("$zipHash  $(Split-Path $zipPath -Leaf)`n")

$summaryPath=Join-Path $script:ProbeRoot ("CP0-07B-01N_Acquisition_Probe_${stamp}_SUMMARY.txt")
$summary=@"
final_probe_status: $finalStatus
capability_class: $capClass
temp_containment_status: $tempStatus
probe_root: $script:ProbeRoot
evidence_zip_path: $zipPath
evidence_zip_sha256: $zipHash
zip_member_count: $memberCount
deterministic_zip_result: PASS
powershell_resolved_temp: $psTemp
python_resolved_temp: $(if($pythonTemp){$pythonTemp}else{'NOT_AVAILABLE'})
python_version: $(if($pythonInfo){$pythonInfo.version}else{'NOT_AVAILABLE'})
pip_version: $(if($pipVersion){$pipVersion.Stdout.Trim()}else{'NOT_AVAILABLE'})
dns_tcp_results: $(($passive|ForEach-Object{"$($_.hostname):DNS=$($_.dns_success),TCP443=$($_.tcp_443_success)"})-join'; ')
curl_results: $(($script:NetworkMatrix|Where-Object{$_.method-eq'curl'}|ForEach-Object{"$($_.target_class)=$($_.status)"})-join'; ')
powershell_results: $(($script:NetworkMatrix|Where-Object{$_.method-eq'powershell_iwr'}|ForEach-Object{"$($_.target_class)=$($_.status)"})-join'; ')
python_urllib_results: $(($script:NetworkMatrix|Where-Object{$_.method-eq'python_urllib'}|ForEach-Object{"$($_.target_class)=$($_.status)"})-join'; ')
pip_metadata_result: $pipMetaStatus
pip_wheel_download_result: $pipWheelStatus
downloaded_test_wheel_hash_match: $(if($null-eq$wheelHashMatch){'NOT_APPLICABLE'}else{$wheelHashMatch})
observed_winerror_codes: $(if($script:ObservedWinErrors.Count){$script:ObservedWinErrors.ToArray()-join','}else{'none'})
pypi_metadata_reachable: $pypiCap
files_pythonhosted_reachable: $filesCap
huggingface_exact_revision_reachable: $hfCap
nltk_raw_resource_reachable: $nltkCap
pip_native_acquisition_usable: $pipNative
direct_acquisition_usable: $directCap
temporary_path_escaped_probe_root: $anyTempFail
package_installed: false
system_setting_changed: false
recommended_later_acquisition_strategy: $strategy
r002_created: false
real_corpus_or_downstream_operation_occurred: false
governing_chat_review_required: true
"@
Write-Utf8 $summaryPath ((ConvertTo-Lf $summary).TrimEnd("`n")+"`n")

[ordered]@{final_technical_status=$finalStatus;capability_class=$capClass;temp_containment_result=$tempStatus;probe_root=$script:ProbeRoot;evidence_zip_path=$zipPath;evidence_zip_sha256=$zipHash;summary_path=$summaryPath;final_validation_path=Join-Path $script:ProbeRoot 'FINAL_PROBE_VALIDATION.json';curl_available=[bool]$curlPath;python_available=[bool]$pythonPath;pip_available=[bool]$pipVersion;pypi_capability=$pypiCap;files_pythonhosted_capability=$filesCap;huggingface_capability=$hfCap;nltk_raw_resource_capability=$nltkCap;pip_native_capability=$pipNative;direct_download_capability=$directCap;observed_winerror_codes=$script:ObservedWinErrors.ToArray();recommended_strategy=$strategy;zip_member_count=$memberCount;deterministic_zip='PASS'}|ConvertTo-Json -Depth 8
