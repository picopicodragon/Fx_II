$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Set-Location $root
$python=Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run .\scripts\setup.ps1 first.' }
Write-Host 'Fx_II dashboard: http://127.0.0.1:8765' -ForegroundColor Green
Write-Host 'Keep this window open and keep the MT4 terminal running. Ctrl+C stops the Python engine.'
Write-Host 'Notification settings are loaded from current Windows user environment at startup.'
& $python -m fxii start
