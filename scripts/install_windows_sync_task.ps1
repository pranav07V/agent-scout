#Requires -Version 5.1
<#
.SYNOPSIS
    Registers a Windows 11 Task Scheduler logon job that pulls `agent-scout` and syncs
    approved skills into Antigravity, Codex, and Claude Code using NTFS Directory Junctions.
#>
param(
    [string]$RepoPath = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
)

$ErrorActionPreference = "Stop"
$ScoutExe = Join-Path $RepoPath ".venv\Scripts\scout.exe"
if (-not (Test-Path $ScoutExe)) {
    Write-Host "[ERROR] scout.exe not found at $ScoutExe. Run pip install -e . first." -ForegroundColor Red
    exit 1
}

$Cmd = "git -C `"$RepoPath`" pull --ff-only; & `"$ScoutExe`" sync --apply --repo-dir `"$RepoPath`""
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -Command `"$Cmd`""
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Trigger.Delay = "PT60S"
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName "AgentScoutSkillSync" -Action $Action -Trigger $Trigger -Settings $Settings `
    -Description "Pulls approved Agent Scout skills and updates local junctions for Antigravity, Codex, and Claude Code." -Force | Out-Null

Write-Host "[OK] Registered AgentScoutSkillSync (runs 60s after Windows logon)." -ForegroundColor Green
