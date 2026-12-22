$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
function Confirm-CloudBoxExit { if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE." } }
$python=Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    foreach ($candidate in @('py','python','python3')) {
        if (!(Get-Command $candidate -ErrorAction SilentlyContinue)) {continue}
        $flags=@()
        if ($candidate -eq 'py') { $flags=@('-3.12') }
        & $candidate @flags -c "import sys;sys.exit(not ((3,12)<=sys.version_info[:2]<=(3,14)))" 2>$null
        if ($LASTEXITCODE -eq 0) {
            & $candidate @flags -m venv .venv
            Confirm-CloudBoxExit
            break
        }
    }
}
if (!(Test-Path -LiteralPath $python)) {throw 'Install Python 3.12 and add it to PATH.'}
if (!(Get-Command npm.cmd -ErrorAction SilentlyContinue)) {throw 'Install Node.js 22.12 or newer.'}
& $python scripts/init_env.py
Confirm-CloudBoxExit
& $python -m pip install --disable-pip-version-check -r backend/requirements.txt
Confirm-CloudBoxExit
Push-Location backend
try { & $python -m alembic upgrade head; Confirm-CloudBoxExit } finally {Pop-Location}
Push-Location frontend
try { npm.cmd ci --no-audit --no-fund; Confirm-CloudBoxExit } finally {Pop-Location}
Write-Host "Setup complete. Run .\scripts\start.ps1"
