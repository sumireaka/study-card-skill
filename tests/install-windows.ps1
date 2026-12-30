param([string]$Font)
$ErrorActionPreference = 'Stop'
$tool = Join-Path (Split-Path -Parent $PSScriptRoot) 'install.ps1'
$testHome = Join-Path ([IO.Path]::GetTempPath()) ("cards clean " + [guid]::NewGuid().ToString('N'))
function Test-CardsInstall {
    param([string[]] $Options)
    if ($Font) { $Options = @('-Font', $Font) + $Options }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $tool -HomeDir $testHome @Options
    if ($LASTEXITCODE -ne 0) { throw 'installer failed' }
}
Test-CardsInstall
$root = Join-Path $testHome 'skills\math-solution-image'
$python = Join-Path $testHome 'venvs\math-solution-image\Scripts\python.exe'
if (-not (Test-Path -LiteralPath "$testHome\previews\math-solution-image\install-test.png")) { throw 'missing example' }
& $python -I -c "import sys,importlib.util as u; assert sys.prefix!=sys.base_prefix and not any(u.find_spec(m) for m in ['rdkit','schemdraw','reportlab'])"
if ($LASTEXITCODE -ne 0) { throw 'base dependencies not isolated' }
Set-Content -LiteralPath "$root\config.json" -Value '{"fontsize":34}'
Set-Content -LiteralPath "$testHome\my-notes.json" -Value 'saved'
Test-CardsInstall
if (Test-Path -LiteralPath "$testHome\backups") { throw 'unexpected replacement' }
Add-Content -LiteralPath "$root\README.md" -Value 'local copy'
Test-CardsInstall -Options @('-Upgrade','-Circuit')
if ((Get-Content -Raw "$root\config.json").Trim() -ne '{"fontsize":34}') { throw 'config was changed' }
if (-not (Test-Path -LiteralPath "$testHome\backups")) { throw 'upgrade not archived' }
Test-CardsInstall -Options @('-Uninstall')
if ((Test-Path -LiteralPath $root) -or (Get-Content -Raw "$testHome\my-notes.json").Trim() -ne 'saved') { throw 'uninstall failed' }
Write-Output "PASS fresh, repeat, upgrade, uninstall under $testHome"
