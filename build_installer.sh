#!/usr/bin/env bash
# Builds the Crim+ installer for the computer you run it on (Linux or macOS).
# Needs Python 3.9+ with venv (on Debian/Ubuntu also python3-tk if modules should be able to use tkinter).
# Output: dist/crimplus-<version>-<linux|macos>-<x86_64|arm64>.tar.gz
# PyInstaller can't cross-compile: build on Linux for Linux and on a Mac for macOS (Intel and Apple Silicon each need their own build).
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null || { echo "Python 3 wasn't found. Install it and run this again."; exit 1; }

case "$(uname -s)" in Linux) OS=linux ;; Darwin) OS=macos ;; *) echo "Use build_installer.bat on Windows."; exit 1 ;; esac
case "$(uname -m)" in x86_64|amd64) ARCH=x86_64 ;; arm64|aarch64) ARCH=arm64 ;; *) echo "Unsupported CPU $(uname -m)"; exit 1 ;; esac
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/CrimInterpreter.py | head -1)
NAME="crimplus-$VERSION-$OS-$ARCH"
echo; echo "===== Crim+ $VERSION installer build ($OS $ARCH) ====="; echo

echo "[1/5] Installing build tools (PyInstaller, pygame-ce, pydub) into build/venv..."
rm -rf build
mkdir -p build dist
"$PY" -m venv build/venv
# shellcheck disable=SC1091
. build/venv/bin/activate
python -m pip install --quiet --upgrade pip pyinstaller pygame-ce pydub
# pydub needs audioop, which Python removed in 3.13
if python -c "import sys; sys.exit(0 if sys.version_info >= (3, 13) else 1)"; then python -m pip install --quiet audioop-lts; fi

echo "[2/5] Packing the VS Code extension..."
python make_vsix.py

echo "[3/5] Building crim (this takes a few minutes)..."
python -m PyInstaller --noconfirm --clean --onedir --console --name crim \
  --distpath build/dist --workpath build/work --specpath build \
  --paths src --paths extension \
  --hidden-import rose --hidden-import check --hidden-import cobra_stdlib --hidden-import pygame --hidden-import pydub \
  src/crim_main.py

echo "[4/5] Quick test of crim..."
build/dist/crim/crim --version
build/dist/crim/crim rose list

echo "[5/5] Making $NAME.tar.gz ..."
STAGE="build/stage/$NAME"
mkdir -p "$STAGE/vscode"
cp -R build/dist/crim "$STAGE/crim"
cp installer/unix/rose installer/unix/install.sh installer/unix/uninstall.sh "$STAGE/"
cp registry.json "$STAGE/"
cp build/CrimPlus.vsix "$STAGE/vscode/"
cp -R extension/examples "$STAGE/examples"
cp installer/after-install.txt "$STAGE/after-install.txt"
chmod +x "$STAGE/rose" "$STAGE/install.sh" "$STAGE/uninstall.sh"
tar -C build/stage -czf "dist/$NAME.tar.gz" "$NAME"
cp get-crimplus.sh dist/get-crimplus.sh

echo; echo "Done! dist/$NAME.tar.gz"
echo "Install it with:  tar xzf dist/$NAME.tar.gz && ./$NAME/install.sh"
