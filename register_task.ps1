$action = New-ScheduledTaskAction -Execute "D:\Cold Email\run_scheduler.bat" -WorkingDirectory "D:\Cold Email"

# AtStartup fires on every boot with no user sign-in required; AtLogOn is kept as a
# redundant fallback. Previously this only had AtLogOn with an Interactive logon type,
# which ties the whole process tree to the desktop session's console -- a reboot, sleep,
# or session change kills it, and AtLogOn only refires on a genuine fresh sign-in, not a
# resume. That's why the scheduler silently stopped for days after a Windows Update reboot.
$triggerStartup = New-ScheduledTaskTrigger -AtStartup
$triggerLogon = New-ScheduledTaskTrigger -AtLogOn

$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -StartWhenAvailable

# S4U runs as this user's identity without storing a password, independent of any
# interactive desktop session -- survives lock/sleep/reboot without needing a live console.
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U -RunLevel Limited

Register-ScheduledTask -TaskName "ColdEmailScheduler" -Action $action -Trigger @($triggerStartup, $triggerLogon) -Settings $settings -Principal $principal -Force
Get-ScheduledTask -TaskName "ColdEmailScheduler" | Select-Object TaskName, State
