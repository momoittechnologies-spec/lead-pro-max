# Shows background task status, local portal health, and recent log lines.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== Scheduled Tasks ==="
foreach ($name in @("LEAD PRO MAX Portal", "LEAD PRO MAX Office Connect", "LEAD PRO MAX AI Worker")) {
  $t = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
  if ($t) {
    $info = Get-ScheduledTaskInfo -TaskName $name -ErrorAction SilentlyContinue
    Write-Host ("  {0}: {1} (LastRun: {2})" -f $name, $t.State, $info.LastRunTime)
  } else {
    Write-Host ("  {0}: Not registered" -f $name)
  }
}

Write-Host "`n=== Local Portal Health ==="
try {
  $r = Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/health" -TimeoutSec 3
  Write-Host ("  OK | version={0} | outreach_enabled={1} | http://127.0.0.1:8765" -f $r.version, $r.outreach_enabled)
} catch {
  Write-Host "  Offline / not responding on http://127.0.0.1:8765"
}

Write-Host "`n=== Recent Logs (.data\logs) ==="
foreach ($log in @("portal.log", "bridge.log", "worker.log")) {
  $p = Join-Path $Root ".data\logs\$log"
  if (Test-Path $p) {
    Write-Host "  --- $log ---"
    Get-Content $p -Encoding UTF8 -Tail 5 | ForEach-Object { Write-Host "    $_" }
  }
}
