# CrimCobra - rose modules with Python in them

Crim+ is deliberately small. CrimCobra lets a rose module carry **Python files**, so a module can do things Crim+ can't:
use the internet, list folders, ask the computer about itself, do heavy maths - anything Python can do.
Every plain function in the module's Python becomes a Crim+ **instruction**.

```
use webtools, filetools and systemtools
set page to fetch_text with "https://example.com"
set names to list_files with "exercises"
say os_name
```

## Making one

Write a Python file. Every function that doesn't start with `_` becomes an instruction with the same name:

```python
# mathplus.py
import math

def hypot(a, b):                  # use it:  set h to hypot with 3 and 4
    return math.sqrt(a * a + b * b)

def pi_digits(places=3):          # an input with a default can be left out:  say pi_digits
    return round(math.pi, int(places))

def total(*numbers):              # any number of inputs:  say total with 1 and 2 and 3
    return sum(numbers)

def _helper():                    # starts with _ : private, not an instruction
    ...
```

Then turn it into a module:

```
rose cm "mathplus.py"                       a module made of Python only
rose cm -m "tools.crim" "helpers.py"        Crim+ and Python files together (they can call each other)
```

`rose cm` reads the Python without running it, lists the instructions you get, and warns you about packages that
aren't part of Python. It approves the module on your computer, because it's your own code. Share the `.rose` file as usual.

## What crosses between Crim+ and Python

| Crim+ gives Python | Python gives back to Crim+ |
|---|---|
| numbers, text, lists, records (dictionaries) | numbers, text, lists (tuples and sets become lists), dictionaries (become records: `name of data`) |
| | `True` / `False` become `1` / `0` |
| | `None` means "no value": fine as a line, an error if you try to use it as a value |
| | anything else (an object, a file...) is an error - turn it into numbers or text first |

Inputs are copies, so changing a list inside Python never changes the Crim+ variable.

## The `crimcobra` helper (optional)

`import crimcobra` inside your Python file gives you:

| | |
|---|---|
| `crimcobra.error("message")` | stops the program with a friendly Crim+ error that shows the line of Crim+ that called you |
| `crimcobra.say(a, b, ...)` | prints like the `say` statement |
| `crimcobra.ask("question")` | asks the person a question and returns their answer |
| `crimcobra.get("name", default)` / `crimcobra.set("name", value)` | read / write a Crim+ variable |
| `crimcobra.call("instruction", args...)` | call any instruction (Crim+ or Python) |
| `crimcobra.path("file.txt")` / `crimcobra.path("file.txt", write=True)` | a full path that is guaranteed to stay inside the program's folder (or save folder) - the same safety rule as Crim+'s file statements |
| `crimcobra.program_folder()` / `crimcobra.save_folder()` | those folders |
| `crimcobra.version` | the Crim+ version |

If your Python raises an error, Crim+ stops with a message that names the module, the function, the Python file and its line.

## Trust: Python can do anything

A Crim+ module can only do what the language allows. **A Python module can do anything on the computer** - read or delete
files, use the internet, run programs. So Python is never run until the person has approved it:

- `rose download webtools` shows what's in the module and asks (`yes` / `no` / `show` to read the code first).
  Not in a terminal? Add `--yes` only for modules you trust.
- If a program uses a Python module you haven't approved, Crim+ asks at the `use` line (in a terminal), or stops and tells you what to do.
- The approval is tied to the **exact code**. If a module is updated and its Python changes, you're asked again
  (`rose update all` leaves such updates alone until you approve them).
- `rose list` shows `[Python: approved]` or `[Python: NOT approved]`. `rose code name` prints the Python. `rose trust name` /
  `rose untrust name` give and take back approval. Approvals live in `~/.rose/trusted.json`.
- `CRIM_ALLOW_PYTHON=1` skips the question (for automated tests). Don't leave it on.

## Packages that aren't part of Python

A module can use Python's standard library anywhere (`urllib`, `json`, `sqlite3`, `statistics`, `tkinter`...).
Other packages (like `requests`) have to be installed where Crim+ can see them:

```
python -m pip install --target "%USERPROFILE%\.rose\site-packages" requests
```

The Crim+ installer's `crim.exe` bundles the common standard library (see `src/cobra_stdlib.py`, add a line there for one that's
missing) and reads `~/.rose/site-packages`, so pure-Python packages work there too.

## Good to know

- The Python runs inside the interpreter, so a Python function that never finishes freezes the program (and the interpreter has no time limit for it). Put time limits on anything that waits (`webtools` does).
- Python modules aren't available in the web (HTML) version, and a standalone game built with the Share menu asks for approval in a console window.
- `run file` starts a separate copy of Crim+; it shares your approvals.
- Names are shared: a Python function can't have the same name as an instruction you or another module already made (you get a clear message).

## Examples (`cobra-examples/`)

- `filetools.py` - `list_files`, `folder_exists`, `file_size`, `copy_file`, `move_file`, `delete_folder`, `file_extension` (kept inside the program's folder)
- `webtools.py` - `fetch_text`, `fetch_json`, `url_encode` (http/https only, time limit, 5 MB cap)
- `systemtools.py` - `os_name`, `today`, `now`, `cpu_count`, `env_var`, `open_web_page`, `beep`...

Build one: `rose cm cobra-examples/webtools.py`
