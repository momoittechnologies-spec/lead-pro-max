# Run as the ordinary Windows user who owns the local office database.
# Does not wake a powered-off computer or install system services.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = (Get-Command python.exe -ErrorAction Stop).Source
$Config = Join-Path $Root ".data\bridge.json"
if (-not (Test-Path $Config)) { throw "Run python bridge.py configure first." }
if (-not (Test-Path (Join-Path $Root ".data\demo.sqlite"))) { throw "Start the local portal first." }
$TaskName = "LEAD PRO MAX Office Connect"
$User = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Action = New-ScheduledTaskAction -Execute $Python -Argument ('"' + (Join-Path $Root 'bridge.py') + '" run') -WorkingDirectory $Root
$Triggers = @((New-ScheduledTaskTrigger -AtLogOn -User $User), (New-ScheduledTaskTrigger -Daily -At 9am))
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Triggers -Principal $Principal -Settings $Settings -Description "Outbound-only LPM bridge; source mode and IST office hours are enforced in Python." -Force | Out-Null
Write-Host "Registered $TaskName. Stop any manually running research worker before starting this scheduled task."
Write-Host "Start-ScheduledTask -TaskName '$TaskName'"
Write-Host "To remove: Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
