$ErrorActionPreference = "Stop"

$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PythonW = (Get-Command pythonw.exe -ErrorAction Stop).Source
$LogFile = Join-Path $ProjectDir "data\server.log"
$TaskName = "AIAgentWebServer"

New-Item -ItemType Directory -Force -Path (Join-Path $ProjectDir "data") | Out-Null

$Action = New-ScheduledTaskAction `
    -Execute $PythonW `
    -Argument "-u `"$ProjectDir\run.py`" --no-browser --log-file `"$LogFile`"" `
    -WorkingDirectory $ProjectDir

$Trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Days 0) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "AI Agent Web Server (auto-start at Windows logon)" `
    -Force | Out-Null

Write-Output "Scheduled task '$TaskName' registered ($PythonW)."
