$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot '../scripts/notification-profile.ps1')
$path=Join-Path $env:RUNNER_TEMP ('fxii-notify-'+[guid]::NewGuid().ToString('N')+'.clixml')
try {
    foreach ($key in (Get-FxIINotificationKeys)) { [Environment]::SetEnvironmentVariable($key,'offline-test-value','Process') }
    $env:FXII_LINE_EXPECTED_BOT_ID='U'+('a'*32)
    Save-FxIINotificationProfile $path
    if ((Get-Content -LiteralPath $path -Raw).Contains('offline-test-value')) { throw 'Plaintext secret in profile' }
    foreach ($key in (Get-FxIINotificationKeys)) { [Environment]::SetEnvironmentVariable($key,$null,'Process') }
    if (-not (Import-FxIINotificationProfile $path)) { throw 'Missing profile' }
    if ($env:GMAIL_APP_PASSWORD -ne 'offline-test-value' -or $env:FXII_LINE_EXPECTED_BOT_ID -ne ('U'+('a'*32))) { throw 'DPAPI round trip failed' }
    $env:GMAIL_APP_PASSWORD='offline-second-value'
    Save-FxIINotificationProfile $path
    if ((Get-Content -LiteralPath $path -Raw).Contains('offline-second-value')) { throw 'Plaintext secret in replacement profile' }
    if (-not (Import-FxIINotificationProfile $path) -or $env:GMAIL_APP_PASSWORD -ne 'offline-second-value') { throw 'Profile replacement failed' }
    Write-Host 'DPAPI PROFILE ROUND TRIP PASS'
} finally {
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force }
    foreach ($key in (Get-FxIINotificationKeys)) { [Environment]::SetEnvironmentVariable($key,$null,'Process') }
}
