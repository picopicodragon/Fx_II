$ErrorActionPreference='Stop'
Unregister-ScheduledTask -TaskName 'Fx_II-Demo-Forward-Test' -Confirm:$false
Write-Host 'Removed Fx_II startup task.'
