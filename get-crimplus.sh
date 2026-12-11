#!/bin/sh
# One-line installer for Linux and macOS:
#   curl -fsSL https://github.com/CrimsonCyan-CODE/criminstaller/releases/latest/download/get-crimplus.sh | sh
# Downloads the right build for this computer from GitHub Releases and runs its install.sh.
# Options: CRIM_VERSION=1.6.0 (default: latest)   CRIM_REPO=owner/repo   any extra arguments go to install.sh
set -eu
REPO="${CRIM_REPO:-CrimsonCyan-CODE/Crim-PLUS}"

case "$(uname -s)" in Linux) OS=linux ;; Darwin) OS=macos ;; *) echo "Unsupported system: $(uname -s)" >&2; exit 1 ;; esac
case "$(uname -m)" in x86_64|amd64) ARCH=x86_64 ;; arm64|aarch64) ARCH=arm64 ;; *) echo "Unsupported CPU: $(uname -m)" >&2; exit 1 ;; esac

VERSION="${CRIM_VERSION:-}"
if [ -z "$VERSION" ]; then
  url=$(curl -fsSL -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest")
  VERSION=${url##*/}; VERSION=${VERSION#v}
fi
NAME="crimplus-$VERSION-$OS-$ARCH"
TMP=$(mktemp -d)
trap 'rm -rf "${TMP:?}"' EXIT
echo "Downloading $NAME ..."
curl -fSL "https://github.com/$REPO/releases/download/v$VERSION/$NAME.tar.gz" -o "$TMP/crim.tar.gz"
tar -xzf "$TMP/crim.tar.gz" -C "$TMP"
"$TMP/$NAME/install.sh" "$@"
