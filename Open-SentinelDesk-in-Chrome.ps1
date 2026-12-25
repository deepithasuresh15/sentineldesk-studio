param([switch]$VerifyOnly)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$url='http://localhost:8100'
$loop='http://127.0.0.1:8100'
function Ready {
  try { $h=Invoke-RestMethod "$loop/api/health" -TimeoutSec 2; return ($h.ok -eq $true -and $h.app -eq 'SentinelDesk' -and $h.synthetic -eq $true) } catch { return $false }
}
function Port-InUse {
  $client=New-Object System.Net.Sockets.TcpClient
  try { $t=$client.ConnectAsync('127.0.0.1',8100);return ($t.Wait(600) -and $client.Connected) }
  catch { return $false } finally {$client.Dispose()}
}
function Find-Chrome {
  $paths=@("$env:ProgramFiles\Google\Chrome\Application\chrome.exe","${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe","$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")
  foreach($p in $paths){if($p -and (Test-Path -LiteralPath $p -PathType Leaf)){return $p}}
  throw 'Google Chrome not found. Start the project using Start-SentinelDesk.cmd and open the local URL manually.'
}
try {
 $chrome=Find-Chrome
 if(-not (Ready)){
   if(Port-InUse){throw 'Port 8100 is occupied by another service. No existing process was stopped.'}
   $python=Join-Path $root '.venv\Scripts\python.exe'
   if(-not (Test-Path -LiteralPath $python)){throw 'Virtual environment missing. Follow the README setup steps first.'}
   $stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
   $p=Start-Process -FilePath $python -ArgumentList '-m','uvicorn','sentineldesk.app:create_app','--factory','--host','127.0.0.1','--port','8100' -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $root "sentinel-$stamp.stdout.log") -RedirectStandardError (Join-Path $root "sentinel-$stamp.stderr.log") -PassThru
   $deadline=(Get-Date).AddSeconds(25)
   while((Get-Date) -lt $deadline -and -not (Ready)){if($p.HasExited){throw "SentinelDesk stopped. See sentinel-$stamp.stderr.log."};Start-Sleep -Milliseconds 500}
   if(-not (Ready)){throw 'SentinelDesk did not become ready. Check the local server log.'}
   Write-Host "Started SentinelDesk demo: $url"
 }else{Write-Host "SentinelDesk is already running: $url"}
 if($VerifyOnly){Write-Host "Health verified; Chrome found at standard installed path. No window opened.";exit 0}
 Start-Process -FilePath $chrome -ArgumentList $url
 Write-Host "Opened SentinelDesk in Google Chrome."
 exit 0
}catch{Write-Host "SentinelDesk launcher: $($_.Exception.Message)" -ForegroundColor Red;exit 1}
