# Crim+ installer kit

Builds the Crim+ installers: `CrimPlus-Setup-1.6.0.exe` on Windows, and `crimplus-1.6.0-<linux|macos>-<x86_64|arm64>.tar.gz`
on Linux and macOS. Each puts `crim` (the interpreter, no Python needed), the `rose` package manager, a starter
`registry.json`, the examples, and (if VS Code is found) the Crim+ VS Code extension on a person's computer.

## Build it on Linux or macOS
PyInstaller can't cross-compile, so build on the OS you're targeting (Intel and Apple Silicon Macs each need their own build).
1. Install Python 3.9+ (with `venv`; on Debian/Ubuntu also `python3-tk` if modules should be able to use tkinter).
2. Run `./build_installer.sh`. It makes a virtualenv, packs the extension, builds `crim` with PyInstaller, smoke-tests it, and writes `dist/crimplus-<version>-<os>-<cpu>.tar.gz`.
3. To try it: `tar xzf dist/crimplus-*.tar.gz && ./crimplus-*/install.sh`

Installs to `~/.local/share/crimplus` (no admin), links `crim` and `rose` into `~/.local/bin`, adds a marked block to your
shell startup file (PATH + `CRIM_HOME`; `--no-path` skips it), and installs the VS Code extension if `code` is found (`--no-vscode` skips).
Uninstall with `~/.local/share/crimplus/uninstall.sh`.

**Build everything automatically:** `.github/workflows/release.yml` builds Windows, Linux (x86_64 + arm64) and macOS (Apple Silicon + Intel)
when you push a tag like `v1.6.0`, and attaches the files to a GitHub Release. `get-crimplus.sh` is the one-line installer
(`curl -fsSL .../get-crimplus.sh | sh`); set `CRIM_REPO` inside it if your repo isn't `CrimsonCyan-CODE/Crim-PLUS`.

**macOS note:** the binaries aren't notarized. `install.sh` removes the download quarantine flag, so it works. Double-clicking a raw
download would be blocked by Gatekeeper until you sign and notarize (Apple Developer account, `codesign` + `notarytool`).

## Build it on Windows
1. Install Python 3 (python.org, tick "Add Python to PATH").
2. Install Inno Setup 6.3 or newer (https://jrsoftware.org/isdl.php).
3. Double-click `build_installer.bat`. It packs the extension, builds crim.exe with PyInstaller,
   smoke-tests it, then compiles the installer into `dist\`.

## What the installer does
- Installs to `%LOCALAPPDATA%\Programs\CrimPlus` (no admin needed).
- Optional: adds that folder to your PATH, so `crim` and `rose` work in any new terminal.
- Optional (only shown if VS Code / Insiders / VSCodium is found): installs `CrimPlus.vsix`.
- Sets `CRIM_HOME`; the extension also checks the default folder, so it finds crim.exe on its own.
- Uninstall removes the files and the PATH entry. Your downloaded modules in `%USERPROFILE%\.rose` stay.

## Folder map
- `src/`        interpreter (v1.6.0), rose, and the crim.exe entry point
- `extension/`  the VS Code extension (v0.15.0): runs crim.exe, checks errors without Python, and knows about `use` and rose modules
- `installer/`  the Inno Setup script, rose.cmd, the "after install" note, and `unix/` (install.sh, uninstall.sh and the `rose` wrapper for Mac/Linux)
- `tests/`  `python tests/test_modules.py`, `test_particles.py`, `test_tween.py`, `test_resize.py`, `test_folders_runfile.py`, `test_cobra.py` and `node tests/test_extension.js`, `test_extension_modules.js` (they use a fake pygame / fake VS Code, so nothing needs to be installed)
- `tools/make_wizard_art.py`  redraws the red/black wizard images (`python tools/make_wizard_art.py extension/icon.png installer`; needs Pillow)
- `registry.json`  starter registry (installed next to crim.exe; copy to your GitHub repo to publish modules)
- `make_vsix.py`   packs `extension/` into a .vsix (the build script runs it)

## Look
The setup wizard is red and black: a black header band with a red title, plus red/black sidebar and header art
(`installer/wizard-*.bmp`). Inno Setup can't recolor the page bodies or buttons on its own, so those stay standard.

## Notes
- `crim rose list` and `rose list` are the same thing. `rose.cmd` just calls `crim.exe rose ...`.
- In exe mode the extension's Share menu only offers "Web page"; the zip / standalone .exe options
  build with Python, so set `crim.interpreterPath` to CrimInterpreter.py to use those.
- Sound effects with speed/pitch need pydub and ffmpeg; ffmpeg is not bundled.

## Tweens (smooth movement)

```
move hero right 200 pixels and up 100 pixels in 2 seconds, exponential out
slide hero to x 600 and y 200 over 2 seconds with bounce
slide ghost to opacity 0 over 1 second
slide hero to rotation 360 over 1 second with back
```
Styles: linear, smooth, quad, cubic, quart, quint, sine, exponential, circular, back, elastic, bounce (add `in`, `out` or `in out`). See `extension/examples/tween-demo.crim`.

## Modules (v1.6)
```
use display, sound and time            # built-in modules, one line
use ui, colors and mathtools           # modules installed with rose (rose download <name>)
this script uses: display              # the older form still works
```
A rose module can bring **instructions, things (shapes, text, lists, characters), variables, groups and when/every handlers**.
It can't run actions (say, loops, files) when it loads - it only sets things up. If a module and your program both make
something with the same name, Crim+ stops with a clear message instead of quietly overwriting it.

## Calling instructions like built-ins (v1.6)
Instructions (yours, or from a module) can be called by name, no `run` needed:
```
use mathtools
set n to fibonacci with 10          # inputs after "with", joined by "and"
say pi                              # no inputs: just the name
say clamp with 15 and 0 and 10
draw_box with "hello"               # as a line, too
beep                                # a lone name runs an instruction with no inputs
```
`run fibonacci using 10` still works. A variable with the same name wins over the instruction, and a call takes
everything after `with` as its inputs (put the call in its own `set` first if you want to do maths with the answer).

## Resizing while running (v1.6)
```
set width of healthbar to hp * 2       # pixels; a number, a variable or a sum
set height of healthbar to 8
```
Works on shapes and images. A shape can shrink to 0 (an empty bar); an image keeps at least 1 pixel. A bar anchored
`top left` keeps its left edge in place as it shrinks. The web version doesn't support this yet (it's listed in the
"can't convert" message, like `set x / y of`).
`ui` v1.2 uses this for ready-made shapes: `show_bar`, `set_bar`, `hide_bar`, `show_button`, `button_pressed`, `hide_button`.

## Folders, and running other Crim+ files (v1.6)
```
create folder "exercises/one"                   # also makes the folders above it; fine if it already exists
write "say 40 + 2" to file "exercises/one/ex.crim"

run file "exercises/one/ex.crim" into result    # runs it in its own copy of Crim+
say ok of result                                # 1 if it finished with no error, otherwise 0
say output of result                            # what it printed
say errors of result                            # its error message, or ""
# also: exit_code of result, timed_out of result
run file "ask.crim" with input "Sam" within 5 seconds into result   # answer its questions; stop it after 5 seconds
```
- Files have to end in `.crim` and stay inside your program's folder (the same safety rule as other files).
- The file runs on its own: it can't change your variables, a file that never finishes is stopped (10 seconds unless you say
  `within`), and files that run files stop a few levels down.
- It needs the real interpreter (`crim` or `python CrimInterpreter.py`). A standalone game made with the Share menu says it isn't
  available there. The web version can't do either of these.
- The `runner` module wraps this: `use runner`, then `run_crim with "ex.crim"`, `crim_output`, `crim_error`, `run_crim_expect with ...`.

## CrimCobra: modules with Python in them (v1.6)
A rose module can carry Python files; every plain function in them becomes an instruction. That removes the limits of
Crim+ itself (the internet, folders, system info, heavy maths...).
```
rose cm "tools.py"                       # build a module from Python (or: rose cm -m "a.crim" "b.py")
use webtools
set page to fetch_text with "https://example.com"
```
Python can do anything on the computer, so each module's Python has to be **approved once** (`rose download` asks, and
shows you the code if you say `show`); a changed module is asked about again. `rose code`, `rose trust`, `rose untrust` and
`rose list` help with that. Full guide: **COBRA.md**. Examples: `cobra-examples/` (`filetools`, `webtools`, `systemtools`).
`crim.exe` bundles the common standard library (`src/cobra_stdlib.py` lists it); other packages go in `~/.rose/site-packages`.

## Computed colors (v1.6)
```
set color of hero to c                          # c is a variable
set color of hero to run rainbow using 120      # an instruction result (colors module)
change color of team to item pick of palette    # a group, from a list
say "Game over" in c
```
Typed-out colors (`red`, `"red"`, `"#ff8800"`) work exactly as before. A misspelled color word like `purpel` is now caught
when the line runs (with a "did you mean purple?"), not while you type.

## Sharing
`extension/tools/crim_build.py` (the Share menu) now packs the rose modules your program uses into a `crim_modules` folder,
so a friend can run it without installing anything with rose.
