param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$PassThroughArgs
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PyExe = Join-Path $RootDir "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $PyExe)) {
    $PyExe = "python"
}

& $PyExe (Join-Path $RootDir "fresh_start.py") @PassThroughArgs
exit $LASTEXITCODE
