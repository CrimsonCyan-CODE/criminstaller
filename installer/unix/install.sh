#!/bin/sh
# Crim+ installer for Linux and macOS. Run from inside the unpacked download:   ./install.sh
# No admin needed: everything goes in your home folder.
#
#   ./install.sh                  install to ~/.local/share/crimplus, link crim and rose into ~/.local/bin
#   ./install.sh --prefix DIR     install somewhere else (DIR/crim, DIR/rose, ...)
#   ./install.sh --no-path        don't touch your shell startup file
#   ./install.sh --no-vscode      don't install the VS Code extension
set -eu

PREFIX="${CRIM_PREFIX:-$HOME/.local/share/crimplus}"
BIN_DIR="${CRIM_BIN_DIR:-$HOME/.local/bin}"
DO_PATH=1
DO_VSCODE=1
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift ;;
    --no-path) DO_PATH=0 ;;
    --no-vscode) DO_VSCODE=0 ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done

HERE=$(cd "$(dirname "$0")" && pwd)
[ -x "$HERE/crim/crim" ] || { echo "Can't find crim/crim next to install.sh. Run this from the unpacked download." >&2; exit 1; }

# This script replaces whatever is in PREFIX, so refuse anything that could be a real folder of yours.
case "$PREFIX" in
  ""|/|"$HOME"|"$HOME/"|/usr|/usr/local|/opt|/bin|/etc|/var) echo "Refusing to install into '$PREFIX'. Pick a dedicated folder, e.g. --prefix \$HOME/crimplus" >&2; exit 1 ;;
esac

echo "Installing Crim+ to $PREFIX"
rm -rf "${PREFIX:?}"
mkdir -p "$PREFIX" "$BIN_DIR"
cp -R "$HERE/crim/." "$PREFIX/"
cp "$HERE/rose" "$PREFIX/rose"
cp "$HERE/registry.json" "$PREFIX/registry.json"
cp "$HERE/uninstall.sh" "$PREFIX/uninstall.sh"
cp -R "$HERE/examples" "$PREFIX/examples"
mkdir -p "$PREFIX/vscode" && cp "$HERE/vscode/CrimPlus.vsix" "$PREFIX/vscode/"
chmod +x "$PREFIX/crim" "$PREFIX/rose" "$PREFIX/uninstall.sh"

# macOS: a download from a browser is "quarantined", which makes Gatekeeper block the unsigned binary.
if [ "$(uname -s)" = "Darwin" ]; then
  xattr -dr com.apple.quarantine "$PREFIX" 2>/dev/null || true
fi

ln -sf "$PREFIX/crim" "$BIN_DIR/crim"
ln -sf "$PREFIX/rose" "$BIN_DIR/rose"
echo "Linked crim and rose into $BIN_DIR"

# ---------------------------------------------------------------- PATH and CRIM_HOME
MARK="# >>> Crim+ >>>"
MARK_END="# <<< Crim+ <<<"
if [ "$DO_PATH" = 1 ]; then
  case "${SHELL:-}" in
    */zsh)  RC="$HOME/.zshrc" ;;
    */fish) RC="$HOME/.config/fish/config.fish" ;;
    *)      if [ "$(uname -s)" = "Darwin" ]; then RC="$HOME/.bash_profile"; else RC="$HOME/.bashrc"; fi ;;
  esac
  if [ -f "$RC" ] && grep -qF "$MARK" "$RC"; then
    echo "Your shell startup file ($RC) already has the Crim+ lines."
  else
    mkdir -p "$(dirname "$RC")"
    {
      echo ""
      echo "$MARK"
      case "$RC" in
        *config.fish)
          echo "set -gx CRIM_HOME \"$PREFIX\""
          echo "fish_add_path \"$BIN_DIR\"" ;;
        *)
          echo "export CRIM_HOME=\"$PREFIX\""
          echo "case \":\$PATH:\" in *\":$BIN_DIR:\"*) ;; *) export PATH=\"$BIN_DIR:\$PATH\" ;; esac" ;;
      esac
      echo "$MARK_END"
    } >> "$RC"
    echo "Added Crim+ to $RC (open a NEW terminal for it to take effect)."
  fi
fi

# ---------------------------------------------------------------- VS Code
if [ "$DO_VSCODE" = 1 ]; then
  FOUND=""
  for c in code code-insiders codium \
           "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code" \
           "/Applications/Visual Studio Code - Insiders.app/Contents/Resources/app/bin/code-insiders" \
           "/Applications/VSCodium.app/Contents/Resources/app/bin/codium"; do
    if command -v "$c" >/dev/null 2>&1 || [ -x "$c" ]; then
      if "$c" --install-extension "$PREFIX/vscode/CrimPlus.vsix" --force >/dev/null 2>&1; then
        echo "Installed the Crim+ extension into $(basename "$c")"
      else
        echo "Couldn't add the extension to $(basename "$c"). Do it by hand: Extensions panel > ... > Install from VSIX > $PREFIX/vscode/CrimPlus.vsix"
      fi
      FOUND=1
    fi
  done
  [ -n "$FOUND" ] || echo "VS Code not found, skipped the extension (file: $PREFIX/vscode/CrimPlus.vsix)."
fi

echo ""
"$PREFIX/crim" --version || true
echo ""
sed 's#"C:\\path\\to\\program.crim"#"~/program.crim"#' "$HERE/after-install.txt"
