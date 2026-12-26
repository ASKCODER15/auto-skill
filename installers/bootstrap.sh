#!/usr/bin/env sh
# Auto Skill — One-Line macOS / Linux / WSL Remote Bootstrapper
# Example:
#   curl -fsSL https://raw.githubusercontent.com/ASKCODER15/auto-skill/main/installers/bootstrap.sh | sh
set -eu

REPO_URL="${AUTO_SKILL_REPO_URL:-https://github.com/ASKCODER15/auto-skill.git}"
TARGET_DIR="${AUTO_SKILL_INSTALL_DIR:-$HOME/.auto-skill/app}"

if ! command -v git >/dev/null 2>&1; then
  echo "ERROR: 'git' is required for one-line remote install." >&2
  exit 1
fi

if [ -d "$TARGET_DIR/.git" ]; then
  echo "Updating existing Auto Skill install in $TARGET_DIR ..."
  git -C "$TARGET_DIR" pull --ff-only
else
  mkdir -p "$(dirname "$TARGET_DIR")"
  echo "Cloning Auto Skill into $TARGET_DIR ..."
  git clone --depth 1 "$REPO_URL" "$TARGET_DIR"
fi

sh "$TARGET_DIR/installers/install.sh" "$@"
