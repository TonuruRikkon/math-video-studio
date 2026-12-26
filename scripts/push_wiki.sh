#!/usr/bin/env bash
set -euo pipefail

# Helper script to publish local wiki/ pages to GitHub Wiki.
# Prerequisite (one-time on GitHub web UI):
#   Open your repo -> Wiki tab -> click "Create the first page" -> Save.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WIKI_SRC="$ROOT/wiki"
WIKI_REMOTE="${1:-https://github.com/TonuruRikkon/math-video-studio.wiki.git}"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo ">>> Cloning wiki repo: $WIKI_REMOTE"
git clone "$WIKI_REMOTE" "$TMP_DIR/wiki_repo"

echo ">>> Syncing markdown pages from $WIKI_SRC ..."
cp -f "$WIKI_SRC"/*.md "$TMP_DIR/wiki_repo/"

cd "$TMP_DIR/wiki_repo"
git add .
if git diff --cached --quiet; then
  echo "No wiki changes to push."
  exit 0
fi

git commit -m "Update Math Video Studio Wiki documentation and screenshots"
git push origin HEAD
echo ">>> Done! Wiki updated successfully."
