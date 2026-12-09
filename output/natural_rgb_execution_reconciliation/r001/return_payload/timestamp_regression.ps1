Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$resultPath = 'D:\WKU_CIS\Advanced Artificial Intelligence\execution\natural_rgb_execution_reconciliation\r001\TIMESTAMP_REGRESSION_RESULT.json'
if (Test-Path -LiteralPath $resultPath) { throw 'APPEND_ONLY_COLLISION' }
$literal = '2026-08-02T11:09:05.4253366Z'
$changedLiteral = '2026-08-02T11:09:05.4253367Z'
$json = '{"modified_utc":"2026-08-02T11:09:05.4253366Z"}'
$defaultValue = ($json | ConvertFrom-Json).modified_utc
$correctedValue = ($json | ConvertFrom-Json -DateKind String).modified_utc
$redReproduced = ([string]$defaultValue -cne $literal)
$greenExactRoundTrip = ($correctedValue -ceq $literal)
$greenDetects100nsChange = ($correctedValue -cne $changedLiteral)
$passed = $redReproduced -and $greenExactRoundTrip -and $greenDetects100nsChange
$result = [ordered]@{
    status = if ($passed) { 'PASS' } else { 'FAIL' }
    powershell_version = $PSVersionTable.PSVersion.ToString()
    original_literal = $literal
    default_parsed_type = $defaultValue.GetType().FullName
    original_comparator_operand = [string]$defaultValue
    red_false_mismatch_reproduced = $redReproduced
    corrected_type = $correctedValue.GetType().FullName
    green_exact_round_trip = $greenExactRoundTrip
    green_detects_100ns_change = $greenDetects100nsChange
    policy = 'Compare original strings exactly, plus size and SHA-256. No timestamp tolerance or evidence rewriting.'
}
[IO.File]::WriteAllText($resultPath, (($result | ConvertTo-Json) + "`n"), [Text.UTF8Encoding]::new($false))
$result | ConvertTo-Json
if (-not $passed) { exit 2 }
