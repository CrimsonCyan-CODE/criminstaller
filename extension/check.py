"""Parse-only syntax check for Crim+ and CDSL level files (never runs the program).

Usage:  python check.py path/to/CrimInterpreter.py [cdsl]   < source text on stdin
        crim.exe --vscode-check [cdsl]                       (the same check, built into crim.exe)
Prints one line of JSON: {"errors": [{"line": N, "message": "..."}]}
or {"fatal": "..."} if the interpreter itself couldn't be loaded.
"""
import importlib.util
import json
import re
import sys


KEY_LINE = re.compile(r"^(?:-\s+)?[A-Za-z_][\w ]*?\s*:(?:\s|$)")
DATA_HEAD = re.compile(r"^info\s+of\s+(\w+)\s*:$", re.I)
DATA_END = re.compile(r"^end\s+(\w+)\s+info$", re.I)


def strip_comment(raw):
    q = False
    for i, ch in enumerate(raw):
        if ch == '"':
            q = not q
        elif ch == "#" and not q:
            return raw[:i]
    return raw


def looks_like_data(source):
    for raw in source.splitlines():
        t = strip_comment(raw).strip()
        if t and not DATA_HEAD.match(t) and (KEY_LINE.match(t) or t.startswith("- ") or t == "-"):
            return True
    return False


def check_data(source):
    """Light structural check for CDSL data blocks (nested keys, lists, values)."""
    errors, name, closed = [], None, False
    for n, raw in enumerate(source.splitlines(), 1):
        t = strip_comment(raw).strip()
        if not t:
            continue
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            errors.append({"line": n, "message": "Indent with spaces, not tabs."})
        if closed:
            errors.append({"line": n, "message": f"There is more after 'end {name} info'. One block per file, please."})
            break
        m = DATA_HEAD.match(t)
        if m:
            if name is not None:
                errors.append({"line": n, "message": f"A second 'info of ...' before '{name}' ended."})
            name = m.group(1)
            continue
        if name is None:
            errors.append({"line": n, "message": "A CDSL file starts with a line like 'info of settings:'."})
            break
        m = DATA_END.match(t)
        if m:
            if m.group(1).lower() != name.lower():
                errors.append({"line": n, "message": f"This closes '{m.group(1)}', but the open block is '{name}'. Use 'end {name} info'."})
            closed = True
            continue
        if t.count('"') % 2:
            errors.append({"line": n, "message": "This line has an opening quote that never closes."})
        outside = re.sub(r'"[^"]*"', "", t)
        if outside.count("[") != outside.count("]"):
            errors.append({"line": n, "message": "The [ ] brackets on this line don't match."})
        if not (KEY_LINE.match(t) or t == "-" or t.startswith("- ")):
            errors.append({"line": n, "message": f"I don't understand {t!r}. Use 'key: value', 'key:' (then indented lines), or '- item'."})
    if name is None:
        errors.append({"line": 1, "message": "I found no 'info of ...:' line."})
    elif not closed:
        errors.append({"line": 1, "message": f"'{name}' never ends. Finish it with 'end {name} info'."})
    return errors


def main(argv=None, mod=None):
    """argv: [interpreter_path, "cdsl"?] normally; just ["cdsl"?] when `mod` (the loaded interpreter) is given."""
    argv = sys.argv[1:] if argv is None else argv
    interp_path = argv[0] if mod is None and argv else None
    flags = argv if mod is not None else argv[1:]
    cdsl = "cdsl" in flags
    source = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        if mod is None:
            spec = importlib.util.spec_from_file_location("crim_interpreter", interp_path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules["crim_interpreter"] = mod
            spec.loader.exec_module(mod)
        parse_program, load_lines = mod.parse_program, mod.load_lines
        parse_cdsl = getattr(mod, "parse_cdsl", None)
    except BaseException as e:  # noqa: BLE001
        print(json.dumps({"fatal": f"Couldn't load the interpreter: {e}"}))
        return
    if cdsl and looks_like_data(source) and getattr(mod, "parse_cdsl_data", None) is None:
        # older interpreter: it can't read data files, so use the built-in structure check
        print(json.dumps({"errors": check_data(source)}))
        return
    if cdsl and parse_cdsl is None:
        print(json.dumps({"fatal": "This interpreter is too old for CDSL level files (needs v0.23 or newer)."}))
        return

    errors = []
    try:
        if cdsl:
            parse_cdsl(source, "level")
        else:
            parse_program(load_lines(source))
    except mod.CrimError as e:
        text = str(e)
        m = re.match(r"Line (\d+):\s*(.*)", text, re.S)
        if not m:
            m = re.match(r"[^\n]*?, line (\d+):\s*(.*)", text, re.S)
        if m:
            errors.append({"line": int(m.group(1)), "message": m.group(2).strip()})
        else:
            errors.append({"line": 1, "message": text})
    except RecursionError:
        errors.append({"line": 1, "message": "Something in this program nests too deeply."})
    except Exception as e:  # noqa: BLE001
        errors.append({"line": 1, "message": f"Unexpected parser problem: {e}"})
    print(json.dumps({"errors": errors}))


if __name__ == "__main__":
    main()
