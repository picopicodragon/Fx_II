param([string]$Destination = (Join-Path ([Environment]::GetFolderPath('Desktop')) ('FxII_Audit_'+(Get-Date -Format yyyyMMdd_HHmmss))))
$ErrorActionPreference='Stop'
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
$base='http://127.0.0.1:8765'
$token=(Invoke-RestMethod "$base/api/bootstrap").token
$headers=@{'X-FXII-Token'=$token}
$paths=@{status='status';portfolio='portfolio';nextgen_research='nextgen-research';strategy_research='strategy-research';history='strategy-history?days=30';quality='ai-quality';resources='resources';gmail='gmail';line='line';journal='journal?limit=1000'}
foreach($name in $paths.Keys){
  try {
    # Preserve raw UTF-8 bytes rather than decoding through PowerShell response.Content.
    Invoke-WebRequest -UseBasicParsing -Uri "$base/api/$($paths[$name])" -Headers $headers -TimeoutSec 120 -OutFile (Join-Path $Destination "$name.json")
    Write-Host "PASS $name"
  } catch { Write-Warning "$name failed"; $_.Exception.Message | Set-Content (Join-Path $Destination "$name.error.txt") -Encoding UTF8 }
}
Compress-Archive -Path "$Destination\*" -DestinationPath "$Destination.zip" -Force
Write-Host "$Destination.zip"
