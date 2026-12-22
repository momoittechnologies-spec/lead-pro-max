param(
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not $Apply) {
    Write-Host "=== Previewing sample/demo data to remove ===" -ForegroundColor Cyan
    python "$root\Clean-DemoData.py" --db "$root\.data\demo.sqlite"
    Write-Host ""
    Write-Host "To actually remove these sample records (with automatic verified backup), run:" -ForegroundColor Yellow
    Write-Host "  powershell -ExecutionPolicy Bypass -File .\Clean-DemoData.ps1 -Apply" -ForegroundColor Yellow
    exit 0
}

Write-Host "=== Stopping LEAD PRO MAX background services ===" -ForegroundColor Cyan
powershell -ExecutionPolicy Bypass -File "$root\Stop-Office.ps1"
Start-Sleep -Seconds 2

Write-Host "=== Creating verified backup and removing sample/demo data ===" -ForegroundColor Cyan
python "$root\Clean-DemoData.py" --db "$root\.data\demo.sqlite" --apply
if ($LASTEXITCODE -ne 0) {
    throw "Clean-DemoData.py failed with exit code $LASTEXITCODE. No restart performed."
}

Write-Host "=== Restarting LEAD PRO MAX services ===" -ForegroundColor Cyan
Start-ScheduledTask -TaskName "LEAD PRO MAX Portal"
Start-ScheduledTask -TaskName "LEAD PRO MAX Office Connect"
Start-Sleep -Seconds 2
powershell -ExecutionPolicy Bypass -File "$root\Status-Office.ps1"
