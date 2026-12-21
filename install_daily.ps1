# Current user, interactive token, no elevation or stored Windows password.
$ErrorActionPreference = 'Stop'
$name = 'Mimale Baby - Daily'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$python = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
$script = Join-Path $PSScriptRoot 'daily.py'
if (-not (Test-Path -LiteralPath $script -PathType Leaf)) { throw 'Missing daily.py' }
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing -and ($existing.Actions.Arguments -ne ('-X utf8 "' + $script + '"'))) {
    throw 'Another job has this name. Review the existing task before proceeding.'
}
$action = New-ScheduledTaskAction -Execute $python -Argument ('-X utf8 "' + $script + '"') -WorkingDirectory $PSScriptRoot
$atLogin = New-ScheduledTaskTrigger -AtLogOn -User $identity
$atLogin.Delay = 'PT1M'
$timers = foreach ($hour in 8, 12, 18) {
    $timer = New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($hour))
    $timer.StartBoundary = ('2026-01-01T{0:00}:00:00+03:00' -f $hour)
    $timer
}
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 40)
$job = New-ScheduledTask -Action $action -Trigger ($timers + $atLogin) -Settings $settings -Principal $principal -Description 'WB + Ozon. 08:00 Moscow. Retry if missing. Encrypted report only.'
Register-ScheduledTask -TaskName $name -InputObject $job -Force | Select-Object TaskName,State
Get-ScheduledTaskInfo -TaskName $name | Select-Object NextRunTime,LastTaskResult
