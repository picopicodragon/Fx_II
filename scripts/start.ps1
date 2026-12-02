$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location $root
$python=Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run .\scripts\setup.ps1 first.' }
Write-Host 'Fx_II dashboard: http://127.0.0.1:8765' -ForegroundColor Green
Write-Host 'Keep this window open and keep the MT4 terminal running. Ctrl+C stops the Python engine.'
. (Join-Path $PSScriptRoot 'notification-profile.ps1')
if (Import-FxIINotificationProfile) { Write-Host 'Verified local notification profile loaded' }
& $python -m fxii start
