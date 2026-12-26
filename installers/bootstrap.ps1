<#
.SYNOPSIS
  Auto Skill — One-Line Windows Remote Bootstrapper
.EXAMPLE
  irm https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.ps1 | iex
#>
$ErrorActionPreference = "Stop"

$RepoUrl   = if ($env:AUTO_SKILL_REPO_URL) { $env:AUTO_SKILL_REPO_URL } else { "https://github.com/ASKCODER15/auto-skill.git" }
$TargetDir = if ($env:AUTO_SKILL_INSTALL_DIR) { $env:AUTO_SKILL_INSTALL_DIR } else { Join-Path $env:USERPROFILE ".auto-skill\app" }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: 'git' is required for one-line remote install. Install Git or download the repo ZIP." -ForegroundColor Red
    exit 1
}

if (Test-Path (Join-Path $TargetDir ".git")) {
    Write-Host "Updating existing Auto Skill install in $TargetDir ..." -ForegroundColor Cyan
    git -C $TargetDir pull --ff-only
} else {
    New-Item -ItemType Directory -Path (Split-Path $TargetDir -Parent) -Force | Out-Null
    Write-Host "Cloning Auto Skill into $TargetDir ..." -ForegroundColor Cyan
    git clone --depth 1 $RepoUrl $TargetDir
}

powershell -ExecutionPolicy Bypass -File (Join-Path $TargetDir "installers\install.ps1")
