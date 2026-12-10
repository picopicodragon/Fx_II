param([Parameter(Mandatory=$true)][string]$Terminal)
$ErrorActionPreference='Stop'
$env:FXII_DEMO_EXECUTION='0'
if (-not (Get-Process terminal -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Terminal })) {
    Start-Process -FilePath $Terminal
}
Start-Sleep -Seconds 20
try { $null=Invoke-RestMethod 'http://127.0.0.1:8765/api/bootstrap' -TimeoutSec 3; return } catch {}
& (Join-Path $PSScriptRoot 'start.ps1')
