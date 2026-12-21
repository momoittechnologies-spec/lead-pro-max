# Registers silent background tasks (pythonw.exe, no console windows) for the current Windows user.
# Does not wake a powered-off computer or require administrator rights.
param(
  [switch]$IncludeWorker,
  [ValidateSet('demo','local-ai','live')][string]$WorkerMode = 'live'
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = (Get-Command python.exe -ErrorAction Stop).Source
$PythonW = Join-Path (Split-Path -Parent $PythonExe) "pythonw.exe"
if (-not (Test-Path $PythonW)) {
  Write-Warning "pythonw.exe not found next to python.exe; falling back to python.exe (console window may appear)."
  $PythonW = $PythonExe
}
$DbPath = Join-Path $Root ".data\demo.sqlite"
if (-not (Test-Path $DbPath)) { throw "Start Start.cmd once first to initialize the database and CEO password." }

$User = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries

$PortalTask = "LEAD PRO MAX Portal"
$PortalAction = New-ScheduledTaskAction -Execute $PythonW -Argument ('"' + (Join-Path $Root 'office.py') + '"') -WorkingDirectory $Root
$PortalTrigger = New-ScheduledTaskTrigger -AtLogOn -User $User
Register-ScheduledTask -TaskName $PortalTask -Action $PortalAction -Trigger $PortalTrigger -Principal $Principal -Settings $Settings -Description "Localhost-only LEAD PRO MAX portal (logs in .data\logs\portal.log)." -Force | Out-Null
Write-Host "Registered '$PortalTask' (silent background via $(Split-Path -Leaf $PythonW))."

$BridgeTask = "LEAD PRO MAX Office Connect"
$BridgeConfig = Join-Path $Root ".data\bridge.json"
if (Test-Path $BridgeConfig) {
  $BridgeAction = New-ScheduledTaskAction -Execute $PythonW -Argument ('"' + (Join-Path $Root 'bridge.py') + '" run') -WorkingDirectory $Root
  $BridgeTriggers = @((New-ScheduledTaskTrigger -AtLogOn -User $User), (New-ScheduledTaskTrigger -Daily -At 9am))
  Register-ScheduledTask -TaskName $BridgeTask -Action $BridgeAction -Trigger $BridgeTriggers -Principal $Principal -Settings $Settings -Description "Outbound-only LPM bridge; IST office hours enforced in Python (logs in .data\logs\bridge.log)." -Force | Out-Null
  Write-Host "Registered '$BridgeTask' (silent background via $(Split-Path -Leaf $PythonW))."
} else {
  Write-Host "Skipped '$BridgeTask' (.data\bridge.json not configured; portal runs standalone)."
}

$WorkerTask = "LEAD PRO MAX AI Worker"
if ($IncludeWorker) {
  $WorkerAction = New-ScheduledTaskAction -Execute $PythonW -Argument ('"' + (Join-Path $Root 'worker.py') + '" --mode ' + $WorkerMode) -WorkingDirectory $Root
  $WorkerTriggers = @((New-ScheduledTaskTrigger -AtLogOn -User $User), (New-ScheduledTaskTrigger -Daily -At 9am))
  Register-ScheduledTask -TaskName $WorkerTask -Action $WorkerAction -Trigger $WorkerTriggers -Principal $Principal -Settings $Settings -Description "Silent local AI worker (--mode $WorkerMode); IST office hours enforced in Python (logs in .data\logs\worker.log)." -Force | Out-Null
  Write-Host "Registered '$WorkerTask' (silent background, mode=$WorkerMode via $(Split-Path -Leaf $PythonW))."
} else {
  Write-Host "Tip: pass -IncludeWorker (and optional -WorkerMode demo|local-ai|live) to also schedule '$WorkerTask'."
}

Write-Host ""
Write-Host "Close any old cmd windows running Start.cmd / Start-Connected-Office.cmd, then run:"
Write-Host "  Start-ScheduledTask -TaskName '$PortalTask'"
if (Test-Path $BridgeConfig) { Write-Host "  Start-ScheduledTask -TaskName '$BridgeTask'" }
if ($IncludeWorker) { Write-Host "  Start-ScheduledTask -TaskName '$WorkerTask'" }
Write-Host "Check status: .\Status-Office.ps1"
Write-Host "Stop cleanly: .\Stop-Office.ps1"
$RemoveList = @("'$PortalTask'", "'$BridgeTask'")
if ($IncludeWorker) { $RemoveList += "'$WorkerTask'" }
Write-Host ("Remove tasks: Unregister-ScheduledTask -TaskName {0} -Confirm:`$false" -f ($RemoveList -join ','))
