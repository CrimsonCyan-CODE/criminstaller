#!/usr/bin/env python3
"""
rose - the package manager for Crim+

  rose download mathtools            install a module from the registry
  rose download path/or/url.rose     install a module from a .rose file or link
  rose update all                    update every installed module
  rose update mathtools              update just one module
  rose cm "script.crim"              (create module) turn a Crim+ script into a module
  rose cm -m "a.crim" "b.crim"       (create module) one module made of several files
  rose cm "tools.py"                 (CrimCobra) a module with Python in it: every plain function becomes an instruction
  rose cm -m "a.crim" "b.py"         Crim+ and Python files together
  rose list                          show installed modules
  rose remove mathtools              uninstall a module
  rose code webtools                 read the Python inside a module
  rose trust webtools                approve a module's Python (rose download asks you too)
  rose untrust webtools              take the approval back
(add --yes to download / update / trust to approve Python without being asked; only do that for modules you trust)

Use an installed module in a Crim+ program with:   use mathtools
(or several at once:  use mathtools, ui and colors)
(Installed with Crim+? `crim rose <command>` does the same thing as `rose <command>`.)
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

VERSION = "0.1"

# Where `rose download` and `rose update` look for modules: a JSON file shaped like
#   {"packages": {"mathtools": {"version": "1.0", "url": "https://.../mathtools.rose"}}}
# Change this line (or set the ROSE_REGISTRY environment variable) to use your own.
REGISTRY_URL = os.environ.get("ROSE_REGISTRY") or \
    "https://raw.githubusercontent.com/CrimsonCyan-CODE/Crim-PLUS/main/registry.json"

BUILTIN_MODULES = ("time", "display", "sound", "random")
NAME_RE = re.compile(r"^[A-Za-z_]\w*$")
BUNDLE_FORMAT = 1


class RoseError(Exception):
    pass


# ---------------------------------------------------------------- storage

def rose_home():
    return os.environ.get("ROSE_HOME") or os.path.join(os.path.expanduser("~"), ".rose")


def modules_dir():
    return os.path.join(rose_home(), "modules")


def module_path(name):
    return os.path.join(modules_dir(), name + ".rose")


def version_key(version):
    return tuple(int(n) for n in re.findall(r"\d+", str(version))) or (0,)


def check_bundle(bundle, where="module"):
    """Makes sure a .rose bundle has the right shape. Returns it."""
    if not isinstance(bundle, dict):
        raise RoseError(f"{where} isn't a rose module.")
    name = bundle.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise RoseError(f"{where} has a bad module name. Names use letters, numbers and _, starting with a letter.")
    if name in BUILTIN_MODULES:
        raise RoseError(f"'{name}' is a built-in Crim+ module, so a rose module can't use that name.")
    files = bundle.setdefault("files", [])
    python = bundle.get("python", [])
    if not isinstance(files, list) or not isinstance(python, list) or not (files or python):
        raise RoseError(f"{where} has no files in it.")
    for entry in files + python:
        if not (isinstance(entry, dict) and isinstance(entry.get("name"), str) and isinstance(entry.get("source"), str)):
            raise RoseError(f"{where} has a broken file entry.")
    if not python:
        bundle.pop("python", None)
    bundle.setdefault("version", "1.0")
    return bundle


def read_installed(name):
    try:
        with open(module_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def installed_names():
    folder = modules_dir()
    if not os.path.isdir(folder):
        return []
    return sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".rose"))


def write_bundle(bundle, path):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def install_bundle(bundle):
    write_bundle(bundle, module_path(bundle["name"]))


# ---------------------------------------------------------------- network

def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": f"rose/{VERSION}"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        raise RoseError(f"The server said {e.code} for {url}") from None
    except (urllib.error.URLError, OSError) as e:
        raise RoseError(f"Couldn't reach {url} ({getattr(e, 'reason', e)}). Check your internet connection.") from None


def fetch_json(url):
    try:
        return json.loads(fetch(url).decode("utf-8"))
    except ValueError:
        raise RoseError(f"{url} didn't contain valid JSON.") from None


def fetch_registry():
    data = fetch_json(REGISTRY_URL)
    packages = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, dict):
        raise RoseError("The registry isn't in the right format (it needs a \"packages\" section).")
    return packages


def download_bundle(url, expected_name=None):
    bundle = check_bundle(fetch_json(url), where=f"The module at {url}")
    if expected_name and bundle["name"] != expected_name:
        raise RoseError(f"Asked for '{expected_name}' but the file is a module called '{bundle['name']}'.")
    return bundle


# ---------------------------------------------------------------- CrimCobra (modules with Python files)

def cobra():
    """The interpreter module, which holds the Python-module helpers (summary, approval records)."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import CrimInterpreter as ci
        return ci
    except Exception:
        raise RoseError("Modules with Python in them need CrimInterpreter.py next to rose.py (or use: crim rose ...).") from None


def split_flags(args):
    yes = any(a in ("--yes", "-y") for a in args)
    return yes, [a for a in args if a not in ("--yes", "-y")]


def approve_python(bundle, assume_yes=False):
    """Before installing a module that carries Python: shows what is in it and asks. Remembers an approval. Returns True if approved."""
    files = bundle.get("python") or []
    if not files:
        return True
    ci = cobra()
    digest = ci.python_digest(files)
    if ci.python_trusted(bundle["name"], digest):
        return True
    print(f"\nThe module '{bundle['name']}' {bundle.get('version', '')} includes Python code (CrimCobra).")
    print(ci.COBRA_WARNING + "\n")
    print(ci.cobra_describe(ci.cobra_summary(files)) + "\n")
    if assume_yes:
        print("(approved because you used --yes)")
    elif not (sys.stdin and sys.stdin.isatty()):
        raise RoseError(f"'{bundle['name']}' needs your approval because it includes Python. Run this again in a terminal, or add --yes if you trust it.")
    else:
        while True:
            answer = input("Approve it? (yes / no / show): ").strip().lower()
            if answer in ("y", "yes"):
                break
            if answer in ("n", "no", ""):
                raise RoseError(f"Not approved, so '{bundle['name']}' was not installed.")
            if answer in ("s", "show"):
                print_python(files)
    ci.remember_trust(bundle["name"], digest)
    return True


def print_python(files):
    for entry in files:
        print(f"\n----- {entry['name']} -----")
        for i, text in enumerate(entry["source"].splitlines(), 1):
            print(f"{i:>4} | {text}")
    print()


def check_python_source(path, source):
    """Reads a Python file for a module without running it: syntax, the functions it gives, packages it needs."""
    try:
        ci = cobra()
    except RoseError:
        print("  (CrimInterpreter.py not found next to rose.py, so skipping the Python check)")
        return
    info = ci.cobra_summary([{"name": os.path.basename(path), "source": source}])[0]
    if info["error"]:
        raise RoseError(f"{os.path.basename(path)} has a mistake on {info['error']}, so I didn't make the module.")
    print(ci.cobra_describe([info]))
    if not info["functions"]:
        print(f"  Heads up: {os.path.basename(path)} has no plain functions, so it won't give Crim+ any instructions. "
              "(Functions starting with _ are kept private.)")
    if info["packages"]:
        print(f"  Heads up: {', '.join(info['packages'])} {'is' if len(info['packages']) == 1 else 'are'} not part of Python itself. "
              "Whoever uses this module must install it: python -m pip install --target "
              f"\"{os.path.join(ci.rose_home(), 'site-packages')}\" {' '.join(info['packages'])}")


# ---------------------------------------------------------------- commands

def cmd_download(args):
    assume_yes, args = split_flags(args)
    if not args:
        raise RoseError("Which module? Example: rose download mathtools")
    registry = None
    for target in args:
        if target.lower().endswith(".rose") and os.path.isfile(target):
            with open(target, encoding="utf-8") as f:
                try:
                    bundle = check_bundle(json.load(f), where=target)
                except ValueError:
                    raise RoseError(f"{target} isn't a rose module.") from None
        elif target.lower().startswith(("http://", "https://")):
            bundle = download_bundle(target)
        else:
            if not NAME_RE.match(target):
                raise RoseError(f"'{target}' isn't a module name, a .rose file, or a link.")
            if registry is None:
                registry = fetch_registry()
            if target not in registry:
                raise RoseError(f"The registry doesn't have a module called '{target}'.")
            bundle = download_bundle(registry[target]["url"], expected_name=target)
        approve_python(bundle, assume_yes)
        old = read_installed(bundle["name"])
        install_bundle(bundle)
        note = f" (was {old.get('version', '?')})" if old else ""
        print(f"Installed {bundle['name']} {bundle['version']}{note}.")
        print(f"  use it with:  use {bundle['name']}")


def cmd_update(args):
    assume_yes, args = split_flags(args)
    if not args:
        raise RoseError("Update what? Use: rose update all   or   rose update mathtools")
    names = installed_names() if args == ["all"] else args
    if not names:
        print("No modules installed yet.")
        return
    registry = fetch_registry()
    updated = 0
    for name in names:
        current = read_installed(name)
        if current is None:
            print(f"{name}: not installed (try: rose download {name})")
        elif name not in registry:
            print(f"{name}: not in the registry, skipping (made locally?)")
        elif version_key(registry[name].get("version", "0")) > version_key(current.get("version", "0")):
            bundle = download_bundle(registry[name]["url"], expected_name=name)
            try:
                approve_python(bundle, assume_yes)
            except RoseError as e:
                print(f"{name}: the new version has new Python code, so I left it alone. ({e})")
                continue
            install_bundle(bundle)
            print(f"{name}: updated {current.get('version', '?')} -> {bundle['version']}")
            updated += 1
        else:
            print(f"{name}: already up to date ({current.get('version', '?')})")
    print(f"Done. {updated} module(s) updated.")


def read_source(path):
    if not os.path.isfile(path):
        raise RoseError(f"I can't find the file {path!r}.")
    with open(path, encoding="utf-8") as f:
        return f.read()


def validate_source(path, source):
    """Checks a Crim+ file with the real interpreter, if it's sitting next to rose.py."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import CrimInterpreter as ci
    except Exception:
        print("  (CrimInterpreter.py not found next to rose.py, so skipping the syntax check)")
        return
    try:
        program = ci.parse_program(ci.load_lines(source))
    except ci.CrimError as e:
        raise RoseError(f"{os.path.basename(path)} has a problem, so I didn't make the module:\n  {e}") from None
    setup_kinds = getattr(ci, "MODULE_SETUP_KINDS", ("define", "uses"))
    loose = [s for s in program if s[0] not in setup_kinds]
    if loose:
        print(f"  Heads up: {os.path.basename(path)} has {len(loose)} statement(s) that do something when run (like say, loops or files). "
              "A module only sets things up (instructions, things like shapes and lists, variables, when/every handlers), so those will be ignored.")
    if not any(s[0] in ("define", "element", "set") for s in program):
        print(f"  Heads up: {os.path.basename(path)} doesn't contain any instructions, things or variables, so the module won't do anything.")


def cmd_cm(args):
    multiple, name, version, outdir, paths = False, None, "1.0", ".", []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-m":
            multiple = True
        elif a in ("--name", "--version", "-o"):
            if i + 1 >= len(args):
                raise RoseError(f"{a} needs a value after it.")
            value = args[i + 1]
            if a == "--name": name = value
            elif a == "--version": version = value
            else: outdir = value
            i += 1
        elif a.startswith("-") and len(a) > 1:
            raise RoseError(f"I don't know the option {a!r}.")
        else:
            paths.append(a)
        i += 1
    if not paths:
        raise RoseError('Which script? Example: rose cm "mathtools.crim"   or   rose cm "tools.py"   or   rose cm -m "a.crim" "b.py"')
    if not multiple and len(paths) > 1:
        raise RoseError("That's more than one file. Use -m for a module made of several files: rose cm -m \"a.crim\" \"b.crim\"")
    if not re.match(r"^\d+(\.\d+)*$", version):
        raise RoseError(f"Version {version!r} should look like 1.0 or 1.2.3")
    name = name or os.path.splitext(os.path.basename(paths[0]))[0]
    bundle = check_bundle({"name": name, "version": version, "files": [{"name": "x", "source": ""}]}, where="The module")
    files, python, seen = [], [], set()
    for path in paths:
        file_name = os.path.basename(path)
        if file_name in seen:
            raise RoseError(f"Two files are both called {file_name!r}. Rename one.")
        seen.add(file_name)
        source = read_source(path)
        print(f"Checking {file_name}...")
        if file_name.lower().endswith(".py"):
            check_python_source(path, source)
            python.append({"name": file_name, "source": source})
        else:
            validate_source(path, source)
            files.append({"name": file_name, "source": source})
    bundle = {"rose_format": 2 if python else BUNDLE_FORMAT, "name": name, "version": version, "files": files}
    if python:
        bundle["python"] = python
    out_path = os.path.join(outdir, name + ".rose")
    write_bundle(bundle, out_path)
    install_bundle(bundle)
    if python:
        ci = cobra()
        ci.remember_trust(name, ci.python_digest(python))
    total = len(files) + len(python)
    print(f"Created module '{name}' {version} from {total} file(s){' (' + str(len(python)) + ' of them Python)' if python else ''}.")
    if python:
        print("  It's your own Python, so it's approved on this computer. Anyone you share it with is asked to approve it first.")
    print(f"  saved to:     {os.path.abspath(out_path)}   (share this file)")
    print(f"  installed to: {module_path(name)}")
    print(f"  use it with:  use {name}")


def cmd_list(args):
    names = installed_names()
    if not names:
        print("No modules installed yet. Try: rose download <name>")
        return
    for name in names:
        bundle = read_installed(name) or {}
        count = len(bundle.get("files", [])) + len(bundle.get("python", []))
        tag = ""
        if bundle.get("python"):
            try:
                ci = cobra()
                approved = ci.python_trusted(name, ci.python_digest(bundle["python"]))
            except RoseError:
                approved = False
            tag = "  [Python: approved]" if approved else f"  [Python: NOT approved - rose trust {name}]"
        print(f"{name} {bundle.get('version', '?')}  ({count} file{'s' if count != 1 else ''}){tag}")


def cmd_remove(args):
    if not args:
        raise RoseError("Remove which module? Example: rose remove mathtools")
    for name in args:
        if not NAME_RE.match(name) or not os.path.isfile(module_path(name)):
            print(f"{name}: not installed.")
            continue
        os.remove(module_path(name))
        try:
            cobra().forget_trust(name)
        except RoseError:
            pass
        print(f"Removed {name}.")


def python_bundle(name):
    bundle = read_installed(name) if NAME_RE.match(name or "") else None
    if bundle is None:
        raise RoseError(f"'{name}' isn't installed.")
    if not bundle.get("python"):
        raise RoseError(f"'{name}' has no Python in it.")
    return bundle


def cmd_code(args):
    if not args:
        raise RoseError("Which module? Example: rose code webtools")
    for name in args:
        print_python(python_bundle(name)["python"])


def cmd_trust(args):
    assume_yes, args = split_flags(args)
    if not args:
        raise RoseError("Which module? Example: rose trust webtools")
    for name in args:
        approve_python(python_bundle(name), assume_yes)
        print(f"{name}: approved.")


def cmd_untrust(args):
    if not args:
        raise RoseError("Which module? Example: rose untrust webtools")
    for name in args:
        print(f"{name}: approval taken back." if cobra().forget_trust(name) else f"{name}: wasn't approved.")


HELP = __doc__.strip()

COMMANDS = {
    "download": cmd_download, "install": cmd_download,
    "update": cmd_update,
    "cm": cmd_cm,
    "list": cmd_list,
    "remove": cmd_remove, "uninstall": cmd_remove,
    "code": cmd_code, "trust": cmd_trust, "untrust": cmd_untrust,
}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(HELP)
        return 0
    if argv[0] in ("-v", "--version"):
        print(f"rose v{VERSION}")
        return 0
    command = COMMANDS.get(argv[0])
    if command is None:
        print(f"I don't know the command {argv[0]!r}.\n\n{HELP}", file=sys.stderr)
        return 1
    try:
        command(argv[1:])
    except RoseError as e:
        print(f"rose: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print()
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
