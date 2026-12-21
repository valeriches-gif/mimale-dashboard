# Loopback settings service, restricted to the signed-in user.
$ErrorActionPreference = 'Stop'
$name = 'Mimale Baby - Settings'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$python = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
$script = Join-Path $PSScriptRoot 'settings_server.py'
if (-not (Test-Path -LiteralPath $script -PathType Leaf)) { throw 'Missing settings_server.py' }
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
$arg = '-X utf8 "' + $script + '"'
if ($existing -and ($existing.Actions.Arguments -ne $arg)) { throw 'Unexpected task with this name.' }
$action = New-ScheduledTaskAction -Execute $python -Argument $arg -WorkingDirectory $PSScriptRoot
$atLogin = New-ScheduledTaskTrigger -AtLogOn -User $identity
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2)
$task = New-ScheduledTask -Action $action -Trigger $atLogin -Settings $settings -Principal $principal -Description 'Mimale Baby owner settings on 127.0.0.1:53217 only.'
Register-ScheduledTask -TaskName $name -InputObject $task -Force | Out-Null
Start-ScheduledTask -TaskName $name
Start-Sleep -Seconds 3
Get-ScheduledTask -TaskName $name | Select-Object TaskName,State
