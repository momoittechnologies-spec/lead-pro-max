# Cleanly stops LEAD PRO MAX background tasks and matching local pythonw/python processes.
param([switch]$Disable)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

foreach ($name in @("LEAD PRO MAX AI Worker", "LEAD PRO MAX Office Connect", "LEAD PRO MAX Portal")) {
  $t = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
  if ($t) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if ($Disable) { Disable-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue | Out-Null }
    Write-Host ("Stopped task: {0}{1}" -f $name, $(if ($Disable) { " (disabled)" } else { "" }))
  }
}

# Also terminate any matching foreground/windowless office.py, bridge.py or worker.py started from this folder.
$procs = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -and $_.CommandLine -like "*$Root*" -and ($_.CommandLine -match "office\.py" -or $_.CommandLine -match "bridge\.py" -or $_.CommandLine -match "worker\.py") }
foreach ($p in $procs) {
  Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
  Write-Host ("Stopped process PID {0}: {1}" -f $p.ProcessId, $p.Name)
}
Write-Host "Done."
