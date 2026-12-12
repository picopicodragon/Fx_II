$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$python=Join-Path $PWD '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Existing Fx_II Python environment required' }
& $python -m unittest discover -s tests -p test_ai_multiprovider.py -v
if ($LASTEXITCODE -ne 0) { throw 'Free AI unit tests failed' }
& $python -m compileall -q fxii
if ($LASTEXITCODE -ne 0) { throw 'Compile failed' }
if (Get-Command node -ErrorAction SilentlyContinue) {
  & node --check fxii/static/multi-ai.js
  if ($LASTEXITCODE -ne 0) { throw 'UI syntax failed' }
}
Write-Host 'Offline free AI checks passed. No API keys or paid requests used.'
