#!/usr/bin/env bash
# Add the alias vibe-sandbox to ~/.bashrc, pointing at this repository's launcher.
# Idempotent: an existing vibe-sandbox alias is replaced, never duplicated.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
BASHRC="$HOME/.bashrc"
LINE="alias vibe-sandbox='$SCRIPT_DIR/vibe-sandbox.sh'"

touch "$BASHRC"
if grep -qxF "$LINE" "$BASHRC"; then
  echo "install: alias vibe-sandbox already in $BASHRC"
  exit 0
fi
if grep -q '^alias vibe-sandbox=' "$BASHRC"; then
  # Drop the old line and append the new one, through a temporary file (sed -i differs across platforms).
  tmp="$(mktemp)"
  grep -v '^alias vibe-sandbox=' "$BASHRC" > "$tmp" || true
  printf '%s\n' "$LINE" >> "$tmp"
  cat "$tmp" > "$BASHRC"
  rm -f "$tmp"
  echo "install: alias vibe-sandbox updated in $BASHRC"
else
  printf '%s\n' "$LINE" >> "$BASHRC"
  echo "install: alias vibe-sandbox added to $BASHRC"
fi
echo "install: run 'source $BASHRC' or open a new shell"
