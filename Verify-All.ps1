# Offline verification suite for LEAD PRO MAX (Phase 10)
# No cloud deployment, GitHub push, live outreach or paid APIs.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$env:PYTHONDONTWRITEBYTECODE = "1"

Write-Host "=== 1. Python unit & HTTP integration tests ==="
python -B -m unittest discover -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n=== 2. Worker preflight diagnostics ==="
python -B worker.py --diagnose
if ($LASTEXITCODE -ne 0) { Write-Warning "Diagnose reported non-zero (check Ollama/DB status above)." }

Write-Host "`n=== 3. JavaScript syntax checks ==="
node --check app.js
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
node --check ui/format.js
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
node --check ui/charts.js
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
node --check cloud/worker.mjs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
node --check cloud/ui.mjs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "`n=== 4. Cloud Worker tests ==="
node --test cloud/test_relay_compat.mjs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$NodeVer = (node -p "process.versions.node").Trim()
$Parts = $NodeVer.Split(".") | ForEach-Object { [int]$_ }
if ($Parts[0] -gt 22 -or ($Parts[0] -eq 22 -and $Parts[1] -ge 13)) {
  node --test cloud/test_worker.mjs
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
  Write-Warning "Installed Node $NodeVer < 22.13; skipping node:sqlite cloud/test_worker.mjs."
}

Write-Host "`n=== 5. PowerShell syntax check ==="
foreach ($f in @("Install-Office-Schedule.ps1", "Status-Office.ps1", "Stop-Office.ps1", "Verify-All.ps1")) {
  $Tokens = $null; $Errors = $null
  [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $Root $f), [ref]$Tokens, [ref]$Errors) | Out-Null
  if ($Errors.Count -gt 0) { $Errors | ForEach-Object { Write-Error "$f : $($_.Message)" }; exit 1 }
}

Write-Host "`n=== ALL OFFLINE CHECKS COMPLETE ==="
