$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$python=Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (!(Test-Path $python) -or !(Test-Path 'frontend\node_modules\vite\bin\vite.js')) { throw 'Run .\scripts\setup.ps1 first.' }
foreach($port in 8000,5173) {
    if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $port) {throw "Port $port is in use. Stop the existing server first."}
}
$api=$null
$web=$null
try {
    $api=Start-Process -FilePath $python -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log' -WorkingDirectory (Resolve-Path backend).Path -WindowStyle Hidden -PassThru
    $web=Start-Process -FilePath (Get-Command node.exe).Source -ArgumentList 'node_modules/vite/bin/vite.js' -WorkingDirectory (Resolve-Path frontend).Path -WindowStyle Hidden -PassThru
    $ready=$false
    for($i=0;$i -lt 45;$i++) {
        if($web.HasExited -or $api.HasExited){throw 'Startup failed. Check .env and run the manual commands in README.md to see errors.'}
        try {
            $null=Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:5173/api/v1/readiness' -TimeoutSec 3
            $ready=$true
            break
        } catch {Start-Sleep -Seconds 1}
    }
    if(!$ready){throw 'Server readiness timed out. Run setup and check .env.'}
    Write-Host "CloudBox http://localhost:5173   API http://localhost:8000/docs   Ctrl+C to stop"
    while(!$api.HasExited -and !$web.HasExited) { Start-Sleep -Seconds 2 }
    throw 'One server stopped unexpectedly.'
} finally {
    foreach($process in $web,$api) {if ($process -and !$process.HasExited) {Stop-Process -Id $process.Id}}
}
