#!/usr/bin/env sh
# Auto Skill v2.1 — Universal macOS / Linux / WSL 1-Click Installer
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
REPO_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
SKILL_SRC="$REPO_ROOT/skill/auto-skill"
BIN_SCRIPT="$REPO_ROOT/bin/auto-skill"
ENTRY_PY="$REPO_ROOT/auto_skill.py"

AUTO_TRIGGER="1"
DEFAULT_PROFILE="guide"
UNINSTALL="0"

while [ $# -gt 0 ]; do
  case "$1" in
    --no-auto-trigger) AUTO_TRIGGER="0" ;;
    --profile) shift; DEFAULT_PROFILE="${1:-pro}" ;;
    --uninstall) UNINSTALL="1" ;;
    *) ;;
  esac
  shift || true
done

if command -v python3 >/dev/null 2>&1; then
  PY_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PY_BIN="python"
else
  echo "ERROR: python3 (3.10+) not found on PATH." >&2
  exit 1
fi

if [ "$UNINSTALL" = "1" ]; then
  "$PY_BIN" "$ENTRY_PY" trigger --remove >/dev/null 2>&1 || true
  for d in \
    "$HOME/.agents/skills/auto-skill" \
    "$HOME/.gemini/config/skills/auto-skill" \
    "$HOME/.claude/skills/auto-skill" \
    "$HOME/.codex/skills/auto-skill" \
    "$HOME/.opencode/skills/auto-skill" \
    "$HOME/.config/opencode/skills/auto-skill" \
    "$HOME/.cursor/skills/auto-skill" \
    "$HOME/.windsurf/skills/auto-skill"
  do
    rm -rf "$d" 2>/dev/null || true
  done
  rm -f "$HOME/.local/bin/auto-skill" 2>/dev/null || true
  echo "Removed Auto Skill links and always-on triggers cleanly."
  exit 0
fi

echo ""
echo "=== AUTO SKILL v2.1 — UNIVERSAL MULTI-AGENT INSTALLER ==="
PY_VER="$($PY_BIN -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo "[1/6] Verified Python $PY_VER ($PY_BIN)"

STATE_DIR="${AUTO_SKILL_HOME:-$HOME/.auto-skill}"
mkdir -p "$STATE_DIR"
printf "%s" "$REPO_ROOT" > "$STATE_DIR/engine_root.txt"
chmod +x "$BIN_SCRIPT" "$SKILL_SRC/scripts/run_auto_skill.py" 2>/dev/null || true
echo "[2/6] Registered engine pointer -> $STATE_DIR/engine_root.txt"

link_agent() {
  label="$1"; parent_dir="$2"; skills_dir="$3"; always_create="$4"
  if [ "$always_create" = "1" ] || [ -d "$parent_dir" ]; then
    mkdir -p "$skills_dir"
    rm -rf "$skills_dir/auto-skill"
    ln -s "$SKILL_SRC" "$skills_dir/auto-skill"
    echo "      + $label -> $skills_dir/auto-skill"
  fi
}

echo "[3/6] Syncing universal auto-skill across coding agents:"
link_agent "Universal (~/.agents)"    "$HOME/.agents"          "$HOME/.agents/skills"          "1"
link_agent "Antigravity / Gemini CLI" "$HOME/.gemini"          "$HOME/.gemini/config/skills"   "0"
link_agent "Claude Code"              "$HOME/.claude"          "$HOME/.claude/skills"          "0"
link_agent "OpenAI Codex"             "$HOME/.codex"           "$HOME/.codex/skills"           "0"
link_agent "OpenCode (~/.opencode)"   "$HOME/.opencode"        "$HOME/.opencode/skills"        "0"
link_agent "OpenCode (~/.config)"     "$HOME/.config/opencode" "$HOME/.config/opencode/skills" "0"
link_agent "Cursor"                   "$HOME/.cursor"          "$HOME/.cursor/skills"          "0"
link_agent "Windsurf"                 "$HOME/.windsurf"        "$HOME/.windsurf/skills"        "0"

if [ "$AUTO_TRIGGER" = "1" ]; then
  "$PY_BIN" "$ENTRY_PY" trigger --install >/dev/null
  echo "[4/6] Activated Always-On Zero-Memory Trigger across detected agents"
else
  echo "[4/6] Skipped Always-On Trigger (--no-auto-trigger)"
fi

LOCAL_BIN="$HOME/.local/bin"
mkdir -p "$LOCAL_BIN"
ln -sf "$BIN_SCRIPT" "$LOCAL_BIN/auto-skill"
echo "[5/6] Linked CLI -> $LOCAL_BIN/auto-skill (ensure ~/.local/bin is in PATH)"

"$PY_BIN" "$ENTRY_PY" config --set-profile "$DEFAULT_PROFILE" >/dev/null
echo "[6/6] Scanning local skills & verifying setup..."
"$PY_BIN" "$ENTRY_PY" setup-check
