param(
    [ValidateRange(1, 65535)][int]$Port = 8000,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$localUrl = "http://127.0.0.1:$Port/"
$existing = $null
try {
    $existing = Invoke-RestMethod -Uri ($localUrl + 'health') -TimeoutSec 2
} catch { }
if ($existing -and $existing.app -eq 'card-pages') {
    Write-Host "Card search is already running: $localUrl"
    if (-not $NoBrowser) { Start-Process $localUrl }
    exit 0
}
$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    & (Join-Path $PSScriptRoot 'setup.ps1')
}
$serverArgs = @((Join-Path $PSScriptRoot 'local_server.py'), '--port', "$Port")
if (-not $NoBrowser) { $serverArgs += '--open' }
& $venvPython @serverArgs
exit $LASTEXITCODE
