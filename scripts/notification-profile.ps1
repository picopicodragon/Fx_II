# Windows current-user DPAPI profile. No secrets in Git or stdout.
function Get-FxIINotificationKeys {
    @('GMAIL_ENABLED','GMAIL_USER','GMAIL_APP_PASSWORD','GMAIL_TO','GMAIL_SMTP_HOST','GMAIL_SMTP_PORT','LINE_ACCESS_TOKEN','LINE_USER_ID','LINE_URL','FXII_LINE_EXPECTED_BOT_ID')
}
function Get-FxIINotificationProfilePath {
    if (-not $env:LOCALAPPDATA) { throw 'LOCALAPPDATA missing' }
    Join-Path $env:LOCALAPPDATA 'Fx_II\notification-profile.clixml'
}
function ConvertFrom-FxIISecureValue([Security.SecureString]$Value) {
    $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($Value)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
function Import-FxIINotificationProfile([string]$Path=(Get-FxIINotificationProfilePath)) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    if ($env:OS -ne 'Windows_NT') { throw 'Windows DPAPI required' }
    $decoded=@{}
    try {
        $profile=Import-Clixml -LiteralPath $Path -ErrorAction Stop
        if ($profile -isnot [System.Collections.IDictionary] -or $profile.Count -ne @(Get-FxIINotificationKeys).Count) { throw 'Profile schema' }
        foreach ($key in (Get-FxIINotificationKeys)) {
            if ($profile[$key] -isnot [Security.SecureString]) { throw 'Invalid protected field' }
            $decoded[$key]=ConvertFrom-FxIISecureValue $profile[$key]
            if (-not $decoded[$key]) { throw 'Empty protected field' }
        }
        if ($decoded['FXII_LINE_EXPECTED_BOT_ID'] -notmatch '^U[0-9a-fA-F]{32}$') { throw 'Invalid pinned identity' }
    } catch { throw 'Notification profile invalid or not decryptable by this Windows user' }
    foreach ($key in $decoded.Keys) { [Environment]::SetEnvironmentVariable($key,$decoded[$key],'Process') }
    return $true
}
function Save-FxIINotificationProfile([string]$Path=(Get-FxIINotificationProfilePath)) {
    if ($env:OS -ne 'Windows_NT') { throw 'Windows DPAPI required' }
    $profile=@{}
    foreach ($key in (Get-FxIINotificationKeys)) {
        $value=[Environment]::GetEnvironmentVariable($key,'Process')
        if (-not $value) { throw "Notification setting missing: $key" }
        $profile[$key]=ConvertTo-SecureString -String $value -AsPlainText -Force
    }
    if ($env:FXII_LINE_EXPECTED_BOT_ID -notmatch '^U[0-9a-fA-F]{32}$') { throw 'Invalid pinned identity' }
    New-Item -ItemType Directory -Path (Split-Path $Path -Parent) -Force | Out-Null
    $tmp=$Path+'.'+[guid]::NewGuid().ToString('N')+'.tmp'
    try {
        Export-Clixml -InputObject $profile -LiteralPath $tmp -ErrorAction Stop
        if (Test-Path -LiteralPath $Path) {
            # PowerShell binds a null string argument as an empty path.
            # Supply a real encrypted backup path and remove only on success.
            $backup=$tmp+'.bak'
            [IO.File]::Replace($tmp,$Path,$backup)
            if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force }
        }
        else { [IO.File]::Move($tmp,$Path) }
    } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force } }
}
