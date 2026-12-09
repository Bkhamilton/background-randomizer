$ErrorActionPreference = 'Stop'
if (Get-ScheduledTask -TaskName 'Background Randomizer' -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName 'Background Randomizer'
    Unregister-ScheduledTask -TaskName 'Background Randomizer' -Confirm:$false
}
Write-Host 'Scheduled task removed. Images, settings and current wallpaper are preserved.'
