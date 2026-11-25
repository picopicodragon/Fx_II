# Optional: launches Fx_II after this user logs in. No elevated privileges intended.
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$start=Join-Path $root 'scripts\start.ps1'
$action=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$start`"" -WorkingDirectory $root
$trigger=New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal=New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'Fx_II-Demo-Forward-Test' -Action $action -Trigger $trigger -Principal $principal -Description 'Start USDJPY demo-only Fx_II engine at user logon' -Force | Out-Null
Write-Host 'Registered task Fx_II-Demo-Forward-Test (runs only while you are logged on).'
