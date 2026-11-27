"""Read-only Windows storage probe. Missing fields stay unknown."""
import json,math,subprocess,sys,time

def parse(raw):
    data=json.loads(raw)
    if isinstance(data,dict):data=[data]
    if not isinstance(data,list):raise ValueError('Invalid disk list')
    out=[]
    for row in data:
        if not isinstance(row,dict):continue
        def number(key,positive=False):
            v=row.get(key)
            return v if type(v) in (int,float) and math.isfinite(v) and (v>0 if positive else v>=0) else None
        temp=number('Temperature',True)
        if temp is not None and temp>150:temp=None
        out.append(dict(name=str(row.get('FriendlyName') or '')[:100],temperature=temp,wear=number('Wear'),power_on_hours=number('PowerOnHours'),read_errors=number('ReadErrorsTotal'),write_errors=number('WriteErrorsTotal'),health=str(row.get('HealthStatus') or 'unknown')[:40]))
    temps=[d['temperature'] for d in out if d['temperature'] is not None]
    return dict(ssd_temp_c=max(temps) if temps else None,storage_devices=out,storage_probe_at=time.time())

def storage():
    if sys.platform!='win32':return dict(ssd_temp_c=None,storage_devices=[],storage_error='unsupported')
    cmd="$ErrorActionPreference='Stop'; @(Get-PhysicalDisk | Where-Object MediaType -eq 'SSD' | ForEach-Object { $d=$_; $r=$d | Get-StorageReliabilityCounter; [pscustomobject]@{FriendlyName=$d.FriendlyName;HealthStatus=[string]$d.HealthStatus;Temperature=$r.Temperature;Wear=$r.Wear;PowerOnHours=$r.PowerOnHours;ReadErrorsTotal=$r.ReadErrorsTotal;WriteErrorsTotal=$r.WriteErrorsTotal} }) | ConvertTo-Json -Compress"
    try:
        p=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],capture_output=True,timeout=8,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return parse(p.stdout.decode('utf-8-sig',errors='replace'))
    except (OSError,ValueError,subprocess.SubprocessError):
        return dict(ssd_temp_c=None,storage_devices=[],storage_probe_at=time.time(),storage_error='unavailable')
