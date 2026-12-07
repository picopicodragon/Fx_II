param([Parameter(Mandatory=$true)][string]$Root,[Parameter(Mandatory=$true)][string]$Expected)
$ErrorActionPreference='Stop'
$python=Join-Path $Root '.venv\Scripts\python.exe'
& $python -m pip install 'pypdf>=5,<7'
if ($LASTEXITCODE) { throw 'CME PDF reader installation failed' }
& (Join-Path $PSScriptRoot 'deploy-strategy-research.ps1') -Root $Root -Expected $Expected -UnattendedFlat
Set-Location $Root
$action=New-ScheduledTaskAction -Execute $python -Argument '-m fxii.participation_collect' -WorkingDirectory $Root
$trigger=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(60) -RepetitionInterval (New-TimeSpan -Hours 1)
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'Fx_II Participation' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
& $python -m fxii.participation_collect
if ($LASTEXITCODE) { Write-Warning 'Partial source coverage. Collector will retry hourly. See the source status above.' }
