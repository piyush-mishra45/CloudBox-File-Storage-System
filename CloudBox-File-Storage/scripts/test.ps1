$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
function Confirm-CloudBoxTest { if ($LASTEXITCODE -ne 0) {throw "Test command failed ($LASTEXITCODE)"} }
Push-Location backend
try { & ..\.venv\Scripts\python.exe -m pytest -q; Confirm-CloudBoxTest } finally {Pop-Location}
Push-Location frontend
try {
    npm.cmd test
    Confirm-CloudBoxTest
    npm.cmd run build
    Confirm-CloudBoxTest
    npm.cmd run e2e
    Confirm-CloudBoxTest
} finally {Pop-Location}
