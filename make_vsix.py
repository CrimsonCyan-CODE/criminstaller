#!/usr/bin/env python3
"""Packs the extension/ folder into a .vsix (a .vsix is just a zip with a specific layout).

  python make_vsix.py                 -> build/CrimPlus.vsix
  python make_vsix.py out/path.vsix   -> that path
"""
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP = {"__pycache__", ".git", "node_modules"}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "build", "CrimPlus.vsix")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    ext_dir = os.path.join(HERE, "extension")
    meta_dir = os.path.join(HERE, "vsix-meta")
    with open(os.path.join(ext_dir, "package.json"), encoding="utf-8") as f:
        version = json.load(f)["version"]
    with open(os.path.join(meta_dir, "extension.vsixmanifest"), encoding="utf-8") as f:
        manifest = f.read()
    manifest = re.sub(r'(<Identity [^>]*Version=")[^"]*(")', lambda m: m.group(1) + version + m.group(2), manifest, count=1)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        with open(os.path.join(meta_dir, "[Content_Types].xml"), "rb") as f:
            z.writestr("[Content_Types].xml", f.read())
        z.writestr("extension.vsixmanifest", manifest)
        count = 0
        for root, dirs, files in os.walk(ext_dir):
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            for name in sorted(files):
                full = os.path.join(root, name)
                rel = os.path.relpath(full, ext_dir).replace(os.sep, "/")
                z.write(full, "extension/" + rel)
                count += 1
    print(f"Built {out}  (extension v{version}, {count} files)")


if __name__ == "__main__":
    main()
