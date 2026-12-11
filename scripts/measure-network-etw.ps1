# Bounded Windows diagnostic: metadata only, no packet capture or DNS lookup.
param([int]$Seconds=60,[string]$OutputFile="$env:LOCALAPPDATA\Fx_II\network-etw-summary.json")
$ErrorActionPreference='Stop'
if($Seconds -lt 10 -or $Seconds -gt 120){throw 'Seconds must be 10..120'}
$name='FxII-Net-'+[guid]::NewGuid().ToString('N')
$etl=Join-Path $env:TEMP ($name+'.etl')
$start=Get-Date
$processes=@{}
Get-Process | ForEach-Object {$processes[[string]$_.Id]=$_.ProcessName}
$groups=@{}; $unknown=0; $events=0
try {
    & logman.exe start $name -p Microsoft-Windows-Kernel-Network 0xffffffffffffffff 5 -o $etl -ets | Out-Null
    if($LASTEXITCODE -ne 0){throw 'ETW start failed; administrator and provider required'}
    try {Start-Sleep -Seconds $Seconds} finally {& logman.exe stop $name -ets | Out-Null}
    $end=Get-Date
    Get-WinEvent -Path $etl -Oldest | ForEach-Object {
        $e=$_; $events++
        if($e.ProviderName -eq 'Microsoft-Windows-Kernel-Network'){
            $xml=[xml]$e.ToXml();$fields=@{}
            foreach($d in $xml.Event.EventData.Data){if($d.Name){$fields[[string]$d.Name]=[string]$d.'#text'}}
            # Known TCP send/receive IDs; unknown events never counted as bytes.
            $dir=switch($e.Id){10{'tx'} 11{'rx'} 26{'tx'} 27{'rx'} default{''}}
            $bytes=0L
            if($dir -and [long]::TryParse($fields['size'],[ref]$bytes) -and $bytes -ge 0 -and $fields['PID']){
                $pidKey=$fields['PID'];$remote=if($dir -eq 'tx'){$fields['daddr']}else{$fields['saddr']}
                if(-not $remote){$remote='unknown'}
                $key="$pidKey|$remote"
                if(-not $groups.ContainsKey($key)){$groups[$key]=[ordered]@{pid=$pidKey;process=$processes[$pidKey];remote=$remote;tx=0L;rx=0L}}
                $groups[$key][$dir]+=$bytes
            }else{$unknown++}
        }
    }
    $report=[ordered]@{scope='ETW TCP event payload size; not wire bytes or provider billing';start=$start.ToUniversalTime().ToString('o');end=$end.ToUniversalTime().ToString('o');events=$events;unmapped=$unknown;status=if($groups.Count){'partial'}else{'unverified'};groups=@($groups.Values)}
    New-Item -ItemType Directory -Force (Split-Path $OutputFile) | Out-Null
    $report|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $OutputFile -Encoding UTF8
    Write-Host "ETW diagnostic: $OutputFile"
}finally{Remove-Item -LiteralPath $etl -Force -ErrorAction SilentlyContinue}
