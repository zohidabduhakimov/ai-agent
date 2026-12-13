$ErrorActionPreference = "Stop"
$TaskName = "AIAgentWebServer"

$Task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($null -ne $Task) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Output "Scheduled task '$TaskName' removed."
} else {
    Write-Output "Scheduled task '$TaskName' was not registered."
}
