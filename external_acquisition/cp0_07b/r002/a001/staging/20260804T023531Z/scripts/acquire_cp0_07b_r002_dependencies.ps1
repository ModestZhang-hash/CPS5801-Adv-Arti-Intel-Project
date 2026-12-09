[CmdletBinding()]
param()

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$script:ProjectRoot = 'D:\WKU_CIS\Advanced Artificial Intelligence'
$script:Stamp = '20260804T023531Z'
$script:StagingRoot = Join-Path $script:ProjectRoot "external_acquisition\cp0_07b\r002\a001\staging\$script:Stamp"
$script:AuditRoot = Join-Path $script:ProjectRoot "audit\cp0_07b\r002_external_acquisition\a001\$script:Stamp"
$script:BaseRoot = Join-Path $script:ProjectRoot 'external_acquisition\cp0_07b\r002\a001'
$script:BundleName = 'CP0-07B_r002_External_Acquisition_Bundle_20260804_a001'
$script:BundleRoot = Join-Path $script:StagingRoot 'bundle'
$script:FinalRoot = Join-Path $script:BaseRoot $script:BundleName
$script:FinalZip = $script:FinalRoot + '.zip'
$script:Sidecar = $script:FinalZip + '.sha256'
$script:Summary = $script:FinalRoot + '.RETURN_TO_CHAT.txt'
$script:BlockedSummary = Join-Path $script:BaseRoot "CP0-07B_r002_a001_External_Acquisition_Blocked_$script:Stamp`_SUMMARY.txt"
$script:CommandLog = Join-Path $script:StagingRoot 'COMMAND_EXECUTION_LOG.jsonl'
$script:Utf8 = New-Object System.Text.UTF8Encoding($false)
$script:CommandCounter = 0
$script:LastStage = 'namespace_validation'
$script:AcquisitionStart = [DateTime]::UtcNow.ToString('o')
$script:ProfilePath = [Environment]::GetFolderPath('UserProfile')
$script:OriginalEnvironment = [ordered]@{}
$script:HttpClient = $null

function Test-Under([string]$Path, [string]$Root) {
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    $full = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    $base = [IO.Path]::GetFullPath($Root).TrimEnd('\')
    return $full.Equals($base, [StringComparison]::OrdinalIgnoreCase) -or $full.StartsWith($base + '\', [StringComparison]::OrdinalIgnoreCase)
}

function Assert-AuthorizedWrite([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    $allowed = (Test-Under $full $script:StagingRoot) -or (Test-Under $full $script:AuditRoot) -or
        $full.Equals([IO.Path]::GetFullPath($script:FinalRoot), [StringComparison]::OrdinalIgnoreCase) -or
        (Test-Under $full $script:FinalRoot) -or
        $full.Equals([IO.Path]::GetFullPath($script:FinalZip), [StringComparison]::OrdinalIgnoreCase) -or
        $full.Equals([IO.Path]::GetFullPath($script:Sidecar), [StringComparison]::OrdinalIgnoreCase) -or
        $full.Equals([IO.Path]::GetFullPath($script:Summary), [StringComparison]::OrdinalIgnoreCase) -or
        $full.Equals([IO.Path]::GetFullPath($script:BlockedSummary), [StringComparison]::OrdinalIgnoreCase)
    if (-not $allowed) { throw "UNAUTHORIZED_WRITE_PATH:$full" }
}

function Sanitize([string]$Text) {
    if ($null -eq $Text) { return $null }
    $value = $Text
    if ($script:ProfilePath) { $value = $value.Replace($script:ProfilePath, '%USERPROFILE%') }
    $value = [regex]::Replace($value, '(?i)(https?://)([^/\s:@]+):([^/\s@]+)@', '$1<redacted-credentials>@')
    $value = [regex]::Replace($value, '(?i)(authorization|cookie|password|passwd|token|secret|api[_-]?key)\s*[=:]\s*[^\s;]+', '$1=<redacted>')
    $value = [regex]::Replace($value, '(?i)([?&](?:x-amz-[^=]+|signature|sig|token|key|credential)=[^&\s]+)', '<redacted-query>')
    return $value
}

function Write-Utf8([string]$Path, [string]$Text) {
    Assert-AuthorizedWrite $Path
    $normalized = (($Text -replace "`r`n", "`n") -replace "`r", "`n")
    [IO.File]::WriteAllText($Path, $normalized, $script:Utf8)
}

function Write-Json([string]$Path, $Value, [int]$Depth = 20) {
    Write-Utf8 $Path (($Value | ConvertTo-Json -Depth $Depth) + "`n")
}

function Get-Sha([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Quote-Arg([string]$Value) {
    if ($Value -notmatch '[\s"]') { return $Value }
    return '"' + ($Value -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
}

function Add-CommandRecord($Record) {
    [IO.File]::AppendAllText($script:CommandLog, (($Record | ConvertTo-Json -Depth 12 -Compress) + "`n"), $script:Utf8)
}

function Invoke-LoggedChild {
    param([string]$Stage,[string]$Purpose,[string]$Executable,[string[]]$Arguments,[string]$StdoutPath,[string]$StderrPath,[string[]]$NetworkTargets=@(),[int]$TimeoutSeconds=600,[string[]]$SafeArguments=$null)
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) { throw "COMMAND_NOT_AVAILABLE:$Executable" }
    Assert-AuthorizedWrite $StdoutPath; Assert-AuthorizedWrite $StderrPath
    $script:CommandCounter++; $id = 'CMD-{0:d4}' -f $script:CommandCounter
    $start = [DateTime]::UtcNow; $timedOut = $false; $exitCode = 126; $stdout=''; $stderr=''
    try {
        $info = New-Object Diagnostics.ProcessStartInfo
        $info.FileName = $Executable
        $info.Arguments = (($Arguments | ForEach-Object { Quote-Arg $_ }) -join ' ')
        $info.WorkingDirectory = $script:StagingRoot
        $info.UseShellExecute = $false; $info.CreateNoWindow = $true
        $info.RedirectStandardOutput = $true; $info.RedirectStandardError = $true
        $process = New-Object Diagnostics.Process; $process.StartInfo = $info
        $null = $process.Start(); $outTask=$process.StandardOutput.ReadToEndAsync(); $errTask=$process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) { $timedOut=$true; try{$process.Kill()}catch{}; $process.WaitForExit() }
        $stdout=$outTask.Result; $stderr=$errTask.Result; $exitCode=if($timedOut){124}else{[int]$process.ExitCode}
    } catch { $stderr=$_.Exception.Message; $exitCode=126 }
    $stdout=Sanitize $stdout; $stderr=Sanitize $stderr
    Write-Utf8 $StdoutPath $stdout; Write-Utf8 $StderrPath $stderr
    $end=[DateTime]::UtcNow; $argsForLog=if($SafeArguments){$SafeArguments}else{$Arguments}
    Add-CommandRecord ([ordered]@{command_id=$id;stage=$Stage;purpose=$Purpose;executable=Sanitize $Executable;sanitized_arguments=@($argsForLog|ForEach-Object{Sanitize $_});start_utc=$start.ToString('o');end_utc=$end.ToString('o');elapsed_seconds=[math]::Round(($end-$start).TotalSeconds,6);exit_code=$exitCode;timed_out=$timedOut;network_targets=$NetworkTargets;stdout_path=Sanitize $StdoutPath;stderr_path=Sanitize $StderrPath;stdout_sha256=Get-Sha $StdoutPath;stderr_sha256=Get-Sha $StderrPath;result=if($exitCode-eq0){'SUCCESS'}elseif($timedOut){'TIMEOUT'}else{'FAILED'}})
    return [pscustomobject]@{ExitCode=$exitCode;Stdout=$stdout;Stderr=$stderr;TimedOut=$timedOut}
}

function Add-InternalRecord([string]$Stage,[string]$Purpose,[DateTime]$Start,[int]$ExitCode,[string[]]$Targets,[string]$StdoutPath,[string]$StderrPath,[string]$Result) {
    $script:CommandCounter++; $end=[DateTime]::UtcNow
    Add-CommandRecord ([ordered]@{command_id=('CMD-{0:d4}' -f $script:CommandCounter);stage=$Stage;purpose=$Purpose;executable='PowerShell .NET HTTP client';sanitized_arguments=@();start_utc=$Start.ToString('o');end_utc=$end.ToString('o');elapsed_seconds=[math]::Round(($end-$Start).TotalSeconds,6);exit_code=$ExitCode;timed_out=$false;network_targets=$Targets;stdout_path=Sanitize $StdoutPath;stderr_path=Sanitize $StderrPath;stdout_sha256=Get-Sha $StdoutPath;stderr_sha256=Get-Sha $StderrPath;result=$Result})
}

function Test-AllowedFinalHost([string]$HostName,[string]$Class) {
    $hostLower=$HostName.ToLowerInvariant()
    if($Class -eq 'pypi'){return $hostLower -eq 'pypi.org'}
    if($Class -eq 'huggingface'){return $hostLower -eq 'huggingface.co' -or $hostLower.EndsWith('.huggingface.co') -or $hostLower.EndsWith('.hf.co')}
    if($Class -eq 'nltk'){return $hostLower -eq 'raw.githubusercontent.com'}
    return $false
}

function Download-OfficialFile([string]$Stage,[string]$Purpose,[string]$Url,[string]$Destination,[string]$Class,[string]$LogStem) {
    Assert-AuthorizedWrite $Destination
    $start=[DateTime]::UtcNow; $stdoutPath=Join-Path $script:StagingRoot "logs\$LogStem.stdout.txt"; $stderrPath=Join-Path $script:StagingRoot "logs\$LogStem.stderr.txt"
    $result=$null; $errorText=''; $exit=1
    try {
        $request=New-Object Net.Http.HttpRequestMessage([Net.Http.HttpMethod]::Get,[Uri]$Url)
        $request.Headers.UserAgent.ParseAdd('CP0-07B-R002-A001-external-acquisition/1.0')
        $response=$script:HttpClient.SendAsync($request).Result
        $finalUri=$response.RequestMessage.RequestUri; $hostName=$finalUri.Host
        if(-not(Test-AllowedFinalHost $hostName $Class)){throw "UNEXPECTED_REDIRECT_DOMAIN:$hostName"}
        if(-not$response.IsSuccessStatusCode){throw "HTTP_STATUS_FAILURE:$([int]$response.StatusCode)"}
        $bytes=$response.Content.ReadAsByteArrayAsync().Result
        [IO.File]::WriteAllBytes($Destination,$bytes)
        $result=[ordered]@{status='PASS';requested_url=$Url;final_resolved_url=$finalUri.GetLeftPart([UriPartial]::Path);final_hostname=$hostName;http_status=[int]$response.StatusCode;content_type=if($response.Content.Headers.ContentType){$response.Content.Headers.ContentType.ToString()}else{$null};acquisition_utc=[DateTime]::UtcNow.ToString('o');byte_count=$bytes.Length;sha256=Get-Sha $Destination}
        Write-Utf8 $stdoutPath (($result|ConvertTo-Json -Depth 6)+"`n"); Write-Utf8 $stderrPath ''; $exit=0
    } catch { $errorText=Sanitize $_.Exception.Message; Write-Utf8 $stdoutPath ''; Write-Utf8 $stderrPath $errorText }
    Add-InternalRecord $Stage $Purpose $start $exit @(([Uri]$Url).Host) $stdoutPath $stderrPath $(if($exit-eq0){'SUCCESS'}else{'FAILED'})
    if($exit-ne0){throw "DOWNLOAD_FAILED:${Purpose}:$errorText"}
    return $result
}

function Get-MetadataDigest([string]$Path) {
    if(-not(Test-Path -LiteralPath $Path -PathType Container)){return [ordered]@{exists=$false;file_count=0;total_bytes=0;metadata_sha256=$null}}
    $lines=@(Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue|Sort-Object FullName|ForEach-Object{"$($_.FullName.Substring($Path.TrimEnd('\').Length).TrimStart('\') -replace '\\','/')|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)"})
    $tempFile=Join-Path $script:StagingRoot ('metadata\digest_'+[Guid]::NewGuid().ToString('N')+'.txt');Write-Utf8 $tempFile (($lines-join"`n")+"`n");$digest=Get-Sha $tempFile;Remove-Item -LiteralPath $tempFile -Force
    $items=@(Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue)
    return [ordered]@{exists=$true;file_count=$items.Count;total_bytes=($items|Measure-Object Length -Sum).Sum;metadata_sha256=$digest}
}

function Throw-Hard([string]$Code,[string]$Expected,[string]$Observed){throw "$Code|EXPECTED=$Expected|OBSERVED=$Observed"}

try {
    if(-not(Test-Path -LiteralPath $script:ProjectRoot -PathType Container)){Throw-Hard 'CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PROJECT_ROOT_NOT_FOUND' $script:ProjectRoot 'not found'}
    foreach($path in @($script:StagingRoot,$script:AuditRoot)){if(-not(Test-Path -LiteralPath $path -PathType Container)){Throw-Hard 'CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW' 'precreated timestamp namespace' "missing:$path"}}
    foreach($path in @($script:FinalRoot,$script:FinalZip,$script:Sidecar,$script:Summary)){if(Test-Path -LiteralPath $path){Throw-Hard 'BLOCKED_A001_OUTPUT_NAMESPACE_COLLISION' 'all final outputs absent' "exists:$path"}}
    foreach($rel in @('temp','pip_cache','pip_build_tracker','pycache','download','metadata','logs','bundle','bundle\locks','bundle\wheelhouse','bundle\pypi_metadata','bundle\tokenizer','bundle\nltk_resource','bundle\logs','bundle\scripts')){$path=Join-Path $script:StagingRoot $rel;Assert-AuthorizedWrite $path;if(-not(Test-Path -LiteralPath $path)){New-Item -ItemType Directory -Path $path|Out-Null}}
    Write-Utf8 $script:CommandLog ''

    $script:LastStage='temporary_containment'
    foreach($name in @('TEMP','TMP','TMPDIR','PIP_CACHE_DIR','PIP_BUILD_TRACKER','PYTHONPYCACHEPREFIX','PYTHONDONTWRITEBYTECODE','PIP_DISABLE_PIP_VERSION_CHECK','PIP_NO_INPUT','PIP_PROGRESS_BAR','PIP_NO_COLOR','TOKENIZERS_PARALLELISM','HF_HUB_DISABLE_TELEMETRY','PIP_INDEX_URL','PIP_EXTRA_INDEX_URL','PIP_TRUSTED_HOST','HTTP_PROXY','HTTPS_PROXY','NO_PROXY')){$script:OriginalEnvironment[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
    $contain=[ordered]@{TEMP=Join-Path $script:StagingRoot 'temp';TMP=Join-Path $script:StagingRoot 'temp';TMPDIR=Join-Path $script:StagingRoot 'temp';PIP_CACHE_DIR=Join-Path $script:StagingRoot 'pip_cache';PIP_BUILD_TRACKER=Join-Path $script:StagingRoot 'pip_build_tracker';PYTHONPYCACHEPREFIX=Join-Path $script:StagingRoot 'pycache';PYTHONDONTWRITEBYTECODE='1';PIP_DISABLE_PIP_VERSION_CHECK='1';PIP_NO_INPUT='1';PIP_PROGRESS_BAR='off';PIP_NO_COLOR='1';TOKENIZERS_PARALLELISM='false';HF_HUB_DISABLE_TELEMETRY='1';PIP_INDEX_URL='https://pypi.org/simple'}
    foreach($pair in $contain.GetEnumerator()){[Environment]::SetEnvironmentVariable($pair.Key,[string]$pair.Value,'Process')}
    [Environment]::SetEnvironmentVariable('PIP_EXTRA_INDEX_URL',$null,'Process');[Environment]::SetEnvironmentVariable('PIP_TRUSTED_HOST',$null,'Process')

    $pythonPath=if(Test-Path -LiteralPath 'D:\Python\Python31314\python.exe'){'D:\Python\Python31314\python.exe'}else{try{(Get-Command python.exe -ErrorAction Stop).Source}catch{$null}}
    if(-not$pythonPath){Throw-Hard 'BLOCKED_SUITABLE_ACQUISITION_PYTHON_NOT_FOUND' 'native Windows CPython 3.10+ with pip' 'none found'}
    $runtimeCode="import json,platform,struct,tempfile,sys;print(json.dumps({'implementation':platform.python_implementation(),'version':platform.python_version(),'architecture_bits':struct.calcsize('P')*8,'machine':platform.machine(),'tempdir':tempfile.gettempdir(),'executable':sys.executable}))"
    $runtime=Invoke-LoggedChild 'environment' 'Validate Python runtime and temporary directory' $pythonPath @('-B','-c',$runtimeCode) (Join-Path $script:StagingRoot 'logs\python_runtime.stdout.json') (Join-Path $script:StagingRoot 'logs\python_runtime.stderr.txt') @() 60 @('-B','-c','<runtime and temp validation>')
    if($runtime.ExitCode-ne0){Throw-Hard 'BLOCKED_SUITABLE_ACQUISITION_PYTHON_NOT_FOUND' 'runtime probe success' $runtime.Stderr}
    $pythonInfo=$runtime.Stdout|ConvertFrom-Json
    if($pythonInfo.implementation-ne'CPython'-or[version]$pythonInfo.version-lt[version]'3.10'-or$pythonInfo.architecture_bits-ne64-or$pythonInfo.machine-notmatch'AMD64|x86_64'){Throw-Hard 'BLOCKED_SUITABLE_ACQUISITION_PYTHON_NOT_FOUND' 'CPython 3.10+ Windows x86-64' ($pythonInfo|ConvertTo-Json -Compress)}
    $psTemp=[IO.Path]::GetTempPath();if(-not(Test-Under $psTemp (Join-Path $script:StagingRoot 'temp'))-or-not(Test-Under $pythonInfo.tempdir (Join-Path $script:StagingRoot 'temp'))){Throw-Hard 'BLOCKED_TEMP_CONTAINMENT_FAILURE' 'PowerShell and Python temp under staging temp' "PowerShell=$psTemp;Python=$($pythonInfo.tempdir)"}
    $pipVersion=Invoke-LoggedChild 'environment' 'Read pip version' $pythonPath @('-B','-m','pip','--version') (Join-Path $script:StagingRoot 'logs\pip_version.stdout.txt') (Join-Path $script:StagingRoot 'logs\pip_version.stderr.txt') @() 60
    if($pipVersion.ExitCode-ne0){Throw-Hard 'BLOCKED_SUITABLE_ACQUISITION_PYTHON_NOT_FOUND' 'pip available' $pipVersion.Stderr}
    $syntaxCode="import ast,sys;ast.parse(open(sys.argv[1],encoding='utf-8').read(),filename=sys.argv[1])"
    foreach($helper in @(Get-ChildItem -LiteralPath (Join-Path $script:StagingRoot 'scripts') -Filter '*.py' -File|Sort-Object Name)){
        $syntax=Invoke-LoggedChild 'environment' "Validate Python helper syntax $($helper.Name)" $pythonPath @('-B','-c',$syntaxCode,$helper.FullName) (Join-Path $script:StagingRoot "logs\syntax_$($helper.BaseName).stdout.txt") (Join-Path $script:StagingRoot "logs\syntax_$($helper.BaseName).stderr.txt") @() 60 @('-B','-c','<AST syntax validation>','<staging helper>')
        if($syntax.ExitCode-ne0){Throw-Hard 'CP0-07B_R002_A001_EXTERNAL_ACQUISITION_INCOMPLETE_PENDING_CHAT_REVIEW' 'all helper scripts syntax-valid' $syntax.Stderr}
    }
    [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
    Add-Type -AssemblyName System.Net.Http
    $handler=New-Object Net.Http.HttpClientHandler;$handler.AllowAutoRedirect=$true;$script:HttpClient=New-Object Net.Http.HttpClient($handler);$script:HttpClient.Timeout=[TimeSpan]::FromSeconds(120)

    $protectedBefore=[ordered]@{cp0_06_r003=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\r003');cp0_06_r003_f1=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\finalization_repairs\r003-f1');cp0_07a=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07a');r001=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07b\r001');p001=Get-MetadataDigest (Join-Path $script:ProjectRoot 'audit\cp0_07b\cp0_07b_01n_acquisition_probe\20260804T012252Z')}
    Write-Json (Join-Path $script:StagingRoot 'metadata\PROTECTED_STATE_BEFORE.json') $protectedBefore
    $os=Get-CimInstance Win32_OperatingSystem
    $proxyPresence=[ordered]@{};foreach($name in @('HTTP_PROXY','HTTPS_PROXY','NO_PROXY')){$proxyPresence[$name]=[ordered]@{is_set=-not[string]::IsNullOrWhiteSpace([string]$script:OriginalEnvironment[$name])}}
    $environment=[ordered]@{schema='cp0-07b-acquisition-environment-v1';acquisition_utc=$script:AcquisitionStart;windows=[ordered]@{caption=$os.Caption;version=$os.Version;build_number=$os.BuildNumber};powershell_version=$PSVersionTable.PSVersion.ToString();powershell_edition=$PSVersionTable.PSEdition;python=[ordered]@{implementation=$pythonInfo.implementation;version=$pythonInfo.version;architecture_bits=$pythonInfo.architecture_bits;machine=$pythonInfo.machine;executable=Sanitize $pythonPath;executable_sha256=Get-Sha $pythonPath};pip_version=$pipVersion.Stdout.Trim();temporary_directories=[ordered]@{powershell=$psTemp;python=$pythonInfo.tempdir;containment_root=Join-Path $script:StagingRoot 'temp'};proxy_variable_presence=$proxyPresence;elevated=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)}
    Write-Json (Join-Path $script:BundleRoot 'ACQUISITION_ENVIRONMENT.json') $environment
    Write-Utf8 (Join-Path $script:BundleRoot 'locks\requirements-top-level.in') "nltk==3.9.4`ntransformers==5.14.1`n"

    $script:LastStage='wheelhouse_download'
    $pipArgs=@('-B','-m','pip','download','--requirement',(Join-Path $script:BundleRoot 'locks\requirements-top-level.in'),'--dest',(Join-Path $script:BundleRoot 'wheelhouse'),'--index-url','https://pypi.org/simple','--only-binary=:all:','--platform','win_amd64','--python-version','313','--implementation','cp','--abi','cp313','--disable-pip-version-check','--no-input','--progress-bar','off','--retries','1','--timeout','60','-vvv')
    $pipDownload=Invoke-LoggedChild 'wheelhouse_acquisition' 'Download full CPython 3.13 Windows x86-64 binary wheel closure' $pythonPath $pipArgs (Join-Path $script:StagingRoot 'logs\pip_download.stdout.log') (Join-Path $script:StagingRoot 'logs\pip_download.stderr.log') @('pypi.org','files.pythonhosted.org') 1800 @('-B','-m','pip','download','<exact frozen requirements>','--dest','<staging wheelhouse>','--index-url','https://pypi.org/simple','--only-binary=:all:','--platform','win_amd64','--python-version','313','--implementation','cp','--abi','cp313','--retries','1','--timeout','60','-vvv')
    Write-Utf8 (Join-Path $script:BundleRoot 'logs\pip_download_verbose.log') ($pipDownload.Stdout+"`n"+$pipDownload.Stderr)
    if($pipDownload.ExitCode-ne0){Throw-Hard 'CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW' 'pip download exit code 0' "exit_code=$($pipDownload.ExitCode)"}

    $script:LastStage='wheelhouse_inspection'
    $inspect=Invoke-LoggedChild 'offline_validation' 'Inspect wheelhouse metadata and CRC' $pythonPath @('-B',(Join-Path $script:StagingRoot 'scripts\inspect_wheelhouse.py'),'--wheelhouse',(Join-Path $script:BundleRoot 'wheelhouse'),'--inventory',(Join-Path $script:BundleRoot 'WHEELHOUSE_INVENTORY.json'),'--requests',(Join-Path $script:StagingRoot 'metadata\selected_package_versions.json')) (Join-Path $script:StagingRoot 'logs\inspect_wheelhouse.stdout.txt') (Join-Path $script:StagingRoot 'logs\inspect_wheelhouse.stderr.txt') @() 600 @('-B','<inspect_wheelhouse.py>','<bounded paths>')
    if($inspect.ExitCode-ne0){Throw-Hard 'BLOCKED_SOURCE_DISTRIBUTION_OR_INVALID_ARTIFACT_PRESENT' 'valid target-compatible wheels only' $inspect.Stderr}
    $inventory=Get-Content -Raw -LiteralPath (Join-Path $script:BundleRoot 'WHEELHOUSE_INVENTORY.json')|ConvertFrom-Json
    $prohibited=@('torch','torchvision','torchaudio','tensorflow','tensorflow-cpu','jax','jaxlib','sentence-transformers','accelerate','flash-attn','xformers','bitsandbytes','optimum','onnxruntime','faiss','faiss-cpu','faiss-gpu','langchain','llama-index','haystack','datasets','openai','anthropic','vllm','text-embeddings-inference')
    $foundProhibited=@($inventory.records|Where-Object{$_.normalized_package_name-in$prohibited});if($foundProhibited.Count){Throw-Hard 'BLOCKED_PROHIBITED_DEPENDENCY_PRESENT' 'zero prohibited dependencies' (($foundProhibited.normalized_package_name)-join',')}

    $script:LastStage='official_pypi_metadata'
    $metadataLog=New-Object Collections.Generic.List[string]
    foreach($request in @(Get-Content -Raw -LiteralPath (Join-Path $script:StagingRoot 'metadata\selected_package_versions.json')|ConvertFrom-Json)){
        $name=[string]$request.normalized_package_name;$version=[string]$request.version;$url="https://pypi.org/pypi/$name/$version/json";$dest=Join-Path $script:BundleRoot "pypi_metadata\${name}__${version}.json";$receipt=Download-OfficialFile 'pypi_metadata' "Acquire official PyPI metadata $name==$version" $url $dest 'pypi' ("pypi_"+$name+'_'+$version);$metadataLog.Add("$name==$version`t$($receipt.byte_count)`t$($receipt.sha256)")
    }
    Write-Utf8 (Join-Path $script:BundleRoot 'logs\metadata_acquisition.log') (($metadataLog.ToArray()-join"`n")+"`n")
    $reconcile=Invoke-LoggedChild 'offline_validation' 'Reconcile all wheels with official PyPI metadata' $pythonPath @('-B',(Join-Path $script:StagingRoot 'scripts\reconcile_pypi_metadata.py'),'--inventory',(Join-Path $script:BundleRoot 'WHEELHOUSE_INVENTORY.json'),'--metadata-dir',(Join-Path $script:BundleRoot 'pypi_metadata'),'--output',(Join-Path $script:BundleRoot 'PYPI_METADATA_RECONCILIATION.json')) (Join-Path $script:StagingRoot 'logs\reconcile.stdout.txt') (Join-Path $script:StagingRoot 'logs\reconcile.stderr.txt') @() 600 @('-B','<reconcile_pypi_metadata.py>','<bounded paths>')
    if($reconcile.ExitCode-ne0){Throw-Hard 'BLOCKED_WHEEL_OFFICIAL_METADATA_RECONCILIATION_FAILURE' 'all wheels reconcile' $reconcile.Stderr}

    $script:LastStage='tokenizer_acquisition'
    $revision='e7f32e3c00f91d699e8c43b53106206bcc72bb22';$tokenReceipts=New-Object Collections.Generic.List[object];$tokenLog=New-Object Collections.Generic.List[string]
    foreach($name in @('config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json')){$url="https://huggingface.co/Alibaba-NLP/gte-modernbert-base/resolve/$revision/$name";$dest=Join-Path $script:BundleRoot "tokenizer\$name";$receipt=Download-OfficialFile 'tokenizer_acquisition' "Acquire frozen tokenizer file $name" $url $dest 'huggingface' ("tokenizer_"+($name-replace'\.','_'));$tokenReceipts.Add($receipt);$tokenLog.Add("$name`t$($receipt.byte_count)`t$($receipt.sha256)`t$($receipt.final_hostname)")}
    Write-Json (Join-Path $script:StagingRoot 'metadata\TOKENIZER_HTTP_RECEIPTS.json') $tokenReceipts.ToArray();Write-Utf8 (Join-Path $script:BundleRoot 'logs\tokenizer_acquisition.log') (($tokenLog.ToArray()-join"`n")+"`n")

    $script:LastStage='nltk_resource_acquisition'
    $nltkUrl='https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/tokenizers/punkt_tab.zip';$nltkReceipt=Download-OfficialFile 'nltk_resource_acquisition' 'Acquire exact punkt_tab archive' $nltkUrl (Join-Path $script:BundleRoot 'nltk_resource\punkt_tab.zip') 'nltk' 'nltk_punkt_tab';Write-Json (Join-Path $script:StagingRoot 'metadata\NLTK_HTTP_RECEIPT.json') $nltkReceipt;Write-Utf8 (Join-Path $script:BundleRoot 'logs\nltk_resource_acquisition.log') ("punkt_tab.zip`t$($nltkReceipt.byte_count)`t$($nltkReceipt.sha256)`n")

    $script:LastStage='offline_validation'
    [Environment]::SetEnvironmentVariable('PIP_NO_INDEX','1','Process');[Environment]::SetEnvironmentVariable('HF_HUB_OFFLINE','1','Process');[Environment]::SetEnvironmentVariable('TRANSFORMERS_OFFLINE','1','Process')
    $closure=Invoke-LoggedChild 'offline_validation' 'Verify dependency closure for CPython 3.13 Windows x86-64' $pythonPath @('-B',(Join-Path $script:StagingRoot 'scripts\verify_dependency_closure.py'),'--inventory',(Join-Path $script:BundleRoot 'WHEELHOUSE_INVENTORY.json'),'--output',(Join-Path $script:BundleRoot 'DEPENDENCY_CLOSURE_REPORT.json')) (Join-Path $script:StagingRoot 'logs\closure.stdout.txt') (Join-Path $script:StagingRoot 'logs\closure.stderr.txt') @() 600 @('-B','<verify_dependency_closure.py>','<bounded paths>');if($closure.ExitCode-ne0){Throw-Hard 'BLOCKED_INCOMPLETE_WHEEL_DEPENDENCY_CLOSURE' 'PASS' $closure.Stderr}
    $tokenVerify=Invoke-LoggedChild 'offline_validation' 'Verify frozen tokenizer snapshot' $pythonPath @('-B',(Join-Path $script:StagingRoot 'scripts\verify_tokenizer_snapshot.py'),'--tokenizer-dir',(Join-Path $script:BundleRoot 'tokenizer'),'--http-receipts',(Join-Path $script:StagingRoot 'metadata\TOKENIZER_HTTP_RECEIPTS.json'),'--output',(Join-Path $script:BundleRoot 'TOKENIZER_ACQUISITION_RECEIPT.json')) (Join-Path $script:StagingRoot 'logs\token_verify.stdout.txt') (Join-Path $script:StagingRoot 'logs\token_verify.stderr.txt') @() 600 @('-B','<verify_tokenizer_snapshot.py>','<bounded paths>');if($tokenVerify.ExitCode-ne0){Throw-Hard 'CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW' 'valid four-file tokenizer snapshot' $tokenVerify.Stderr}
    $nltkVerify=Invoke-LoggedChild 'offline_validation' 'Verify exact punkt_tab archive identity and safe ZIP structure' $pythonPath @('-B',(Join-Path $script:StagingRoot 'scripts\verify_nltk_resource.py'),'--archive',(Join-Path $script:BundleRoot 'nltk_resource\punkt_tab.zip'),'--http-receipt',(Join-Path $script:StagingRoot 'metadata\NLTK_HTTP_RECEIPT.json'),'--output',(Join-Path $script:BundleRoot 'NLTK_RESOURCE_ACQUISITION_RECEIPT.json')) (Join-Path $script:StagingRoot 'logs\nltk_verify.stdout.txt') (Join-Path $script:StagingRoot 'logs\nltk_verify.stderr.txt') @() 600 @('-B','<verify_nltk_resource.py>','<bounded paths>');if($nltkVerify.ExitCode-ne0){Throw-Hard 'CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW' 'exact safe punkt_tab.zip' $nltkVerify.Stderr}

    foreach($file in @(Get-ChildItem -LiteralPath (Join-Path $script:StagingRoot 'scripts') -File)){Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $script:BundleRoot ('scripts\'+$file.Name))}
    Copy-Item -LiteralPath $script:CommandLog -Destination (Join-Path $script:BundleRoot 'COMMAND_EXECUTION_LOG.jsonl')
    $protectedAfter=[ordered]@{cp0_06_r003=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\r003');cp0_06_r003_f1=Get-MetadataDigest (Join-Path $script:ProjectRoot 'execution\cp0_06b\finalization_repairs\r003-f1');cp0_07a=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07a');r001=Get-MetadataDigest (Join-Path $script:ProjectRoot 'construction\cp0_07b\r001');p001=Get-MetadataDigest (Join-Path $script:ProjectRoot 'audit\cp0_07b\cp0_07b_01n_acquisition_probe\20260804T012252Z')}
    $protectedState=[ordered]@{before=$protectedBefore;after=$protectedAfter;cp0_06_unchanged=($protectedBefore.cp0_06_r003.metadata_sha256-ceq$protectedAfter.cp0_06_r003.metadata_sha256)-and($protectedBefore.cp0_06_r003_f1.metadata_sha256-ceq$protectedAfter.cp0_06_r003_f1.metadata_sha256);cp0_07a_unchanged=$protectedBefore.cp0_07a.metadata_sha256-ceq$protectedAfter.cp0_07a.metadata_sha256;r001_unchanged=$protectedBefore.r001.metadata_sha256-ceq$protectedAfter.r001.metadata_sha256;p001_unchanged=$protectedBefore.p001.metadata_sha256-ceq$protectedAfter.p001.metadata_sha256;r002_not_created=-not(Test-Path -LiteralPath (Join-Path $script:ProjectRoot 'construction\cp0_07b\r002'))}
    Write-Json (Join-Path $script:StagingRoot 'metadata\PROTECTED_STATE_BOUNDARY.json') $protectedState

    $script:LastStage='deterministic_bundle_construction'
    $finalize=Invoke-LoggedChild 'finalization' 'Construct manifests, promote final root, and build deterministic ZIP' $pythonPath @('-B',(Join-Path $script:StagingRoot 'scripts\build_deterministic_bundle.py'),'--bundle',$script:BundleRoot,'--staging',$script:StagingRoot,'--audit',$script:AuditRoot,'--final-root',$script:FinalRoot,'--final-zip',$script:FinalZip,'--sidecar',$script:Sidecar,'--summary',$script:Summary,'--acquisition-start',$script:AcquisitionStart,'--protected-state',(Join-Path $script:StagingRoot 'metadata\PROTECTED_STATE_BOUNDARY.json')) (Join-Path $script:StagingRoot 'logs\finalizer.stdout.json') (Join-Path $script:StagingRoot 'logs\finalizer.stderr.txt') @() 1200 @('-B','<build_deterministic_bundle.py>','<bounded paths>')
    if($finalize.ExitCode-ne0){Throw-Hard 'CP0-07B_R002_A001_EXTERNAL_ACQUISITION_INCOMPLETE_PENDING_CHAT_REVIEW' 'deterministic final bundle construction PASS' $finalize.Stderr}
    $finalize.Stdout
    exit 0
} catch {
    $failure=Sanitize $_.Exception.Message
    foreach($target in @($script:FinalRoot,$script:FinalZip,$script:Sidecar,$script:Summary)){if(Test-Path -LiteralPath $target){$resolved=[IO.Path]::GetFullPath($target);if($resolved.Equals([IO.Path]::GetFullPath($script:FinalRoot),[StringComparison]::OrdinalIgnoreCase)-or(Test-Under $resolved $script:FinalRoot)){Remove-Item -LiteralPath $script:FinalRoot -Recurse -Force -ErrorAction SilentlyContinue}else{Remove-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue}}}
    $downloaded=@();if(Test-Path -LiteralPath (Join-Path $script:BundleRoot 'wheelhouse')){$downloaded=@(Get-ChildItem -LiteralPath (Join-Path $script:BundleRoot 'wheelhouse') -File -ErrorAction SilentlyContinue|ForEach-Object{[ordered]@{filename=$_.Name;byte_count=$_.Length;sha256=Get-Sha $_.FullName}})}
    $status=[ordered]@{status='CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW';task_id='CP0-07B-R002-A001-EXTERNAL-ACQUISITION-BUNDLE-CONSTRUCTION';bundle_revision='a001';hard_stop=$failure;last_completed_stage=$script:LastStage;downloaded_artifacts=$downloaded;package_installation_occurred=$false;virtual_environment_created=$false;real_corpus_accessed=$false;downstream_operation_occurred=$false;minimum_governing_chat_decision_required='Review the hard stop and explicitly authorize any corrected append-only acquisition attempt.'}
    Write-Json (Join-Path $script:AuditRoot 'ACQUISITION_BLOCKED_STATUS.json') $status
    $report="# CP0-07B r002 a001 External Acquisition Hard Stop`n`n- Status: CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW`n- Exact failed check: $failure`n- Last completed stage: $script:LastStage`n- Downloaded artifact count: $($downloaded.Count)`n- Package installation occurred: false`n- Virtual environment created: false`n- Real corpus or downstream operation occurred: false`n- Minimum governing-Chat decision: review this hard stop and explicitly authorize any corrected append-only acquisition attempt.`n"
    Write-Utf8 (Join-Path $script:AuditRoot 'ACQUISITION_HARD_STOP_REPORT.md') $report
    if(Test-Path -LiteralPath $script:CommandLog){Copy-Item -LiteralPath $script:CommandLog -Destination (Join-Path $script:AuditRoot 'COMMAND_EXECUTION_LOG.jsonl') -Force}
    $evidenceFiles=@(Get-ChildItem -LiteralPath $script:AuditRoot -File|Where-Object{$_.Name-ne'BLOCKED_EVIDENCE_SHA256SUMS.txt'}|Sort-Object Name);$sumLines=@($evidenceFiles|ForEach-Object{"$(Get-Sha $_.FullName)  $($_.Name)"});Write-Utf8 (Join-Path $script:AuditRoot 'BLOCKED_EVIDENCE_SHA256SUMS.txt') (($sumLines-join"`n")+"`n")
    Write-Utf8 $script:BlockedSummary "final_technical_status: CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW`nlast_completed_stage: $script:LastStage`nhard_stop: $failure`naudit_root: $script:AuditRoot`nstaging_root: $script:StagingRoot`npackage_installed: false`nvirtual_environment_created: false`nreal_corpus_or_downstream_operation_occurred: false`ngoverning_chat_review_required: true`n"
    [ordered]@{status='CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BLOCKED_PENDING_CHAT_REVIEW';hard_stop=$failure;audit_root=$script:AuditRoot;staging_root=$script:StagingRoot;blocked_summary=$script:BlockedSummary}|ConvertTo-Json -Depth 6
    exit 2
} finally {
    if($script:HttpClient){$script:HttpClient.Dispose()}
}
