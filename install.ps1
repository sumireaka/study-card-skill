[CmdletBinding()]
param(
    [string]$HomeDir = (Join-Path $env:USERPROFILE '.codex'),
    [string]$Python,
    [string]$Font,
    [switch]$Circuit,
    [switch]$Chemistry,
    [switch]$Pdf,
    [switch]$All,
    [switch]$Upgrade,
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$entry = Join-Path $PSScriptRoot 'scripts\install.py'
if (-not (Test-Path -LiteralPath $entry -PathType Leaf)) { throw 'Extract the entire ZIP before running install.ps1.' }
$candidates = @()
if ($Python) {
    $candidates += @{Exe=$Python; Flags=@()}
} else {
    $localPython = Join-Path $HomeDir 'venvs\math-solution-image\Scripts\python.exe'
    foreach ($version in @('-3.12','-3.13','-3')) { $candidates += @{Exe='py.exe'; Flags=@($version)} }
    $candidates += @{Exe='python.exe'; Flags=@()}
    $candidates += @{Exe='python3.exe'; Flags=@()}
    $candidates += @{Exe=$localPython; Flags=@()}
}
$selected = $null
foreach ($item in $candidates) {
    $command = Get-Command -Name $item.Exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command -or $command.Source -like '*\Microsoft\WindowsApps\python*.exe') { continue }
    $flags = $item.Flags
    $probe = & $command.Source @flags -I -X utf8 -c 'import sys,venv;print(1) if sys.version_info >= (3,10) else sys.exit(1)' 2>$null
    if ($LASTEXITCODE -eq 0 -and $probe) { $selected = $command.Source; break }
}
if (-not $selected) { throw 'Python 3.10+ with venv required. Install Python 3.12 x64 for this user, or supply -Python C:\path\python.exe.' }
$options = @('--home', $HomeDir)
if ($Circuit) { $options += '--circuit' }
if ($Chemistry) { $options += '--chemistry' }
if ($Pdf) { $options += '--pdf' }
if ($All) { $options += '--all' }
if ($Font) { $options += @('--font', $Font) }
if ($Upgrade) { $options += '--upgrade' }
if ($Uninstall) { $options += '--uninstall' }
& $selected @flags -I -B -X utf8 $entry @options
if ($LASTEXITCODE -ne 0) { throw "Installation failed ($LASTEXITCODE). See the diagnostic above. Your notebook remains separate." }
