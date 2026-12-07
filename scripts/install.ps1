<#
.SYNOPSIS
    Installs KeyRipple for the current user and starts it at every logon (no console window).

.PARAMETER InstallDir
    Where to install. Default: %LOCALAPPDATA%\Programs\KeyRipple

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#>
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\KeyRipple')
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$taskName = 'KeyRipple'

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { throw 'Python 3.10+ was not found on PATH.' }
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "pythonw.exe not found next to $python" }

# stop a running copy so files can be replaced
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object CommandLine -match 'keyripple' |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

New-Item -ItemType Directory -Force $InstallDir | Out-Null
Remove-Item -Recurse -Force (Join-Path $InstallDir 'keyripple') -ErrorAction SilentlyContinue
Copy-Item -Recurse (Join-Path $repo 'src\keyripple') $InstallDir
$config = Join-Path $InstallDir 'config.json'
if (-not (Test-Path $config)) { Copy-Item (Join-Path $repo 'config.example.json') $config }

$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pythonw `
    -Argument "-m keyripple --config `"$config`" --log `"$InstallDir\keyripple.log`"" -WorkingDirectory $InstallDir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Description 'KeyRipple - reactive keyboard lighting' -Force | Out-Null
Start-ScheduledTask -TaskName $taskName

Write-Output "KeyRipple installed to $InstallDir and started. Settings: $config"
