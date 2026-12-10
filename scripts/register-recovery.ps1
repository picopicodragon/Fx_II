# Start the verified existing MT4 terminal before Fx_II at interactive logon.
param([Parameter(Mandatory=$true)][string]$Terminal)
$ErrorActionPreference='Stop'
$Terminal=(Resolve-Path -LiteralPath $Terminal).Path
if ((Split-Path $Terminal -Leaf) -ne 'terminal.exe') { throw 'MT4 terminal.exe required' }
$root=Split-Path -Parent $PSScriptRoot
$start=Join-Path $root 'scripts\start.ps1'
$action=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$root\scripts\recover.ps1`" -Terminal `"$Terminal`"" -WorkingDirectory $root
$trigger=New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal=New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Fx_II-Demo-Forward-Test' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'MT4 and Fx_II after interactive logon; no automatic broker orders' -Force | Out-Null
