#!/usr/bin/env python3
"""Crim+ share tool: turn a .crim program into something you can send to friends.

  python crim_build.py web  game.crim                 -> game.html          (opens in any browser, nothing to install)
  python crim_build.py zip  game.crim                 -> game-share.zip     (friend needs Python; has a double-click play.bat)
  python crim_build.py game game.crim --name "My Game" -> dist/My Game.exe  (friend needs nothing; build on Windows for a Windows .exe)
  python crim_build.py exe                            -> dist/crim.exe      (the Crim+ interpreter itself, to run any .crim)

Every command accepts --interpreter path/to/CrimInterpreter.py (default: next to the .crim file, or next to this tool).
"""
import argparse
import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {"__pycache__", "build", "dist", "node_modules", ".git", ".vscode", ".idea"}
SKIP_SUFFIXES = (".zip", ".exe", ".pyc", ".html", ".spec")

LAUNCHER = '''import os
import sys


def _resource_dir():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def _save_dir(name):
    root = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    path = os.path.join(root, "CrimGames", name)
    os.makedirs(path, exist_ok=True)
    return path


GAME_FILE = os.path.join(_resource_dir(), "game", {game_file!r})
os.environ.setdefault("CRIM_SAVE_DIR", _save_dir({save_name!r}))

import CrimInterpreter

sys.argv = [sys.argv[0], GAME_FILE]
try:
    CrimInterpreter.main()
finally:
    # keep a double-clicked console window open so the player can read the last lines
    try:
        if getattr(sys, "frozen", False) and sys.stdin and sys.stdin.isatty():
            input("\\nPress Enter to close...")
    except (EOFError, OSError):
        pass
'''


def default_icon(given):
    if given:
        return os.path.abspath(given)
    logo = os.path.join(HERE, "crim-logo.ico")
    return logo if os.path.isfile(logo) else None


def die(message, code=1):
    print(f"\n{message}", file=sys.stderr)
    sys.exit(code)


def find_interpreter(given, game_path=None):
    candidates = []
    if given:
        candidates.append(given)
    if game_path:
        folder = os.path.dirname(os.path.abspath(game_path))
        candidates += [os.path.join(folder, "CrimInterpreter.py"), os.path.join(folder, "crim.py")]
    candidates += [os.path.join(HERE, "CrimInterpreter.py"), os.path.join(HERE, "..", "CrimInterpreter.py")]
    for c in candidates:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    die("I can't find CrimInterpreter.py. Pass it with --interpreter path\\\\to\\\\CrimInterpreter.py")


USE_LINE = re.compile(r"^\s*(?:this script uses:\s*|use\s+)(\w+(?:\s*(?:,\s*and\s+|,|\s+and\s+)\s*\w+)*)\s*$")
USE_SPLIT = re.compile(r"\s*(?:,\s*and\s+|,|\s+and\s+)\s*")
BUILTIN_MODULES = {"display", "sound", "time", "random"}


def modules_used(source):
    """Module names used by 'use a, b and c' / 'this script uses: a' lines."""
    names = set()
    for line in source.splitlines():
        m = USE_LINE.match(line)
        if m:
            names.update(USE_SPLIT.split(m.group(1)))
    return names


def find_rose_module(name, root):
    home = os.environ.get("ROSE_HOME") or os.path.join(os.path.expanduser("~"), ".rose")
    for folder in (os.path.join(root, "crim_modules"), os.path.join(home, "modules")):
        path = os.path.join(folder, name + ".rose")
        if os.path.isfile(path):
            return path
    return None


def module_closure(source, root):
    """(built-in modules used, {rose module name: .rose path}) for a program, following modules that use other modules."""
    builtin, rose, todo = set(), {}, list(modules_used(source))
    while todo:
        name = todo.pop()
        if name in BUILTIN_MODULES:
            builtin.add(name)
        elif name not in rose:
            path = find_rose_module(name, root)
            if not path:
                continue
            rose[name] = path
            try:
                with open(path, encoding="utf-8") as f:
                    for entry in json.load(f)["files"]:
                        todo.extend(modules_used(entry["source"]))
            except (OSError, ValueError, KeyError, TypeError):
                pass
    return builtin, rose


def python_modules(rose):
    """{module: [python files]} for the rose modules that carry Python (CrimCobra)."""
    out = {}
    for name, path in rose.items():
        try:
            with open(path, encoding="utf-8") as f:
                files = json.load(f).get("python") or []
        except (OSError, ValueError, AttributeError):
            continue
        if files:
            out[name] = files
    return out


def python_imports(modules):
    """(every package the modules' Python imports, the ones that are not part of Python itself)."""
    stdlib = getattr(sys, "stdlib_module_names", set())
    found = set()
    for files in modules.values():
        for entry in files:
            try:
                tree = ast.parse(entry["source"])
            except (SyntaxError, KeyError, TypeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    found.update(a.name.split(".")[0] for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    found.add(node.module.split(".")[0])
    found.discard("crimcobra")
    return found, sorted(n for n in found if n not in stdlib)


def project_files(game_path, exclude=None):
    """Every file in the game's folder that belongs in a shared copy (images, sounds, data...),
    plus the rose modules the game uses (so they travel with it)."""
    root = os.path.dirname(os.path.abspath(game_path))
    exclude = os.path.realpath(exclude) if exclude else None
    out = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            if name.startswith(".") or name.lower().endswith(SKIP_SUFFIXES):
                continue
            full = os.path.join(folder, name)
            if exclude and os.path.realpath(full) == exclude:
                continue
            out.append((full, os.path.relpath(full, root)))
    try:
        _builtin, rose = module_closure(read_source(game_path), root)
    except OSError:
        rose = {}
    have = {rel.replace(os.sep, "/") for _full, rel in out}
    for name, path in sorted(rose.items()):
        rel = f"crim_modules/{name}.rose"
        if rel not in have:
            out.append((path, rel))
    return root, out


def read_source(game_path):
    with open(game_path, encoding="utf-8") as f:
        return f.read()


def check_program(interpreter, game_path):
    """Refuse to package a program that has syntax mistakes."""
    result = subprocess.run([sys.executable, interpreter, "--check", game_path], capture_output=True, text=True)
    if result.returncode != 0:
        die("This program has a mistake, so I won't package it yet:\n  " + (result.stderr or result.stdout).strip())


# ------------------------------------------------------------------ web
def cmd_web(args):
    interp = find_interpreter(args.interpreter, args.game)
    out = args.output or os.path.splitext(args.game)[0] + ".html"
    result = subprocess.run([sys.executable, interp, "--convert", args.game, out], text=True)
    if result.returncode != 0:
        die("The web export failed (see the message above).")
    print(f"\nDone: {out}\nSend that one file. It opens in any browser, with nothing to install.")


# ------------------------------------------------------------------ zip
def cmd_zip(args):
    interp = find_interpreter(args.interpreter, args.game)
    check_program(interp, args.game)
    root, files = project_files(args.game, interp)
    main_name = os.path.basename(args.game)
    base = os.path.splitext(main_name)[0]
    out = args.output or os.path.join(root, f"{base}-share.zip")
    source = read_source(args.game)
    used, _rose = module_closure(source, root)
    py_mods = python_modules(_rose)
    needs = []
    if used & {"display", "sound"}:
        needs.append("pygame")
    if "sound" in used:
        needs.append("pydub")
    needs += [n for n in python_imports(py_mods)[1] if n not in needs]
    pip_line = f"  python -m pip install {' '.join(needs)}\n" if needs else ""
    readme = (
        f"{base} (made with Crim+)\n\n"
        "To play:\n"
        "  1. Install Python 3 from python.org (tick 'Add Python to PATH').\n"
        + (f"  2. Open a terminal in this folder and run:\n{pip_line}" if pip_line else "")
        + f"  {'3' if pip_line else '2'}. Double-click play.bat (Windows) or run ./play.sh (Mac/Linux).\n"
        + (f"\nThis game uses modules with Python code in them ({', '.join(sorted(py_mods))}). The first time you run it, it asks whether to allow that code.\n"
           "Python code can do anything on your computer, so only say yes if you trust where you got this game.\n" if py_mods else "")
    )
    bat = (
        "@echo off\r\ncd /d \"%~dp0\"\r\n"
        "where python >nul 2>nul || (echo Python isn't installed. See README.txt & pause & exit /b 1)\r\n"
        f"python CrimInterpreter.py \"{main_name}\"\r\npause\r\n"
    )
    sh = f"#!/bin/sh\ncd \"$(dirname \"$0\")\"\npython3 CrimInterpreter.py \"{main_name}\"\n"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for full, rel in files:
            z.write(full, f"{base}/{rel}")
        z.write(interp, f"{base}/CrimInterpreter.py")
        z.writestr(f"{base}/README.txt", readme)
        z.writestr(f"{base}/play.bat", bat)
        info = zipfile.ZipInfo(f"{base}/play.sh")
        info.external_attr = 0o755 << 16
        z.writestr(info, sh)
    print(f"\nDone: {out}\nSend that zip. Your friend unzips it and double-clicks play.bat (they need Python installed).")


# ------------------------------------------------------------------ exe
def pyinstaller_ready():
    return importlib.util.find_spec("PyInstaller") is not None


def hidden_imports(extra=()):
    flags = []
    for mod in sorted(extra):
        flags += ["--hidden-import", mod]
    for mod in ("pygame", "pydub", "tzdata"):
        if importlib.util.find_spec(mod) is not None:
            flags += ["--hidden-import", mod]
    if importlib.util.find_spec("tzdata") is not None:
        flags += ["--collect-data", "tzdata"]
    return flags


def run_pyinstaller(cmd, dry_run):
    print("\nPyInstaller command:\n  " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    if dry_run:
        print("\n(dry run: not building)")
        return True
    if not pyinstaller_ready():
        die("PyInstaller isn't installed yet. Run this once, then try again:\n  python -m pip install pyinstaller")
    return subprocess.run(cmd).returncode == 0


def cmd_game(args):
    interp = find_interpreter(args.interpreter, args.game)
    check_program(interp, args.game)
    root, files = project_files(args.game, interp)
    main_name = os.path.basename(args.game)
    name = args.name or os.path.splitext(main_name)[0]
    safe = re.sub(r"[^\w\- ]", "", name).strip() or "CrimGame"
    work = tempfile.mkdtemp(prefix="crimbuild_")
    game_dir = os.path.join(work, "game")
    for full, rel in files:
        target = os.path.join(game_dir, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(full, target)
    shutil.copy2(interp, os.path.join(work, "CrimInterpreter.py"))
    with open(os.path.join(work, "launcher.py"), "w", encoding="utf-8") as f:
        f.write(LAUNCHER.format(game_file=main_name, save_name=safe))
    dist = os.path.abspath(args.output or os.path.join(root, "dist"))
    py_mods = python_modules(module_closure(read_source(args.game), root)[1])
    if py_mods and args.windowed:
        print("Heads up: this game uses modules with Python in them, which ask for approval in a console window, so the console stays.")
        args.windowed = False
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--name", safe,
           "--add-data", f"{game_dir}{os.pathsep}game", "--distpath", dist,
           "--workpath", os.path.join(work, "build"), "--specpath", work,
           "--windowed" if args.windowed else "--console"]
    icon = default_icon(args.icon)
    if icon:
        cmd += ["--icon", icon]
    cmd += hidden_imports(python_imports(py_mods)[0])
    cmd.append(os.path.join(work, "launcher.py"))
    if not run_pyinstaller(cmd, args.dry_run):
        die("The build failed (see the PyInstaller messages above).")
    if not args.dry_run:
        exe = os.path.join(dist, safe + (".exe" if os.name == "nt" else ""))
        print(f"\nDone: {exe}\nSend that file. Your friend doesn't need Python.\n"
              f"Note: this build is for the system you built it on ({'Windows' if os.name == 'nt' else sys.platform}).\n"
              "Saved files (write/add to file) go to %APPDATA%\\CrimGames\\" + safe + ".")
    else:
        print(f"\nStaging folder (kept for inspection): {work}")
        for folder, _dirs, names in os.walk(work):
            for n in names:
                print("  " + os.path.relpath(os.path.join(folder, n), work))


def cmd_exe(args):
    interp = find_interpreter(args.interpreter)
    work = tempfile.mkdtemp(prefix="crimbuild_")
    dist = os.path.abspath(args.output or "dist")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--name", "crim", "--console",
           "--distpath", dist, "--workpath", os.path.join(work, "build"), "--specpath", work]
    icon = default_icon(args.icon)
    if icon:
        cmd += ["--icon", icon]
    cmd += hidden_imports()
    cmd.append(interp)
    if not run_pyinstaller(cmd, args.dry_run):
        die("The build failed (see the PyInstaller messages above).")
    if not args.dry_run:
        print(f"\nDone: {os.path.join(dist, 'crim.exe' if os.name == 'nt' else 'crim')}\n"
              "Run any program with:  crim game.crim")


def main():
    p = argparse.ArgumentParser(description="Package Crim+ programs so other people can run them.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn, needs_game in (("web", cmd_web, True), ("zip", cmd_zip, True), ("game", cmd_game, True), ("exe", cmd_exe, False)):
        s = sub.add_parser(name)
        if needs_game:
            s.add_argument("game", help="your .crim file")
        s.add_argument("--interpreter", help="path to CrimInterpreter.py")
        s.add_argument("-o", "--output", help="output file (web/zip) or folder (game/exe)")
        if name in ("game", "exe"):
            s.add_argument("--icon", help=".ico file for the .exe")
            s.add_argument("--dry-run", action="store_true", help="show what would be built without building")
        if name == "game":
            s.add_argument("--name", help="name of the program (default: the file name)")
            s.add_argument("--windowed", action="store_true", help="no console window (for games that only use the display)")
        s.set_defaults(fn=fn)
    args = p.parse_args()
    if getattr(args, "game", None) and not os.path.isfile(args.game):
        die(f"I can't find {args.game!r}.")
    args.fn(args)


if __name__ == "__main__":
    main()
