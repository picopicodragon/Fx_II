param([Parameter(Mandatory=$true)][string]$Terminal)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$install=Split-Path -Parent (Resolve-Path -LiteralPath $Terminal).Path
$editor=Join-Path $install 'metaeditor.exe'
if (-not (Test-Path $editor)) { throw 'MetaEditor missing' }
$dirs=@(Get-ChildItem "$env:APPDATA\MetaQuotes\Terminal" -Directory | Where-Object {
    $origin=Join-Path $_.FullName 'origin.txt'
    (Test-Path $origin) -and ((Get-Content $origin -Raw).Trim().TrimEnd('\') -ieq $install.TrimEnd('\')) -and (Test-Path (Join-Path $_.FullName 'MQL4\Experts'))
})
if ($dirs.Count -ne 1) { throw 'Cannot identify exactly one MT4 data directory; no EA changed' }
$experts=Join-Path $dirs[0].FullName 'MQL4\Experts'
$stage=Join-Path $env:TEMP ('FxII_EA_'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
foreach($name in @('Fx_II_Bridge','Fx_II_Observer')) {
    $src=Join-Path $stage "$name.mq4"
    Copy-Item (Join-Path $root "mt4\$name.mq4") $src
    $log=Join-Path $stage "$name.log"
    Start-Process -FilePath $editor -ArgumentList "/compile:`"$src`" /log:`"$log`"" -Wait
    if (-not (Test-Path (Join-Path $stage "$name.ex4")) -or -not (Test-Path $log) -or (Get-Content $log -Raw) -notmatch '(?i)0 error\(s\)|0 errors') { throw "Compilation not verified: $name" }
}
$backup=Join-Path $stage 'backup'
New-Item -ItemType Directory -Path $backup | Out-Null
foreach($name in @('Fx_II_Bridge','Fx_II_Observer')) {
    foreach($ext in @('mq4','ex4')) {
        $target=Join-Path $experts "$name.$ext"
        if(Test-Path $target){Copy-Item $target $backup}
        Copy-Item (Join-Path $stage "$name.$ext") $target -Force
    }
}
Write-Host "RESEARCH EA COMPILED AND COPIED; backup: $backup"
Write-Host 'Verify reloaded EAs and research_M1 CSV; do not enable AutoTrading.'
