param(
    [Parameter(Mandatory=$true)][string]$Root,
    [Parameter(Mandatory=$true)][string]$Expected,
    [switch]$StartPaper,
    [switch]$ValidateOnly,
    [switch]$PositionSafe,
    [switch]$UnattendedFlat,
    [int]$ReviewRequoteOrderId=0
)
$ErrorActionPreference = 'Stop'
if (-not $ValidateOnly -and -not $PositionSafe -and -not $UnattendedFlat) { throw 'Use -PositionSafe or -UnattendedFlat for nextgen rollout' }
$env:GIT_PAGER = 'cat'
$production = 'develop/v0.4.0'
$branch = 'develop/v0.5.1-chart-fix'
$url = 'http://127.0.0.1:8765'
Set-Location $Root
$python = Join-Path $Root '.venv\Scripts\python.exe'
function Check-Exit([string]$Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}
function Assert-Clean {
    if (git status --porcelain --untracked-files=no) { throw 'Tracked files modified; deployment stopped' }
    Check-Exit 'Git status failed'
}
function Get-Revision([string]$Ref) {
    $v = (git rev-parse $Ref).Trim()
    Check-Exit "Cannot resolve $Ref"
    return $v
}
function Get-Token {
    return (Invoke-RestMethod "$url/api/bootstrap" -TimeoutSec 15).token
}
function Get-DemoState {
    Invoke-RestMethod "$url/api/execution/demo" -Headers $headers -TimeoutSec 30
}
function Assert-Flat($State) {
    if ($State.executor.connected -ne $true -or $null -eq $State.executor.orders) { throw 'Executor evidence unavailable' }
    if ($State.executor.orders -ne 0) { throw 'MT4 positions or pending orders exist; do not deploy' }
    if (@($State.orders | Where-Object { $_.status -in @('publishing','sent','unknown') }).Count -gt 0) { throw 'Unresolved demo order; do not deploy' }
}
function Save-Env($Names) {
    $saved = @{}
    foreach ($name in $Names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
    return $saved
}
function Restore-Env($Saved) {
    foreach ($name in $Saved.Keys) { [Environment]::SetEnvironmentVariable($name,$Saved[$name],'Process') }
}
Write-Host "`n=== 1. PRECHECK AND VERIFIED DOWNLOAD ==="
if ($Expected -notmatch '^[0-9a-f]{40}$') { throw 'Full commit SHA required' }
if (-not (Test-Path $python)) { throw 'Fx_II Python environment missing' }
if ((git branch --show-current).Trim() -ne $production) { throw 'Unexpected production branch' }
Assert-Clean
$current = Get-Revision 'HEAD'
if ($current -ne $Expected -and $current -notin @('0602ca01321d279cfffeebb450d7cc212da47136','23a7e8fd70f9a5e411df79bf4a85bf13a6415255','11e49d265c7b48b9d7fae1fcfa0b569b268e7555','5c5608b12f4f42070030d4120e017cc30f431fb9','b3667a5779b282eba40f9adf0da645d04d11ed57','e56665424c525e710b6a6b50cc18257a11a03c70','b235c2f8b5ba48c94a7d8ef7bd90bebc72ccd7fc','d3633179f25e5fda2e8f99500ad6a78bb99b5d67','ecf7592b6772e0f0f87741efb39d3d325e480a81','3eb41485755e07ac9727a0fd4e4289e1fa03be03','dc6db5c90b255fd267ccfdce1ad63c94b8f3895b','126aa46215b9cae5bb525b96ebb4d97f9afa53ac','51aa88e3aa7d8ace01665364ca6777a847965a5b','5a8af465e2b52cccf3eaa3c1c5d0df7260ad5ae0','9e2a8a04ccf08473633b3cc4889b6f787bcfb7ae','bb696d7039746cbbead194e570230be07fa53278','0e5c533d40f7d23c4c6e655e6af9ed0db2df165e','e91688c54e46f04f0ce608771fb187ef06f24738','a1c5ffce71a4ddf320f9863e525e47ead1888b7a','a726b656b7097192e3c2cf7ab8af8718e11450c4','a1e4b46e8c8fcdaa033449339a477c465e70626c','ad33a620becd922bfcf234943662072db31ee49a','d3b655d23321c9fb435ad2dccc4abc2aa21cfc72','b279c289c73a8313e5a3ac9c7960ce88d0924258','46c408a20e6f2b88bd2f5fdfe718654f048c97ce','69dcf8ccc565c8565e48c94765752165a436d35b','8258a826f5ede1fb0c7215153b9c005c79d0ea06','8613f26759bf2e82eb71214fe681f9b2c727a168','0c1c25fb61c4169f9de35cb5b51b72afbd101e83')) { throw 'Unexpected installed version; inspect before deploying' }
git --no-pager fetch origin "refs/heads/${branch}:refs/remotes/origin/${branch}" "refs/heads/${production}:refs/remotes/origin/${production}"
Check-Exit 'Fetch failed'
if ((Get-Revision "origin/$branch") -ne $Expected) { throw 'Unexpected research commit' }
$remote = Get-Revision "origin/$production"
foreach ($parent in @($current,$remote)) {
    git merge-base --is-ancestor $parent $Expected
    Check-Exit 'Branch divergence; do not force push'
}
if ($UnattendedFlat -and ($PositionSafe -or $ReviewRequoteOrderId)) { throw 'Unattended deployment requires flat executor' }
if ($PositionSafe) {
    if ($StartPaper -or $ReviewRequoteOrderId -gt 0) { throw 'PositionSafe cannot start research or review orders during deployment' }
    git diff --quiet $current $Expected -- mt4 fxii/demo_transport.py fxii/bridge.py fxii/dispatch_envelope.py fxii/demo_review.py fxii/engine.py
    Check-Exit 'EA or protected execution paths changed; flat deployment required'
}
Write-Host "COMMIT VERIFICATION PASS: $Expected"
$stage = Join-Path $env:LOCALAPPDATA ('Fx_II\StrategyValidation\' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path (Split-Path $stage -Parent) -Force | Out-Null
git --no-pager worktree add --detach $stage $Expected
Check-Exit 'Isolated checkout failed'
Write-Host "`n=== 2. ISOLATED BUILD AND FULL REGRESSION ==="
$keys = @('FXII_HOME','FXII_BRIDGE_DIR','FXII_DEMO_EXECUTION','FXII_OFFICIAL_SWAP_POLL','FXII_OFFICIAL_SWAP_PERMISSION','FXII_EXTERNAL_INDEX_PERMISSION','FXII_EXTERNAL_INDEX_FILE','FXII_MACRO_FILE','FXII_MACRO_PERMISSION','OPENAI_API_KEY','GOOGLE_APPLICATION_CREDENTIALS','PYTHONPATH','GMAIL_ENABLED','GMAIL_USER','GMAIL_TO','GMAIL_APP_PASSWORD','GMAIL_SMTP_HOST','GMAIL_SMTP_PORT','LINE_ACCESS_TOKEN','LINE_USER_ID','LINE_URL','FXII_LINE_EXPECTED_BOT_ID')
$saved = Save-Env $keys
try {
    Set-Location $stage
    $env:FXII_HOME = Join-Path $stage '.audit-home'
    $env:FXII_BRIDGE_DIR = Join-Path $stage '.audit-bridge'
    $env:FXII_DEMO_EXECUTION='0'
    $env:FXII_OFFICIAL_SWAP_POLL='0'
    $env:FXII_OFFICIAL_SWAP_PERMISSION='0'
    $env:FXII_EXTERNAL_INDEX_PERMISSION='0'
    $env:FXII_MACRO_PERMISSION='0'
    $env:PYTHONPATH=$stage
    foreach ($key in @('OPENAI_API_KEY','GOOGLE_APPLICATION_CREDENTIALS','GMAIL_ENABLED','GMAIL_USER','GMAIL_TO','GMAIL_APP_PASSWORD','GMAIL_SMTP_HOST','GMAIL_SMTP_PORT','LINE_ACCESS_TOKEN','LINE_USER_ID','LINE_URL','FXII_LINE_EXPECTED_BOT_ID')) {
        [Environment]::SetEnvironmentVariable($key,$null,'Process')
    }
    & $python -m pip install --only-binary=:all: -r (Join-Path $stage 'requirements-nextgen.txt')
    Check-Exit 'Model dependency installation failed; production code unchanged'
    & $python -m compileall -q fxii tests
    Check-Exit 'Build failed'
    & $python -m pytest -q tests/test_dispatch_envelope.py tests/test_strategy_research.py tests/test_ai_context_recovery.py tests/test_research_quotes.py tests/test_research_policy_v2.py tests/test_rollover_report.py tests/test_research_followups.py tests/test_twelve_data_collector.py tests/test_rollover_strategy.py tests/test_demo_review.py tests/test_notification_policy.py tests/test_notification_priority.py tests/test_executor_read_retry.py tests/test_notification_environment.py tests/test_requote_review.py tests/test_decision_timeline.py tests/test_profit_trailing.py tests/test_pullback_strategy.py tests/test_ai_quality.py tests/test_portfolio_floating.py tests/test_position_safe_deploy.py tests/test_mail_details.py tests/test_position_overview.py tests/test_trade_history.py tests/test_quality_phase2.py tests/test_disagreement_research.py tests/test_strategy_history.py
    Check-Exit 'Research tests failed'
    & $python -m pytest -q
    Check-Exit 'Full regression failed'
} finally { Restore-Env $saved; Set-Location $Root }
Write-Host 'ALL TESTS PASS'
if (Get-Command node -ErrorAction SilentlyContinue) {
    & node --check (Join-Path $stage 'fxii\static\app.js')
    Check-Exit 'Dashboard JavaScript syntax failed'
    & node --check (Join-Path $stage 'fxii\static\research.js')
    Check-Exit 'Research JavaScript syntax failed'
    & node --check (Join-Path $stage 'fxii\static\strategy-history.js')
    Check-Exit 'Strategy history JavaScript syntax failed'
    & node --check (Join-Path $stage 'fxii\static\nextgen.js')
    Check-Exit 'Nextgen JavaScript syntax failed'
    & node --test (Join-Path $stage 'tests/test_chart_ui.cjs')
    Check-Exit 'Chart interaction tests failed'
}

Write-Host "`n=== 3. LIVE READ-ONLY RESEARCH PROBE (NO ORDERS) ==="
$saved = Save-Env $keys
try {
    Set-Location $stage
    $env:FXII_DEMO_EXECUTION='0'
    $env:FXII_OFFICIAL_SWAP_POLL='0'
    $env:FXII_OFFICIAL_SWAP_PERMISSION='0'
    $env:FXII_EXTERNAL_INDEX_PERMISSION='0'
    $env:FXII_MACRO_PERMISSION='0'
    $env:PYTHONPATH=$stage
    foreach ($key in @('OPENAI_API_KEY','GOOGLE_APPLICATION_CREDENTIALS','GMAIL_ENABLED','GMAIL_USER','GMAIL_TO','GMAIL_APP_PASSWORD','GMAIL_SMTP_HOST','GMAIL_SMTP_PORT','LINE_ACCESS_TOKEN','LINE_USER_ID','LINE_URL','FXII_LINE_EXPECTED_BOT_ID')) {
        [Environment]::SetEnvironmentVariable($key,$null,'Process')
    }
    $probe = @'
import json, sqlite3, sys, time
from pathlib import Path
from contextlib import closing
from fxii.config import home, load_settings
from fxii.store import Store
from fxii.bridge import Bridge
from fxii.multi_engine import MultiEngine, get_state
from fxii.market import market_state
from fxii.strategy_research import tick, report
from fxii.research_quotes import feeds
from collections import Counter
from fxii.dispatch_envelope import envelope,wire_limits
from fxii.execution_plan import Contract
src=home()/'fxii.sqlite3'
dst=Path(sys.argv[1])/'research_probe.sqlite3'
if not src.is_file() or dst.exists():raise SystemExit('Invalid production or probe DB')
with closing(sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as a:
    with closing(sqlite3.connect(dst)) as b:
        deadline=time.monotonic()+30
        def progress(status,remaining,total):
            if time.monotonic()>deadline:raise TimeoutError('Read-only backup timeout')
        a.backup(b,pages=100,progress=progress,sleep=.05)
store=Store(dst)
store.set('strategy_research_enabled_v1','true')
engine=MultiEngine(store,Bridge())
primary,pairs=engine.collect()
if not primary:raise SystemExit('Fresh MT4 demo data unavailable')
now=time.time()
# Force a new evaluation only in the copied DB, rather than reusing a previous cycle.
with store.connect() as db:
    db.execute('DELETE FROM strategy_cycles WHERE account=? AND server=?',(primary['account'],primary['server']))
marks,contracts=feeds(engine,primary)
tick(engine,primary,pairs,get_state(store),load_settings(),market_state(store,now),now)
x=report(store,primary)
with store.connect() as db:
    row=db.execute("SELECT payload FROM demo_transport WHERE id=1 AND symbol='AUDUSD' AND status='rejected'").fetchone()
if row is None:raise SystemExit('Historical rejected order missing')
p=json.loads(row['payload'])
c=Contract('AUDUSD',.66379,.66386,100000,.00001,159.671,.01,20,.01,159.671,1,1,424000,0)
r=dict(lots=p['lots'],sl=p['sl'],tp=p['tp'],planned_loss_jpy=p['loss'])
bounds=envelope(c,r,p['side'],2250,300000,max(0,-p['ranking']['swap_jpy']))
loss,gross=wire_limits('AUDUSD',dict(p,dispatch_envelope=bounds))
for n in (-5,-1,0,1,5):
    price=c.bid+n*c.tick
    unit=c.size*r['lots']*bounds['conversion_high']
    assert abs(price-r['sl'])*unit<=loss+.01 and price*unit<=gross+.01
print(json.dumps(dict(historical_replay=True,nominal_loss=p['loss'],wire_loss=loss,nominal_notional=p['notional'],wire_notional=gross,execution_enabled=False)))
assert not x['execution_enabled'] and len(x['books'])==6
assert len(x['latest']['candidates'])==48
assert len(x['shadow_research']['books'])==6 and len(x['shadow_research']['candidates'])==48
assert x['shadow_research']['execution_enabled'] is False and not x['shadow_research']['errors']
from fxii.strategy_history import report as history_report
sh=history_report(store,primary,7,now)
assert sh['account_ready'] and len(sh['books'])==12 and all(b['status']=='ok' for b in sh['books']) and not sh['execution_enabled']
assert 'F_PULLBACK' in x['strategies'] and x['pullback_research']['execution_enabled'] is False
from fxii.ai_quality import report as quality_report
quality=quality_report(store,primary,load_settings(),now)
assert quality['policy']=='ai_quality_v1' and quality['execution_enabled'] is False
assert quality['candidate_count']==48 and quality['status']=='ok'
assert quality['phase2']['policy']=='ai_quality_phase2_v1' and quality['phase2']['execution_enabled'] is False
total=store.portfolio_floating_range(primary['account'],primary['server'],1,now)
assert all((r['floating'] is None) or r['pair_count']==4 for r in total['samples'])
assert all(all(k in r for k in ('floating','swap','buy','sell')) for r in total['samples'])
realized=store.portfolio_realized(primary['account'],primary['server'])
assert realized['status']!='invalid_history'
print(json.dumps(dict(portfolio_realized_trades=realized['trade_count'],portfolio_realized_points=len(realized['samples']),history_sources=sum(v is not None for v in realized['history_at'].values()))))
print(json.dumps(dict(portfolio_floating_complete=total['complete_count'],portfolio_floating_incomplete=total['incomplete_count'],expected_pairs=total['expected_pairs'],read_only=True)))
print(json.dumps(dict(ai_quality_policy=quality['policy'],source_count=len(quality['source_health']),quote_counts=quality['quote_counts'],quality_review_enabled=quality['quality_review_enabled'],no_orders=True)))
assert x['latest']['paper_margin_model']==dict(rate=.05,broker_verified=False,account_free_margin_used=False)
assert not any(v['reason']=='Market / fresh closed-bar data unavailable' for v in x['latest']['candidates'] if 'reason' in v)
print(json.dumps(dict(paper_margin_model=x['latest']['paper_margin_model'],paper_quote_symbols=sorted(marks),paper_contract_symbols=sorted(contracts),broker_positions=x['latest']['positions'],excluded_reasons=dict(Counter(v.get('reason','eligible') for v in x['latest']['candidates']))),indent=2))
print(json.dumps(dict(read_only_production=True,execution_enabled=False,market=x['latest']['market'],books=len(x['books']),candidates=len(x['latest']['candidates']),eligible=sum(v['eligible'] for v in x['latest']['candidates']),models=len(x['latest']['models']),usable_models=sum(v['usable'] for v in x['latest']['models']),pair_ready={s:p.get('ready',False) for s,p in pairs.items()}),indent=2))
'@
    $probe | & $python - $stage
    Check-Exit 'Live read-only probe failed; production unchanged'
} finally { Restore-Env $saved; Set-Location $Root }
Write-Host 'LIVE RESEARCH PROBE PASS'
if ($ValidateOnly) {
    if ((Get-Revision 'HEAD') -ne $current) { throw 'Installed version changed during validation' }
    Write-Host 'VALIDATION ONLY COMPLETE: production unchanged; no orders; no restart'
    Write-Host "Validation directory: $stage"
    return
}

Write-Host "`n=== 4. SAFE STOP PREFLIGHT ==="
$headers = @{'X-FXII-Token'=(Get-Token)}
$demo = Get-DemoState
$demoOptIn = (-not $UnattendedFlat) -and (-not $PositionSafe) -and ($demo.process_opt_in -eq $true)
$positionBaseline=Join-Path $stage 'position_before.json'
function Invoke-PositionEvidence([string]$Phase,[string]$Output='') {
    Push-Location $stage
    try {
        $envSaved=Save-Env @('PYTHONPATH')
        try {
            $env:PYTHONPATH=$stage
            $guardArgs=@('-m','fxii.position_safe_deploy',$Phase,'--baseline',$positionBaseline)
            if ($Output) { $guardArgs+=@('--output',$Output) }
            & $python @guardArgs
            Check-Exit 'Position-safe evidence failed; do not rearm; inspect MT4 and deployment state'
        } finally { Restore-Env $envSaved }
    } finally { Pop-Location }
}
function Assert-DeploymentState($State) {
    if (-not $PositionSafe) { Assert-Flat $State; return }
    if ($State.executor.connected -ne $true -or $null -eq $State.executor.orders -or $State.executor.orders -gt 1 -or $State.execution_enabled -ne $false -or @($State.orders | Where-Object { $_.status -in @('publishing','sent','unknown') }).Count -gt 0) { throw 'Position-safe preflight refused' }
}
$researchBefore=Invoke-RestMethod "$url/api/strategy-research" -Headers $headers -TimeoutSec 30
if ($ReviewRequoteOrderId -gt 0) {
    if ($demo.execution_enabled -or $demo.executor.connected -ne $true -or $null -eq $demo.executor.orders -or $demo.executor.orders -ne 0) { throw 'Stopped flat executor required for requote review' }
    $reviewTarget=@($demo.orders | Where-Object { $_.id -eq $ReviewRequoteOrderId -and $_.status -eq 'unknown' -and $_.detail -eq 'UNCERTAIN_138' })
    if ($reviewTarget.Count -ne 1) { throw 'Exact unresolved requote required' }
    Write-Host '=== REQUOTE REVIEW PREVIEW (NO WRITES) ==='
    Push-Location $stage
    try {
        & $python -m fxii.requote_review --order-id $ReviewRequoteOrderId
        Check-Exit 'Requote evidence did not reconcile; deployment stopped'
        Write-Host 'Check MT4 Account History (All History) and Trade tab: no corresponding fill or pending order.'
        if ((Read-Host 'Enter REVIEW-NO-FILL after verifying MT4') -cne 'REVIEW-NO-FILL') { throw 'Review cancelled' }
        $reviewBackup=Join-Path $stage 'before_requote_review.sqlite3'
        $backupReview=@'
import sqlite3,sys
from pathlib import Path
from contextlib import closing
from fxii.config import home
p=home()/'fxii.sqlite3';dst=Path(sys.argv[1])
if dst.exists():raise SystemExit('Review backup already exists')
with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=15)) as a:
    with closing(sqlite3.connect(dst)) as b:
        a.backup(b)
        if b.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('Review backup invalid')
'@
        $backupReview | & $python - $reviewBackup
        Check-Exit 'Review backup failed'
        & $python -m fxii.requote_review --order-id $ReviewRequoteOrderId --confirm
        Check-Exit 'Requote review failed'
        Write-Host "REQUOTE REVIEW PASS; backup: $reviewBackup"
    } finally { Pop-Location }
    $demo=Get-DemoState
}
Assert-DeploymentState $demo
Invoke-RestMethod "$url/api/execution/demo-auto" -Method Post -Headers $headers -ContentType 'application/json' -Body '{"enabled":false}' -TimeoutSec 90 | Out-Null
Start-Sleep -Seconds 16
$demo=Get-DemoState
Assert-DeploymentState $demo
if ($PositionSafe) {
    Invoke-PositionEvidence 'capture'
    Write-Host 'Check the MT4 Trade tab matches the printed ticket, side, lots, entry, SL and TP. Do not edit or close orders.' -ForegroundColor Yellow
    if ((Read-Host 'Type KEEP-POSITION after confirming broker SL/TP and no other orders') -cne 'KEEP-POSITION') { throw 'Position-safe update cancelled; current process unchanged, demo entries revoked' }
    Invoke-PositionEvidence 'verify' (Join-Path $stage 'position_pre_stop.json')
}
if ($demo.execution_enabled) { throw 'Demo execution not revoked' }
$owners=@(Get-NetTCPConnection -LocalPort 8765 -State Listen | Select-Object -ExpandProperty OwningProcess -Unique)
if ($owners.Count -ne 1) { throw 'Cannot identify one Fx_II listener' }
Write-Host "`n=== 5. STOP CURRENT FX_II ==="
if ($UnattendedFlat) {
    & $python (Join-Path $stage 'scripts/stop-flat-console.py') $owners[0] $Root
    Check-Exit 'Graceful stop request failed'
} else {
Write-Host 'Press Ctrl+C in the existing Fx_II startup window. KEEP MT4 RUNNING.' -ForegroundColor Yellow
Read-Host 'Press Enter here AFTER Fx_II has stopped' | Out-Null
}
$deadline=(Get-Date).AddSeconds(120)
do {
    $running=@($owners | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue })
    if ($running.Count -eq 0) { break }
    Start-Sleep -Seconds 1
} while ((Get-Date) -lt $deadline)
if ($running.Count -gt 0 -or @(Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue).Count -gt 0) { throw 'Old Fx_II still running; deployment stopped' }

if ($PositionSafe) { Invoke-PositionEvidence 'verify' (Join-Path $stage 'position_stopped.json') }
Write-Host "`n=== 6. DATABASE BACKUP ==="
$backup=Join-Path $stage 'production_backup'
New-Item -ItemType Directory -Path $backup -Force | Out-Null
$backupCode=@'
import sqlite3,sys,shutil
from pathlib import Path
from contextlib import closing
from fxii.config import home
target=Path(sys.argv[1]);source=home()/'fxii.sqlite3'
if not source.is_file():raise SystemExit('Production DB missing')
with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as src:
    if src.execute("SELECT COUNT(*) FROM demo_transport WHERE status IN ('publishing','sent','unknown')").fetchone()[0]:raise SystemExit('Unresolved database order')
    if src.execute("SELECT COUNT(*) FROM commands WHERE status IN ('pending','publishing','sent','unknown')").fetchone()[0]:raise SystemExit('Unresolved legacy command')
    with closing(sqlite3.connect(target/'fxii.sqlite3')) as dst:
        src.backup(dst)
        if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('Backup integrity failed')
for filename in ('market-research.sqlite3','participation.sqlite3','polymarket.sqlite3'):
    p=home()/filename
    if p.is_file():
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as a, closing(sqlite3.connect(target/filename)) as b:
            a.backup(b)
            if b.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('Additional DB backup failed')
research=home()/'nextgen-research.sqlite3'
if research.is_file():
    with closing(sqlite3.connect(research.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as src:
        with closing(sqlite3.connect(target/research.name)) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('Research DB backup integrity failed')
p=home()/'config.json'
if p.is_file():shutil.copy2(p,target/'config.json')
p=home()/'nextgen-models.json'
if p.is_file():shutil.copy2(p,target/p.name)
print('DATABASE BACKUP PASS')
'@
$backupCode | & $python - $backup
Check-Exit 'Database backup failed'
Write-Host "Backup: $backup"

Write-Host "`n=== 7. PRODUCTION DEPLOYMENT ==="
if ((Get-Revision 'HEAD') -ne $current) { throw 'Installed version changed' }
Assert-Clean
git --no-pager merge --ff-only $Expected
Check-Exit 'Fast-forward deployment failed'
if ((Get-Revision 'HEAD') -ne $Expected) { throw 'Deployed version mismatch' }
& $python -m compileall -q fxii
Check-Exit 'Production build failed'
Write-Host 'PRODUCTION BUILD PASS'

Write-Host "`n=== 8. RESTART FX_II ==="
$launch=Save-Env @('FXII_DEMO_EXECUTION','FXII_OFFICIAL_SWAP_POLL','FXII_OFFICIAL_SWAP_PERMISSION','FXII_EXTERNAL_INDEX_PERMISSION','PYTHONPATH')
try {
    $env:FXII_DEMO_EXECUTION=if ($demoOptIn) {'1'} else {'0'}
    $env:FXII_OFFICIAL_SWAP_POLL='0'
    $env:FXII_OFFICIAL_SWAP_PERMISSION='0'
    $env:FXII_EXTERNAL_INDEX_PERMISSION='0'
    $env:PYTHONPATH=$Root
    $process=Start-Process -FilePath $python -ArgumentList @('-m','fxii','start') -WorkingDirectory $Root -PassThru
} finally { Restore-Env $launch }
$deadline=(Get-Date).AddSeconds(120);$token=$null
while ((Get-Date) -lt $deadline) {
    if ($process.HasExited) { throw 'Fx_II startup exited; inspect its console' }
    try { $token=Get-Token; if ($token) { break } } catch {}
    Start-Sleep -Seconds 2
}
if (-not $token) { throw 'Startup unverified; inspect Fx_II console' }
$headers=@{'X-FXII-Token'=$token}
$demo=Get-DemoState
if ($demo.execution_enabled -or $demo.process_opt_in -ne $demoOptIn) { throw 'Unexpected demo permission state after startup' }
if ($PositionSafe) { Invoke-PositionEvidence 'verify' (Join-Path $stage 'position_restarted.json') }
$swap=Invoke-RestMethod "$url/api/swap-reference" -Headers $headers -TimeoutSec 30
if ($swap.validity_hours -ne 48) { throw '48-hour swap policy missing' }
$html=(Invoke-WebRequest "$url/" -UseBasicParsing -TimeoutSec 15).Content
foreach ($id in @('participationPanel','strategyStart','strategyStop','strategyResearch','strategyExternalSave','demoManualOn','min_minutes_between_trades','priceCursorLabel','decisionchart','profitTrailingPolicy','qualityReport','qualityPhase2Policy','totalpnlchart','totalPnlStatus','resourceChartCursorLabel','accountAssetGroup','pairAssetGroup','totalrealizedchartCursorLabel','totallotchartCursorLabel','positionOverview','positionOverviewRows','positionOverviewStatus','positionOverviewTotal','tradeClosedRows','tradeOrderRows','tradeSymbol','priceDetailHint','sh-pnl','sh-return','sh-count','sh-win','sh-dd','sh-activity','shSummary','shTrades')) {
    if ($html -notmatch ('id="'+$id+'"')) { throw "Missing dashboard element $id" }
}
$research=Invoke-RestMethod "$url/api/strategy-research" -Headers $headers -TimeoutSec 30
if ($research.execution_enabled -ne $false -or $research.exit_research.policy -ne 'target_trailing_v1' -or $research.exit_research.primary -ne 'TR-20' -or $research.strategies -notcontains 'F_PULLBACK' -or $research.pullback_research.policy -ne 'trend_pullback_early_v1') { throw 'Paper trailing research not verified' }
if ($research.exit_research.floor_policy -ne 'target_floor_trailing_v1' -or @($research.exit_research.variants).Count -ne 11 -or @($research.exit_research.floor_variants).Count -ne 5 -or $null -eq $research.exit_research.expanded_complete_cohorts) { throw 'Floor trailing research not verified' }
$shadowDeadline=(Get-Date).AddSeconds(150)
do {
    $research=Invoke-RestMethod "$url/api/strategy-research" -Headers $headers -TimeoutSec 30
    $shadow=$research.shadow_research
    if ($null -ne $shadow -and @($shadow.books).Count -eq 6 -and @($shadow.candidates).Count -eq 48 -and @($research.books).Count -eq 6 -and @($research.latest.candidates).Count -eq 48) { break }
    Start-Sleep -Seconds 3
} while ((Get-Date) -lt $shadowDeadline)
if ($research.enabled -ne $true -or @($shadow.books).Count -ne 6 -or @($shadow.candidates).Count -ne 48 -or @($research.books).Count -ne 6 -or @($research.latest.candidates).Count -ne 48 -or @($shadow.errors).Count -ne 0) { throw 'Parallel research cycle not verified; keep demo disabled' }
if ($null -eq $shadow -or $shadow.execution_enabled -ne $false -or @($shadow.strategies).Count -ne 6 -or @($shadow.pre_variants).Count -ne 3) { throw 'Disagreement research verification failed' }
$quality=Invoke-RestMethod "$url/api/ai-quality" -Headers $headers -TimeoutSec 30
if ($quality.policy -ne 'ai_quality_v1' -or $quality.execution_enabled -ne $false -or $quality.phase2.policy -ne 'ai_quality_phase2_v1' -or $quality.phase2.execution_enabled -ne $false) { throw 'AI quality verification failed' }
$assets=Invoke-RestMethod "$url/api/research?days=1&symbol=USDJPY" -Headers $headers -TimeoutSec 30
if ($assets.portfolio_floating.expected_pairs -ne 4 -or $null -eq $assets.portfolio_floating.samples) { throw 'Portfolio floating data missing' }
if ($null -eq $assets.portfolio_realized -or $assets.portfolio_realized.status -eq 'invalid_history') { throw 'Portfolio realized history not verified' }
$portfolio=Invoke-RestMethod "$url/api/portfolio" -Headers $headers -TimeoutSec 30
if ($portfolio.position_overview.expected_pairs -ne 4 -or @($portfolio.position_overview.pairs).Count -ne 4) { throw 'Position overview verification failed' }
$history=Invoke-RestMethod "$url/api/trade-history?symbol=ALL&limit=100" -Headers $headers -TimeoutSec 30
if ($history.account_ready -ne $true -or $null -eq $history.closed -or $null -eq $history.orders) { throw 'Trade history verification failed' }
$strategyHistory=Invoke-RestMethod "$url/api/strategy-history?days=7" -Headers $headers -TimeoutSec 30
if ($strategyHistory.account_ready -ne $true -or $strategyHistory.execution_enabled -ne $false -or @($strategyHistory.books).Count -ne 12 -or @($strategyHistory.books | Where-Object {$_.status -ne 'ok'}).Count -ne 0) { throw 'Strategy history verification failed' }
$flowDeadline=(Get-Date).AddSeconds(150)
do {
    $research=Invoke-RestMethod "$url/api/strategy-research" -Headers $headers -TimeoutSec 30
    $flowRows=@(@($research.latest.candidates)+@($research.latest.shadow_candidates) | Where-Object {$_.participation.policy -eq 'participation_v1'})
    if ($flowRows.Count -eq 96) { break }
    Start-Sleep -Seconds 3
} while ((Get-Date) -lt $flowDeadline)
if ($flowRows.Count -ne 96) { throw 'Participation research cycle unavailable' }
Write-Host 'PARTICIPATION API PASS: 96 CANDIDATES'
Write-Host 'STRATEGY HISTORY API PASS: 12 BOOKS'
$nextgenDeadline=(Get-Date).AddSeconds(150)
do {
    $nextgen=Invoke-RestMethod "$url/api/nextgen-research" -Headers $headers -TimeoutSec 30
    if ($nextgen.execution_enabled -eq $false -and @($nextgen.rules).Count -ge 68) { break }
    Start-Sleep -Seconds 3
} while ((Get-Date) -lt $nextgenDeadline)
if ($nextgen.execution_enabled -ne $false -or @($nextgen.rules).Count -lt 68) { throw 'Nextgen research not verified; keep demo disabled' }
if ($null -eq $nextgen.models -or $html -notmatch 'id="ngRules"' -or $html -notmatch 'id="ngForecast"' -or $html -notmatch 'id="ngTalib"' -or $html -notmatch 'id="ngTimesMetrics"' -or $html -notmatch 'id="ngTimesRecent"') { throw 'Nextgen UI missing' }
Write-Host 'NEXTGEN API PASS: RESEARCH ONLY'
if ($nextgen.polymarket.budget_jpy -ne 0 -or $nextgen.polymarket.execution_enabled -ne $false -or $html -notmatch 'id="ngPMMarkets"') { throw 'Polymarket verification failed' }
$pythonw = Join-Path $Root '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) { throw 'pythonw missing' }
$action=New-ScheduledTaskAction -Execute $pythonw -Argument '-m fxii.polymarket_collect' -WorkingDirectory $Root
$trigger=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 4)
Register-ScheduledTask -TaskName 'Fx_II Polymarket' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
$existing=Get-ScheduledTask -TaskName 'Fx_II Participation' -ErrorAction SilentlyContinue
if ($existing) {
    $pa=New-ScheduledTaskAction -Execute $pythonw -Argument '-m fxii.participation_background' -WorkingDirectory $Root
    Set-ScheduledTask -TaskName 'Fx_II Participation' -Action $pa | Out-Null
}
Start-ScheduledTask -TaskName 'Fx_II Polymarket'
if ($nextgen.lab.execution_enabled -ne $false -or $html -notmatch 'id="ngLabGates"') { throw 'Research lab verification failed' }
Write-Host 'STARTUP VERIFICATION PASS'

Write-Host "`n=== 9. GITHUB SYNCHRONIZATION ==="
git --no-pager push origin HEAD:refs/heads/develop/v0.4.0
Check-Exit 'GitHub sync failed; local deployment completed. Do not force push.'

Write-Host "`n=== 10. START PAPER RESEARCH (NO MT4 ORDERS) ==="
if ($StartPaper) {
    $result=Invoke-RestMethod "$url/api/strategy-research/mode" -Method Post -Headers $headers -ContentType 'application/json' -Body '{"enabled":true,"confirmation":"STRATEGY RESEARCH PAPER ONLY"}' -TimeoutSec 30
    if ($result.enabled -ne $true -or $result.execution_enabled -ne $false) { throw 'Paper research start not verified' }
}
$research=Invoke-RestMethod "$url/api/strategy-research" -Headers $headers -TimeoutSec 30
$demo=Get-DemoState
if ($demo.execution_enabled -or $research.execution_enabled -ne $false) { throw 'Unexpected order permission' }
if ($PositionSafe -and $demo.process_opt_in -ne $false) { throw 'Position-safe process unexpectedly armed' }
[pscustomobject]@{
    version=(Get-Revision 'HEAD')
    position_safe=[bool]$PositionSafe
    position_evidence=if ($PositionSafe) {$positionBaseline} else {$null}
    demo_execution_enabled=$demo.execution_enabled
    demo_process_opt_in=$demo.process_opt_in
    executor_connected=$demo.executor.connected
    manual_swap_ready=$demo.manual_swap_ready
    validity_hours=$swap.validity_hours
    research_enabled=$research.enabled
    research_execution_enabled=$research.execution_enabled
    research_books=@($research.books).Count
    shadow_books=@($research.shadow_research.books).Count
    shadow_candidates=@($research.shadow_research.candidates).Count
    shadow_errors=@($research.shadow_research.errors).Count
    research_open_before=@($researchBefore.books | Where-Object {$_.open -gt 0}).Count
    research_open_after=@($research.books | Where-Object {$_.open -gt 0}).Count
    backup=$backup
} | ConvertTo-Json
git --no-pager status -sb
Write-Host "Dashboard: $url"
Write-Host 'DEPLOYMENT COMPLETE'
