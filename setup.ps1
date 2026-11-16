param([string]$Python)

$ErrorActionPreference = 'Stop'
$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

function Test-Python([string]$Executable, [string[]]$Prefix = @()) {
    try {
        $result = & $Executable @Prefix -c 'import sys; print(sys.executable); sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $result) { return [string]($result | Select-Object -Last 1) }
    } catch { }
    return $null
}

if (-not (Test-Path -LiteralPath $venvPython)) {
    $selectedPython = $null
    if ($Python) {
        $selectedPython = Test-Python $Python
        if (-not $selectedPython) { throw "Cannot run Python 3.10 or newer at: $Python" }
    } else {
        foreach ($name in @('python', 'python3', 'py')) {
            $command = Get-Command $name -ErrorAction SilentlyContinue
            if (-not $command -or $command.Source -like '*\Microsoft\WindowsApps\*') { continue }
            $prefix = @()
            if ($name -eq 'py') { $prefix = @('-3') }
            $selectedPython = Test-Python $command.Source $prefix
            if ($selectedPython) { break }
        }
        if (-not $selectedPython) {
            $candidates = @(
                "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe",
                "$env:ProgramFiles\Python*\python.exe"
            )
            foreach ($candidate in (Get-ChildItem -Path $candidates -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)) {
                $selectedPython = Test-Python $candidate.FullName
                if ($selectedPython) { break }
            }
        }
    }
    if (-not $selectedPython) {
        throw 'Python 3.10 or newer is required. Install it from https://www.python.org/downloads/windows/ and run start.cmd again, or run setup.ps1 -Python C:\path\to\python.exe.'
    }
    Write-Host "Creating local environment with $selectedPython"
    & $selectedPython -m venv (Join-Path $PSScriptRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
}

& $venvPython -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check your internet connection and run setup.ps1 again.' }
& $venvPython -c "import PIL, playwright.sync_api; from zoneinfo import ZoneInfo; ZoneInfo('Europe/Istanbul'); print('Windows setup ready.')"
if ($LASTEXITCODE -ne 0) { throw 'The Python environment could not be verified.' }
