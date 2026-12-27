<#
.SYNOPSIS
  Auto Skill v2.1 — Universal 1-Click Windows Installer (No Admin Required)
.DESCRIPTION
  1. Links the universal `auto-skill` skill into all detected coding agents
     (~/.agents, Antigravity/Gemini CLI, Claude Code, Codex, OpenCode, Cursor, Windsurf).
  2. Installs the Always-On Zero-Memory Trigger (backup-safe hook + compact marked rule).
  3. Adds `bin/` to User PATH and builds the SQLite FTS5 registry.
  4. Prints an instant Setup Recognition Card so anyone knows it's ready right away.
#>
param(
    [string]$VaultPath = "",
    [string]$BrandPrefix = "",
    [string]$TasteFile = "",
    [ValidateSet("guide", "ship", "auto", "deep", "beginner", "creator", "pro", "advanced", "lean", "autopilot", "swarm")]
    [string]$DefaultProfile = "guide",
    [switch]$NoAutoTrigger,
    [switch]$SkipPath,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SkillSrc = Join-Path $RepoRoot "skill\auto-skill"
$BinDir   = Join-Path $RepoRoot "bin"
$EntryPy  = Join-Path $RepoRoot "auto_skill.py"

$PyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PyCmd) {
    Write-Host "ERROR: 'python' (3.10+) was not found on PATH. Install Python from https://python.org first." -ForegroundColor Red
    exit 1
}

if ($Uninstall) {
    Write-Host "`n=== AUTO SKILL — CLEAN UNINSTALL ===" -ForegroundColor Yellow
    & python $EntryPy trigger --remove | Out-Null
    foreach ($dir in @(
        "$env:USERPROFILE\.agents\skills\auto-skill",
        "$env:USERPROFILE\.gemini\config\skills\auto-skill",
        "$env:USERPROFILE\.claude\skills\auto-skill",
        "$env:USERPROFILE\.codex\skills\auto-skill",
        "$env:USERPROFILE\.opencode\skills\auto-skill",
        "$env:USERPROFILE\.cursor\skills\auto-skill",
        "$env:USERPROFILE\.windsurf\skills\auto-skill"
    )) {
        if (Test-Path $dir) {
            $item = Get-Item $dir -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                cmd /c rmdir "$dir" | Out-Null
            } else {
                Remove-Item -Path $dir -Recurse -Force
            }
        }
    }
    Write-Host "Removed Auto Skill links and always-on triggers cleanly." -ForegroundColor Green
    exit 0
}

Write-Host "`n=== AUTO SKILL v3.0 — UNIVERSAL MULTI-AGENT INSTALLER ===" -ForegroundColor Cyan
$PyVer = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Write-Host "[1/6] Verified Python $PyVer -> $($PyCmd.Source)" -ForegroundColor Green

# 2. Initialize ~/.auto-skill state & engine pointer (zero-restart discovery)
$StateDir = if ($env:AUTO_SKILL_HOME) { $env:AUTO_SKILL_HOME } else { Join-Path $env:USERPROFILE ".auto-skill" }
if (-not (Test-Path $StateDir)) {
    New-Item -ItemType Directory -Path $StateDir -Force | Out-Null
}
Set-Content -Path (Join-Path $StateDir "engine_root.txt") -Value $RepoRoot -Encoding UTF8 -NoNewline
Write-Host "[2/6] Registered engine pointer -> $StateDir\engine_root.txt" -ForegroundColor Green

# 3. Link `auto-skill` into all installed coding agent skill directories via NTFS Junction
$AgentCandidates = @(
    @{ Name = "Universal (~/.agents)";      Parent = Join-Path $env:USERPROFILE ".agents";                SkillsDir = Join-Path $env:USERPROFILE ".agents\skills";                AlwaysCreate = $true  },
    @{ Name = "Antigravity / Gemini CLI";   Parent = Join-Path $env:USERPROFILE ".gemini";                SkillsDir = Join-Path $env:USERPROFILE ".gemini\config\skills";         AlwaysCreate = $false },
    @{ Name = "Claude Code";                Parent = Join-Path $env:USERPROFILE ".claude";                SkillsDir = Join-Path $env:USERPROFILE ".claude\skills";                AlwaysCreate = $false },
    @{ Name = "OpenAI Codex";               Parent = Join-Path $env:USERPROFILE ".codex";                 SkillsDir = Join-Path $env:USERPROFILE ".codex\skills";                 AlwaysCreate = $false },
    @{ Name = "OpenCode";                   Parent = Join-Path $env:USERPROFILE ".opencode";              SkillsDir = Join-Path $env:USERPROFILE ".opencode\skills";              AlwaysCreate = $false },
    @{ Name = "Cursor";                     Parent = Join-Path $env:USERPROFILE ".cursor";                SkillsDir = Join-Path $env:USERPROFILE ".cursor\skills";                AlwaysCreate = $false },
    @{ Name = "Windsurf";                   Parent = Join-Path $env:USERPROFILE ".windsurf";              SkillsDir = Join-Path $env:USERPROFILE ".windsurf\skills";              AlwaysCreate = $false }
)

$LinkedAgents = @()
foreach ($ag in $AgentCandidates) {
    if ($ag.AlwaysCreate -or (Test-Path $ag.Parent)) {
        if (-not (Test-Path $ag.SkillsDir)) {
            New-Item -ItemType Directory -Path $ag.SkillsDir -Force | Out-Null
        }
        $TargetLink = Join-Path $ag.SkillsDir "auto-skill"
        if (Test-Path $TargetLink) {
            $item = Get-Item $TargetLink -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                cmd /c rmdir "$TargetLink" | Out-Null
            } else {
                Remove-Item -Path $TargetLink -Recurse -Force
            }
        }
        try {
            New-Item -ItemType Junction -Path $TargetLink -Target $SkillSrc | Out-Null
            $LinkedAgents += "$($ag.Name) [Junction]"
        } catch {
            Copy-Item -Path $SkillSrc -Destination $TargetLink -Recurse -Force
            $LinkedAgents += "$($ag.Name) [Copied]"
        }
    }
}
Write-Host "[3/6] Synced universal skill to $($LinkedAgents.Count) agent roots:" -ForegroundColor Green
foreach ($la in $LinkedAgents) { Write-Host "      + $la" }

# 4. Always-On Zero-Memory Trigger (backup-safe hook + marked rules)
if (-not $NoAutoTrigger) {
    & python $EntryPy trigger --install | Out-Null
    Write-Host "[4/6] Activated Always-On Zero-Memory Trigger across detected agents" -ForegroundColor Green
} else {
    Write-Host "[4/6] Skipped Always-On Trigger (-NoAutoTrigger)" -ForegroundColor Yellow
}

# 5. Add bin/ to User PATH (idempotent)
if (-not $SkipPath) {
    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $UserPath) { $UserPath = "" }
    $Parts = $UserPath -split ";" | Where-Object { $_ -ne "" }
    if ($Parts -notcontains $BinDir) {
        [Environment]::SetEnvironmentVariable("Path", (($Parts + $BinDir) -join ";"), "User")
        Write-Host "[5/6] Added '$BinDir' to User PATH" -ForegroundColor Green
    } else {
        Write-Host "[5/6] '$BinDir' already present on User PATH" -ForegroundColor Green
    }
    if (($env:PATH -split ";") -notcontains $BinDir) { $env:PATH = "$BinDir;$env:PATH" }
} else {
    Write-Host "[5/6] Skipped User PATH modification (-SkipPath)" -ForegroundColor Yellow
}

# 6. Save optional preferences, index local skills, and print Setup Recognition Card
$CfgArgs = @($EntryPy, "config", "--set-profile", $DefaultProfile)
if ($VaultPath -and (Test-Path $VaultPath)) {
    $CfgArgs += @("--add-vault", $VaultPath)
    if ($BrandPrefix) { $CfgArgs += @("--brand-prefix", $BrandPrefix) }
}
if ($TasteFile -and (Test-Path $TasteFile)) {
    $CfgArgs += @("--add-taste", $TasteFile)
}
& python @CfgArgs | Out-Null

Write-Host "[6/6] Scanning local skills & verifying setup..." -ForegroundColor Green
& python $EntryPy setup-check
