#!/usr/bin/env bash
# Export a clean, personal-data-free template copy of obsidian-brain for public GitHub.
#
# Usage:
#   ./scripts/export-template.sh [TARGET_DIR]
#
# Defaults to ../obsidian-brain-template (sibling of this repository).
# Never touches this repository's git remotes or private vault content.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET_DIR="${1:-$(dirname "$REPO_ROOT")/obsidian-brain-template}"

if [ "$(cd "$(dirname "$TARGET_DIR")" 2>/dev/null && pwd)/$(basename "$TARGET_DIR")" = "$REPO_ROOT" ]; then
  echo "error: TARGET_DIR cannot be the source repository itself" >&2
  exit 2
fi

mkdir -p "$TARGET_DIR"

rsync -a --delete \
  --exclude='/.git/' \
  --exclude='/.vault-index/' \
  --exclude='__pycache__/' \
  --exclude='*.pyc' \
  --exclude='.DS_Store' \
  --exclude='/.env' \
  --exclude='/.env.local' \
  --exclude='/.env.*.local' \
  --exclude='/docs/operativa-diaria.md' \
  --exclude='/vault/Daily/*.md' \
  --exclude='/vault/Inbox/*.md' \
  --exclude='/vault/Projects/*' \
  --exclude='/vault/Areas/*' \
  --exclude='/vault/Resources/*' \
  --exclude='/vault/Archive/*' \
  --exclude='/vault/Attachments/*' \
  --exclude='/vault/.obsidian/*' \
  --exclude='/vault/.trash/' \
  "$REPO_ROOT/" "$TARGET_DIR/"

# Restore empty-folder placeholders so Git tracks the closed P.A.R.A. map cleanly (V-01, V-14)
for dir in Projects Areas Resources Archive Inbox Daily Attachments .obsidian; do
  mkdir -p "$TARGET_DIR/vault/$dir"
  touch "$TARGET_DIR/vault/$dir/.gitkeep"
done

# Initialize a virgin git repository on first export (zero private commit history)
if [ ! -d "$TARGET_DIR/.git" ]; then
  git -C "$TARGET_DIR" init -b main
fi

if ! git -C "$TARGET_DIR" rev-parse --verify HEAD >/dev/null 2>&1; then
  SRC_NAME="$(git -C "$REPO_ROOT" config user.name || true)"
  SRC_EMAIL="$(git -C "$REPO_ROOT" config user.email || true)"
  if [ -n "$SRC_NAME" ]; then
    git -C "$TARGET_DIR" config user.name "$SRC_NAME"
  fi
  if [ -n "$SRC_EMAIL" ]; then
    git -C "$TARGET_DIR" config user.email "$SRC_EMAIL"
  fi
  git -C "$TARGET_DIR" add -A
  git -C "$TARGET_DIR" commit -m "feat: initial obsidian-brain template"
fi

echo "==> Running vault-lint --strict on exported template..."
python3 "$TARGET_DIR/hermes-agent/scripts/vault-lint" "$TARGET_DIR/vault" --strict

echo "==> Exported clean template to: $TARGET_DIR"
