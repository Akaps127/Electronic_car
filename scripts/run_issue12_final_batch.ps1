param(
    [Parameter(Mandatory=$true)][string]$Scenarios,
    [Parameter(Mandatory=$true)][string]$Variants,
    [Parameter(Mandatory=$true)][string]$RepIds,
    [Parameter(Mandatory=$true)][string]$RunTag
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot
$outputDir = Join-Path $repoRoot 'reports/improvement_12/final_validation/raw'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$env:PYTHONPATH = 'src'
$env:OPENBLAS_NUM_THREADS = '1'
$env:ISSUE12_OUTPUT_DIR = $outputDir

Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
public static class Issue12PowerRequest {
  [DllImport("kernel32.dll", SetLastError=true)]
  public static extern uint SetThreadExecutionState(uint flags);
}
'@
$ES_CONTINUOUS = [uint32]2147483648
$ES_SYSTEM_REQUIRED = [uint32]1
$powerState = [Issue12PowerRequest]::SetThreadExecutionState($ES_CONTINUOUS -bor $ES_SYSTEM_REQUIRED)
if ($powerState -eq 0) { throw 'SetThreadExecutionState failed; refusing to start a long batch without a keep-awake request.' }
Write-Output "run_tag=$RunTag start=$(Get-Date -Format o) pid=$PID power_request=active output=$outputDir scenarios=$Scenarios variants=$Variants reps=$RepIds"

$exitCode = 0
try {
    uv run --active python scripts/issue12_followup.py --scenarios $Scenarios --variants $Variants --rep-ids $RepIds
    $exitCode = $LASTEXITCODE
} finally {
    [void][Issue12PowerRequest]::SetThreadExecutionState($ES_CONTINUOUS)
    Write-Output "run_tag=$RunTag end=$(Get-Date -Format o) exit_code=$exitCode power_request=cleared"
}
exit $exitCode
