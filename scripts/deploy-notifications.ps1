param(
    [Parameter(Mandatory=$true)][string]$Root,
    [Parameter(Mandatory=$true)][string]$Expected
)
$ErrorActionPreference='Stop'
$env:GIT_PAGER='cat'
Set-Location $Root
$python=Join-Path $Root '.venv\Scripts\python.exe'
$url='http://127.0.0.1:8765'
if ($Expected -notmatch '^[0-9a-f]{40}$') { throw 'Full expected SHA required' }
if ((git rev-parse HEAD).Trim() -ne '5f678cfbb27573597bc7d47d123cd21240fdfe8a') { throw 'Unexpected installed version' }
if ((git rev-parse origin/develop/v0.4.0-strategy-research).Trim() -ne $Expected) { throw 'Unexpected downloaded version' }
$src=git --no-pager show "${Expected}:scripts/notification-profile.ps1"
if ($LASTEXITCODE -ne 0 -or -not $src) { throw 'Profile helper unavailable' }
. ([ScriptBlock]::Create(($src -join "`n")))
$src=git --no-pager show "${Expected}:scripts/deploy-strategy-research.ps1"
if ($LASTEXITCODE -ne 0 -or -not $src) { throw 'Deployment script unavailable' }
$deploy=[ScriptBlock]::Create(($src -join "`n"))
$keys=Get-FxIINotificationKeys
$saved=@{}
foreach ($key in $keys) { $saved[$key]=[Environment]::GetEnvironmentVariable($key,'Process') }
try {
    Write-Host "`n=== NOTIFICATION RECOVERY (NO ORDERS) ==="
    $loaded=Import-FxIINotificationProfile
    Write-Host "Protected profile exists: $loaded"
    foreach ($key in $keys) {
        if (-not [Environment]::GetEnvironmentVariable($key,'Process')) {
            foreach ($scope in @('User','Machine')) {
                $v=[Environment]::GetEnvironmentVariable($key,$scope)
                if ($v) { [Environment]::SetEnvironmentVariable($key,$v,'Process');break }
            }
        }
    }
    function Read-Private([string]$Prompt) {
        $value=Read-Host -Prompt $Prompt -AsSecureString
        ConvertFrom-FxIISecureValue $value
    }
    function Set-PrivateFields([string[]]$Names,[bool]$Force) {
        foreach ($key in $Names) {
            if ($Force -or -not [Environment]::GetEnvironmentVariable($key,'Process')) {
                $v=Read-Private "Enter $key (hidden; blank cancels)"
                if (-not $v) { throw 'Credential input cancelled; production unchanged' }
                [Environment]::SetEnvironmentVariable($key,$v,'Process')
            }
        }
    }
    $mode=Read-Host 'KEEP: use existing values / REENTER: enter Gmail and LINE again / VALIDATE: offline validation only'
    if ($mode -ceq 'VALIDATE') { & $deploy -Root $Root -Expected $Expected -ValidateOnly;return }
    if ($mode -cnotin @('KEEP','REENTER')) { Write-Host 'Cancelled';return }
    $env:GMAIL_ENABLED='true'
    $env:GMAIL_SMTP_HOST='smtp.gmail.com'
    $env:GMAIL_SMTP_PORT='465'
    $env:LINE_URL='https://api.line.me/v2/bot/message/push'
    Set-PrivateFields @('GMAIL_USER','GMAIL_TO','GMAIL_APP_PASSWORD','LINE_ACCESS_TOKEN','LINE_USER_ID') ($mode -ceq 'REENTER')
    $verify=Read-Host 'VERIFY: authenticate SMTP and look up LINE sender (no messages sent)'
    if ($verify -cne 'VERIFY') { Write-Host 'Cancelled';return }
    $check=@'
import json,sqlite3,ssl,smtplib,urllib.request
from contextlib import closing
from fxii.config import home
from fxii import gmail_notify as g,line_notify as l
out={"gmail_configured":False,"gmail_auth":False,"line_configured":False,"line_identity":False}
mail=g.config();line,_=l.config()
out["gmail_configured"]=mail is not None
out["line_configured"]=line is not None
if mail:
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com",465,timeout=10,context=ssl.create_default_context()) as s:s.login(mail[0],mail[1])
        out["gmail_auth"]=True
    except Exception as ex:out["gmail_error_type"]=type(ex).__name__
    try:
        p=home()/"fxii.sqlite3"
        with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=5)) as db:
            out["historical_recipient_matches"]=db.execute("SELECT COUNT(*) FROM primary_mail_outbox WHERE recipient=?",(g.gmail_binding(mail),)).fetchone()[0]
    except Exception:out["historical_recipient_matches"]=None
if line:
    try:
        req=urllib.request.Request("https://api.line.me/v2/bot/info",headers={"Authorization":"Bearer "+line[0]})
        with urllib.request.build_opener(l.NoRedirect()).open(req,timeout=10) as response:bot=json.loads(response.read(16384))
        out.update(line_identity=True,bot_id=bot["userId"],display_name=bot.get("displayName"),basic_id=bot.get("basicId"))
    except Exception as ex:out["line_error_type"]=type(ex).__name__
print(json.dumps(out,ensure_ascii=True))
'@
    $raw=$check | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Notification preflight failed' }
    $verified=($raw -join "`n") | ConvertFrom-Json
    [pscustomobject]@{
        gmail_configured=$verified.gmail_configured
        gmail_auth=$verified.gmail_auth
        gmail_error_type=$verified.gmail_error_type
        historical_recipient_matches=$verified.historical_recipient_matches
        line_configured=$verified.line_configured
        line_identity=$verified.line_identity
        line_error_type=$verified.line_error_type
        line_account=$verified.display_name
        line_basic_id=$verified.basic_id
    } | ConvertTo-Json
    if ($verified.gmail_auth -ne $true -or $verified.line_identity -ne $true -or $verified.bot_id -notmatch '^U[0-9a-fA-F]{32}$') { throw 'Credential verification failed; no deployment' }
    if ($env:FXII_LINE_EXPECTED_BOT_ID -and $env:FXII_LINE_EXPECTED_BOT_ID -ne $verified.bot_id) { throw 'LINE differs from previously pinned identity; no deployment' }
    $headers=@{'X-FXII-Token'=(Invoke-RestMethod "$url/api/bootstrap" -TimeoutSec 15).token}
    $d=Invoke-RestMethod "$url/api/execution/demo" -Headers $headers -TimeoutSec 30
    if ($d.executor.connected -ne $true -or $null -eq $d.executor.orders -or $d.executor.orders -ne 0 -or @($d.orders | Where-Object {$_.status -in @('publishing','sent','unknown')}).Count) { throw 'Flat resolved demo executor required' }
    Write-Host 'Check the LINE account is the ORIGINAL intended account and the entered Gmail / LINE recipients are correct.'
    Write-Host 'DEPLOY-NOTIFY: save protected Windows-user profile and deploy. Otherwise validate only.'
    $approval=Read-Host 'Enter DEPLOY-NOTIFY'
    if ($approval -cne 'DEPLOY-NOTIFY') { & $deploy -Root $Root -Expected $Expected -ValidateOnly;return }
    $env:FXII_LINE_EXPECTED_BOT_ID=$verified.bot_id
    Save-FxIINotificationProfile
    Write-Host 'Protected profile saved (DPAPI; no plaintext credential output)'
    & $deploy -Root $Root -Expected $Expected -StartPaper
    Set-Location $Root
    if ((git rev-parse HEAD).Trim() -ne $Expected) { throw 'Deployment not verified' }
    $headers=@{'X-FXII-Token'=(Invoke-RestMethod "$url/api/bootstrap" -TimeoutSec 15).token}
    $gmail=Invoke-RestMethod "$url/api/gmail" -Headers $headers -TimeoutSec 30
    $line=Invoke-RestMethod "$url/api/line" -Headers $headers -TimeoutSec 30
    if ($gmail.configured -ne $true -or $gmail.digest_minutes -ne 120 -or $null -ne $gmail.local_count_limit -or $line.configured -ne $true) { throw 'Notification configuration not verified after restart' }
    Write-Host "`n=== GMAIL TEST ==="
    $test=Read-Host 'SEND-TEST: send one Gmail test / other: keep demo stopped'
    if ($test -cne 'SEND-TEST') { Write-Host 'Demo remains stopped';return }
    $mail=Invoke-RestMethod "$url/api/gmail/test" -Headers $headers -Method Post -TimeoutSec 60
    $mail | ConvertTo-Json
    if ($mail.status -ne 'accepted') { throw 'Gmail test not accepted; demo remains stopped' }
    $line=Invoke-RestMethod "$url/api/line" -Headers $headers -TimeoutSec 30
    $d=Invoke-RestMethod "$url/api/execution/demo" -Headers $headers -TimeoutSec 30
    [pscustomobject]@{gmail_configured=$gmail.configured;gmail_digest_minutes=$gmail.digest_minutes;gmail_test_status=$mail.status;line_configured=$line.configured;line_blocked_reason=$line.provider.blocked;demo_execution_enabled=$d.execution_enabled;manual_swap_ready=$d.manual_swap_ready;demo_orders=$d.executor.orders} | ConvertTo-Json
    if ($line.provider.blocked -or $d.executor.connected -ne $true -or $d.executor.orders -ne 0 -or $d.manual_swap_ready -ne $true -or $d.process_opt_in -ne $true) { Write-Host 'Demo remains stopped; inspect status';return }
    $resume=Read-Host 'After confirming Gmail receipt: RECEIVED-AND-ARM to resume demo trial / other: keep stopped'
    if ($resume -cne 'RECEIVED-AND-ARM') { Write-Host 'Demo remains stopped';return }
    $armed=Invoke-RestMethod "$url/api/execution/demo-auto" -Headers $headers -Method Post -ContentType 'application/json' -Body '{"enabled":true,"confirmation":"RAKUTEN DEMO MANUAL SWAP TRIAL"}' -TimeoutSec 90
    if ($armed.enabled -ne $true) { throw 'Demo resume not verified' }
    $d=Invoke-RestMethod "$url/api/execution/demo" -Headers $headers -TimeoutSec 30
    [pscustomobject]@{version=(git rev-parse HEAD).Trim();demo_execution_enabled=$d.execution_enabled;demo_blocked_reason=$d.blocked;manual_swap_ready=$d.manual_swap_ready;line_sender_pinned=$true;gmail_test_status=$mail.status} | ConvertTo-Json
    Write-Host 'NOTIFICATION RECOVERY AND DEMO RESTART COMPLETE'
} finally {
    foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key,$saved[$key],'Process') }
    Set-Location $Root
}
