<#
.SYNOPSIS
    Stops KeyRipple, removes its logon task and deletes the install folder.
#>
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\KeyRipple')
)
$ErrorActionPreference = 'Stop'

Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object CommandLine -match 'keyripple' |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Unregister-ScheduledTask -TaskName 'KeyRipple' -Confirm:$false -ErrorAction SilentlyContinue
if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }

Write-Output 'KeyRipple removed. Re-apply your lighting profile in the vendor software if needed.'
