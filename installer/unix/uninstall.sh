#!/bin/sh
# Removes Crim+ (the files, the crim/rose links and the lines install.sh added to your shell startup file).
# Modules you downloaded with rose stay in ~/.rose.
set -eu
PREFIX=$(cd "$(dirname "$0")" && pwd)
BIN_DIR="${CRIM_BIN_DIR:-$HOME/.local/bin}"
# Only ever delete a folder that really is a Crim+ install.
[ -x "$PREFIX/crim" ] && [ -f "$PREFIX/registry.json" ] || { echo "This doesn't look like a Crim+ install folder ($PREFIX). Nothing removed." >&2; exit 1; }
for n in crim rose; do
  link="${BIN_DIR:?}/$n"
  if [ -h "$link" ] && [ "$(readlink "$link")" = "$PREFIX/$n" ]; then rm -f "$link"; fi
done
for RC in "$HOME/.zshrc" "$HOME/.bashrc" "$HOME/.bash_profile" "$HOME/.config/fish/config.fish"; do
  if [ -f "$RC" ] && grep -qF "# >>> Crim+ >>>" "$RC"; then
    tmp=$(mktemp)
    sed '/# >>> Crim+ >>>/,/# <<< Crim+ <<</d' "$RC" > "$tmp" && cat "$tmp" > "$RC"
    rm -f "$tmp"
    echo "Cleaned $RC"
  fi
done
cd "$HOME"
rm -rf "${PREFIX:?}"
echo "Crim+ removed."
