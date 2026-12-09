param([int]$IntervalMinutes = 0)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path config.json)) { Copy-Item config.example.json config.json }
$config = Get-Content config.json -Raw | ConvertFrom-Json
if ($IntervalMinutes -eq 0) { $IntervalMinutes = [int]$config.interval_minutes }
if ($IntervalMinutes -lt 1 -or $IntervalMinutes -gt 1440) { throw 'Interval must be 1-1440 minutes.' }
if (!(Test-Path .venv/Scripts/python.exe)) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw 'Python virtual environment creation failed.' }
}
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
$images = $config.image_directory
if (![IO.Path]::IsPathRooted($images)) { $images = Join-Path $PSScriptRoot $images }
New-Item -ItemType Directory -Force -Path $images | Out-Null
$script = Join-Path $PSScriptRoot 'wallpaper.py'
$pythonw = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$action = New-ScheduledTaskAction -Execute $pythonw -Argument ('"' + $script + '"') -WorkingDirectory $PSScriptRoot
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$periodic = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes($IntervalMinutes) -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)
$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Background Randomizer' -Action $action -Trigger @($periodic,$logon) -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "Installed Background Randomizer, every $IntervalMinutes minutes. Add images to $images and run .venv\Scripts\python.exe wallpaper.py to test."
