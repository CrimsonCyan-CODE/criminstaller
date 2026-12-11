# Crim+ for VS Code

Language support for **Crim+** (`.crim` files).

## Features
- **Modules, the friendly way**: `use display, sound and time` (the older `this script uses: display` still works). Completion offers the built-in modules and the ones you installed with `rose`, and it knows the instructions, shapes, lists and variables those modules bring, so no false "never given a value" warnings
- **Calling instructions without `run`** (interpreter v1.6+): `set n to fibonacci with 10`, `say pi`, `draw_box with "hi"`; completion offers your instructions and your modules' instructions by name
- **CrimCobra** (interpreter v1.6+): modules with Python files; completion offers their functions as instructions and marks Python modules in the `use` list
- **`create folder` and `run file`** (interpreter v1.6+): make folders, and run another Crim+ file and read what it printed and whether it failed; completion and hover help included
- **`set width of` / `set height of`** (interpreter v1.6+): resize shapes and images while the program runs, with completion and hover help
- **Computed colors** (interpreter v1.6+): `set color of hero to c`, `change color of team to c` and `say "hi" in c` take a variable or an instruction result like `run rainbow using 90`, as well as typed-out colors
- **Syntax highlighting** for keywords, elements, details, colors, strings, comments, numbers and more
- **IntelliSense**: context-aware autocomplete (keywords, `end` suggestions for the block you're in, the right detail keys for each element kind, colors, positions, keys, your own variables / elements / instructions), hover docs, Go to Definition (F12), and an Outline of your elements and instructions
- Highlighting and autocomplete for `clear screen`, `say "hi" in red` and `text color is red` (needs the matching interpreter)
- **Formatting** (Shift+Alt+F), **rename** (F2) for variables / elements / instructions, and warnings for names you use but never set (usually typos)
- **Share** (right-click → Share Crim+ Program): a web page, a zip, or a standalone `.exe` for friends
- Autocomplete, hover docs and warnings for `and` / `or` / `not`, `%` / `mod`, `round` / `abs` / `sum of` / `largest of`, `x of hero`, `set x of hero to ...`, and `every` / `after` timers (needs the matching interpreter)
- **CDSL data files**: `.cdsl` files can also hold nested settings (`key: value`, indented sections, `- list items`, `[inline, lists]`, `true` / `false`), ending with `end name info`. They get highlighting, snippets (`data`, `key`, `item`) and structure checking. With interpreter v0.25+ you load them with `read file "settings.cdsl"` (the variable is named by the file's `info of name:` line, or add `into settings`) and read values with `of`: `name of player of settings`, `stars of item 0 of levels of settings`, `for each level in levels of settings, do:`\n- **Groups** (interpreter v0.24+): `put a, b into a group called "name"`, `add x to group name`, `remove x from group name`, `display` / `hide` / `show` a group, `hide all shapes` / `show all shapes`, and `change color of name to red`. Highlighting, snippets, completions (it suggests your groups), hover docs and Go to Definition
- **Shapes**: `hitbox is 30 by 30 pixels`, `rotation is 45 degrees`, and `set color of` / `set shape of` / `set rotation of` while the program runs
- **One-direction positions**: `position from the left is 200 pixels`, and variables or sums inside positions (`x pixels from left`). Names used there get the usual "never given a value" warnings
- **Key combinations**: `when left arrow is held or a is held, do:` (also `and`, and a mix of `held` / `pressed`)
- **Tweens** (needs the interpreter that has them): `move hero right 200 pixels and up 100 pixels in 2 seconds, exponential out`, or `slide hero to x 600 over 2 seconds with bounce` (also `opacity` and `rotation`). Snippets `movein` and `slide`. See `examples/tween-demo.crim`
- **Particles** (needs the interpreter that has them): describe them with `sparks is particles, details are:` (`colors are`, `size`, `amount`, `rate`, `speed`, `lifetime`, `direction`, `spread`, `gravity`, `shape`, `fade out`, `shrink`), then `burst sparks at hero` for a one-time puff, or `stream fire from hero` to keep making them (`stop fire` ends it). Highlighting, snippets (`particles`, `burst`, `stream`), completions, hover docs and error squiggles. See `examples/particles-demo.crim`
- **Run button** (top-right of the editor) and **F5** to run the current file
- **Error squiggles** as you type, using your interpreter's own parser (it only parses, it never runs your program)
- **Snippets**: type `if`, `repeat`, `foreach`, `textel`, `shapeel`, `whenkey`, `displaysetup`... and press Tab
- **Crim+: Convert to HTML** command (runs `--convert`)
- **Level files (CDSL)**: `.cdsl` files get highlighting, snippets, completions (it suggests the shapes/images you described in nearby `.crim` files) and error squiggles. `read file "x.cdsl"` (`read level file` still works), `build level` and `move level` are highlighted and have snippets and hover docs (needs interpreter v0.23+). Lines can end with `rotated 90 degrees` (blocks and slabs only turn in multiples of 90)
- Comment toggling with Ctrl+/ (`#`), bracket matching, auto-indent

## Setup
1. Install Python and make sure `python` works in a terminal (or set `crim.pythonPath` to `py` / `python3`).
2. Open a `.crim` file. If `CrimInterpreter.py` (or `crim.py`) sits next to it or in the workspace folder, it's found automatically.
   Otherwise the first time you press Run you'll be asked to pick your interpreter file, and it's remembered.
   You can change it any time with **Crim+: Select Interpreter** or the `crim.interpreterPath` setting.

Games that use `open display` need `pip install pygame`.

## Level files (CDSL)
Describe a level in a `level.cdsl` file:

```
info of level:
spike at (2, 0)
block at (3, 0)
multiple spikes from (4, 0) to (9, 0)
multiple blocks from (10, 0) to (15, 1)
end level info
```
`x` counts cells to the right, `y` counts cells up from the ground (`y = 0` sits on the ground).
Every name used (`spike`, `block`) must be described in your `.crim` program, e.g. `spike is shape, details are: ...`.
Then, in the program:

```
read file "level.cdsl" into mylevel
build level mylevel, tile size is 40 pixels, ground is 550 pixels from top, start is 800 pixels from left
move level mylevel left 5 pixels
```
Touching works as usual: `when player touches spike, do:`. Level files are not supported by Convert to HTML yet.
