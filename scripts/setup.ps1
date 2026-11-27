# Run from any PowerShell terminal on Windows 11. No Administrator required.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if ([Environment]::OSVersion.Version.Build -lt 22000) { throw 'Fx_II requires Windows 11 (build 22000 or newer).' }
Write-Host '[Fx_II] Preparing a Windows 11 Python environment...' -ForegroundColor Cyan
$python = $null
foreach ($cmd in @('py', 'python')) {
  try {
    if ($cmd -eq 'py') { & py -3.12 --version 2>$null; if ($LASTEXITCODE -eq 0) {$python='py -3.12'; break} }
    else { & python --version 2>$null; if ($LASTEXITCODE -eq 0) {$python='python'; break} }
  } catch {}
}
if (-not $python) { throw 'Install Python 3.12 from python.org first (enable py launcher).' }
if (-not (Test-Path '.venv\Scripts\python.exe')) {
  if ($python -eq 'py -3.12') { & py -3.12 -m venv .venv }
  else { & python -m venv .venv }
  if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$exe=Join-Path $root '.venv\Scripts\python.exe'
& $exe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'pip upgrade failed' }
& $exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
& $exe -m fxii bootstrap
if ($LASTEXITCODE -ne 0) { throw 'Local secrets/bootstrap failed' }
$terminalRoot=Join-Path $env:APPDATA 'MetaQuotes\Terminal'
$copies=0
if (Test-Path $terminalRoot) {
  Get-ChildItem -Path $terminalRoot -Directory | ForEach-Object {
    $experts=Join-Path $_.FullName 'MQL4\Experts'
    if (Test-Path $experts) {
      Copy-Item (Join-Path $root 'mt4\Fx_II_Bridge.mq4') (Join-Path $experts 'Fx_II_Bridge.mq4') -Force
      Copy-Item (Join-Path $root 'mt4\Fx_II_Observer.mq4') (Join-Path $experts 'Fx_II_Observer.mq4') -Force
      Copy-Item (Join-Path $root 'mt4\Fx_II_DemoExecutor.mq4') (Join-Path $experts 'Fx_II_DemoExecutor.mq4') -Force
      Write-Host "  Copied EA source to $experts"
      $copies++
    }
  }
}
Write-Host "[Fx_II] EA source copies: $copies" -ForegroundColor Green
Write-Host 'MT4: File > Open Data Folder > MQL4 > Experts, then compile Fx_II_Bridge.mq4 with MetaEditor (F7).'
Write-Host 'Attach Fx_II_Bridge to ONE USDJPY chart on the RakutenSecurities-Demo account.'
Write-Host 'Keep MT4 AutoTrading OFF. Attach read-only Observer to MXNJPY, AUDJPY and optionally AUDUSD.'
Write-Host 'Then run: .\scripts\start.ps1'
