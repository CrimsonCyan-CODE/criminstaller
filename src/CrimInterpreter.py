#!/usr/bin/env python3
"""
Crim+ interpreter, prototype v1.6.0
(Mouse: "when right clicked, do:" inside a thing or tile (also left / middle), "when the tilemap is clicked, do:" / "when the display is right clicked, do:", and the values "mouse x", "mouse y", "mouse tile x", "mouse tile y", "tile at (x, y)")
(Picture backgrounds: display background is "board.png")
(Tilemaps: "use tilemap", "plug tilemap to display", "grass is tile, details are:" (size, texture, color), "place grass at tile (0, 0)", "place grass from tile (0, 0) to tile (9, 0)", "remove tile at (0, 0)")
(Groups: "put ... into a group called ...", "add ... to group ...", "remove ... from group ...",
 "display <group>", "hide/show <group>", "hide/show all shapes", "change color of <group> to ...")
(CDSL files: read file "settings.cdsl" into settings   (or just: read file "settings.cdsl")
 reads level files and data files alike; then: name of player of settings, stars of item 0 of levels of settings)
(modules: "use mathtools", "use ui, colors and mathtools" (or the older "this script uses: mathtools") turns on a built-in module or one installed with rose;
 rose modules can bring instructions, things (shapes, text, lists...), variables and when/every handlers)
(resize while running: "set width of bar to 120", "set height of bar to 8")
(folders: "create folder \"exercises/one\"" makes it, and any folders above it; fine if it already exists)
(CrimCobra: a rose module can include Python files; every plain function in them becomes an instruction - "use webtools", "set page to fetch_text with \"http://...\"". You approve a module's Python once, and rose shows you what it contains)
(run another Crim+ file: "run file \"ex1.crim\" into result", then "output of result", "errors of result", "ok of result";
 optional: "with input \"Sam\"" (or a list, one answer per item) and "within 5 seconds" - the file runs in its own copy of Crim+)
(calling instructions without "run": "set n to fibonacci with 10", "say pi", "draw_box with \"hi\"" - "run fibonacci using 10" still works)
(colors can be computed: "set color of hero to c", "change color of team to c", "say \"hi\" in c" where c is a variable or "run rainbow using 90")
(crim rose <command> runs the rose package manager; crim --vscode-check is used by the VS Code extension)
"""

import ast
import base64
import copy
import difflib
import hashlib
import inspect
import io
import json
import math
import operator
import os
import random as rnd_mod
import re
import subprocess
import sys
import time
import traceback
import types
from collections import deque
from datetime import datetime, timezone

if os.name == "nt":
    sys.path.append(os.path.expanduser("~\\AppData\\Roaming\\Python\\Python314\\site-packages"))

try:
    import pydub
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    AudioSegment = None
    PYDUB_AVAILABLE = False


class CrimError(Exception):
    pass


class CdslData(dict):
    """A section of a loaded CDSL data file (asking for a missing key is an error)."""


class StopSignal(Exception):
    def __init__(self, number):
        super().__init__()
        self.number = number


VERSION = "1.6.0"
MAX_CALL_DEPTH = 150
MAX_RUN_DEPTH = 3          # 'run file' may start programs that start programs, this many levels deep
GENERIC_FROZEN = False     # crim.exe (the installer's interpreter) sets this; a standalone shared game must not


class ReturnSignal(Exception):
    def __init__(self, value):
        super().__init__()
        self.value = value


# ---------------------------------------------------------------- patterns

SAY_RE = re.compile(
    r'^say\s+(?P<expr>.+?)'
    r'(?P<wait>\s+and wait for input(?:\s*,\s*store input in\s+(?P<var>\w+))?)?$'
)
SET_RE = re.compile(r'^set\s+(?P<name>\w+)(?:\[(?P<idx>.+?)\])?\s+to\s+(?P<expr>.+)$')
IF_RE = re.compile(r'^(?:but )?if\s+(?P<cond>.+?)\s*,?\s*then do:?$')
ELSE_RE = re.compile(r'^anything else(?P<num>\s+that is (?:a )?number)?\s*,?\s*do:?$')
REPEAT_RE = re.compile(r'^repeat\s+(?P<count>.+?)(?:\s+times)?\s*:?$')
FOREVER_RE = re.compile(r'^forever\s*:?$')
WHILE_RE = re.compile(r'^(?P<kw>as long as|until)\s+(?P<cond>.+?)\s*,?\s*do:?$')
ALWAYS_RE = re.compile(r'^always\s*,?\s*do:?$')
DEFINE_RE = re.compile(
    r'^(?:definition of|instruction to)\s+(?P<name>\w+)(?:\s+using\s+(?P<params>.+?))?\s*(?:is)?\s*:?$'
)
RUN_RE = re.compile(r'^(?:run|perform)\s+(?P<name>\w+)(?:\s+using\s+(?P<args>.+))?$')
RETURN_RE = re.compile(r'^give back\s+(?P<expr>.+)$')
STOP_RE = re.compile(r'^stop$')
CLEAR_RE = re.compile(r'^clear screen$')
TEXT_COLOR_RE = re.compile(r'^text color is\s+(?P<color>.+)$')
SAY_COLOR_RE = re.compile(r'^(?P<expr>.+?)\s+in\s+(?P<color>"#[0-9A-Fa-f]{6}"|[A-Za-z]+)$')
COLOR_RESET_WORDS = ("default", "normal", "reset", "none")
END_RE = re.compile(r'^end\s+(?P<what>if|repeat|forever|while|always|when|for each|definition|instruction|every|after)$')
CLAUSE_RE = re.compile(r'^(but if\b|anything else\b)')
THEN_RE = re.compile(r',\s*then\b')
QUOTED_RE = re.compile(r'^"((?:\\.|[^"\\])*)"$')
NAME_RE = re.compile(r'^[A-Za-z_]\w*$')
NUMBER_RE = re.compile(r'^\s*-?\d+(\.\d+)?\s*$')

COMPARE_RE = re.compile(
    r'^(?P<left>.+?)\s*'
    r'(?P<op><\s*or\s*=|>\s*or\s*=|<=|>=|!=|<|>|=|\s+is not\s+|\s+is\s+)'
    r'\s*(?P<right>.+)$'
)
COMPARATORS = {
    "<": operator.lt, ">": operator.gt, "=": operator.eq,
    "<or=": operator.le, "<=": operator.le,
    ">or=": operator.ge, ">=": operator.ge,
    "!=": operator.ne, "is": operator.eq, "isnot": operator.ne,
}
UNARY_CONDITIONS = (
    (" is not a color", "not color"),
    (" is a color", "color"),
    (" is not a number", "not number"),
    (" is a number", "number"),
    (" contains letters", "letters"),
)

TOKEN_RE = re.compile(
    r'\s*(?:(?P<func>3rt|sqrt|sin|cos|tan)(?![A-Za-z0-9_])'
    r'|(?P<func2>abs|round|floor|ceil)(?![A-Za-z0-9_])(?=\s*\(|\s+[A-Za-z0-9_\-])'
    r'|(?P<op>\bof\b|\bmod\b|[-+*/^%()\[\]])'
    r'|(?P<num>\d+(?:\.\d+)?)'
    r'|(?P<name>[A-Za-z_]\w*))'
)
FUNCTIONS = {"sqrt", "3rt", "sin", "cos", "tan"}

USES_RE = re.compile(r'^(?:this script uses:\s*|use\s+)(?P<module>\w+)$')
USES_LIST_RE = re.compile(r'^(?:this script uses:\s*|use\s+)(?P<names>\w+(?:\s*(?:,\s*and\s+|,|\s+and\s+)\s*\w+)+)$')
USE_SPLIT_RE = re.compile(r'\s*(?:,\s*and\s+|,|\s+and\s+)\s*')
OPEN_DISPLAY_RE = re.compile(r'^open display$')
ELEMENT_RE = re.compile(r'^(?P<name>\w+)\s+is\s+(?P<kind>text|image|shape|list|grid|character|sound|particles|tile)\s*,\s*details are\s*:?$')
SHOW_RE = re.compile(r'^display\s+(?P<name>\w+)$')
WINDOW_RE = re.compile(r'^display\s+(?P<key>width|height|background)\s+is\s+(?P<value>.+)$')
SET_OF_RE = re.compile(r'^set\s+(?P<prop>\w+)\s+of\s+(?P<name>(?:that\s+)?\w+)\s+to\s+(?P<value>.+)$')
WHEN_RE = re.compile(r'^when\s+(?:(?P<button>left|right|middle)\s+)?clicked\s*,?\s*do:?$')
WHEN_CLICK_RE = re.compile(r'^when\s+the\s+(?P<target>display|tilemap)\s+is\s+(?:(?P<button>left|right|middle)\s+)?clicked\s*,?\s*do:?$')
CLICK_KEYS = {"left": "on_click", "right": "on_click_right", "middle": "on_click_middle"}
MOUSE_BUTTONS = {1: "left", 2: "middle", 3: "right"}
MOUSE_VALUE_RE = re.compile(r'^mouse\s+(?P<what>tile\s+x|tile\s+y|x|y)$')
TILE_AT_VALUE_RE = re.compile(r'^tile\s+at\s*\(\s*(?P<x>[^,()]+?)\s*,\s*(?P<y>[^()]+?)\s*\)$')
ELEMENT_END_RE = re.compile(r'^end\s+\w+\s+(?:details|definition)$')
TOUCHING_RE = re.compile(
    r'^(?P<a>(?:that\s+)?\w+)\s+(?:is\s+(?P<neg>not\s+)?touching|touches)\s+(?P<b>(?:that\s+)?\w+)$'
)
WHEN_KEY_RE = re.compile(r'^when\s+(?P<key>.+?)\s+is\s+(?P<mode>pressed|held)\s*,?\s*do:?$')
WHEN_TOUCH_RE = re.compile(r'^when\s+(?P<a>\w+)\s+touches\s+(?P<b>\w+)\s*,?\s*do:?$')
MOVE_RE = re.compile(r'^move\s+(?P<target>(?:that\s+)?\w+)\s+(?P<dir>left|right|up|down)\s+(?P<amount>.+?)(?:\s+pixels?)?$')
CHANGE_RE = re.compile(r'^change\s+(?:(?P<prop>\w+)\s+of\s+)?(?P<name>\w+)(?:\[(?P<idx>.+?)\])?\s+by\s+(?P<amount>.+)$')
PLAY_RE = re.compile(r'^play\s+(?:sound\s+)?(?P<file>.+)$')
MAKE_RE = re.compile(r'^make\s+(?P<count>.+?)\s+cop(?:y|ies) of\s+(?P<name>\w+)$')
DETAIL_RE = re.compile(
    r'^(?P<key>\w+)\s+(?P<verb>is|says|are)\s+(?P<value>.+)$'
)
TIMEZONE_MOD_RE = re.compile(r'^(?:with\s+)?timezone being\s+(?P<tz>.+?)(?:\s+time)?$')
INCLUDE_MOD_RE = re.compile(r'^(?:and\s+)?include:\s*(?P<what>\w+)$')
OPACITY_MOD_RE = re.compile(r'^(?:with\s+)?opacity being\s+(?P<n>\d+(?:\.\d+)?)\s*%$')
PERCENT_RE = re.compile(r'^(\d+(?:\.\d+)?)\s*%$')
PIXELS_RE = re.compile(r'^(\d+)(?:\s*(?:pixels?|px))?$')
SHAPE_RE = re.compile(r'^(?:(\d+)\s+sides?|(circle|oval|ellipse))$')
HITBOX_RE = re.compile(r'^(?P<w>\d+)\s*(?:pixels?)?\s*(?:by|x)\s*(?P<h>\d+)\s*(?:pixels?)?$')
ROTATION_RE = re.compile(r'^(-?\d+(?:\.\d+)?)\s*(?:degrees?)?$', re.IGNORECASE)

WAIT_RE = re.compile(r'^wait\s+(?P<time>.+?)\s*seconds?$')
LOOP_SOUND_RE = re.compile(r'^loop\s+(?P<file>.+?)\s+(?P<count>\d+)\s+times$')
CHANGE_TEXTURE_RE = re.compile(r'^change texture of\s+(?P<name>\w+)\s+from\s+(?P<old>.+?)\s+to\s+(?P<new>.+)$')
FOR_EACH_RE = re.compile(r'^for each\s+(?P<var>\w+)\s+in\s+(?P<list>\w+(?:\s+of\s+\w+)*)\s*,?\s*do:?$')
REVERSE_RE = re.compile(r'^played (?:in )?reverse$')

RANDOM_RE = re.compile(r'^random number between\s+(?P<min>-?\d+)\s+and\s+(?P<max>-?\d+)$')
PATROL_RE = re.compile(r'^patrol\s+(?P<name>\w+)\s+from\s+(?P<dir1>left|right|up|down)\s+to\s+(?P<dir2>left|right|up|down)$')
ORBIT_RE = re.compile(r'^orbit\s+(?P<a>\w+)\s+around\s+(?P<b>\w+)$')
# particles
BURST_RE = re.compile(r'^burst\s+(?P<name>\w+)\s+at\s+(?P<where>.+)$')
STREAM_RE = re.compile(r'^stream\s+(?P<name>\w+)\s+from\s+(?P<where>.+)$')
STOP_PARTICLES_RE = re.compile(r'^stop\s+(?P<name>\w+)$')
MAX_PARTICLES = 4000
STALK_RE = re.compile(r'^stalk\s+(?P<a>\w+)\s+towards\s+(?P<b>\w+)(?:\s+with\s+(?P<delay>\d+(?:\.\d+)?)\s+delay)?$')

# Group patterns
GROUP_PUT_RE = re.compile(r'^put\s+(?P<items>.+?)\s+into\s+a\s+group\s+called\s+"(?P<name>\w+)"$')
GROUP_ADD_RE = re.compile(r'^add\s+(?P<items>.+?)\s+to group\s+(?P<name>\w+)$')
GROUP_REMOVE_RE = re.compile(r'^remove\s+(?P<items>.+?)\s+from group\s+(?P<name>\w+)$')
GROUP_HIDE_RE = re.compile(r'^hide\s+(?P<name>\w+)$')
GROUP_SHOW_RE = re.compile(r'^show\s+(?P<name>\w+)$')
GROUP_HIDE_ALL_SHAPES_RE = re.compile(r'^hide all shapes$')
GROUP_SHOW_ALL_SHAPES_RE = re.compile(r'^show all shapes$')
GROUP_COLOR_RE = re.compile(r'^change color of\s+(?P<name>\w+)\s+to\s+(?P<color>.+)$')

# timers, math and reading things
TIMER_RE = re.compile(r'^(?P<kind>every|after)\s+(?P<time>.+?)\s*seconds?\s*,?\s*do:?$')
NOT_RE = re.compile(r'^not\s+(?P<rest>.+)$')
RANDOM_EXPR_RE = re.compile(r'^random number between\s+(?P<a>.+?)\s+and\s+(?P<b>.+)$')
AGG_RE = re.compile(r'^(?P<fn>sum|average|smallest|largest) of\s+(?P<args>.+)$')
WINDOW_SIZE_RE = re.compile(r'^display\s+(?P<dim>width|height)$')
GEOMETRY_PROPS = {
    "x": "x", "left": "x", "y": "y", "top": "y", "width": "width", "height": "height",
    "right": "right", "bottom": "bottom", "opacity": "opacity",
}
STATEMENT_STARTERS = (
    "say", "set", "change", "move", "play", "loop", "make", "wait", "stalk", "orbit", "patrol", "run", "perform",
    "stop", "clear", "text", "if", "repeat", "forever", "until", "always", "when", "display", "open", "this",
    "instruction", "definition", "add", "remove", "empty", "sort", "write", "read", "delete", "every", "after", "give", "build", "put", "hide", "show",
    "burst", "stream", "slide", "use", "create", "plug", "place",
)

# tilemaps: use tilemap / plug tilemap to display / grass is tile, details are: / place grass at tile (0, 0)
_TILE_AT = r'(?:tile\s*)?\(\s*(?P<{x}>[^,()]+?)\s*,\s*(?P<{y}>[^()]+?)\s*\)'
PLUG_RE = re.compile(r'^plug\s+tilemap\s+to\s+display(?:\s*(?:,|with)\s*(?P<opts>.+))?$')
PLACE_AT_RE = re.compile(r'^place\s+(?P<name>\w+)\s+at\s+' + _TILE_AT.format(x="x1", y="y1") + r'$')
PLACE_RANGE_RE = re.compile(r'^place\s+(?P<name>\w+)\s+from\s+' + _TILE_AT.format(x="x1", y="y1")
                            + r'\s+to\s+' + _TILE_AT.format(x="x2", y="y2") + r'$')
REMOVE_TILE_RE = re.compile(r'^remove\s+tile\s+at\s+' + _TILE_AT.format(x="x1", y="y1") + r'$')
TILE_SIZE_RE = re.compile(r'^size\s+is\s+(?P<w>\d+(?:\.\d+)?)\s*(?:x|\u00d7|by)\s*(?P<h>\d+(?:\.\d+)?)$', re.IGNORECASE)
TILE_TEXTURE_RE = re.compile(r'^texture\s+is\s+(?P<file>.+)$', re.IGNORECASE)
DEFAULT_TILE_PIXELS = 32
MAX_TILES = 20000

# CDSL level files and the statements that use them
READ_LEVEL_RE = re.compile(r'^read\s+level\s+(?:file\s+)?(?P<file>.+?)\s+into\s+(?P<var>\w+)$')
READ_CDSL_RE = re.compile(r'^read\s+file\s+(?P<file>"[^"]*\.cdsl")$', re.IGNORECASE)
BUILD_LEVEL_RE = re.compile(r'^build\s+level\s+(?P<var>\w+)(?:\s*,\s*(?P<opts>.+))?$')
MOVE_LEVEL_RE = re.compile(r'^move\s+level\s+(?P<var>\w+)\s+(?P<dir>left|right|up|down)\s+(?P<amount>.+?)(?:\s+pixels?)?$')
LEVEL_OPTION_RES = {
    "tile": re.compile(r'^tile\s+size(?:\s+is)?\s+(?P<v>.+?)(?:\s+pixels?)?$'),
    "ground": re.compile(r'^ground(?:\s+(?:is|at))?\s+(?P<v>.+?)(?:\s+pixels?)?(?:\s+from(?:\s+the)?\s+top)?$'),
    "start": re.compile(r'^start(?:s)?(?:\s+(?:is|at))?\s+(?P<v>.+?)(?:\s+pixels?)?(?:\s+from(?:\s+the)?\s+left)?$'),
}
CDSL_NUM = r'-?\d+(?:\.\d+)?'
CDSL_HEADER_RE = re.compile(r'^info\s+of\s+(?P<n>\w+)\s*:$', re.IGNORECASE)
CDSL_END_RE = re.compile(r'^end\s+(?P<n>\w+)\s+info$', re.IGNORECASE)
CDSL_AT_RE = re.compile(
    r'^(?P<kind>[A-Za-z_]\w*)\s+at\s*\(\s*(?P<x>' + CDSL_NUM + r')\s*,\s*(?P<y>' + CDSL_NUM + r')\s*\)'
    r'(?:\s+rotated\s+(?P<rotation>' + CDSL_NUM + r')\s+degrees?)?$', re.IGNORECASE)
CDSL_MULTI_RE = re.compile(
    r'^multiple\s+(?P<kind>[A-Za-z_]\w*)\s+from\s*\(\s*(?P<x1>' + CDSL_NUM + r')\s*,\s*(?P<y1>' + CDSL_NUM + r')\s*\)'
    r'\s*to\s*\(\s*(?P<x2>' + CDSL_NUM + r')\s*,\s*(?P<y2>' + CDSL_NUM + r')\s*\)'
    r'(?:\s+rotated\s+(?P<rotation>' + CDSL_NUM + r')\s+degrees?)?$', re.IGNORECASE)
MAX_LEVEL_OBJECTS = 20000


def _cdsl_number(text):
    value = float(text)
    return int(value) if value.is_integer() else value


def _cdsl_rotation(kind, value, where):
    rotation = float(value) if value is not None else 0.0
    if kind.lower().rstrip("s") in ("block", "slab") and rotation % 90:
        raise CrimError(f"{where}: {kind} rotation must be a multiple of 90 degrees.")
    rotation %= 360
    return int(rotation) if rotation.is_integer() else rotation


CDSL_KEY_RE = re.compile(r'^(?P<key>[A-Za-z_][\w ]*?)\s*:(?:\s+(?P<rest>.*))?$')


def _cdsl_strip_comment(raw):
    quoted = False
    for i, ch in enumerate(raw):
        if ch == '"':
            quoted = not quoted
        elif ch == "#" and not quoted:
            return raw[:i]
    return raw


def _cdsl_is_data(text):
    for raw in text.splitlines():
        line = _cdsl_strip_comment(raw).strip()
        if line and not CDSL_HEADER_RE.match(line) and not CDSL_END_RE.match(line):
            if line == "-" or line.startswith("- ") or CDSL_KEY_RE.match(line):
                return True
    return False


def _cdsl_scalar(text, where):
    text = text.strip()
    if text.startswith('"'):
        if len(text) < 2 or not text.endswith('"') or text[1:-1].count('"'):
            raise CrimError(f"{where}: this text needs a closing quote: {text!r}.")
        return text[1:-1]
    if text.startswith("["):
        if not text.endswith("]"):
            raise CrimError(f"{where}: this list needs a closing ]: {text!r}.")
        inner, items, start, quoted = text[1:-1], [], 0, False
        for i, ch in enumerate(inner + ","):
            if ch == '"':
                quoted = not quoted
            elif ch == "," and not quoted:
                piece = inner[start:i]
                start = i + 1
                if piece.strip():
                    items.append(_cdsl_scalar(piece, where))
        return items
    if text in ("true", "false"):
        return text
    if NUMBER_RE.match(text):
        return float(text)
    return text


def _cdsl_node(lines, filename):
    indent = lines[0][0]
    if lines[0][1] == "-" or lines[0][1].startswith("- "):
        items, current = [], None
        for ind, text, number in lines:
            if ind == indent:
                if not (text == "-" or text.startswith("- ")):
                    raise CrimError(f"{filename}, line {number}: I expected a '- item' here, but found {text!r}.")
                rest = text[1:].lstrip()
                current = [[(ind + len(text) - len(rest), rest, number)] if rest else [], number]
                items.append(current)
            else:
                current[0].append((ind, text, number))
        result = []
        for sub, number in items:
            if not sub:
                result.append("")
            elif len(sub) == 1 and not (sub[0][1] == "-" or sub[0][1].startswith("- ") or CDSL_KEY_RE.match(sub[0][1])):
                result.append(_cdsl_scalar(sub[0][1], f"{filename}, line {sub[0][2]}"))
            else:
                result.append(_cdsl_node(sub, filename))
        return result
    result, key, children = CdslData(), None, []
    def finish():
        if key is None:
            return
        name, rest, number = key
        if rest:
            if children:
                raise CrimError(f"{filename}, line {number}: '{name}' has a value and also indented lines under it. Use one or the other.")
            result[name] = _cdsl_scalar(rest, f"{filename}, line {number}")
        else:
            result[name] = _cdsl_node(children, filename) if children else ""
    for ind, text, number in lines:
        if ind > indent:
            if key is None:
                raise CrimError(f"{filename}, line {number}: this line is indented too far.")
            children.append((ind, text, number))
            continue
        if ind < indent:
            raise CrimError(f"{filename}, line {number}: this line is indented less than the lines above it. Keep matching lines lined up.")
        m = CDSL_KEY_RE.match(text)
        if not m:
            raise CrimError(f"{filename}, line {number}: I don't understand {text!r}. Use 'key: value', 'key:' (then indented lines), or '- item'.")
        finish()
        key, children = (m.group("key").strip(), (m.group("rest") or "").strip(), number), []
    finish()
    return result


def parse_cdsl_data(text, filename="level file"):
    name, lines, closed = None, [], False
    for number, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise CrimError(f"{filename}, line {number}: indent with spaces, not tabs.")
        body = _cdsl_strip_comment(raw).rstrip()
        line = body.strip()
        if not line:
            continue
        where = f"{filename}, line {number}"
        if closed:
            raise CrimError(f"{where}: there is more after 'end {name} info'. One block per file, please.")
        m = CDSL_HEADER_RE.match(line)
        if m:
            if name is not None:
                raise CrimError(f"{where}: a second 'info of ...' before '{name}' ended. Close it with 'end {name} info'.")
            name = m.group("n")
            continue
        if name is None:
            raise CrimError(f"{where}: a CDSL file starts with a line like 'info of settings:'.")
        m = CDSL_END_RE.match(line)
        if m:
            if m.group("n").lower() != name.lower():
                raise CrimError(f"{where}: this closes '{m.group('n')}', but the open block is '{name}'. Use 'end {name} info'.")
            closed = True
            continue
        lines.append((len(body) - len(body.lstrip()), line, number))
    if name is None:
        raise CrimError(f"{filename}: I found no 'info of ...:' line.")
    if not closed:
        raise CrimError(f"{filename}: '{name}' never ends. Finish it with 'end {name} info'.")
    return {"name": name, "data": _cdsl_node(lines, filename) if lines else {}}


def parse_cdsl(text, filename="level file"):
    if _cdsl_is_data(text):
        return parse_cdsl_data(text, filename)
    name, entries, closed = None, [], False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        where = f"{filename}, line {number}"
        if closed:
            raise CrimError(f"{where}: there is more after 'end {name} info'. One level per file, please.")
        m = CDSL_HEADER_RE.match(line)
        if m:
            if name is not None:
                raise CrimError(f"{where}: a second 'info of ...' before '{name}' ended. Close it with 'end {name} info'.")
            name = m.group("n")
            continue
        if name is None:
            raise CrimError(f"{where}: a level file starts with a line like 'info of level:'.")
        m = CDSL_END_RE.match(line)
        if m:
            if m.group("n").lower() != name.lower():
                raise CrimError(f"{where}: this closes '{m.group('n')}', but the open block is '{name}'. Use 'end {name} info'.")
            closed = True
            continue
        m = CDSL_AT_RE.match(line)
        if m:
            x, y = _cdsl_number(m.group("x")), _cdsl_number(m.group("y"))
            rotation = _cdsl_rotation(m.group("kind"), m.group("rotation"), where)
            entries.append({
                "kind": m.group("kind"), "x1": x, "y1": y, "x2": x, "y2": y,
                "rotation": rotation, "line": number,
            })
            continue
        m = CDSL_MULTI_RE.match(line)
        if m:
            x1, y1, x2, y2 = (_cdsl_number(m.group(k)) for k in ("x1", "y1", "x2", "y2"))
            if any(isinstance(v, float) for v in (x1, y1, x2, y2)):
                raise CrimError(f"{where}: 'multiple ... from ... to ...' needs whole numbers, like (4, 0) to (9, 0).")
            rotation = _cdsl_rotation(m.group("kind"), m.group("rotation"), where)
            entries.append({
                "kind": m.group("kind"), "x1": min(x1, x2), "y1": min(y1, y2),
                "x2": max(x1, x2), "y2": max(y1, y2), "rotation": rotation, "line": number,
            })
            continue
        raise CrimError(
            f"{where}: I don't understand {line!r}. Try 'spike at (2, 0)' "
            "or 'multiple spikes from (4, 0) to (9, 0)'."
        )
    if name is None:
        raise CrimError(f"{filename}: I found no 'info of level:' line.")
    if not closed:
        raise CrimError(f"{filename}: '{name}' never ends. Finish it with 'end {name} info'.")
    return {"name": name, "entries": entries}

TEXTFN_RE = re.compile(r'^(?P<fn>length|uppercase|lowercase|trim) of\s+(?P<arg>.+)$')
SPLIT_RE = re.compile(r'^split\s+(?P<text>.+?)\s+by\s+(?P<sep>.+)$')
JOIN_RE = re.compile(r'^join\s+(?P<list>\w+)\s+with\s+(?P<sep>.+)$')
RANDOM_ITEM_RE = re.compile(r'^random item from\s+(?P<list>\w+)$')
CONTAINS_RE = re.compile(r'^(?P<left>.+?)\s+contains\s+(?P<right>.+)$')
NOT_CONTAINS_RE = re.compile(r'^(?P<left>.+?)\s+does not contain\s+(?P<right>.+)$')
STARTS_RE = re.compile(r'^(?P<left>.+?)\s+starts with\s+(?P<right>.+)$')
ENDS_RE = re.compile(r'^(?P<left>.+?)\s+ends with\s+(?P<right>.+)$')
FILE_EXISTS_RE = re.compile(r'^file\s+(?P<file>.+?)\s+(?P<neg>does not exist|exists)$')
FILE_ADD_RE = re.compile(r'^add\s+(?P<expr>.+?)\s+to file\s+(?P<file>.+)$')
WRITE_RE = re.compile(r'^write\s+(?P<expr>.+?)\s+to file\s+(?P<file>.+)$')
READ_RE = re.compile(r'^read\s+(?P<lines>lines of\s+)?file\s+(?P<file>.+?)\s+into\s+(?P<var>\w+)$')
DELETE_FILE_RE = re.compile(r'^delete file\s+(?P<file>.+)$')
CREATE_FOLDER_RE = re.compile(r'^create folder\s+(?P<folder>.+)$')
RUN_FILE_RE = re.compile(r'^run file\s+(?P<file>.+?)(?:\s+with input\s+(?P<input>.+?))?(?:\s+within\s+(?P<secs>.+?)\s+seconds?)?\s+into\s+(?P<var>\w+)$')
LIST_ADD_RE = re.compile(r'^add\s+(?P<value>.+?)\s+to\s+(?P<list>\w+)$')
REMOVE_ITEM_RE = re.compile(r'^remove item\s+(?P<index>.+?)\s+from\s+(?P<list>\w+)$')
REMOVE_RE = re.compile(r'^remove\s+(?P<value>.+?)\s+from\s+(?P<list>\w+)$')
EMPTY_RE = re.compile(r'^empty\s+(?P<list>\w+)$')
SORT_RE = re.compile(r'^sort\s+(?P<list>\w+)$')
PX_POS_RE = re.compile(
    r'^(?:at\s+)?(?P<a>\d+(?:\.\d+)?)\s*(?:pixels?|px)?\s+from\s+(?:the\s+)?(?P<side_a>left|right|top|bottom)'
    r'(?:\s*(?:,|and)\s*(?P<b>\d+(?:\.\d+)?)\s*(?:pixels?|px)?\s+from\s+(?:the\s+)?(?P<side_b>left|right|top|bottom))?$'
)

POS_PART_RE = re.compile(
    r'^(?:at\s+)?(?P<expr>.+?)\s*(?:pixels?|px)?\s+from\s+(?:the\s+)?(?P<side>left|right|top|bottom)$',
    re.IGNORECASE,
)
POS_FROM_RE = re.compile(
    r'^position\s+from\s+(?:the\s+)?(?P<side>left|right|top|bottom)\s+(?:is|are)\s+(?P<value>.+)$',
    re.IGNORECASE,
)
KEY_TERM_RE = re.compile(r'^(?P<key>.+?)\s+is\s+(?P<mode>pressed|held)$')

MODULES = ("time", "display", "sound", "random", "tilemap")

# ---------------------------------------------------------------- rose modules
# Modules installed by the `rose` package manager are single .rose files (JSON).
# They are looked for in <script folder>/crim_modules, then in ~/.rose/modules
# (or $ROSE_HOME/modules). When a program says "use <module>", the module's setup is loaded:
# instructions, things (shapes, text, lists, characters...), variables, groups and when/every handlers.
# Statements that DO something (say, loops, files...) are not run - a module only sets things up.
MODULE_SETUP_KINDS = ("define", "uses", "element", "set", "group_put", "group_add", "group_remove", "when_key", "when_touch", "when_click", "timer")

ROSE_SCRIPT_DIRS = []

def set_script_dir(script_path):
    ROSE_SCRIPT_DIRS[:] = [os.path.dirname(os.path.abspath(script_path))]

def rose_dirs(extra=None):
    dirs = [os.path.join(d, "crim_modules") for d in ([extra] if extra else []) + ROSE_SCRIPT_DIRS]
    home = os.environ.get("ROSE_HOME") or os.path.join(os.path.expanduser("~"), ".rose")
    dirs.append(os.path.join(home, "modules"))
    return dirs

def find_rose_module(name, extra=None):
    for d in rose_dirs(extra):
        path = os.path.join(d, name + ".rose")
        if os.path.isfile(path): return path
    return None

def rose_module_names(extra=None):
    names = set()
    for d in rose_dirs(extra):
        if os.path.isdir(d): names.update(f[:-5] for f in os.listdir(d) if f.endswith(".rose"))
    return sorted(names)

def load_rose_module(name, number, extra=None, seen=None):
    """Returns the setup statements (instructions, things, variables, handlers, module imports) of a rose module, ready to run."""
    seen = set() if seen is None else seen
    if name in seen: return []
    seen.add(name)
    path = find_rose_module(name, extra)
    if not path: raise CrimError(f"Line {number}: the module '{name}' isn't installed. Try: rose download {name}")
    try:
        with open(path, encoding="utf-8") as f: bundle = json.load(f)
        files = bundle.get("files", [])
        sources = [(entry["name"], entry["source"]) for entry in files]
        if not files and not bundle.get("python"): raise KeyError("files")
    except (OSError, ValueError, KeyError, TypeError):
        raise CrimError(f"Line {number}: the module '{name}' looks broken. Try: rose download {name}") from None
    out = []
    for file_name, source in sources:
        try: program = parse_program(load_lines(source))
        except CrimError as e: raise CrimError(f"Line {number}: module '{name}' (file {file_name}) has a problem: {e}") from None
        for stmt in program:
            if stmt[0] == "uses":
                out.append(stmt)
                if stmt[1] not in MODULES: out.extend(load_rose_module(stmt[1], number, extra, seen))
            elif stmt[0] in MODULE_SETUP_KINDS: out.append(stmt)
    return out

# ---------------------------------------------------------------- CrimCobra: rose modules with Python files
# A .rose module may carry Python files ("python": [{"name": ..., "source": ...}]). When a program says "use <module>",
# the module's Python is loaded and every plain function in it (not starting with _) becomes an instruction.
# Python can do anything on the computer, so each module's Python has to be approved once (the approval is tied to the
# exact code, so a changed module has to be approved again).

COBRA_STATE = {"interp": None, "line": 0}

def rose_home():
    return os.environ.get("ROSE_HOME") or os.path.join(os.path.expanduser("~"), ".rose")

def read_rose_bundle(name, extra=None):
    path = find_rose_module(name, extra)
    if not path: return None
    try:
        with open(path, encoding="utf-8") as f: bundle = json.load(f)
    except (OSError, ValueError): return None
    return bundle if isinstance(bundle, dict) else None

def rose_python_modules(name, extra=None, seen=None):
    """[(module, python files)] for a module and the modules it uses, the ones it depends on first."""
    seen = set() if seen is None else seen
    if name in seen or name in MODULES: return []
    seen.add(name)
    bundle = read_rose_bundle(name, extra)
    if not bundle: return []
    out = []
    for entry in bundle.get("files", []):
        try: program = parse_program(load_lines(entry["source"]))
        except (CrimError, KeyError, TypeError): continue
        for stmt in program:
            if stmt[0] == "uses": out.extend(rose_python_modules(stmt[1], extra, seen))
    if isinstance(bundle.get("python"), list) and bundle["python"]: out.append((name, bundle["python"]))
    return out

def python_digest(files):
    h = hashlib.sha256()
    for entry in sorted(files, key=lambda e: e["name"]):
        h.update(entry["name"].encode("utf-8") + b"\0" + entry["source"].encode("utf-8") + b"\0")
    return h.hexdigest()

def trust_path(): return os.path.join(rose_home(), "trusted.json")

def read_trust():
    try:
        with open(trust_path(), encoding="utf-8") as f: data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError): return {}

def python_trusted(name, digest):
    if os.environ.get("CRIM_ALLOW_PYTHON") == "1": return True
    entry = read_trust().get(name)
    return isinstance(entry, dict) and entry.get("sha256") == digest

def remember_trust(name, digest):
    data = read_trust()
    data[name] = {"sha256": digest, "approved": time.strftime("%Y-%m-%d")}
    os.makedirs(rose_home(), exist_ok=True)
    tmp = trust_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, indent=2)
    os.replace(tmp, trust_path())

def forget_trust(name):
    data = read_trust()
    if name not in data: return False
    del data[name]
    with open(trust_path(), "w", encoding="utf-8") as f: json.dump(data, f, indent=2)
    return True

def cobra_summary(files):
    """What a module's Python files contain, read without running them: functions (with how many inputs) and packages it imports."""
    stdlib = getattr(sys, "stdlib_module_names", None)
    out = []
    for entry in files:
        info = {"name": entry["name"], "lines": entry["source"].count("\n") + 1, "functions": [], "packages": [], "error": None}
        try: tree = ast.parse(entry["source"])
        except SyntaxError as e:
            info["error"] = f"line {e.lineno}: {e.msg}"; out.append(info); continue
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                a = node.args
                total = len(a.posonlyargs) + len(a.args)
                info["functions"].append((node.name, total - len(a.defaults), None if a.vararg else total))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import): found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level: found.add(node.module.split(".")[0])
        if stdlib is not None: info["packages"] = sorted(n for n in found if n not in stdlib and n != "crimcobra")
        out.append(info)
    return out

def cobra_describe(summary):
    lines = []
    for info in summary:
        if info["error"]:
            lines.append(f"  {info['name']}   has a mistake on {info['error']}"); continue
        gives = ", ".join(name if lo == 0 and hi == 0 else f"{name} ({lo if lo == hi else str(lo) + '-' + (str(hi) if hi is not None else 'any')} input{'' if lo == hi == 1 else 's'})" for name, lo, hi in info["functions"]) or "nothing yet"
        lines.append(f"  {info['name']}   {info['lines']} lines   gives you: {gives}")
        if info["packages"]: lines.append(f"      it also needs these packages installed: {', '.join(info['packages'])}")
    return "\n".join(lines)

COBRA_WARNING = ("Python code can do anything on this computer: read or delete files, use the internet, run programs.\n"
                 "Only allow it if you trust where it came from.")

def _cobra_error(message): raise CrimError(f"Line {COBRA_STATE['line']}: {message}")
def _cobra_interp():
    if COBRA_STATE["interp"] is None: raise CrimError("crimcobra can only be used while a Crim+ program is running.")
    return COBRA_STATE["interp"]
def _cobra_say(*things): print(*[show(t) for t in things])
def _cobra_ask(prompt=""): return _cobra_interp().ask(prompt)
def _cobra_get(name, default=None): return _cobra_interp().env.get(name, default)
def _cobra_set(name, value):
    if not isinstance(name, str) or not NAME_RE.match(name): _cobra_error(f"{name!r} can't be a variable name.")
    interp = _cobra_interp(); interp.env[name] = interp.from_python(value, name, COBRA_STATE["line"], "crimcobra.set")
def _cobra_path(name, write=False): return _cobra_interp().file_path(name, COBRA_STATE["line"], for_write=write)
def _cobra_call(name, *args):
    interp = _cobra_interp()
    return interp.call(name, [interp.from_python(a, name, COBRA_STATE["line"], "crimcobra.call") for a in args], COBRA_STATE["line"])

CRIMCOBRA = types.ModuleType("crimcobra")
CRIMCOBRA.__doc__ = "Helpers for Python files in rose modules (CrimCobra)."
CRIMCOBRA.version = VERSION
CRIMCOBRA.error, CRIMCOBRA.say, CRIMCOBRA.ask = _cobra_error, _cobra_say, _cobra_ask
CRIMCOBRA.get, CRIMCOBRA.set, CRIMCOBRA.call, CRIMCOBRA.path = _cobra_get, _cobra_set, _cobra_call, _cobra_path
CRIMCOBRA.program_folder = lambda: os.path.abspath(_cobra_interp().base_dir)
CRIMCOBRA.save_folder = lambda: os.path.abspath(_cobra_interp().save_dir)

def expand_rose_uses(program, extra=None):
    """For the HTML converter: puts each rose module's setup right after its 'use' line."""
    out, seen = [], set()
    for stmt in program:
        out.append(stmt)
        if stmt[0] == "uses" and stmt[1] not in MODULES and stmt[1] not in seen:
            seen.add(stmt[1])
            out.extend(load_rose_module(stmt[1], stmt[2], extra))
    return out

KIND_DETAILS = {
    "text": {"text", "position", "font", "size", "color", "opacity"},
    "image": {"picture", "position", "width", "height", "opacity"},
    "shape": {"shape", "position", "width", "height", "color", "opacity", "hitbox", "rotation"},
    "list": {"items"},
    "grid": {"rows", "columns", "gap", "shape", "width", "height", "color"},
    "character": None,
    "sound": {"volume", "speed", "pitch", "sound"},
    "tile": {"size", "texture", "color"},
}
REQUIRED = {
    "text": ("text", "a 'text is ...' or 'text says ...' line"),
    "image": ("picture", "a 'picture is ...' line"),
    "shape": ("shape", "a 'shape is ...' line"),
    "list": ("items", "an 'items are [...]' line"),
    "grid": ("rows", "a 'rows is ...' line"),
    "character": (None, None),
    "sound": ("sound", "a 'sound is \"file.mp3\"' line"),
    "tile": (None, None),
}
POSITIONS = {
    "center": (0.5, 0.5), "top": (0.5, 0.0), "bottom": (0.5, 1.0),
    "left": (0.0, 0.5), "right": (1.0, 0.5),
    "top left": (0.0, 0.0), "top right": (1.0, 0.0),
    "bottom left": (0.0, 1.0), "bottom right": (1.0, 1.0),
}
TIMEZONES = {
    "eastern": "America/New_York", "central": "America/Chicago",
    "mountain": "America/Denver", "pacific": "America/Los_Angeles",
    "utc": "UTC", "gmt": "UTC",
    "new york": "America/New_York", "chicago": "America/Chicago",
    "denver": "America/Denver", "los angeles": "America/Los_Angeles",
    "london": "Europe/London", "paris": "Europe/Paris", "tokyo": "Asia/Tokyo",
}
COLORS = {
    "purple": (160, 32, 240), "red": (255, 0, 0), "green": (0, 200, 0),
    "blue": (30, 100, 255), "yellow": (255, 230, 0), "orange": (255, 140, 0),
    "pink": (255, 105, 180), "white": (255, 255, 255), "black": (0, 0, 0),
    "gray": (150, 150, 150), "grey": (150, 150, 150), "cyan": (0, 220, 220),
    "magenta": (255, 0, 255), "brown": (140, 80, 30), "teal": (0, 140, 140),
    "gold": (255, 200, 0), "navy": (0, 0, 128),
    "crimson": (220, 20, 60), "maroon": (128, 0, 0), "darkred": (139, 0, 0),
    "coral": (255, 127, 80), "salmon": (250, 128, 114), "rose": (255, 0, 127),
    "peach": (255, 218, 185), "khaki": (240, 230, 140), "beige": (245, 245, 220),
    "sand": (194, 178, 128), "chocolate": (210, 105, 30), "lime": (50, 255, 50),
    "mint": (152, 255, 152), "lightgreen": (144, 238, 144), "darkgreen": (0, 100, 0),
    "olive": (128, 128, 0), "skyblue": (135, 206, 235), "lightblue": (173, 216, 230),
    "darkblue": (0, 0, 139), "turquoise": (64, 224, 208), "indigo": (75, 0, 130),
    "violet": (238, 130, 238), "lavender": (230, 230, 250), "plum": (221, 160, 221),
    "silver": (192, 192, 192), "lightgray": (200, 200, 200), "lightgrey": (200, 200, 200),
    "darkgray": (90, 90, 90), "darkgrey": (90, 90, 90),
}
FONT_FAMILIES = {
    "sans serif": "arial,helvetica,dejavusans,freesans",
    "sans-serif": "arial,helvetica,dejavusans,freesans",
    "serif": "timesnewroman,times,dejavuserif,freeserif",
    "monospace": "couriernew,courier,dejavusansmono,freemono",
}
DEFAULT_WINDOW = {"width": 760, "height": 320, "background": "#14101c", "background_image": None}
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")

KEYMAP = {
    "right arrow": "K_RIGHT", "left arrow": "K_LEFT", "up arrow": "K_UP", "down arrow": "K_DOWN",
    "space": "K_SPACE", "enter": "K_RETURN", "escape": "K_ESCAPE", "tab": "K_TAB",
    "shift": "K_LSHIFT,K_RSHIFT", "ctrl": "K_LCTRL,K_RCTRL",
}
for _ch in "abcdefghijklmnopqrstuvwxyz0123456789":
    KEYMAP[_ch] = "K_" + _ch
KEY_ALIASES = {
    "right": "right arrow", "left": "left arrow", "up": "up arrow", "down": "down arrow",
    "return": "enter", "spacebar": "space", "esc": "escape", "control": "ctrl", "ctl": "ctrl",
}

def strip_comment(line):
    out, in_quotes = [], False
    for ch in line:
        if ch == '"':
            in_quotes = not in_quotes
        if ch == "#" and not in_quotes:
            break
        out.append(ch)
    return "".join(out).rstrip()

def load_lines(source):
    lines = []
    for number, raw in enumerate(source.splitlines(), start=1):
        text = strip_comment(raw).strip()
        if text:
            lines.append((text, number))
    return lines

def to_number(value):
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and NUMBER_RE.match(value):
        return float(value)
    return None

def show(value):
    if isinstance(value, list):
        return "[" + ", ".join(show(v) for v in value) + "]"
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(value, ".10g")
    return str(value)

def clean(x):
    return round(x, 12) + 0.0

def suggest(word, pool, cutoff=0.6):
    options = [p for p in pool if isinstance(p, str) and p != word]
    found = difflib.get_close_matches(str(word), options, n=1, cutoff=cutoff)
    return f" Did you mean '{found[0]}'?" if found else ""

def check_name(name, number):
    if not NAME_RE.match(name):
        raise CrimError(f"Line {number}: '{name}' isn't a good variable name. Use letters, numbers and _, starting with a letter.")
    if name in FUNCTIONS:
        raise CrimError(f"Line {number}: '{name}' is a math word, so it can't be a variable name.")

def parse_group_items(text, number):
    items = [item.strip() for item in text.split(",")]
    for item in items:
        check_name(item, number)
    return items

def unreadable(text, number):
    return CrimError(f'Line {number}: I can\'t read {text!r}. Text goes in "quotes", and pieces are joined with \', then\'.')

def tokenize(text, number):
    tokens, pos = [], 0
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise unreadable(text, number)
        kind = "func" if m.lastgroup == "func2" else m.lastgroup
        tokens.append((kind, m.group(m.lastgroup)))
        pos = m.end()
    if not tokens:
        raise unreadable(text, number)
    return tokens

class MathParser:
    def __init__(self, tokens, source, number):
        self.tokens, self.source, self.number, self.i = tokens, source, number, 0
    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else (None, None)
    def take(self):
        tok = self.peek()
        self.i += 1
        return tok
    def fail(self):
        raise unreadable(self.source, self.number)
    def parse(self):
        node = self.expr()
        if self.i != len(self.tokens):
            self.fail()
        return node
    def expr(self):
        node = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            node = ("bin", self.take()[1], node, self.term())
        return node
    def term(self):
        node = self.unary()
        while self.peek() in (("op", "*"), ("op", "/"), ("op", "%"), ("op", "mod")):
            node = ("bin", self.take()[1], node, self.unary())
        return node
    def unary(self):
        if self.peek() == ("op", "-"):
            self.take()
            return ("neg", self.unary())
        if self.peek() == ("op", "+"):
            self.take()
            return self.unary()
        return self.power()
    def power(self):
        base = self.atom()
        if self.peek() == ("op", "^"):
            self.take()
            return ("bin", "^", base, self.unary())
        return base
    def atom(self):
        kind, val = self.take()
        if kind == "num":
            return ("num", float(val))
        if kind == "name":
            nxt = self.peek()
            if val == "item" and (nxt[0] in ("num", "name") or nxt == ("op", "(")) and nxt != ("name", "that"):
                if nxt[0] == "name":
                    self.take()
                    index_node = ("var", nxt[1])
                else:
                    index_node = self.atom()
                if self.take() != ("op", "of"):
                    self.fail()
                return ("at", self.atom(), index_node)
            if self.peek() == ("op", "["):
                self.take()
                idx_node = self.expr()
                if self.take() != ("op", "]"):
                    self.fail()
                if self.peek() == ("op", "["):
                    self.take()
                    idx2_node = self.expr()
                    if self.take() != ("op", "]"):
                        self.fail()
                    return ("index2", val, idx_node, idx2_node)
                return ("index", val, idx_node)
            if self.peek() == ("op", "of"):
                self.take()
                if self.peek() == ("name", "that"):
                    self.take()
                    target_kind, target_name = self.take()
                    if target_kind != "name":
                        self.fail()
                    prop_node = ("var", target_name)
                else:
                    prop_node = self.atom()
                if prop_node[0] == "var":
                    return ("prop", prop_node[1], val)
                if prop_node[0] in ("prop", "field", "at"):
                    return ("field", prop_node, val)
                self.fail()
            return ("var", val)
        if kind == "func":
            if self.peek() == ("op", "-"):
                self.take()
                return ("func", val, ("neg", self.atom()))
            return ("func", val, self.atom())
        if (kind, val) == ("op", "("):
            node = self.expr()
            if self.take() != ("op", ")"):
                self.fail()
            return node
        self.fail()

def parse_operand(text, number):
    text = text.strip()
    m = QUOTED_RE.match(text)
    if m:
        return ("text", m.group(1).replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\"))
    m = RANDOM_RE.match(text)
    if m:
        return ("random", int(m.group("min")), int(m.group("max")))
    m = RANDOM_EXPR_RE.match(text)
    if m:
        return ("random_expr", parse_operand(m.group("a"), number), parse_operand(m.group("b"), number))
    m = RANDOM_ITEM_RE.match(text)
    if m:
        return ("random_item", m.group("list"))
    m = MOUSE_VALUE_RE.match(text)
    if m:
        return ("mouse", re.sub(r"\s+", "_", m.group("what")))
    m = TILE_AT_VALUE_RE.match(text)
    if m:
        return ("tile_at", parse_operand(m.group("x"), number), parse_operand(m.group("y"), number))
    m = WINDOW_SIZE_RE.match(text)
    if m:
        return ("window_size", m.group("dim"))
    m = AGG_RE.match(text)
    if m:
        return ("agg", m.group("fn"), parse_args(m.group("args"), number))
    m = CALL_RE.match(text)
    if m:
        return ("call", m.group("name"), parse_args(m.group("args"), number))
    m = TEXTFN_RE.match(text)
    if m:
        return ("textfn", m.group("fn"), parse_operand(m.group("arg"), number))
    m = SPLIT_RE.match(text)
    if m:
        return ("split", parse_operand(m.group("text"), number), parse_operand(m.group("sep"), number))
    m = JOIN_RE.match(text)
    if m:
        return ("join", m.group("list"), parse_operand(m.group("sep"), number))
    m = WITH_CALL_RE.match(text)
    if m and m.group("name") not in STATEMENT_STARTERS:
        return ("call", m.group("name"), parse_args(m.group("args"), number))
    return MathParser(tokenize(text, number), text, number).parse()

CALL_RE = RUN_RE
WITH_CALL_RE = re.compile(r'^(?P<name>[A-Za-z_]\w*)\s+with\s+(?P<args>.+)$')

def split_args(text):
    protected = [(m.start(), m.end()) for m in re.finditer(r'random number between\s+\S+\s+and\s+\S+', text)]
    pieces, start, in_quotes, i = [], 0, False, 0
    while i < len(text):
        ch = text[i]
        if ch == '"':
            in_quotes = not in_quotes
        elif not in_quotes and not any(a <= i < b for a, b in protected):
            m = re.match(r'\s*,\s*|\s+and\s+', text[i:])
            if m:
                pieces.append(text[start:i])
                i += m.end()
                start = i
                continue
        i += 1
    pieces.append(text[start:])
    return [p.strip() for p in pieces]

def parse_args(text, number):
    if not text:
        return []
    pieces = split_args(text)
    if any(not p for p in pieces):
        raise CrimError(f"Line {number}: there's a missing value in this list of inputs.")
    return [parse_operand(p, number) for p in pieces]

def parse_params(text, number):
    if not text:
        return []
    names = [p.strip() for p in re.split(r'\s*,\s*|\s+and\s+', text.strip())]
    for name in names:
        check_name(name, number)
    if len(set(names)) != len(names):
        raise CrimError(f"Line {number}: an instruction can't use the same input name twice.")
    return names

def split_joined(text, number):
    pieces, start = [], 0
    for m in THEN_RE.finditer(text):
        if text.count('"', 0, m.start()) % 2 == 0:
            pieces.append(text[start:m.start()])
            start = m.end()
    pieces.append(text[start:])
    pieces = [p.strip() for p in pieces]
    if any(not p for p in pieces):
        raise CrimError(f"Line {number}: there's nothing between two pieces of this line.")
    return pieces

def parse_joined(text, number):
    return [parse_operand(p, number) for p in split_joined(text, number)]

def split_logic(text, word):
    protected = [(m.start(), m.end()) for m in re.finditer(r'random number between\s+\S+\s+and\s+\S+', text)]
    pieces, start, in_quotes, i = [], 0, False, 0
    needle = f" {word} "
    while i < len(text):
        if text[i] == '"':
            in_quotes = not in_quotes
        elif (not in_quotes and text.startswith(needle, i) and not any(a <= i < b for a, b in protected)):
            pieces.append(text[start:i])
            i += len(needle)
            start = i
            continue
        i += 1
    pieces.append(text[start:])
    return pieces

def parse_condition(text, number):
    text = text.strip()
    dangling = re.search(r'(?:^|\s)(and|or)$', text) or re.match(r'^(and|or)\s', text)
    if dangling:
        raise CrimError(f"Line {number}: there's nothing next to this '{dangling.group(1)}'.")
    for word, kind in (("or", "or"), ("and", "and")):
        pieces = split_logic(text, word)
        if len(pieces) > 1:
            if any(not p.strip() for p in pieces):
                raise CrimError(f"Line {number}: there's nothing next to this '{word}'.")
            return (kind, [parse_condition(p, number) for p in pieces])
    m = NOT_RE.match(text)
    if m:
        return ("not", parse_condition(m.group("rest"), number))
    return parse_simple_condition(text, number)

def leaf_conditions(cond):
    if cond and cond[0] in ("and", "or"):
        for c in cond[1]:
            yield from leaf_conditions(c)
    elif cond and cond[0] == "not":
        yield from leaf_conditions(cond[1])
    elif cond:
        yield cond

def parse_simple_condition(text, number):
    m = TOUCHING_RE.match(text)
    if m:
        return ("touching", parse_target(m.group("a"), number), parse_target(m.group("b"), number), bool(m.group("neg")))
    for suffix, kind in UNARY_CONDITIONS:
        if text.endswith(suffix):
            return (kind, parse_operand(text[:-len(suffix)], number))
    m = FILE_EXISTS_RE.match(text)
    if m:
        return ("file exists", parse_operand(m.group("file"), number), m.group("neg") != "exists")
    for pattern, kind in (
        (NOT_CONTAINS_RE, "not contains"), (CONTAINS_RE, "contains"), (STARTS_RE, "starts"), (ENDS_RE, "ends"),
    ):
        m = pattern.match(text)
        if m:
            return (kind, parse_operand(m.group("left"), number), parse_operand(m.group("right"), number))
    m = COMPARE_RE.match(text)
    if not m:
        raise CrimError(f"Line {number}: I don't understand this condition: {text!r}. Try things like: score is 5, score < 10, name contains \"a\", a is touching b, or join them with 'and' / 'or'.")
    op = COMPARATORS[re.sub(r"\s+", "", m.group("op"))]
    return ("compare", op, parse_operand(m.group("left"), number), parse_operand(m.group("right"), number))

def split_pipes(text):
    pieces, start, in_quotes = [], 0, False
    for i, ch in enumerate(text):
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == "|" and not in_quotes:
            pieces.append(text[start:i])
            start = i + 1
    pieces.append(text[start:])
    return [p.strip().strip(",").strip() for p in pieces]

def unquote(text):
    m = QUOTED_RE.match(text.strip())
    return m.group(1) if m else text.strip()

def parse_position_parts(value, number):
    text = value.strip()
    if not re.search(r"\bfrom\b", text, re.IGNORECASE):
        return None
    parts, seen = [], set()
    for piece in split_args(text):
        m = POS_PART_RE.match(piece)
        if not m:
            raise CrimError(f"Line {number}: I don't understand the position {value!r}. Try: 200 pixels from left, or: x pixels from left, y pixels from top.")
        side = m.group("side").lower()
        axis = "dx" if side in ("left", "right") else "dy"
        if axis in seen:
            raise CrimError(f"Line {number}: two {'left/right' if axis == 'dx' else 'top/bottom'} distances. Give at most one for each direction.")
        seen.add(axis)
        parts.append((side, parse_operand(m.group("expr"), number)))
    return parts

def compose_position(anchor):
    words = [anchor["v"]] if anchor["v"] != "center" else []
    if anchor["h"] != "center":
        words.append(anchor["h"])
    return " ".join(words) or "center"

def apply_position_parts(spec, parts, number):
    for side, node in parts:
        horizontal = side in ("left", "right")
        axis = "dx" if horizontal else "dy"
        spec["anchor"]["h" if horizontal else "v"] = side
        sign = 1 if side in ("left", "top") else -1
        spec["pos_expr"].pop(axis, None)
        if node[0] == "num":
            spec[axis] = sign * node[1]
        else:
            spec[axis] = 0
            spec["pos_expr"][axis] = (sign, node, number)
    spec["position"] = compose_position(spec["anchor"])

def apply_named_position(spec, place_name):
    anchor = {"h": "center", "v": "center"}
    for word in place_name.split():
        if word in ("left", "right"):
            anchor["h"] = word
        elif word in ("top", "bottom"):
            anchor["v"] = word
    spec["anchor"] = anchor
    spec["pos_expr"] = {}
    spec["dx"] = spec["dy"] = 0
    spec["position"] = compose_position(anchor)

def normalize_position(value, number):
    place = re.sub(r"^at\s+", "", value.lower().strip()).replace("-", " ")
    place = place.replace("upper", "top").replace("lower", "bottom").replace("middle", "center")
    place = re.sub(r"\s+corner$", "", place).strip()
    place = re.sub(r"\s+", " ", place)
    if place not in POSITIONS:
        raise CrimError(f"Line {number}: I don't know the position {value!r}. Try: {', '.join(POSITIONS)}.")
    return place

def parse_percent(text, number):
    m = PERCENT_RE.match(text.strip())
    if not m or float(m.group(1)) > 100:
        raise CrimError(f"Line {number}: opacity should look like 35%, between 0% and 100%.")
    return float(m.group(1)) / 100

def parse_pixels(text, label, number):
    m = PIXELS_RE.match(text.strip())
    if not m or int(m.group(1)) == 0:
        raise CrimError(f"Line {number}: {label} should be a whole number of pixels, like 360 or 20 pixels.")
    return int(m.group(1))

def parse_rotation(text, number):
    match = ROTATION_RE.match(text.strip())
    if not match:
        raise CrimError(f"Line {number}: rotation should be a number of degrees, like '90 degrees'.")
    rotation = float(match.group(1)) % 360
    return int(rotation) if rotation.is_integer() else rotation

def normalize_key(text, number):
    key = re.sub(r"^the\s+", "", text.strip().lower())
    key = re.sub(r"\s+key$", "", key)
    key = KEY_ALIASES.get(key, key)
    if key not in KEYMAP:
        raise CrimError(f"Line {number}: I don't know the key {text!r}.")
    return key

def parse_key_condition(text, default_mode, number):
    text = text.strip()
    dangling = re.search(r"(?:^|\s)(and|or)$", text) or re.match(r"^(and|or)\s", text)
    if dangling:
        raise CrimError(f"Line {number}: there's no key next to this '{dangling.group(1)}'.")
    def term(piece):
        piece = piece.strip()
        if not piece:
            raise CrimError(f"Line {number}: there's a key missing next to an 'and' / 'or'.")
        mode = default_mode
        m = KEY_TERM_RE.match(piece)
        if m:
            piece, mode = m.group("key"), m.group("mode")
        return ("key", normalize_key(piece, number), mode)
    groups = []
    for chunk in split_logic(text, "or"):
        terms = [term(t) for t in split_logic(chunk, "and")]
        groups.append(terms[0] if len(terms) == 1 else ("and", terms))
    return groups[0] if len(groups) == 1 else ("or", groups)

def key_names(cond):
    if cond[0] == "key":
        yield cond[1]
    else:
        for c in cond[1]:
            yield from key_names(c)

def check_that_targets(body, allowed):
    for stmt in body:
        kind = stmt[0]
        if kind in ("set_opacity", "set_color", "set_shape", "set_rotation", "set_size", "move", "set_pos"):
            target = stmt[1]
            if target[0] == "that" and target[1] not in allowed:
                name = target[1]
                raise CrimError(f"Line {stmt[-1]}: 'that {name}' only works inside 'when ... touches {name}', or inside a click handler on {name}.")
        elif kind == "chain":
            for cond, _needs_number, clause_body, line in stmt[1]:
                for leaf in leaf_conditions(cond):
                    if leaf[0] == "touching":
                        for target in leaf[1:3]:
                            if target[0] == "that" and target[1] not in allowed:
                                raise CrimError(f"Line {line}: 'that {target[1]}' only works inside 'when ... touches {target[1]}', or inside a click handler on {target[1]}.")
                check_that_targets(clause_body, allowed)
        elif kind in ("repeat", "always", "forever"):
            check_that_targets(stmt[2] if kind == "repeat" else (stmt[2] if kind == "while" else stmt[1]), allowed)
        elif kind == "while":
            check_that_targets(stmt[2], allowed)
        elif kind == "for_each":
            check_that_targets(stmt[3], allowed)

def parse_target(text, number):
    text = text.strip()
    m = re.fullmatch(r"that\s+(\w+)", text)
    if m:
        return ("that", m.group(1))
    if NAME_RE.match(text):
        return ("name", text)
    raise CrimError(f"Line {number}: I don't understand {text!r}. Use a name like mycat, or 'that coin'.")

def parse_shape(value, number):
    m = SHAPE_RE.match(value.strip().lower())
    if not m:
        raise CrimError(f"Line {number}: I don't understand the shape {value!r}. Try '4 sides' or 'circle'.")
    if m.group(2):
        return ("circle", 0)
    sides = int(m.group(1))
    if sides < 3:
        raise CrimError(f"Line {number}: a shape needs at least 3 sides.")
    return ("polygon", sides)



# ---------------------------------------------------------------- tweens (easing)

def _poly_in(n): return lambda t: t ** n
def _poly_out(n): return lambda t: 1 - (1 - t) ** n
def _poly_inout(n): return lambda t: 2 ** (n - 1) * t ** n if t < 0.5 else 1 - (-2 * t + 2) ** n / 2
def _bounce_out(t):
    n1, d1 = 7.5625, 2.75
    if t < 1 / d1: return n1 * t * t
    if t < 2 / d1: t -= 1.5 / d1; return n1 * t * t + 0.75
    if t < 2.5 / d1: t -= 2.25 / d1; return n1 * t * t + 0.9375
    t -= 2.625 / d1; return n1 * t * t + 0.984375
_C1 = 1.70158
_C2 = _C1 * 1.525
_C3 = _C1 + 1
_C4 = 2 * math.pi / 3
_C5 = 2 * math.pi / 4.5
def _elastic_in(t): return t if t in (0, 1) else -(2 ** (10 * t - 10)) * math.sin((10 * t - 10.75) * _C4)
def _elastic_out(t): return t if t in (0, 1) else 2 ** (-10 * t) * math.sin((10 * t - 0.75) * _C4) + 1
def _elastic_inout(t):
    if t in (0, 1): return t
    if t < 0.5: return -(2 ** (20 * t - 10) * math.sin((20 * t - 11.125) * _C5)) / 2
    return 2 ** (-20 * t + 10) * math.sin((20 * t - 11.125) * _C5) / 2 + 1
def _expo_in(t): return 0.0 if t == 0 else 2 ** (10 * t - 10)
def _expo_out(t): return 1.0 if t == 1 else 1 - 2 ** (-10 * t)
def _expo_inout(t):
    if t in (0, 1): return t
    return 2 ** (20 * t - 10) / 2 if t < 0.5 else (2 - 2 ** (-20 * t + 10)) / 2

EASING_FAMILIES = {
    "sine": (lambda t: 1 - math.cos(t * math.pi / 2), lambda t: math.sin(t * math.pi / 2), lambda t: -(math.cos(math.pi * t) - 1) / 2),
    "quad": (_poly_in(2), _poly_out(2), _poly_inout(2)),
    "cubic": (_poly_in(3), _poly_out(3), _poly_inout(3)),
    "quart": (_poly_in(4), _poly_out(4), _poly_inout(4)),
    "quint": (_poly_in(5), _poly_out(5), _poly_inout(5)),
    "exponential": (_expo_in, _expo_out, _expo_inout),
    "circular": (lambda t: 1 - math.sqrt(1 - t * t), lambda t: math.sqrt(1 - (t - 1) ** 2),
                 lambda t: (1 - math.sqrt(1 - (2 * t) ** 2)) / 2 if t < 0.5 else (math.sqrt(1 - (-2 * t + 2) ** 2) + 1) / 2),
    "back": (lambda t: _C3 * t ** 3 - _C1 * t ** 2, lambda t: 1 + _C3 * (t - 1) ** 3 + _C1 * (t - 1) ** 2,
             lambda t: ((2 * t) ** 2 * ((_C2 + 1) * 2 * t - _C2)) / 2 if t < 0.5 else ((2 * t - 2) ** 2 * ((_C2 + 1) * (2 * t - 2) + _C2) + 2) / 2),
    "elastic": (_elastic_in, _elastic_out, _elastic_inout),
    "bounce": (lambda t: 1 - _bounce_out(1 - t), _bounce_out,
               lambda t: (1 - _bounce_out(1 - 2 * t)) / 2 if t < 0.5 else (1 + _bounce_out(2 * t - 1)) / 2),
}
FAMILY_ALIASES = {"quadratic": "quad", "quartic": "quart", "quintic": "quint", "expo": "exponential", "circ": "circular"}
EASINGS = {"linear": lambda t: t}
for _fam, (_in, _out, _inout) in EASING_FAMILIES.items():
    EASINGS[f"{_fam} in"], EASINGS[f"{_fam} out"], EASINGS[f"{_fam} in out"] = _in, _out, _inout
    EASINGS[_fam] = _out  # a bare family name means "out"
for _alias, _fam in FAMILY_ALIASES.items():
    for _suffix in ("", " in", " out", " in out"): EASINGS[_alias + _suffix] = EASINGS[_fam + _suffix]
EASINGS["smooth"] = EASINGS["sine in out"]
EASINGS["ease"] = EASINGS["quad in out"]
EASINGS["ease in"], EASINGS["ease out"], EASINGS["ease in out"] = EASINGS["quad in"], EASINGS["quad out"], EASINGS["quad in out"]
STYLE_HELP = "linear, smooth, quad, cubic, quart, quint, sine, exponential, circular, back, elastic, bounce (add in / out / in out, like 'exponential out')"

TWEEN_RE = re.compile(r"^(?P<verb>move|slide)\s+(?P<target>(?:that\s+)?\w+)\s+(?P<what>.+?)\s+(?P<word>in|over)\s+(?P<dur>.+?)\s*seconds?"
                      r"(?:(?:\s*,\s*|\s+with\s+)(?:with\s+)?(?P<style>[A-Za-z][A-Za-z ]*?))?$", re.IGNORECASE)
TWEEN_MOVE_PART = re.compile(r"^(left|right|up|down)\s+(.+?)(?:\s+pixels?)?$", re.IGNORECASE)
TWEEN_PROP_PART = re.compile(r"^(x|y|opacity|rotation)\s+(.+?)(?:\s*(?:pixels?|px|degrees?|%))?$", re.IGNORECASE)

def parse_tween(m, number):
    verb = m.group("verb").lower()
    target = parse_target(m.group("target"), number)
    what = m.group("what").strip()
    changes = []  # (key, mode, node, shown_name)
    if verb == "move":
        if m.group("word").lower() != "in": return None
        if not re.match(r"(?i)^(left|right|up|down)\b", what): return None
        for part in re.split(r"(?i)\s+and\s+(?=(?:left|right|up|down)\b)", what):
            pm = TWEEN_MOVE_PART.match(part.strip())
            if not pm: raise CrimError(f"Line {number}: I don't understand {part!r}. Try something like: move hero right 200 pixels and up 100 pixels in 2 seconds")
            direction = pm.group(1).lower()
            key = "dx" if direction in ("left", "right") else "dy"
            if any(c[0] == key for c in changes): raise CrimError(f"Line {number}: you can only move one way along each direction. Pick one of left/right and one of up/down.")
            changes.append((key, "by", parse_operand(pm.group(2).strip(), number), direction))
    else:
        if not re.match(r"(?i)^to\s+", what): raise CrimError(f"Line {number}: say where it goes, like: slide hero to x 600 over 2 seconds")
        for part in re.split(r"(?i)\s+and\s+(?=(?:x|y|opacity|rotation)\b)", what[2:].strip()):
            pm = TWEEN_PROP_PART.match(part.strip())
            if not pm: raise CrimError(f"Line {number}: I can slide x, y, opacity and rotation, but I don't understand {part!r}. Try: slide hero to x 600 and y 200 over 2 seconds")
            name = pm.group(1).lower()
            key = {"x": "dx", "y": "dy"}.get(name, name)
            if any(c[0] == key for c in changes): raise CrimError(f"Line {number}: {name} appears twice in this line.")
            changes.append((key, "to", parse_operand(pm.group(2).strip(), number), name))
    style = re.sub(r"\s+", " ", (m.group("style") or "linear").strip().lower())
    if style.startswith("ease ") and style not in EASINGS: style = style[5:]
    if style not in EASINGS:
        raise CrimError(f"Line {number}: I don't know the style {m.group('style')!r}. The styles are: {STYLE_HELP}.")
    return ("tween", target, changes, parse_operand(m.group("dur").strip(), number), style, number)

PARTICLE_DETAILS = ("color / colors", "size", "amount", "rate", "speed", "lifetime", "direction", "spread", "gravity", "shape", "fade out", "shrink")
_NUM = r"-?\d+(?:\.\d+)?"
_RANGE = rf"(?P<a>{_NUM})(?:\s*(?:to|-)\s*(?P<b>{_NUM}))?"
PD_COLOR_RE = re.compile(r"^colou?rs?\s+(?:is|are)\s+(?P<v>.+)$", re.IGNORECASE)
PD_SIZE_RE = re.compile(rf"^size\s+is\s+{_RANGE}(?:\s*(?:pixels?|px))?$", re.IGNORECASE)
PD_AMOUNT_RE = re.compile(r"^amount\s+is\s+(?P<a>\d+)(?:\s+particles?)?$", re.IGNORECASE)
PD_RATE_RE = re.compile(r"^rate\s+is\s+(?P<a>\d+(?:\.\d+)?)(?:\s+(?:particles?\s+)?per\s+second)?$", re.IGNORECASE)
PD_SPEED_RE = re.compile(rf"^speed\s+is\s+{_RANGE}(?:\s*(?:pixels?|px)(?:\s+per\s+second)?)?$", re.IGNORECASE)
PD_LIFE_RE = re.compile(rf"^(?:lifetime|life)\s+is\s+{_RANGE}(?:\s*seconds?)?$", re.IGNORECASE)
PD_DIRECTION_RE = re.compile(r"^direction\s+is\s+(?P<v>.+)$", re.IGNORECASE)
PD_SPREAD_RE = re.compile(rf"^spread\s+is\s+(?P<a>{_NUM})(?:\s*degrees?)?$", re.IGNORECASE)
PD_GRAVITY_RE = re.compile(rf"^gravity\s+is\s+(?P<a>{_NUM})(?:\s*(?:pixels?)?(?:\s+per\s+second)?)?$", re.IGNORECASE)
PD_SHAPE_RE = re.compile(r"^shape\s+is\s+(?P<v>.+)$", re.IGNORECASE)
PD_FADE_RE = re.compile(r"^fade(?:s)?(?:\s+out)?$", re.IGNORECASE)
PD_SHRINK_RE = re.compile(r"^shrink(?:s)?(?:\s+away)?$", re.IGNORECASE)
DIRECTIONS = {"up": 0.0, "right": 90.0, "down": 180.0, "left": 270.0}

def _range(m, number, what, low=0.0, high=1e6):
    a = float(m.group("a"))
    b = float(m.group("b")) if m.group("b") is not None else a
    if a > b: a, b = b, a
    if a < low or b > high:
        raise CrimError(f"Line {number}: {what} should be between {low:g} and {high:g}.")
    return (a, b)

def parse_particles_element(lines, pos, name, number):
    spec = {
        "kind": "particles", "position": "center", "opacity": 1.0, "on_click": None, "dx": 0, "dy": 0,
        "rotation": 0, "anchor": {"h": "center", "v": "center"}, "pos_expr": {},
        "colors": [resolve_color("white", number)], "size": (4.0, 4.0), "amount": 20, "rate": 30.0,
        "speed": (60.0, 160.0), "lifetime": (0.6, 1.2), "direction": 0.0, "spread": 360.0,
        "gravity": 0.0, "shape": ("circle", 0), "fade": False, "shrink": False,
    }
    closer = re.compile(rf"^end\s+{re.escape(name)}\s+(?:details|definition)$")
    pos += 1
    while pos < len(lines):
        text, n = lines[pos]
        pos += 1
        if closer.match(text):
            return ("element", name, spec, "particles", number), pos
        if "|" in text:
            raise CrimError(f"Line {n}: particles don't use a | here. Write one detail per line.")
        m = PD_COLOR_RE.match(text)
        if m:
            parts = [unquote(c.strip()) for c in split_commas(m.group("v"))]
            if not parts or any(not c for c in parts):
                raise CrimError(f"Line {n}: 'color is' needs at least one color, like: color is orange")
            spec["colors"] = [resolve_color(c, n) for c in parts]
            continue
        m = PD_SIZE_RE.match(text)
        if m: spec["size"] = _range(m, n, "size", 1, 200); continue
        m = PD_AMOUNT_RE.match(text)
        if m:
            amount = int(m.group("a"))
            if not 1 <= amount <= 1000: raise CrimError(f"Line {n}: amount should be between 1 and 1000 particles.")
            spec["amount"] = amount
            continue
        m = PD_RATE_RE.match(text)
        if m:
            rate = float(m.group("a"))
            if not 0 < rate <= 1000: raise CrimError(f"Line {n}: rate should be between 1 and 1000 particles per second.")
            spec["rate"] = rate
            continue
        m = PD_SPEED_RE.match(text)
        if m: spec["speed"] = _range(m, n, "speed", 0, 5000); continue
        m = PD_LIFE_RE.match(text)
        if m:
            spec["lifetime"] = _range(m, n, "lifetime", 0.05, 60)
            continue
        m = PD_DIRECTION_RE.match(text)
        if m:
            v = m.group("v").strip().lower()
            if v in DIRECTIONS: spec["direction"] = DIRECTIONS[v]
            else:
                dm = re.fullmatch(rf"({_NUM})(?:\s*degrees?)?", v)
                if not dm: raise CrimError(f"Line {n}: direction should be up, down, left, right, or a number of degrees (0 is up, 90 is right).")
                spec["direction"] = float(dm.group(1)) % 360
            continue
        m = PD_SPREAD_RE.match(text)
        if m:
            spread = float(m.group("a"))
            if not 0 <= spread <= 360: raise CrimError(f"Line {n}: spread should be between 0 and 360 degrees.")
            spec["spread"] = spread
            continue
        m = PD_GRAVITY_RE.match(text)
        if m: spec["gravity"] = float(m.group("a")); continue
        m = PD_SHAPE_RE.match(text)
        if m:
            v = m.group("v").strip().lower()
            spec["shape"] = parse_shape({"square": "4 sides", "triangle": "3 sides", "diamond": "4 sides"}.get(v, v), n)
            continue
        if PD_FADE_RE.match(text): spec["fade"] = True; continue
        if PD_SHRINK_RE.match(text): spec["shrink"] = True; continue
        raise CrimError(f"Line {n}: I don't understand this particle detail: {text!r}. Particles can have: {', '.join(PARTICLE_DETAILS)}.")
    raise CrimError(f"Line {number}: '{name}' never gets closed. Add 'end {name} details' after it.")

def split_commas(text):
    pieces, start, in_quotes = [], 0, False
    for i, ch in enumerate(text):
        if ch == '"': in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            pieces.append(text[start:i]); start = i + 1
    pieces.append(text[start:])
    return pieces

def parse_anchor(text, number):
    t = text.strip()
    if t.lower() in POSITIONS: return ("place", t.lower())
    m = re.fullmatch(r"that\s+(\w+)", t)
    if m: return ("target", ("that", m.group(1)))
    if NAME_RE.match(t): return ("target", ("name", t))
    pieces = split_args(t)
    if len(pieces) == 2 and all(pieces):
        return ("xy", parse_operand(pieces[0], number), parse_operand(pieces[1], number))
    raise CrimError(f"Line {number}: I don't understand where {text!r} is. Use a thing's name (burst sparks at hero), a spot like center, or two numbers (burst sparks at 100 and 200).")

def parse_tile_element(lines, pos, name, number):
    spec = {"kind": "tile", "w": 1, "h": 1, "texture": None, "color": None, "on_click": None, "on_click_right": None, "on_click_middle": None}
    closer = re.compile(rf"^end\s+{re.escape(name)}\s+(?:details|definition)$")
    pos += 1
    while pos < len(lines):
        text, n = lines[pos]
        if closer.match(text):
            if spec["texture"] is None and spec["color"] is None:
                raise CrimError(f"Line {number}: '{name}' needs a 'texture is grass.png' line (or a 'color is ...' line).")
            return ("element", name, spec, "tile", number), pos + 1
        wm = WHEN_RE.match(text)
        if wm:
            click_key = CLICK_KEYS[wm.group("button") or "left"]
            what = f"when {wm.group('button')} clicked" if wm.group("button") else "when clicked"
            if spec[click_key] is not None:
                raise CrimError(f"Line {n}: '{name}' already has a '{what}' part.")
            body, pos = parse_block(lines, pos + 1, ("click handler", n), hint=f"Add 'end {name} details' after it.")
            if not body:
                raise CrimError(f"Line {n}: there's nothing to do after '{what}'.")
            check_that_targets(body, {name})
            spec[click_key] = body
            continue
        m = TILE_SIZE_RE.match(text)
        if m:
            w, h = float(m.group("w")), float(m.group("h"))
            if w <= 0 or h <= 0: raise CrimError(f"Line {n}: a tile has to be at least a little bigger than 0 x 0.")
            spec["w"], spec["h"] = (int(w) if w.is_integer() else w), (int(h) if h.is_integer() else h)
            pos += 1
            continue
        m = TILE_TEXTURE_RE.match(text)
        if m:
            value = m.group("file").strip()
            spec["texture"] = unquote(value) if value[:1] == '"' and value[-1:] == '"' and len(value) > 1 else value
            if not spec["texture"]: raise CrimError(f"Line {n}: 'texture is' needs a picture file, like: texture is grass.png")
            pos += 1
            continue
        if re.match(r"^color\s+is\b", text):
            temp = {"kind": "shape", "color": "white"}
            parse_detail(text, n, temp)
            spec["color"] = temp["color"]
            pos += 1
            continue
        raise CrimError(f"Line {n}: I don't understand this detail: {text!r}. A tile can have: size (like 'size is 1 x 1'), texture (like 'texture is grass.png') and color.")
    raise CrimError(f"Line {number}: '{name}' never gets closed. Add 'end {name} details' after it.")

def parse_element(lines, pos, name, kind, number):
    if kind == "tile":
        return parse_tile_element(lines, pos, name, number)
    if kind == "particles":
        return parse_particles_element(lines, pos, name, number)
    if kind == "character":
        spec = {"kind": "character"}
    elif kind == "sound":
        spec = {"kind": "sound", "sound": None, "volume": 1.0, "speed": 1.0, "pitch": 1.0, "reverse": False}
    else:
        spec = {
            "kind": kind, "position": "center", "opacity": 1.0, "on_click": None, "on_click_right": None, "on_click_middle": None, "dx": 0, "dy": 0,
            "rotation": 0, "anchor": {"h": "center", "v": "center"}, "pos_expr": {},
        }
        if kind == "text":
            spec.update(text=None, font="Sans Serif", size=48, color="white")
        elif kind == "image":
            spec.update(picture=None, width=None, height=None)
        elif kind == "list":
            spec.update(items=None)
        elif kind == "grid":
            spec.update(rows=None, columns=None, gap=10, shape=None, width=50, height=50, color="white")
        else:
            spec.update(shape=None, width=100, height=100, color="white")
    closer = re.compile(rf"^end\s+{re.escape(name)}\s+(?:details|definition)$")
    pos += 1
    while pos < len(lines):
        text, n = lines[pos]
        if closer.match(text):
            if kind not in ("character", "sound"):
                key, what = REQUIRED[kind]
                if key and spec[key] is None:
                    raise CrimError(f"Line {number}: '{name}' needs {what}.")
            elif kind == "sound" and spec["sound"] is None:
                raise CrimError(f"Line {number}: '{name}' needs a 'sound is \"file.mp3\"' line.")
            return ("element", name, spec, kind, number), pos + 1
        wm = WHEN_RE.match(text)
        if wm:
            if kind in ("character", "sound"):
                raise CrimError(f"Line {n}: {kind}s can't be clicked.")
            click_key = CLICK_KEYS[wm.group("button") or "left"]
            what = f"when {wm.group('button')} clicked" if wm.group("button") else "when clicked"
            if spec.get(click_key) is not None:
                raise CrimError(f"Line {n}: '{name}' already has a '{what}' part.")
            body, pos = parse_block(lines, pos + 1, ("click handler", n), hint=f"Add 'end {name} details' after it.")
            if not body:
                raise CrimError(f"Line {n}: there's nothing to do after '{what}'.")
            check_that_targets(body, {name})
            spec[click_key] = body
            continue
        if kind == "sound" and REVERSE_RE.match(text):
            spec["reverse"] = True
            pos += 1
            continue
        parse_detail(text, n, spec)
        pos += 1
    raise CrimError(f"Line {number}: '{name}' never gets closed. Add 'end {name} details' after it.")

def parse_detail(text, number, spec):
    head, *mods = split_pipes(text)
    mods = [m for m in mods if m]
    kind = spec["kind"]
    allowed = ", ".join(sorted(KIND_DETAILS[kind])) if KIND_DETAILS[kind] else "anything"
    a_kind = ("an " if kind == "image" else "a ") + kind
    pf = POS_FROM_RE.match(head)
    if pf:
        here = KIND_DETAILS[kind]
        if not here or "position" not in here:
            raise CrimError(f"Line {number}: {a_kind} doesn't have 'position'. {a_kind.capitalize()} can have: {allowed}.")
        if mods:
            raise CrimError(f"Line {number}: 'position' doesn't take extra options after a |.")
        amount = re.sub(r"\s*(?:pixels?|px)$", "", pf.group("value").strip(), flags=re.IGNORECASE)
        apply_position_parts(spec, [(pf.group("side").lower(), parse_operand(amount, number))], number)
        return
    m = DETAIL_RE.match(head)
    if not m and re.fullmatch(r"color\s+(?:is|says)", head):
        raise CrimError(f"Line {number}: 'color is' has nothing after it. A # starts a comment, so write hex colors in quotes, like \"#800080\".")
    if not m:
        raise CrimError(f"Line {number}: I don't understand this detail: {text!r}. {a_kind.capitalize()} can have: {allowed}.")
    key, verb, value = m.group("key"), m.group("verb"), m.group("value").strip()
    if KIND_DETAILS[kind] is not None and key not in KIND_DETAILS[kind]:
        raise CrimError(f"Line {number}: {a_kind} doesn't have '{key}'. {a_kind.capitalize()} can have: {allowed}.")
    if kind == "character":
        if value.startswith('"') and value.endswith('"'):
            spec[key] = unquote(value)
        else:
            n_val = to_number(value)
            spec[key] = n_val if n_val is not None else value
        return
    if verb == "says" and key != "text":
        raise CrimError(f"Line {number}: only text can use 'says'. Use '{key} is ...'.")
    if key == "items":
        val_str = value.strip("[]")
        items = []
        for x in val_str.split(","):
            x = x.strip()
            if not x: continue
            n = to_number(x)
            items.append(n if n is not None else unquote(x))
        spec["items"] = items
        return
    if key == "text":
        if value == "time":
            info = {"timezone": None, "milliseconds": False}
            for mod in mods:
                tz = TIMEZONE_MOD_RE.match(mod)
                inc = INCLUDE_MOD_RE.match(mod)
                if tz:
                    name = tz.group("tz").strip()
                    info["timezone"] = TIMEZONES.get(name.lower().replace("_", " "), name.replace(" ", "_"))
                elif inc and inc.group("what") == "milliseconds":
                    info["milliseconds"] = True
                else:
                    raise CrimError(f"Line {number}: I don't understand {mod!r} for time.")
            spec["text"] = ("time", info)
        else:
            if mods:
                raise CrimError(f"Line {number}: only time can have extra options after a |.")
            spec["text"] = ("expr", parse_joined(value, number))
        return
    if key == "color":
        spec["color"] = unquote(value)
        resolve_color(spec["color"], number)
        for mod in mods:
            op = OPACITY_MOD_RE.match(mod)
            if not op or float(op.group("n")) > 100:
                raise CrimError(f"Line {number}: I don't understand {mod!r} for color.")
            spec["opacity"] = float(op.group("n")) / 100
        return
    if mods:
        raise CrimError(f"Line {number}: '{key}' doesn't take extra options after a |.")
    if kind == "sound":
        if key == "sound":
            spec["sound"] = unquote(value)
        elif key == "volume":
            spec["volume"] = parse_percent(value, number)
        elif key in ("speed", "pitch"):
            n_val = to_number(value)
            if n_val is None:
                raise CrimError(f"Line {number}: {key} must be a number.")
            spec[key] = n_val
        return
    if key == "position":
        parts = parse_position_parts(value, number)
        if parts:
            apply_position_parts(spec, parts, number)
        else:
            apply_named_position(spec, normalize_position(value, number))
    elif key == "opacity":
        spec["opacity"] = parse_percent(value, number)
    elif key == "rotation":
        spec["rotation"] = parse_rotation(value, number)
    elif key == "font":
        spec["font"] = unquote(value)
    elif key == "size":
        spec["size"] = parse_pixels(value, "size", number)
    elif key in ("width", "height", "rows", "columns", "gap"):
        spec[key] = parse_pixels(value, key, number)
    elif key == "picture":
        spec["picture"] = unquote(value)
    elif key == "hitbox":
        hitbox = HITBOX_RE.match(value.lower())
        if not hitbox or int(hitbox.group("w")) == 0 or int(hitbox.group("h")) == 0:
            raise CrimError(f"Line {number}: hitbox should be positive dimensions, like '10 by 20 pixels'.")
        spec["hitbox"] = (int(hitbox.group("w")), int(hitbox.group("h")))
    else:
        spec["shape"] = parse_shape(value, number)

def expand_use_lines(lines):
    """'use a, b and c' becomes three 'use' lines (same line number), so the rest of the parser only sees one module per line."""
    out = []
    for text, number in lines:
        m = USES_LIST_RE.match(text)
        if m:
            out.extend((f"use {name}", number) for name in USE_SPLIT_RE.split(m.group("names")))
        else:
            out.append((text, number))
    return out

PARSE_DEFINED = set()   # instruction names defined so far in the program being read (lets a lone name be a call)

def parse_program(lines):
    PARSE_DEFINED.clear()
    lines = expand_use_lines(lines)
    stmts, pos = parse_block(lines, 0, None)
    if pos < len(lines):
        text, number = lines[pos]
        if END_RE.match(text) or ELEMENT_END_RE.match(text):
            raise CrimError(f"Line {number}: this '{text}' has nothing to close.")
        raise CrimError(f"Line {number}: this needs an 'if' before it.")
    return stmts

def parse_block(lines, pos, opener, hint=None):
    stmts = []
    while pos < len(lines):
        text, _ = lines[pos]
        if CLAUSE_RE.match(text) or END_RE.match(text) or ELEMENT_END_RE.match(text):
            return stmts, pos
        if opener and opener[0] == "click handler" and WHEN_RE.match(text):
            return stmts, pos       # the next click handler of the same thing starts here
        stmt, pos = parse_statement(lines, pos)
        stmts.append(stmt)
    if opener:
        kind, number = opener
        advice = hint or f"Add 'end {kind}' after it."
        raise CrimError(f"Line {number}: this {kind} never gets closed. {advice}")
    return stmts, pos

def expect_end(lines, pos, kind, open_number):
    text, number = lines[pos]
    m = END_RE.match(text)
    if not m or m.group("what") != kind:
        raise CrimError(f"Line {number}: I expected 'end {kind}' here to close the {kind} from line {open_number}, but found {text!r}.")
    return pos + 1

def parse_statement(lines, pos):
    text, number = lines[pos]
    if text.startswith("if "):
        return parse_chain(lines, pos)
    m = FOR_EACH_RE.match(text)
    if m:
        check_name(m.group("var"), number)
        list_ref = m.group("list")
        if " of " in list_ref:
            list_ref = ("expr", parse_operand(list_ref, number))
        else:
            check_name(list_ref, number)
        body, p = parse_block(lines, pos + 1, ("for each", number))
        return ("for_each", m.group("var"), list_ref, body, number), expect_end(lines, p, "for each", number)
    m = USES_RE.match(text)
    if m:
        name = m.group("module")
        if name not in MODULES and not find_rose_module(name):
            installed = rose_module_names()
            raise CrimError(f"Line {number}: I don't know a module called '{name}'.{suggest(name, list(MODULES) + installed)} The built-in modules are: {', '.join(MODULES)}."
                            + (f" Installed rose modules: {', '.join(installed)}." if installed else "")
                            + f" If '{name}' is a rose module, try: rose download {name}")
        return ("uses", m.group("module"), number), pos + 1
    if OPEN_DISPLAY_RE.match(text):
        return ("open_display", number), pos + 1
    if WHEN_RE.match(text):
        raise CrimError(f"Line {number}: '{text.rstrip(':, ').replace(', do', '')}' goes inside a thing's or tile's details, once, before its 'end ... details' line. To react to a click anywhere, write: when the display is clicked, do:")
    m = WHEN_CLICK_RE.match(text)
    if m:
        body, p = parse_block(lines, pos + 1, ("when", number))
        if not body:
            raise CrimError(f"Line {number}: there's nothing to do after this 'when'.")
        check_that_targets(body, set())
        return ("when_click", m.group("target"), m.group("button") or "left", body, number), expect_end(lines, p, "when", number)
    m = WHEN_KEY_RE.match(text)
    if m:
        cond = parse_key_condition(m.group("key"), m.group("mode"), number)
        body, p = parse_block(lines, pos + 1, ("when", number))
        if not body:
            raise CrimError(f"Line {number}: there's nothing to do after this 'when'.")
        check_that_targets(body, set())
        return ("when_key", cond, m.group("mode"), body, number), expect_end(lines, p, "when", number)
    m = WHEN_TOUCH_RE.match(text)
    if m:
        check_name(m.group("a"), number)
        check_name(m.group("b"), number)
        body, p = parse_block(lines, pos + 1, ("when", number))
        if not body:
            raise CrimError(f"Line {number}: there's nothing to do after this 'when'.")
        check_that_targets(body, {m.group("a"), m.group("b")})
        return ("when_touch", m.group("a"), m.group("b"), body, number), expect_end(lines, p, "when", number)
    if text.startswith("when "):
        raise CrimError(f"Line {number}: I don't understand this 'when' line. Try 'when right arrow is held, do:' or 'when mycat touches coin, do:'.")
    m = WINDOW_RE.match(text)
    if m:
        key, value = m.group("key"), m.group("value").strip()
        if key == "background":
            value = unquote(value)
            if value.lower().endswith(IMAGE_EXTENSIONS):
                key = "background_image"        # display background is "board.png"  (a picture instead of a color)
            else:
                resolve_color(value, number)
        else:
            value = parse_pixels(value, key, number)
        return ("window", key, value, number), pos + 1
    m = SHOW_RE.match(text)
    if m:
        return ("show", m.group("name"), number), pos + 1
    m = SET_OF_RE.match(text)
    if m:
        if m.group("prop") in ("x", "y"):
            return ("set_pos", parse_target(m.group("name"), number), m.group("prop"), parse_operand(m.group("value").strip(), number), number), pos + 1
        if m.group("prop") == "color":
            color = parse_color_value(m.group("value"), number)
            return ("set_color", parse_target(m.group("name"), number), color, number), pos + 1
        if m.group("prop") == "shape":
            shape = parse_shape(unquote(m.group("value").strip()), number)
            return ("set_shape", parse_target(m.group("name"), number), shape, number), pos + 1
        if m.group("prop") == "rotation":
            value = re.sub(r"\s+degrees?$", "", m.group("value").strip(), flags=re.IGNORECASE)
            return ("set_rotation", parse_target(m.group("name"), number), parse_operand(value, number), number), pos + 1
        if m.group("prop") in ("width", "height"):
            value = re.sub(r"\s*(?:pixels?|px)$", "", m.group("value").strip(), flags=re.IGNORECASE)
            return ("set_size", parse_target(m.group("name"), number), m.group("prop"), parse_operand(value, number), number), pos + 1
        if m.group("prop") != "opacity":
            raise CrimError(f"Line {number}: I can change 'opacity', 'x', 'y', 'width', 'height', 'color', 'shape' and 'rotation' for now, not {m.group('prop')!r}.")
        value = m.group("value").strip()
        if value.endswith("%"):
            value = value[:-1]
        return ("set_opacity", parse_target(m.group("name"), number), parse_operand(value, number), number), pos + 1
    m = MOVE_LEVEL_RE.match(text)
    if m:
        return ("move_level", m.group("var"), m.group("dir"), parse_operand(m.group("amount"), number), number), pos + 1
    m = TWEEN_RE.match(text)
    if m:
        stmt = parse_tween(m, number)
        if stmt: return stmt, pos + 1
    m = MOVE_RE.match(text)
    if m:
        amount = parse_operand(m.group("amount"), number)
        return ("move", parse_target(m.group("target"), number), m.group("dir"), amount, number), pos + 1
    if text.startswith("move "):
        raise CrimError(f"Line {number}: say which way, like 'move mycat right 10 pixels' (left, right, up, or down).")
    m = CHANGE_RE.match(text)
    if m:
        check_name(m.group("name"), number)
        idx = parse_operand(m.group("idx"), number) if m.group("idx") else None
        return ("change", m.group("name"), m.group("prop"), idx, parse_operand(m.group("amount"), number), number), pos + 1
    m = PLAY_RE.match(text)
    if m:
        return ("play", unquote(m.group("file")), number), pos + 1
    m = BUILD_LEVEL_RE.match(text)
    if m:
        opts = {}
        for piece in split_args(m.group("opts") or ""):
            for key, rx in LEVEL_OPTION_RES.items():
                om = rx.match(piece.strip())
                if om:
                    if key in opts:
                        raise CrimError(f"Line {number}: '{key}' is given twice in this 'build level' line.")
                    opts[key] = parse_operand(om.group("v"), number)
                    break
            else:
                raise CrimError(f"Line {number}: I don't understand {piece.strip()!r} in 'build level'. Try: build level mylevel, tile size is 40 pixels, ground is 550 pixels from top, start is 800 pixels from left")
        return ("build_level", m.group("var"), opts, number), pos + 1
    if text.startswith("build "):
        raise CrimError(f"Line {number}: to place a level, write: build level mylevel (after: read level file \"level.cdsl\" into mylevel).")
    m = MAKE_RE.match(text)
    if m:
        return ("make", parse_operand(m.group("count"), number), m.group("name"), number), pos + 1
    m = WAIT_RE.match(text)
    if m:
        return ("wait", parse_operand(m.group("time"), number), number), pos + 1
    m = LOOP_SOUND_RE.match(text)
    if m:
        return ("loop_sound", unquote(m.group("file")), int(m.group("count")), number), pos + 1
    m = CHANGE_TEXTURE_RE.match(text)
    if m:
        return ("change_texture", m.group("name"), unquote(m.group("old")), unquote(m.group("new")), number), pos + 1
    m = PATROL_RE.match(text)
    if m:
        return ("patrol", m.group("name"), m.group("dir1"), m.group("dir2"), number), pos + 1
    m = ORBIT_RE.match(text)
    if m:
        return ("orbit", m.group("a"), m.group("b"), number), pos + 1
    m = STALK_RE.match(text)
    if m:
        delay = float(m.group("delay")) if m.group("delay") else 0.0
        return ("stalk", m.group("a"), m.group("b"), delay, number), pos + 1
    m = BURST_RE.match(text)
    if m:
        return ("burst", m.group("name"), parse_anchor(m.group("where"), number), number), pos + 1
    m = STREAM_RE.match(text)
    if m:
        return ("stream", m.group("name"), parse_anchor(m.group("where"), number), number), pos + 1
    m = STOP_PARTICLES_RE.match(text)
    if m:
        return ("stop_particles", m.group("name"), number), pos + 1
    m = PLUG_RE.match(text)
    if m:
        opts = {}
        for piece in (split_args(m.group("opts")) if m.group("opts") else []):
            om = LEVEL_OPTION_RES["tile"].match(piece.strip())
            if not om or "tile" in opts:
                raise CrimError(f"Line {number}: I don't understand {piece.strip()!r} here. Try: plug tilemap to display, tile size is 32 pixels")
            opts["tile"] = parse_operand(om.group("v"), number)
        return ("plug", opts, number), pos + 1
    if text.startswith("plug "):
        raise CrimError(f"Line {number}: to turn the tilemap on, write: plug tilemap to display")
    m = PLACE_AT_RE.match(text)
    if m:
        x, y = parse_operand(m.group("x1"), number), parse_operand(m.group("y1"), number)
        return ("place_tile", m.group("name"), x, y, x, y, number), pos + 1
    m = PLACE_RANGE_RE.match(text)
    if m:
        c = [parse_operand(m.group(k), number) for k in ("x1", "y1", "x2", "y2")]
        return ("place_tile", m.group("name"), c[0], c[1], c[2], c[3], number), pos + 1
    if re.match(r"^place\s+\w+\b", text) and not text.startswith("place_"):
        raise CrimError(f"Line {number}: to put a tile on the map, write: place grass at tile (0, 0)   or   place grass from tile (0, 0) to tile (9, 0)")
    m = REMOVE_TILE_RE.match(text)
    if m:
        return ("remove_tile", parse_operand(m.group("x1"), number), parse_operand(m.group("y1"), number), number), pos + 1
    m = ELEMENT_RE.match(text)
    if m:
        check_name(m.group("name"), number)
        return parse_element(lines, pos, m.group("name"), m.group("kind"), number)
    m = TIMER_RE.match(text)
    if m:
        body, p = parse_block(lines, pos + 1, (m.group("kind"), number))
        if not body:
            raise CrimError(f"Line {number}: there's nothing to do after this '{m.group('kind')}'.")
        return ("timer", m.group("kind"), parse_operand(m.group("time"), number), body, number), expect_end(lines, p, m.group("kind"), number)
    m = REPEAT_RE.match(text)
    if m:
        count = parse_operand(m.group("count"), number)
        body, p = parse_block(lines, pos + 1, ("repeat", number))
        return ("repeat", count, body, number), expect_end(lines, p, "repeat", number)
    if FOREVER_RE.match(text):
        body, p = parse_block(lines, pos + 1, ("forever", number))
        return ("forever", body), expect_end(lines, p, "forever", number)
    m = WHILE_RE.match(text)
    if m:
        cond = parse_condition(m.group("cond"), number)
        if m.group("kw") == "until":
            cond = ("not", cond)
        body, p = parse_block(lines, pos + 1, ("while", number))
        return ("while", cond, body, number), expect_end(lines, p, "while", number)
    if ALWAYS_RE.match(text):
        body, p = parse_block(lines, pos + 1, ("always", number))
        return ("always", body), expect_end(lines, p, "always", number)
    m = DEFINE_RE.match(text)
    if m:
        check_name(m.group("name"), number)
        PARSE_DEFINED.add(m.group("name"))
        params = parse_params(m.group("params"), number)
        body, p = parse_block(lines, pos + 1, ("instruction", number))
        return ("define", m.group("name"), body, params), expect_end(lines, p, "instruction", number)
    m = RUN_RE.match(text)
    if m:
        return ("run", m.group("name"), number, parse_args(m.group("args"), number)), pos + 1
    m = RETURN_RE.match(text)
    if m:
        return ("return", parse_operand(m.group("expr"), number), number), pos + 1
    if STOP_RE.match(text):
        return ("stop", number), pos + 1
    m = SET_RE.match(text)
    if m:
        check_name(m.group("name"), number)
        idx = parse_operand(m.group("idx"), number) if m.group("idx") else None
        return ("set", m.group("name"), idx, parse_joined(m.group("expr"), number), number), pos + 1
    m = FILE_ADD_RE.match(text)
    if m:
        return ("file_write", parse_joined(m.group("expr"), number), parse_operand(m.group("file"), number), True, number), pos + 1
    m = WRITE_RE.match(text)
    if m:
        return ("file_write", parse_joined(m.group("expr"), number), parse_operand(m.group("file"), number), False, number), pos + 1
    m = READ_LEVEL_RE.match(text)
    if m:
        check_name(m.group("var"), number)
        return ("read_level", parse_operand(m.group("file"), number), m.group("var"), number), pos + 1
    m = READ_CDSL_RE.match(text)
    if m:
        return ("read_level", parse_operand(m.group("file"), number), None, number), pos + 1
    m = READ_RE.match(text)
    if m:
        check_name(m.group("var"), number)
        return ("file_read", parse_operand(m.group("file"), number), m.group("var"), bool(m.group("lines")), number), pos + 1
    m = DELETE_FILE_RE.match(text)
    if m:
        return ("file_delete", parse_operand(m.group("file"), number), number), pos + 1
    m = CREATE_FOLDER_RE.match(text)
    if m:
        return ("folder_create", parse_operand(m.group("folder"), number), number), pos + 1
    m = RUN_FILE_RE.match(text)
    if m:
        return ("run_file", parse_operand(m.group("file"), number),
                parse_operand(m.group("input"), number) if m.group("input") else None,
                parse_operand(m.group("secs"), number) if m.group("secs") else None,
                m.group("var"), number), pos + 1
    m = LIST_ADD_RE.match(text)
    if m:
        check_name(m.group("list"), number)
        return ("list_add", m.group("list"), parse_joined(m.group("value"), number), number), pos + 1
    m = REMOVE_ITEM_RE.match(text)
    if m:
        return ("list_remove_index", m.group("list"), parse_operand(m.group("index"), number), number), pos + 1
    m = REMOVE_RE.match(text)
    if m:
        return ("list_remove", m.group("list"), parse_joined(m.group("value"), number), number), pos + 1
    m = EMPTY_RE.match(text)
    if m:
        return ("list_empty", m.group("list"), number), pos + 1
    m = SORT_RE.match(text)
    if m:
        return ("list_sort", m.group("list"), number), pos + 1
    if CLEAR_RE.match(text):
        return ("clear", number), pos + 1
    m = TEXT_COLOR_RE.match(text)
    if m:
        raw = m.group("color").strip()
        quoted = QUOTED_RE.match(raw) is not None
        low = raw.lower()
        if not quoted and low in COLOR_RESET_WORDS:
            return ("text_color", None, number), pos + 1
        if quoted or low in COLORS:
            return ("text_color", resolve_color(unquote(raw), number), number), pos + 1
        if NAME_RE.match(raw):
            return ("text_color_var", raw, number), pos + 1
        return ("text_color", resolve_color(raw, number), number), pos + 1

    # --- Group Statements ---
    m = GROUP_PUT_RE.match(text)
    if m:
        items = parse_group_items(m.group("items"), number)
        return ("group_put", items, m.group("name"), number), pos + 1
    m = GROUP_ADD_RE.match(text)
    if m:
        items = parse_group_items(m.group("items"), number)
        return ("group_add", items, m.group("name"), number), pos + 1
    m = GROUP_REMOVE_RE.match(text)
    if m:
        items = parse_group_items(m.group("items"), number)
        return ("group_remove", items, m.group("name"), number), pos + 1
    m = GROUP_HIDE_RE.match(text)
    if m:
        return ("group_hide", m.group("name"), number), pos + 1
    m = GROUP_SHOW_RE.match(text)
    if m:
        return ("group_show", m.group("name"), number), pos + 1
    if GROUP_HIDE_ALL_SHAPES_RE.match(text):
        return ("hide_all_shapes", number), pos + 1
    if GROUP_SHOW_ALL_SHAPES_RE.match(text):
        return ("show_all_shapes", number), pos + 1
    m = GROUP_COLOR_RE.match(text)
    if m:
        color = parse_color_value(m.group("color"), number)
        return ("group_color", m.group("name"), color, number), pos + 1

    m = SAY_RE.match(text)
    if m:
        expr, color = m.group("expr"), None
        cm = SAY_COLOR_RE.match(expr)
        if cm and expr.count('"', 0, cm.end("expr")) % 2 == 0:
            word = unquote(cm.group("color"))
            if cm.group("color").startswith('"') or word.lower() in COLORS: color = resolve_color(word, number)
            else: color = ("dynamic", word)
            expr = cm.group("expr")
        parts = parse_joined(expr, number)
        wait = m.group("wait") is not None
        var = m.group("var") or "input"
        check_name(var, number)
        return ("say", parts, wait, var, number, color), pos + 1

    first = text.split()[0] if text.split() else ""
    hint = suggest(first, STATEMENT_STARTERS, cutoff=0.6) if first.isalpha() and len(first) >= 3 else ""
    m = WITH_CALL_RE.match(text)
    if m and m.group("name") not in STATEMENT_STARTERS:
        return ("run", m.group("name"), number, parse_args(m.group("args"), number)), pos + 1
    if NAME_RE.match(text) and text not in STATEMENT_STARTERS and (not hint or text in PARSE_DEFINED):
        return ("run", text, number, []), pos + 1
    raise CrimError(f"Line {number}: I don't understand: {text}.{hint}")

def parse_chain(lines, pos):
    start_number = lines[pos][1]
    clauses, subject = [], None
    while True:
        text, number = lines[pos]
        if text.startswith("anything else"):
            m = ELSE_RE.match(text)
            if not m:
                raise CrimError(f"Line {number}: I don't understand: {text}")
            if m.group("num") and subject is None:
                raise CrimError(f"Line {number}: 'that is number' needs an earlier 'if' about a value to check.")
            body, pos = parse_block(lines, pos + 1, ("if", start_number))
            clauses.append((None, bool(m.group("num")), body, number))
            pos = expect_end(lines, pos, "if", start_number)
            break
        m = IF_RE.match(text)
        if not m:
            raise CrimError(f"Line {number}: I don't understand this if line: {text}. It should look like:  if score is 5, then do:")
        cond = parse_condition(m.group("cond"), number)
        if subject is None and cond[0] not in ("touching", "and", "or", "not"):
            subject = cond[2] if cond[0] == "compare" else cond[1]
        body, pos = parse_block(lines, pos + 1, ("if", start_number))
        clauses.append((cond, False, body, number))
        if END_RE.match(lines[pos][0]):
            pos = expect_end(lines, pos, "if", start_number)
            break
    return ("chain", clauses, subject, start_number), pos

def arithmetic(op, a, b, number):
    try:
        if op == "+": return a + b
        if op == "-": return a - b
        if op == "*": return a * b
        if op == "/": return a / b
        if op in ("%", "mod"): return a % b
        result = a ** b
    except ZeroDivisionError:
        raise CrimError(f"Line {number}: you can't divide by zero.") from None
    except OverflowError:
        raise CrimError(f"Line {number}: that number is too big.") from None
    if isinstance(result, complex):
        raise CrimError(f"Line {number}: a negative number can't be raised to a fractional power.")
    return result

def apply_function(name, n, number):
    if name == "abs": return abs(n)
    if name == "round": return float(math.floor(n + 0.5))
    if name == "floor": return float(math.floor(n))
    if name == "ceil": return float(math.ceil(n))
    if name == "sqrt":
        if n < 0: raise CrimError(f"Line {number}: you can't take the square root of a negative number.")
        return math.sqrt(n)
    if name == "3rt": return clean(math.copysign(abs(n) ** (1 / 3), n))
    radians = math.radians(n)
    if name == "sin": return clean(math.sin(radians))
    if name == "cos": return clean(math.cos(radians))
    if abs(math.cos(radians)) < 1e-12: raise CrimError(f"Line {number}: tan of {show(n)} degrees doesn't exist.")
    return clean(math.tan(radians))

def parse_color_value(raw, number):
    """A typed-out color (red, "red", "#ff8800") is checked right away and kept as text.
    Anything else (a variable, 'run rainbow using 90'...) is kept as parts and worked out while the program runs."""
    raw = raw.strip()
    color = unquote(raw)
    if QUOTED_RE.match(raw) or color.lower() in COLORS or re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        resolve_color(color, number)
        return color
    return parse_joined(raw, number)

def resolve_color(text, number):
    t = text.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", t):
        return tuple(int(t[i:i + 2], 16) for i in (1, 3, 5))
    if t in COLORS: return COLORS[t]
    raise CrimError(f"Line {number}: I don't know the color {text!r}.{suggest(t, COLORS)} Try a name like purple, or a hex code in quotes like \"#800080\".")

def place(position, size, window):
    fx, fy = POSITIONS[position]
    return round(fx * (window[0] - size[0])), round(fy * (window[1] - size[1]))

def polygon_points(sides, w, h):
    raw = [(math.cos(-math.pi / 2 + 2 * math.pi * i / sides), math.sin(-math.pi / 2 + 2 * math.pi * i / sides)) for i in range(sides)]
    min_x, max_x = min(x for x, _ in raw), max(x for x, _ in raw)
    min_y, max_y = min(y for _, y in raw), max(y for _, y in raw)
    return [((x - min_x) / (max_x - min_x) * (w - 1), (y - min_y) / (max_y - min_y) * (h - 1)) for x, y in raw]

def overlaps(a, b):
    return a[0] <= b[0] + b[2] and b[0] <= a[0] + a[2] and a[1] <= b[1] + b[3] and b[1] <= a[1] + a[3]

def polygons_overlap(a, b):
    for polygon in (a, b):
        for i, point in enumerate(polygon):
            other = polygon[(i + 1) % len(polygon)]
            axis = (-(other[1] - point[1]), other[0] - point[0])
            if axis == (0, 0): continue
            a_projection = [p[0] * axis[0] + p[1] * axis[1] for p in a]
            b_projection = [p[0] * axis[0] + p[1] * axis[1] for p in b]
            if max(a_projection) < min(b_projection) or max(b_projection) < min(a_projection):
                return False
    return True

class Item:
    def __init__(self, name, spec, get_text, picture_path, base=None, random_place=False):
        self.name, self.base, self.spec, self.get_text, self.picture_path, self.random_place = name, base or name, spec, get_text, picture_path, random_place
        self.group = None

def topmost_clickable(items, rects, pos, button="left"):
    x, y = pos
    key = CLICK_KEYS[button]
    for item in reversed(items):
        if not item.spec.get(key) or item.spec["opacity"] <= 0: continue
        rect = rects.get(item.name)
        if rect and rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]:
            return item
    return None

class PygameBackend:
    def __init__(self):
        self.warned, self.sounds, self.patrol_states, self.orbit_angles = set(), {}, {}, {}

    @staticmethod
    def load_pygame(number):
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        try:
            import pygame
        except ImportError:
            raise CrimError(f"Line {number}: the display needs pygame. Install it with: pip install pygame") from None
        return pygame

    def run(self, window, items, game, number):
        pygame = self.load_pygame(number)
        pygame.init()
        size = (window["width"], window["height"])
        try:
            screen = pygame.display.set_mode(size)
        except pygame.error:
            pygame.quit()
            raise CrimError(f"Line {number}: I couldn't open a window (no screen was found).") from None
        pygame.display.set_caption("Crim+")
        background = resolve_color(window["background"], number)
        background_picture = None
        if window.get("background_image"):
            try:
                background_picture = pygame.image.load(os.path.join(game.base_dir, window["background_image"])).convert()
            except (pygame.error, OSError):
                pygame.quit()
                raise CrimError(f"Line {number}: I couldn't open the background picture {window['background_image']!r}.") from None
            if background_picture.get_size() != tuple(size): background_picture = pygame.transform.smoothscale(background_picture, size)
        keymap = {name: [getattr(pygame, c) for c in KEYMAP[name].split(",")] for name in game.watched_keys()}
        by_key = {const: name for name, consts in keymap.items() for const in consts}
        cache, rotation_cache, rects = {}, {}, {}
        clock = pygame.time.Clock()
        dt = 1 / 60
        try:
            running = True
            while running:
                pressed_now = set()
                try: game.mouse = tuple(pygame.mouse.get_pos())
                except (pygame.error, AttributeError): pass
                for event in pygame.event.get():
                    if event.type == pygame.QUIT: running = False
                    elif event.type == pygame.KEYDOWN:
                        if event.key in by_key: pressed_now.add(by_key[event.key])
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button in MOUSE_BUTTONS:
                        button = MOUSE_BUTTONS[event.button]
                        hit = topmost_clickable(items, rects, event.pos, button)
                        if hit: game.handle_click(hit, button, event.pos)
                        game.handle_display_click(button, event.pos)
                if keymap:
                    down = pygame.key.get_pressed()
                    down_now = {name for name, consts in keymap.items() if any(down[c] for c in consts)}
                    game.update_keys(down_now | pressed_now, pressed_now)
                game.run_always()
                screen.fill(background)
                if background_picture is not None: screen.blit(background_picture, (0, 0))
                for item in list(items):
                    rects.pop(item.name, None)
                    spec = item.spec
                    alpha = round(spec["opacity"] * 255)
                    base_surface = self.surface_for(pygame, item, cache, number)
                    base_w, base_h = base_surface.get_size()
                    rotation = spec.get("rotation", 0) % 360
                    if rotation:
                        key = (item.name, rotation)
                        if key not in rotation_cache:
                            rotation_cache[key] = pygame.transform.rotate(base_surface, -rotation)
                        surface = rotation_cache[key]
                    else:
                        surface = base_surface
                    surface.set_alpha(alpha)
                    w, h = surface.get_size()
                    base_x, base_y = place(spec["position"], (base_w, base_h), size)
                    offset_x = round((w - base_w) / 2)
                    offset_y = round((h - base_h) / 2)
                    if item.random_place:
                        spec["dx"] = game.rng.randint(0, max(0, size[0] - base_w)) - base_x
                        spec["dy"] = game.rng.randint(0, max(0, size[1] - base_h)) - base_y
                        item.random_place = False
                    if spec.get("free"):
                        x = base_x + spec["dx"] - offset_x
                        y = base_y + spec["dy"] - offset_y
                        rects[item.name] = (x, y, w, h)
                        if alpha <= 0 or x + w <= 0 or x >= size[0] or y + h <= 0 or y >= size[1]: continue
                        screen.blit(surface, (x, y))
                        continue
                    x = min(max(base_x + spec["dx"] - offset_x, 0), max(0, size[0] - w))
                    y = min(max(base_y + spec["dy"] - offset_y, 0), max(0, size[1] - h))
                    spec["dx"], spec["dy"] = x - base_x + offset_x, y - base_y + offset_y
                    rects[item.name] = (x, y, w, h)
                    if alpha > 0: screen.blit(surface, (x, y))
                game.update_tweens(dt)
                game.update_particles(dt)
                self.draw_particles(pygame, screen, game.particles, cache)
                game.handle_touches(rects)
                pygame.display.flip()
                dt = min(clock.tick(60) / 1000.0, 0.05)
        finally:
            self.sounds.clear()
            pygame.quit()

    def draw_particles(self, pygame, screen, particles, cache):
        for p in particles:
            t = p["age"] / p["life"]
            size = int(round(p["size"] * (1 - t))) if p["shrink"] else int(round(p["size"]))
            if size < 1: continue
            key = ("particle", p["shape"], size, p["color"])
            surface = cache.get(key)
            if surface is None:
                surface = pygame.Surface((size, size), pygame.SRCALPHA)
                shape, sides = p["shape"]
                if shape == "circle": pygame.draw.ellipse(surface, p["color"], (0, 0, size, size))
                elif sides == 4: surface.fill(p["color"])
                else: pygame.draw.polygon(surface, p["color"], polygon_points(sides, size, size))
                cache[key] = surface
            surface.set_alpha(int(255 * (1 - t)) if p["fade"] else 255)
            screen.blit(surface, (round(p["x"] - size / 2), round(p["y"] - size / 2)))

    def warn_once(self, text):
        if text not in self.warned:
            self.warned.add(text)
            print(f"Heads up: {text}", file=sys.stderr)

    def process_sound(self, pygame, path, speed, pitch, reverse):
        import shutil
        if not shutil.which("ffmpeg"):
            if os.name == "nt":
                guesses = (r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe", os.path.expanduser(r"~\ffmpeg\bin\ffmpeg.exe"))
            else:
                guesses = ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg")
            for p in guesses:
                if os.path.exists(p):
                    AudioSegment.converter = p
                    break
        seg = AudioSegment.from_file(path)
        if reverse: seg = seg.reverse()
        if speed != 1.0: seg = seg._spawn(seg.raw_data, overrides={"frame_rate": int(seg.frame_rate * speed)}).set_frame_rate(44100)
        if pitch != 1.0: seg = seg._spawn(seg.raw_data, overrides={"frame_rate": int(seg.frame_rate * pitch)}).set_frame_rate(44100)
        out = io.BytesIO()
        seg.export(out, format="wav")
        out.seek(0)
        return pygame.mixer.Sound(out)

    def play_sound(self, path, number, loops=0, volume=1.0, speed=1.0, pitch=1.0, reverse=False):
        pygame = self.load_pygame(number)
        try:
            if not pygame.mixer.get_init(): pygame.mixer.init()
            cache_key = f"{path}_{speed}_{pitch}_{reverse}"
            if cache_key not in self.sounds:
                effects = speed != 1.0 or pitch != 1.0 or reverse
                sound = None
                if effects and not PYDUB_AVAILABLE:
                    self.warn_once("speed, pitch and reverse need pydub (pip install pydub) and ffmpeg, so the sound plays normally.")
                elif effects:
                    try:
                        sound = self.process_sound(pygame, path, speed, pitch, reverse)
                    except Exception as err:
                        self.warn_once(f"couldn't apply sound effects ({err}), so the sound plays normally.")
                self.sounds[cache_key] = sound or pygame.mixer.Sound(path)
            channel = self.sounds[cache_key].play(loops=loops)
            if channel: channel.set_volume(volume)
        except Exception as e:
            raise CrimError(f"Line {number}: I couldn't play the sound {os.path.basename(path)!r}. Error: {e}") from None

    def surface_for(self, pygame, item, cache, number):
        spec = item.spec
        kind = spec["kind"]
        if kind == "text":
            key = ("font", spec["font"], spec["size"])
            if key not in cache:
                family = FONT_FAMILIES.get(spec["font"].lower(), spec["font"])
                cache[key] = pygame.font.SysFont(family, spec["size"])
            return cache[key].render(item.get_text(), True, resolve_color(spec["color"], number))
        if kind == "image":
            key = ("image", item.base if item.group == "tilemap" else item.name, spec["width"], spec["height"], item.picture_path)
            if key not in cache:
                cache[key] = self.load_image(pygame, item, number)
            return cache[key]
        key = ("shape", item.base if item.group == "tilemap" else item.name, spec["shape"], spec["width"], spec["height"], spec["color"])
        if key not in cache:
            cache[key] = self.draw_shape(pygame, spec, number)
        return cache[key]

    def load_image(self, pygame, item, number):
        spec = item.spec
        try:
            image = pygame.image.load(item.picture_path).convert_alpha()
        except (pygame.error, OSError):
            raise CrimError(f"Line {number}: I couldn't open the picture {spec['picture']!r}.") from None
        w, h = image.get_size()
        want_w, want_h = spec["width"], spec["height"]
        if want_w and not want_h: want_h = max(1, round(h * want_w / w))
        elif want_h and not want_w: want_w = max(1, round(w * want_h / h))
        if want_w and want_h:
            # tile textures are usually pixel art: scale them crisply instead of blurring them
            scale = pygame.transform.scale if item.group == "tilemap" else pygame.transform.smoothscale
            image = scale(image, (want_w, want_h))
        return image

    def draw_shape(self, pygame, spec, number):
        w, h = spec["width"], spec["height"]
        if w <= 0 or h <= 0: return pygame.Surface((max(w, 1), max(h, 1)), pygame.SRCALPHA)   # an empty bar draws nothing
        color = resolve_color(spec["color"], number)
        surface = pygame.Surface((w, h), pygame.SRCALPHA)
        shape, sides = spec["shape"]
        if shape == "circle": pygame.draw.ellipse(surface, color, (0, 0, w, h))
        elif sides == 4: surface.fill(color)
        else: pygame.draw.polygon(surface, color, polygon_points(sides, w, h))
        return surface

class Interpreter:
    def __init__(self, ask=input, backend=None, base_dir=".", rng=None):
        self.handlers, self.always_blocks, self.bindings, self.touching, self.rects, self.copy_counts, self.levels = [], [], {}, set(), {}, {}, {}
        self.groups = {}
        self.tilemap = None
        self.mouse = (0, 0)
        self.particles, self.emitters = [], {}
        self.tweens = []
        self.rng = rng or rnd_mod.Random()
        self.env, self.defs, self.ask, self.modules, self.elements, self.scene = {}, {}, ask, set(), {}, []
        self.window = dict(DEFAULT_WINDOW)
        self.backend = backend or PygameBackend()
        self.display_open, self.open_line, self.base_dir = False, None, base_dir
        self.patrol_states, self.orbit_angles, self.orbit_targets, self.grids_shown, self.paths, self.stalks, self.frame = {}, {}, {}, set(), {}, [], 0
        self.text_color, self.timers, self.depth = None, [], 0
        self.loaded_modules, self.module_owner = set(), {}
        self.pyfuncs, self.python_loaded = {}, set()
        self.can_prompt = bool(sys.stdin and sys.stdin.isatty() and sys.stdout.isatty())   # may ask you to approve a module's Python
        self.save_dir = os.environ.get("CRIM_SAVE_DIR") or base_dir
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 10000))
        self.use_color = "NO_COLOR" not in os.environ and bool(sys.stdout.isatty() or os.environ.get("CRIM_FORCE_COLOR"))

    def value(self, node, number, bare_ok=False):
        kind = node[0]
        if kind in ("num", "text"): return node[1]
        if kind == "var":
            name = node[1]
            if name in self.env: return self.env[name]
            if bare_ok: return name
            if name in self.defs or name in self.pyfuncs:
                result = self.call(name, [], number)
                if result is None: raise CrimError(f"Line {number}: '{name}' didn't give anything back. Put 'give back ...' inside it to use it as a value.")
                return result
            hint = suggest(name, list(self.env) + list(self.elements) + list(self.defs) + list(self.pyfuncs))
            raise CrimError(f"Line {number}: I don't know what '{name}' is yet.{hint}" + ("" if hint else " Store something in it first."))
        if kind == "prop":
            obj_name, prop_name = node[1], node[2]
            obj = self.env.get(obj_name)
            if isinstance(obj, CdslData):
                if prop_name not in obj: raise CrimError(f"Line {number}: there's no '{prop_name}' in '{obj_name}'.{suggest(prop_name, list(obj))}" + (f" It has: {', '.join(obj)}." if obj else ""))
                return obj[prop_name]
            if isinstance(obj, dict): return obj.get(prop_name, 0)
            if obj_name in self.bindings:
                which = GEOMETRY_PROPS.get(prop_name)
                if which is None: raise CrimError(f"Line {number}: I can read x, y, width, height, left, top, right, bottom and opacity of '{obj_name}', not {prop_name!r}.")
                item = self.bindings[obj_name]
                rect = self.rects.get(item.name)
                if rect is None: x, y, w, h, _bx, _by = self.element_box(item.spec, item.name, obj_name, number)
                else: x, y, w, h = rect
                return float({"x": x, "y": y, "width": w, "height": h, "right": x + w, "bottom": y + h, "opacity": round(item.spec.get("opacity", 1.0) * 100)}[which])
            if obj_name in self.elements:
                which = GEOMETRY_PROPS.get(prop_name)
                if which is None: raise CrimError(f"Line {number}: I can read x, y, width, height, left, top, right, bottom and opacity of '{obj_name}', not {prop_name!r}.")
                return self.element_value(obj_name, which, number)
            raise CrimError(f"Line {number}: I don't know a character called '{obj_name}'.{suggest(obj_name, list(self.env) + list(self.elements))}")
        if kind == "window_size": return float(self.window[node[1]])
        if kind == "mouse":
            x, y = self.mouse
            if node[1] == "x": return float(x)
            if node[1] == "y": return float(y)
            if self.tilemap is None:
                raise CrimError(f"Line {number}: 'mouse tile {node[1][-1]}' needs the tilemap. Put 'use tilemap' at the top and 'plug tilemap to display' before this.")
            return float(math.floor((x if node[1] == "tile_x" else y) / self.tilemap["cell"]))
        if kind == "tile_at":
            if self.tilemap is None:
                raise CrimError(f"Line {number}: 'tile at' needs the tilemap. Put 'use tilemap' at the top and 'plug tilemap to display' before this.")
            found = self.tilemap["cells"].get((self.tile_number(node[1], number), self.tile_number(node[2], number)))
            return found.base if found is not None else ""
        if kind == "random_expr":
            lo, hi = self.number_of(node[1], number), self.number_of(node[2], number)
            if not (lo.is_integer() and hi.is_integer()): raise CrimError(f"Line {number}: 'random number between' needs whole numbers, not {show(lo)} and {show(hi)}.")
            if lo > hi: raise CrimError(f"Line {number}: the first number ({show(lo)}) has to be the smaller one (the second is {show(hi)}).")
            return self.rng.randint(int(lo), int(hi))
        if kind == "agg":
            values = [self.value(a, number) for a in node[2]]
            if len(values) == 1 and isinstance(values[0], list): values = values[0]
            nums = []
            for v in values:
                n = to_number(v)
                if n is None: raise CrimError(f"Line {number}: '{node[1]} of' only works on numbers, and {show(v)!r} isn't one.")
                nums.append(n)
            if not nums:
                if node[1] == "sum": return 0.0
                raise CrimError(f"Line {number}: there's nothing to take the {node[1]} of (the list is empty).")
            return {"sum": sum, "average": lambda x: sum(x) / len(x), "smallest": min, "largest": max}[node[1]](nums)
        if kind == "index":
            base, idx_node = node[1], node[2]
            if base not in self.env: raise CrimError(f"Line {number}: I don't know a list called '{base}'.")
            lst = self.env[base]
            idx = int(self.number_of(idx_node, number))
            if not isinstance(lst, list): raise CrimError(f"Line {number}: '{base}' is not a list.")
            if idx < 0 or idx >= len(lst): raise CrimError(f"Line {number}: index {idx} is out of bounds for list '{base}'.")
            return lst[idx]
        if kind == "field":
            obj = self.value(node[1], number)
            if not isinstance(obj, dict):
                raise CrimError(f"Line {number}: I can only look inside data (like a loaded data file), and this isn't, so I can't read '{node[2]} of' it.")
            if node[2] not in obj:
                raise CrimError(f"Line {number}: there's no '{node[2]}' in there.{suggest(node[2], list(obj))}" + (f" It has: {', '.join(obj)}." if obj else ""))
            return obj[node[2]]
        if kind == "at":
            lst, idx = self.value(node[1], number), int(self.number_of(node[2], number))
            if not isinstance(lst, list):
                raise CrimError(f"Line {number}: that isn't a list, so I can't take item {idx} from it.")
            if idx < 0 or idx >= len(lst):
                raise CrimError(f"Line {number}: index {idx} is out of bounds (the list has {len(lst)} items).")
            return lst[idx]
        if kind == "index2":
            base, idx_node, idx2_node = node[1], node[2], node[3]
            if base not in self.env: raise CrimError(f"Line {number}: I don't know a list called '{base}'.")
            lst = self.env[base]
            i, j = int(self.number_of(idx_node, number)), int(self.number_of(idx2_node, number))
            if not isinstance(lst, list) or not isinstance(lst[i], list): raise CrimError(f"Line {number}: '{base}' is not a 2D list.")
            return lst[i][j]
        if kind == "call":
            result = self.call(node[1], [self.value(a, number) for a in node[2]], number)
            if result is None: raise CrimError(f"Line {number}: '{node[1]}' didn't give anything back. Put 'give back ...' inside it to use it as a value.")
            return result
        if kind == "textfn":
            v = self.value(node[2], number)
            if node[1] == "length": return float(len(v) if isinstance(v, (list, dict)) else len(show(v)))
            text = show(v)
            return text.upper() if node[1] == "uppercase" else text.lower() if node[1] == "lowercase" else text.strip()
        if kind == "split":
            text, sep = show(self.value(node[1], number)), show(self.value(node[2], number))
            return list(text) if sep == "" else text.split(sep)
        if kind == "join":
            lst = self.list_named(node[1], number)
            return show(self.value(node[2], number)).join(show(x) for x in lst)
        if kind == "random_item":
            lst = self.list_named(node[1], number)
            if not lst: raise CrimError(f"Line {number}: the list '{node[1]}' is empty, so there's nothing to pick.")
            return self.rng.choice(lst)
        if kind == "neg": return -self.number_of(node[1], number)
        if kind == "func": return apply_function(node[1], self.number_of(node[2], number), number)
        if kind == "random": return self.rng.randint(node[1], node[2])
        _, op, left, right = node
        return arithmetic(op, self.number_of(left, number), self.number_of(right, number), number)

    def no_such_thing(self, name, number): return CrimError(f"Line {number}: I don't know a thing called '{name}'.{suggest(name, self.elements)}")

    def element_box(self, spec, rect_key, label, number):
        if spec.get("kind") in ("sound", "grid") or "position" not in spec: raise CrimError(f"Line {number}: '{label}' doesn't have a position I can read.")
        win = (self.window["width"], self.window["height"])
        rect = self.rects.get(rect_key)
        if rect: w, h = rect[2], rect[3]
        elif spec["kind"] == "shape": w, h = spec["width"], spec["height"]
        elif spec["kind"] == "text" and POSITIONS[spec["position"]] == (0.0, 0.0): w, h = 0, 0   # top-left text can be placed before it is first drawn
        else: raise CrimError(f"Line {number}: I can't tell where '{label}' is until the display is running.")
        bx, by = place(spec["position"], (w, h), win)
        if spec.get("free"): return bx + spec["dx"], by + spec["dy"], w, h, bx, by
        x = min(max(bx + spec["dx"], 0), max(0, win[0] - w))
        y = min(max(by + spec["dy"], 0), max(0, win[1] - h))
        return x, y, w, h, bx, by

    def element_value(self, name, which, number):
        if name not in self.elements: raise self.no_such_thing(name, number)
        spec = self.elements[name]
        x, y, w, h, _bx, _by = self.element_box(spec, name, name, number)
        return float({"x": x, "y": y, "width": w, "height": h, "right": x + w, "bottom": y + h, "opacity": round(spec.get("opacity", 1.0) * 100)}[which])

    def list_named(self, name, number):
        if name not in self.env or not isinstance(self.env[name], list): raise CrimError(f"Line {number}: '{name}' isn't a list.")
        return self.env[name]

    def require_python_trust(self, module, files, number):
        digest = python_digest(files)
        if python_trusted(module, digest): return
        if not self.can_prompt:
            raise CrimError(f"Line {number}: the module '{module}' includes Python code that you haven't approved yet. "
                            f"To read it: rose code {module}    To approve it: rose trust {module}")
        summary = cobra_summary(files)
        print(f"\nThe module '{module}' includes Python code (CrimCobra).\n{COBRA_WARNING}\n\n{cobra_describe(summary)}\n")
        while True:
            answer = show(self.ask("Allow it? (yes / no / show): ")).strip().lower()
            if answer in ("y", "yes"):
                remember_trust(module, digest)
                return
            if answer in ("n", "no", ""):
                raise CrimError(f"Line {number}: the Python in the module '{module}' wasn't allowed, so the program can't use it.")
            if answer in ("s", "show"):
                for entry in files:
                    print(f"\n----- {entry['name']} -----")
                    for i, text in enumerate(entry["source"].splitlines(), 1): print(f"{i:>4} | {text}")
                print()

    def load_python_modules(self, name, number):
        for module, files in rose_python_modules(name, self.base_dir):
            if module in self.python_loaded: continue
            self.python_loaded.add(module)
            self.load_python_module(module, files, number)

    def load_python_module(self, module, files, number):
        self.require_python_trust(module, files, number)
        site = os.path.join(rose_home(), "site-packages")
        if os.path.isdir(site) and site not in sys.path: sys.path.append(site)
        sys.modules["crimcobra"] = CRIMCOBRA
        saved = (COBRA_STATE["interp"], COBRA_STATE["line"])
        COBRA_STATE["interp"], COBRA_STATE["line"] = self, number
        try:
            for entry in files:
                label = f"<{module}:{entry['name']}>"
                namespace = {"__name__": "crimcobra_" + re.sub(r"\W", "_", module + "_" + os.path.splitext(entry["name"])[0]), "__file__": label}
                try: code = compile(entry["source"], label, "exec")
                except SyntaxError as e: raise CrimError(f"Line {number}: the Python file {entry['name']} in the module '{module}' has a mistake on its line {e.lineno}: {e.msg}") from None
                try: exec(code, namespace)
                except CrimError: raise
                except Exception as e: raise CrimError(self.python_failure(module, None, e, number)) from None
                self.register_python_functions(module, namespace, number)
        finally:
            COBRA_STATE["interp"], COBRA_STATE["line"] = saved

    def register_python_functions(self, module, namespace, number):
        for fname, func in list(namespace.items()):
            if fname.startswith("_") or not inspect.isfunction(func) or func.__module__ != namespace["__name__"]: continue
            if fname in self.defs or fname in self.pyfuncs:
                owner = self.module_owner.get(fname)
                who = f"the module '{owner}'" if owner else "your program"
                raise CrimError(f"Line {number}: the module '{module}' wants to make the instruction '{fname}', but {who} already has one. Rename yours (or use a different module).")
            names, required, variable = [], 0, False
            for p in inspect.signature(func).parameters.values():
                if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD):
                    names.append(p.name); required += p.default is p.empty
                elif p.kind == p.VAR_POSITIONAL: variable = True
                elif p.kind == p.KEYWORD_ONLY and p.default is p.empty:
                    raise CrimError(f"Line {number}: the Python function '{fname}' in the module '{module}' needs a keyword-only input ({p.name}). Use plain inputs instead.")
            self.pyfuncs[fname] = {"func": func, "module": module, "names": names, "min": required, "max": None if variable else len(names)}
            self.module_owner[fname] = module

    def python_failure(self, module, func, error, number):
        where = ""
        for frame in reversed(traceback.extract_tb(error.__traceback__)):
            if frame.filename.startswith(f"<{module}:"):
                where = f" ({frame.filename[len(module) + 2:-1]} line {frame.lineno})"
                break
        what = f"'{func}'" if func else "starting up"
        hint = ""
        if isinstance(error, ModuleNotFoundError) and error.name:
            hint = f" Install it with: python -m pip install --target \"{os.path.join(rose_home(), 'site-packages')}\" {error.name.split('.')[0]}"
        return f"Line {number}: the Python part of the module '{module}' hit a problem in {what}{where}: {type(error).__name__}: {error}.{hint}"

    def from_python(self, value, name, number, source=None):
        """Turns what a Python function gave back into something Crim+ can hold: numbers, text, lists and records."""
        if value is None or isinstance(value, (int, float, str)) and not isinstance(value, bool): return value
        if isinstance(value, bool): return 1 if value else 0
        if isinstance(value, (list, tuple, set)): return [self.from_python("" if v is None else v, name, number, source) for v in value]
        if isinstance(value, dict): return {str(k): self.from_python("" if v is None else v, name, number, source) for k, v in value.items()}
        module = self.pyfuncs.get(name, {}).get("module", "?")
        raise CrimError(f"Line {number}: the Python part of the module '{module}' gave back something Crim+ can't hold ({type(value).__name__}) from '{name}'. "
                        "It can hold numbers, text, lists and dictionaries.")

    def call_python(self, name, args, number):
        info = self.pyfuncs[name]
        given = len(args)
        if given < info["min"] or (info["max"] is not None and given > info["max"]):
            if info["max"] is None: wanted = f"at least {info['min']} value(s)"
            elif info["min"] == info["max"]: wanted = f"{info['max']} value(s) (using {' and '.join(info['names'])})" if info["max"] else "no values"
            else: wanted = f"{info['min']} to {info['max']} values (using {' and '.join(info['names'])})"
            raise CrimError(f"Line {number}: '{name}' takes {wanted}, but you gave {given}.")
        saved = (COBRA_STATE["interp"], COBRA_STATE["line"])
        COBRA_STATE["interp"], COBRA_STATE["line"] = self, number
        try: result = info["func"](*[copy.deepcopy(a) for a in args])
        except (CrimError, StopSignal, ReturnSignal): raise
        except Exception as e: raise CrimError(self.python_failure(info["module"], name, e, number)) from None
        finally: COBRA_STATE["interp"], COBRA_STATE["line"] = saved
        return self.from_python(result, name, number)

    def call(self, name, args, number):
        if name in self.pyfuncs: return self.call_python(name, args, number)
        if name not in self.defs: raise CrimError(f"Line {number}: I don't know an instruction called '{name}'.{suggest(name, list(self.defs) + list(self.pyfuncs))}")
        body, params = self.defs[name]
        if len(args) != len(params):
            wanted = f"{len(params)} value(s) (using {' and '.join(params)})" if params else "no values"
            raise CrimError(f"Line {number}: '{name}' takes {wanted}, but you gave {len(args)}.")
        if self.depth >= MAX_CALL_DEPTH: raise CrimError(f"Line {number}: '{name}' keeps calling itself too deeply.")
        saved = {p: self.env[p] for p in params if p in self.env}
        for p, a in zip(params, args): self.env[p] = a
        self.depth += 1
        result = None
        try: self.run_block(body)
        except StopSignal as e: raise CrimError(f"Line {e.number}: 'stop' only works inside a loop.") from None
        except ReturnSignal as r: result = r.value
        finally:
            self.depth -= 1
            for p in params:
                if p in saved: self.env[p] = saved[p]
                else: self.env.pop(p, None)
        return result

    def file_path(self, name, number, for_write=False):
        name = show(name).strip()
        if not name: raise CrimError(f"Line {number}: which file? The file name is empty.")
        roots = [self.save_dir] if for_write else [self.save_dir, self.base_dir]
        chosen = None
        for root in roots:
            base = os.path.realpath(root)
            full = os.path.realpath(os.path.join(base, name))
            try: inside = (not os.path.isabs(name)) and os.path.commonpath([base, full]) == base
            except ValueError: inside = False
            if not inside: raise CrimError(f"Line {number}: for safety, files have to stay inside your program's folder.")
            chosen = full
            if for_write or os.path.exists(full): break
        return chosen

    def run_crim_file(self, name, answers, seconds, number):
        """Runs another Crim+ file in its own copy of Crim+ (so it can't touch this program's variables, and a runaway
        loop can be stopped). Gives back a record: ok (1 or 0), output, errors, exit_code and timed_out (1 or 0)."""
        shown = show(name).strip()
        if not shown.lower().endswith(".crim"): raise CrimError(f"Line {number}: 'run file' only runs Crim+ files (the name should end in .crim).")
        path = self.file_path(shown, number)
        if not os.path.isfile(path): raise CrimError(f"Line {number}: I can't find the file {shown!r}.")
        if not 0 < seconds <= 300: raise CrimError(f"Line {number}: 'within' needs a number of seconds between 0 and 300.")
        depth = int(os.environ.get("CRIM_RUN_DEPTH", "0") or 0)
        if depth >= MAX_RUN_DEPTH: raise CrimError(f"Line {number}: files are running files too many levels deep. Stopping here.")
        frozen = bool(getattr(sys, "frozen", False))
        if frozen and not GENERIC_FROZEN: raise CrimError(f"Line {number}: 'run file' isn't available in a shared standalone game. Use the Crim+ interpreter (crim) to run it.")
        command = [sys.executable, path] if frozen else [sys.executable, os.path.abspath(__file__), path]
        if isinstance(answers, list): text = "".join(show(a) + "\n" for a in answers)
        else:
            text = show(answers)
            if text and not text.endswith("\n"): text += "\n"
        env = dict(os.environ, CRIM_RUN_DEPTH=str(depth + 1), PYTHONIOENCODING="utf-8")
        timed_out, code, out, err = 0, 0, b"", b""
        try:
            done = subprocess.run(command, input=text.encode("utf-8"), capture_output=True, timeout=seconds, cwd=os.path.dirname(path), env=env)
            code, out, err = done.returncode, done.stdout, done.stderr
        except subprocess.TimeoutExpired as e:
            timed_out, code, out, err = 1, -1, e.stdout or b"", e.stderr or b""
        except OSError as e: raise CrimError(f"Line {number}: I couldn't start that file ({e.strerror}).") from None
        clean = lambda raw: raw.decode("utf-8", errors="replace").replace("\r\n", "\n").rstrip("\r\n")
        errors = clean(err)
        if timed_out: errors = (errors + "\n" if errors else "") + f"Stopped after {show(seconds)} seconds without finishing."
        return {"ok": 1 if code == 0 and not timed_out else 0, "output": clean(out), "errors": errors, "exit_code": code, "timed_out": timed_out}

    def number_of(self, node, number):
        v = self.value(node, number)
        n = to_number(v)
        if n is None: raise CrimError(f"Line {number}: I can't do math with {show(v)!r} because it isn't a number.")
        return n

    def joined(self, parts, number):
        values = [self.value(p, number) for p in parts]
        if len(values) == 1: return values[0]
        return "".join(show(v) for v in values)

    def holds(self, cond, number):
        kind = cond[0]
        if kind == "not": return not self.holds(cond[1], number)
        if kind == "and": return all(self.holds(c, number) for c in cond[1])
        if kind == "or": return any(self.holds(c, number) for c in cond[1])
        if kind == "touching":
            _, a, b, negate = cond
            result = self.touching_now(a, b, number)
            return not result if negate else result
        if kind == "compare":
            _, op, left, right = cond
            a, b = self.value(left, number), self.value(right, number, bare_ok=True)
            x, y = to_number(a), to_number(b)
            if x is not None and y is not None: return op(x, y)
            if op in (operator.eq, operator.ne):
                same = show(a).strip().casefold() == show(b).strip().casefold()
                return same if op is operator.eq else not same
            return False
        if kind in ("contains", "not contains", "starts", "ends"):
            left, right = self.value(cond[1], number), self.value(cond[2], number, bare_ok=True)
            needle = show(right).strip().casefold()
            if isinstance(left, list):
                items = [show(x).strip().casefold() for x in left]
                found = (needle in items if kind in ("contains", "not contains") else bool(items) and items[0 if kind == "starts" else -1] == needle)
            else:
                hay = show(left).casefold()
                found = (needle in hay if kind in ("contains", "not contains") else hay.startswith(needle) if kind == "starts" else hay.endswith(needle))
            return not found if kind == "not contains" else found
        if kind == "file exists":
            exists = os.path.isfile(self.file_path(self.value(cond[1], number), number))
            return not exists if cond[2] else exists
        value = self.value(cond[1], number)
        if kind in ("color", "not color"):
            try: resolve_color(show(value), number); found = True
            except CrimError: found = False
            return found if kind == "color" else not found
        if kind == "letters": return isinstance(value, str) and any(c.isalpha() for c in value)
        if kind == "number": return to_number(value) is not None
        return to_number(value) is None

    def load_module_statement(self, module, stmt, number):
        """Runs one setup statement from a module, refusing to quietly overwrite things you already made."""
        kind = stmt[0]
        if kind == "uses":
            self.modules.add(stmt[1])
            if stmt[1] not in MODULES: self.loaded_modules.add(stmt[1])
            return
        clash = None
        if kind == "element" and (stmt[1] in self.elements or stmt[1] in self.env): clash = ("thing", stmt[1])
        elif kind == "set" and stmt[2] is None and stmt[1] in self.env: clash = ("variable", stmt[1])
        elif kind == "define" and (stmt[1] in self.defs or stmt[1] in self.pyfuncs): clash = ("instruction", stmt[1])
        if clash:
            what, name = clash
            owner = self.module_owner.get(name)
            who = f"the module '{owner}'" if owner else "your program"
            raise CrimError(f"Line {number}: the module '{module}' wants to make the {what} '{name}', but {who} already has one. Rename yours (or use a different module).")
        if kind in ("element", "define") or (kind == "set" and stmt[2] is None):
            self.module_owner[stmt[1]] = module
        self.run_stmt(stmt)

    def color_text(self, color, number):
        """A typed-out color is already checked; a computed one (variable, instruction result...) is checked here."""
        if isinstance(color, str): return color
        if len(color) == 1 and color[0][0] == "var" and color[0][1] not in self.env and color[0][1] not in self.defs and color[0][1] not in self.pyfuncs:
            name = color[0][1]
            raise CrimError(f"Line {number}: '{name}' isn't a color I know, and it isn't a variable yet.{suggest(name, list(COLORS) + list(self.env))} "
                            "A color is a name like purple, a hex code in quotes like \"#800080\", or a variable that holds one.")
        text = show(self.joined(color, number)).strip()
        resolve_color(text, number)
        return text

    def say_color(self, color, number):
        if color and isinstance(color[0], str): return resolve_color(self.color_text([("var", color[1])], number), number)
        return color

    def colorize(self, text, rgb=None):
        rgb = rgb or self.text_color
        if not rgb or not self.use_color: return text
        r, g, b = rgb
        return f"\x1b[38;2;{r};{g};{b}m{text}\x1b[0m"

    def clear_screen(self):
        if not (sys.stdout.isatty() or os.environ.get("CRIM_FORCE_COLOR")): return
        if os.name == "nt": os.system("cls")
        else: print("\x1b[2J\x1b[3J\x1b[H", end="", flush=True)

    def need_module(self, module, number):
        if module not in self.modules: raise CrimError(f"Line {number}: this needs 'use {module}' at the top of the program.")

    def zone(self, name, number):
        if name is None: return None
        if name == "UTC": return timezone.utc
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except Exception: raise CrimError(f"Line {number}: I couldn't find the timezone {name!r}.") from None

    def text_source(self, spec, number):
        kind, data = spec["text"]
        if kind == "time":
            self.need_module("time", number)
            zone = self.zone(data["timezone"], number)
            with_ms = data["milliseconds"]
            def current_time():
                now = datetime.now(zone)
                text = f"{now.hour % 12 or 12}:{now.minute:02d}:{now.second:02d}"
                if with_ms: text += f".{now.microsecond // 1000:03d}"
                return text + (" AM" if now.hour < 12 else " PM")
            return current_time
        show(self.joined(data, number))
        return lambda: show(self.joined(data, number))

    def make_item(self, name, number, spec=None, base=None, random_place=False):
        spec = spec if spec is not None else self.elements[name]
        get_text, path = None, None
        if spec["kind"] == "text": get_text = self.text_source(spec, number)
        elif spec["kind"] == "image":
            path = os.path.join(self.base_dir, spec["picture"])
            if not os.path.isfile(path): raise CrimError(f"Line {number}: I can't find the picture {spec['picture']!r}.")
        return Item(name, spec, get_text, path, base, random_place)

    def spec_for(self, target, number):
        kind, name = target
        if kind == "that":
            item = self.bindings.get(name)
            if item is None: raise CrimError(f"Line {number}: 'that {name}' only works inside a 'when' block that mentions {name}.")
            return item.spec
        if name not in self.elements: raise self.no_such_thing(name, number)
        return self.elements[name]

    def set_element_property(self, target, prop, value, number):
        spec = self.spec_for(target, number)
        spec[prop] = value
        if target[0] == "name" and spec.get("kind") == "grid":
            for item in self.scene:
                if item.base == target[1]:
                    item.spec[prop] = value

    def sides(self, target, number):
        kind, name = target
        if kind == "that":
            item = self.bindings.get(name)
            if item is None: raise CrimError(f"Line {number}: 'that {name}' only works inside a 'when' block that mentions {name}.")
            return [item]
        if name not in self.elements: raise self.no_such_thing(name, number)
        return [item for item in self.scene if item.base == name]

    def touching_now(self, a, b, number):
        for x in self.sides(a, number):
            for y in self.sides(b, number):
                if (x is not y and x.name in self.rects and y.name in self.rects and polygons_overlap(self.collision_polygon(x, self.rects[x.name]), self.collision_polygon(y, self.rects[y.name]))): return True
        return False

    @staticmethod
    def collision_polygon(item, rect):
        spec = item.spec
        width, height = spec.get("width"), spec.get("height")
        if not isinstance(width, (int, float)): width = rect[2]
        if not isinstance(height, (int, float)): height = rect[3]
        hitbox = item.spec.get("hitbox")
        if hitbox is not None: width, height = min(hitbox[0], width), min(hitbox[1], height)
        center_x, center_y = rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
        angle = math.radians(spec.get("rotation", 0))
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        return [(center_x + x * cos_a - y * sin_a, center_y + x * sin_a + y * cos_a) for x, y in ((-width / 2, -height / 2), (width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2))]

    def no_such_level(self, var, number):
        return CrimError(f"Line {number}: I don't have a level called '{var}'.{suggest(var, self.levels)} Load it first with: read level file \"level.cdsl\" into {var}")

    def level_element(self, kind, filename, line):
        candidates = [kind]
        if kind.endswith("es"): candidates.append(kind[:-2])
        if kind.endswith("s"): candidates.append(kind[:-1])
        for name in candidates:
            if name in self.elements:
                if self.elements[name]["kind"] not in ("shape", "image"): raise CrimError(f"{filename}, line {line}: '{name}' is a {self.elements[name]['kind']}, but level objects have to be shapes or images.")
                return name
        singular = candidates[-1]
        raise CrimError(f"{filename}, line {line}: the level uses '{kind}', but your program hasn't described '{singular}' yet.{suggest(singular, self.elements)} Add something like:\n    {singular} is shape, details are:\n        shape is 4 sides\n        width is 40\n        height is 40\n        color is red\n    end {singular} details")

    def tile_number(self, node, number):
        value = self.number_of(node, number)
        if abs(value - round(value)) > 1e-9:
            raise CrimError(f"Line {number}: tile positions are whole numbers, like (3, 2). I got {value:g}.")
        return int(round(value))

    def place_tiles(self, stmt):
        _, name, x1n, y1n, x2n, y2n, number = stmt
        self.need_module("tilemap", number)
        self.need_module("display", number)
        if self.tilemap is None:
            raise CrimError(f"Line {number}: the tilemap isn't plugged in yet. Put this before it: plug tilemap to display")
        if not self.display_open: raise CrimError(f"Line {number}: the display isn't open. Put 'open display' before this line.")
        if name not in self.elements: raise self.no_such_thing(name, number)
        tile = self.elements[name]
        if tile["kind"] != "tile":
            raise CrimError(f"Line {number}: '{name}' isn't a tile. Describe it first with '{name} is tile, details are:'.")
        x1, x2 = sorted((self.tile_number(x1n, number), self.tile_number(x2n, number)))
        y1, y2 = sorted((self.tile_number(y1n, number), self.tile_number(y2n, number)))
        total = (x2 - x1 + 1) * (y2 - y1 + 1)
        if total > MAX_TILES: raise CrimError(f"Line {number}: that would place {total} tiles. The limit is {MAX_TILES} at once.")
        cell = self.tilemap["cell"]
        width, height = max(1, round(tile["w"] * cell)), max(1, round(tile["h"] * cell))
        cells = self.tilemap["cells"]
        for cy in range(y1, y2 + 1):
            for cx in range(x1, x2 + 1):
                old = cells.pop((cx, cy), None)
                if old is not None: self.drop_tile_item(old)
                spec = {"position": "top left", "opacity": 1.0, "on_click": tile["on_click"], "on_click_right": tile["on_click_right"], "on_click_middle": tile["on_click_middle"], "dx": cx * cell, "dy": cy * cell,
                        "rotation": 0, "anchor": {"h": "left", "v": "top"}, "pos_expr": {}, "free": True,
                        "width": width, "height": height}
                if tile["texture"] is not None: spec.update(kind="image", picture=tile["texture"])
                else: spec.update(kind="shape", shape=("polygon", 4), color=tile["color"])
                self.copy_counts[name] = self.copy_counts.get(name, 0) + 1
                item = self.make_item(f"{name}#{self.copy_counts[name]}", number, spec=spec, base=name)
                item.group = "tilemap"
                self.scene.insert(len(cells), item)  # tiles are the bottom layer: everything else is drawn over them
                cells[(cx, cy)] = item

    def drop_tile_item(self, item):
        for i, other in enumerate(self.scene):
            if other is item:
                del self.scene[i]
                break
        self.rects.pop(item.name, None)

    def remove_tile(self, stmt):
        _, xn, yn, number = stmt
        self.need_module("tilemap", number)
        if self.tilemap is None:
            raise CrimError(f"Line {number}: the tilemap isn't plugged in yet. Put this before it: plug tilemap to display")
        old = self.tilemap["cells"].pop((self.tile_number(xn, number), self.tile_number(yn, number)), None)
        if old is not None: self.drop_tile_item(old)

    def build_level(self, stmt):
        _, var, opts, number = stmt
        self.need_module("display", number)
        if not self.display_open: raise CrimError(f"Line {number}: the display isn't open. Put 'open display' before this line.")
        if var not in self.levels: raise self.no_such_level(var, number)
        tile = self.number_of(opts["tile"], number) if "tile" in opts else 40
        ground = self.number_of(opts["ground"], number) if "ground" in opts else self.window["height"]
        start = self.number_of(opts["start"], number) if "start" in opts else 0
        if tile <= 0: raise CrimError(f"Line {number}: the tile size has to be more than 0 pixels.")
        level = self.levels[var]
        filename = level.get("file", "the level file")
        total = sum((e["x2"] - e["x1"] + 1) * (e["y2"] - e["y1"] + 1) for e in level["entries"])
        if total > MAX_LEVEL_OBJECTS: raise CrimError(f"Line {number}: this level would make {total} objects. The limit is {MAX_LEVEL_OBJECTS}.")
        for entry in level["entries"]:
            base = self.level_element(entry["kind"], filename, entry["line"])
            x_cells = range(int(entry["x1"]), int(entry["x2"]) + 1) if entry["x1"] != entry["x2"] else [entry["x1"]]
            y_cells = range(int(entry["y1"]), int(entry["y2"]) + 1) if entry["y1"] != entry["y2"] else [entry["y1"]]
            for cy in y_cells:
                for cx in x_cells:
                    spec = copy.deepcopy(self.elements[base])
                    height = spec.get("height")
                    if not isinstance(height, (int, float)): height = tile
                    spec["anchor"] = {"h": "left", "v": "top"}
                    spec["pos_expr"] = {}
                    spec["position"] = "top left"
                    spec["rotation"] = entry.get("rotation", 0)
                    spec["free"] = True
                    spec["dx"] = start + cx * tile
                    spec["dy"] = ground - cy * tile - height
                    if base.lower() == "halfspike":
                        angle = math.radians(spec["rotation"])
                        spec["dx"] += round(-height * math.sin(angle))
                        spec["dy"] += round(height * math.cos(angle))
                    self.copy_counts[base] = self.copy_counts.get(base, 0) + 1
                    item = self.make_item(f"{base}#{self.copy_counts[base]}", number, spec=spec, base=base)
                    item.group = var
                    self.scene.append(item)

    def start_tween(self, target, changes, dur_node, style, number):
        spec = self.spec_for(target, number)
        duration = self.number_of(dur_node, number)
        if duration <= 0: raise CrimError(f"Line {number}: the time should be more than 0 seconds.")
        ease = EASINGS[style]
        grid_base = target[1] if target[0] == "name" and spec.get("kind") == "grid" else None
        rect_key = self.bindings[target[1]].name if target[0] == "that" else target[1]
        new = []
        for key, mode, node, shown in changes:
            value = self.number_of(node, number)
            if key in ("dx", "dy"):
                if mode == "by":
                    delta = value if shown in ("right", "down") else -value
                    start = spec[key]; end = start + delta
                else:
                    _x, _y, _w, _h, bx, by = self.element_box(spec, rect_key, target[1], number)
                    start = spec[key]; end = value - (bx if key == "dx" else by)
            elif key == "opacity":
                if not 0 <= value <= 100: raise CrimError(f"Line {number}: opacity should be between 0% and 100%.")
                start, end = spec.get("opacity", 1.0), value / 100
            else:
                if spec.get("kind") not in ("shape", "grid"): raise CrimError(f"Line {number}: I can only rotate a shape or grid element.")
                start, end = spec.get("rotation", 0), value
            new.append({"spec": spec, "key": key, "start": start, "end": end, "time": 0.0, "duration": duration, "ease": ease, "grid": grid_base})
        self.tweens = [t for t in self.tweens if not any(t["spec"] is n["spec"] and t["key"] == n["key"] for n in new)] + new

    def update_tweens(self, dt):
        if not self.tweens: return
        alive = []
        for tw in self.tweens:
            tw["time"] += dt
            done = tw["time"] >= tw["duration"]
            value = tw["end"] if done else tw["start"] + (tw["end"] - tw["start"]) * tw["ease"](tw["time"] / tw["duration"])
            if tw["key"] == "rotation" and done: value %= 360
            tw["spec"][tw["key"]] = value
            if tw["grid"]:
                for item in self.scene:
                    if item.base == tw["grid"]: item.spec[tw["key"]] = value
            if not done: alive.append(tw)
        self.tweens = alive

    def particles_spec(self, name, number):
        if name not in self.elements: raise self.no_such_thing(name, number)
        spec = self.elements[name]
        if spec.get("kind") != "particles": raise CrimError(f"Line {number}: '{name}' isn't particles. Describe it first with '{name} is particles, details are:'.")
        return spec

    def anchor_point(self, anchor, number):
        kind = anchor[0]
        if kind == "xy": return self.number_of(anchor[1], number), self.number_of(anchor[2], number)
        if kind == "place":
            fx, fy = POSITIONS[anchor[1]]
            return fx * self.window["width"], fy * self.window["height"]
        target = anchor[1]
        spec = self.spec_for(target, number)
        rect_key = self.bindings[target[1]].name if target[0] == "that" else target[1]
        x, y, w, h, _bx, _by = self.element_box(spec, rect_key, target[1], number)
        return x + w / 2, y + h / 2

    def spawn_particles(self, spec, x, y, count):
        rng = self.rng
        for _ in range(max(0, min(count, MAX_PARTICLES - len(self.particles)))):
            angle = math.radians(spec["direction"] + (rng.random() - 0.5) * spec["spread"])
            speed = rng.uniform(*spec["speed"])
            self.particles.append({
                "x": float(x), "y": float(y), "vx": math.sin(angle) * speed, "vy": -math.cos(angle) * speed,
                "age": 0.0, "life": rng.uniform(*spec["lifetime"]), "size": rng.uniform(*spec["size"]),
                "color": rng.choice(spec["colors"]), "shape": spec["shape"], "gravity": spec["gravity"],
                "fade": spec["fade"], "shrink": spec["shrink"],
            })

    def update_particles(self, dt):
        for name, emitter in list(self.emitters.items()):
            spec = self.elements[name]
            x, y = self.anchor_point(emitter["anchor"], emitter["number"])
            emitter["carry"] = min(emitter["carry"] + spec["rate"] * dt, 2000.0)
            count = int(emitter["carry"])
            emitter["carry"] -= count
            if count: self.spawn_particles(spec, x, y, count)
        if not self.particles: return
        w, h, margin = self.window["width"], self.window["height"], 200
        alive = []
        for p in self.particles:
            p["age"] += dt
            if p["age"] >= p["life"]: continue
            p["vy"] += p["gravity"] * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            if -margin <= p["x"] <= w + margin and -margin <= p["y"] <= h + margin: alive.append(p)
        self.particles = alive

    def display_element(self, name, number):
        what = self.elements[name]["kind"]
        if what == "tile": raise CrimError(f"Line {number}: '{name}' is a tile, so it isn't displayed by itself. Put it on the map with: place {name} at tile (0, 0)")
        if what == "particles": raise CrimError(f"Line {number}: '{name}' is particles, so it isn't displayed. Use: burst {name} at ...   or   stream {name} from ...")
        if what == "grid":
            if name not in self.grids_shown:
                self.grids_shown.add(name)
                self.build_grid(name, number)
        elif what != "sound" and all(item.name != name for item in self.scene):
            self.scene.append(self.make_item(name, number))

    def load_cdsl(self, name, var, number):
        path = self.file_path(name, number)
        try:
            with open(path, encoding="utf-8") as f: text = f.read()
        except FileNotFoundError: raise CrimError(f"Line {number}: I can't find the file {show(name)!r}. Check first with: if file {show(name)!r} exists, then do:") from None
        except OSError as e: raise CrimError(f"Line {number}: I couldn't read that file ({e.strerror}).") from None
        parsed = parse_cdsl(text, show(name))
        var = var or parsed["name"]
        if "data" in parsed:
            self.env[var] = parsed["data"]
            self.levels.pop(var, None)
        else:
            self.levels[var] = parsed
            self.levels[var]["file"] = show(name)

    def group_members(self, group_name, number):
        if group_name not in self.groups:
            raise CrimError(f"Line {number}: I don't know a group called '{group_name}'.")
        return self.groups[group_name]

    def build_grid(self, name, number):
        spec = self.elements[name]
        rows, cols = spec["rows"], spec["columns"]
        if cols is None: raise CrimError(f"Line {number}: '{name}' needs a 'columns is ...' line.")
        gap, w, h = spec["gap"], spec["width"], spec["height"]
        shape = spec["shape"] or ("polygon", 4)
        total_w = cols * w + (cols - 1) * gap
        total_h = rows * h + (rows - 1) * gap
        start_x = (self.window["width"] - total_w) // 2
        start_y = (self.window["height"] - total_h) // 2
        for row in range(rows):
            for col in range(cols):
                item_spec = {
                    "kind": "shape", "shape": shape, "width": w, "height": h, "color": spec["color"], "position": "top left",
                    "opacity": spec.get("opacity", 1.0),
                    "on_click": copy.deepcopy(spec.get("on_click")),
                    "rotation": spec.get("rotation", 0),
                    "dx": start_x + col * (w + gap), "dy": start_y + row * (h + gap),
                    "anchor": {"h": "left", "v": "top"}, "pos_expr": {},
                }
                self.scene.append(Item(f"{name}_{row}_{col}", item_spec, None, None, base=name))

    def apply_position_exprs(self):
        for item in self.scene:
            for axis, (sign, node, number) in item.spec.get("pos_expr", {}).items():
                item.spec[axis] = sign * self.number_of(node, number)

    def run_block(self, stmts):
        for stmt in stmts: self.run_stmt(stmt)

    def run_stmt(self, stmt):
        kind = stmt[0]
        if kind == "say":
            _, parts, wait, var, number, color = stmt
            color = self.say_color(color, number)
            text = show(self.joined(parts, number))
            if wait:
                if text and not text[-1].isspace(): text += " "
                try:
                    ans = self.ask(self.colorize(text, color))
                    n = to_number(ans)
                    self.env[var] = n if n is not None else ans
                except EOFError: raise CrimError("The program asked a question but no answer came.") from None
            else: print(self.colorize(text, color))
        elif kind == "clear": self.clear_screen()
        elif kind == "text_color": self.text_color = stmt[1]
        elif kind == "text_color_var":
            _, name, number = stmt
            if name not in self.env: raise CrimError(f"Line {number}: I don't know what '{name}' is yet. Store something in it first.")
            word = show(self.env[name]).strip()
            self.text_color = None if word.lower() in COLOR_RESET_WORDS else resolve_color(word, number)
        elif kind == "set":
            _, name, idx, parts, number = stmt
            val = self.joined(parts, number)
            if idx is not None:
                if name not in self.env or not isinstance(self.env[name], list): raise CrimError(f"Line {number}: '{name}' is not a list.")
                i = int(self.number_of(idx, number))
                if i < 0 or i >= len(self.env[name]): raise CrimError(f"Line {number}: index {i} is out of bounds for list '{name}'.")
                self.env[name][i] = val
            else: self.env[name] = val
        elif kind == "chain": self.run_chain(stmt)
        elif kind == "for_each":
            _, var, list_name, body, number = stmt
            if isinstance(list_name, tuple):
                items = self.value(list_name[1], number)
                if not isinstance(items, list): raise CrimError(f"Line {number}: that isn't a list, so I can't go through it with 'for each'.")
            elif list_name not in self.env or not isinstance(self.env[list_name], list): raise CrimError(f"Line {number}: I don't know a list called '{list_name}'.")
            else: items = self.env[list_name]
            saved = self.env.get(var)
            try:
                for item in items:
                    self.env[var] = item
                    self.run_block(body)
            except StopSignal: pass
            finally:
                if saved is not None: self.env[var] = saved
                else: self.env.pop(var, None)
        elif kind == "repeat":
            _, count, body, number = stmt
            n = self.number_of(count, number)
            if n < 0 or not n.is_integer(): raise CrimError(f"Line {number}: repeat needs a whole number, not {show(n)}.")
            try:
                for _ in range(int(n)): self.run_block(body)
            except StopSignal: pass
        elif kind == "forever":
            try:
                while True: self.run_block(stmt[1])
            except StopSignal: pass
        elif kind == "while":
            _, cond, body, number = stmt
            try:
                while self.holds(cond, number): self.run_block(body)
            except StopSignal: pass
        elif kind == "always": self.always_blocks.append(stmt[1])
        elif kind == "uses":
            self.modules.add(stmt[1])
            if stmt[1] not in MODULES and stmt[1] not in self.loaded_modules:
                self.loaded_modules.add(stmt[1])
                statements = load_rose_module(stmt[1], stmt[2], self.base_dir)
                self.load_python_modules(stmt[1], stmt[2])
                for s in statements:
                    self.load_module_statement(stmt[1], s, stmt[2])
        elif kind == "open_display":
            self.need_module("display", stmt[1])
            self.display_open, self.open_line = True, stmt[1]
        elif kind == "window":
            _, key, value, number = stmt
            self.need_module("display", number)
            if key == "background_image":
                if not os.path.isfile(os.path.join(self.base_dir, value)):
                    raise CrimError(f"Line {number}: I can't find the background picture {value!r}. Put it in the same folder as your program.")
            elif key == "background":
                self.window["background_image"] = None      # a color replaces an earlier picture
            self.window[key] = value
        elif kind == "element":
            name, spec, kind = stmt[1], stmt[2], stmt[3]
            if kind == "tile": self.need_module("tilemap", stmt[4])
            if kind == "list": self.env[name] = list(spec["items"])
            elif kind == "character": self.env[name] = dict(spec)
            else: self.elements[name] = spec
        elif kind == "show":
            _, name, number = stmt
            self.need_module("display", number)
            if not self.display_open: raise CrimError(f"Line {number}: the display isn't open. Put 'open display' before this line.")
            if name in self.elements:
                self.display_element(name, number)
            elif name in self.groups:
                for item_name in self.groups[name]:
                    self.display_element(item_name, number)
            else:
                raise CrimError(f"Line {number}: I don't know a thing called '{name}'.{suggest(name, self.elements)} Describe it first with '{name} is text, details are:' (or image, or shape).")
        elif kind == "set_opacity":
            _, target, node, number = stmt
            spec = self.spec_for(target, number)
            percent = self.number_of(node, number)
            if not 0 <= percent <= 100: raise CrimError(f"Line {number}: opacity should be between 0% and 100%.")
            self.set_element_property(target, "opacity", percent / 100, number)
        elif kind == "set_color":
            _, target, color, number = stmt
            spec = self.spec_for(target, number)
            if "color" not in spec: raise CrimError(f"Line {number}: I can't change the color of that element.")
            self.set_element_property(target, "color", self.color_text(color, number), number)
        elif kind == "set_shape":
            _, target, shape, number = stmt
            spec = self.spec_for(target, number)
            if spec.get("kind") not in ("shape", "grid"): raise CrimError(f"Line {number}: I can only change the shape of a shape or grid element.")
            self.set_element_property(target, "shape", shape, number)
        elif kind == "set_size":
            _, target, which, node, number = stmt
            spec = self.spec_for(target, number)
            if spec.get("kind") not in ("shape", "image"): raise CrimError(f"Line {number}: I can only change the width or height of a shape or an image.")
            size = round(self.number_of(node, number))
            # a shape may shrink to nothing (an empty bar); an image keeps at least 1 pixel (0 means "work it out from the other side")
            self.set_element_property(target, which, max(1 if spec["kind"] == "image" else 0, size), number)
        elif kind == "set_rotation":
            _, target, node, number = stmt
            spec = self.spec_for(target, number)
            if spec.get("kind") not in ("shape", "grid"): raise CrimError(f"Line {number}: I can only rotate a shape or grid element.")
            rotation = self.number_of(node, number) % 360
            self.set_element_property(target, "rotation", rotation, number)
        elif kind == "read_level":
            _, file_node, var, number = stmt
            self.load_cdsl(self.value(file_node, number), var, number)
        elif kind == "build_level": self.build_level(stmt)
        elif kind == "plug":
            _, opts, number = stmt
            self.need_module("tilemap", number)
            self.need_module("display", number)
            cell = self.number_of(opts["tile"], number) if "tile" in opts else DEFAULT_TILE_PIXELS
            if cell <= 0: raise CrimError(f"Line {number}: the tile size has to be more than 0 pixels.")
            if self.tilemap is not None and self.tilemap["cells"] and self.tilemap["cell"] != cell:
                raise CrimError(f"Line {number}: the tile size can't change after tiles have been placed.")
            if self.tilemap is None: self.tilemap = {"cell": cell, "cells": {}}
            else: self.tilemap["cell"] = cell
        elif kind == "place_tile": self.place_tiles(stmt)
        elif kind == "remove_tile": self.remove_tile(stmt)
        elif kind == "move_level":
            _, var, direction, node, number = stmt
            if var not in self.levels: raise self.no_such_level(var, number)
            amount = self.number_of(node, number)
            axis = "dx" if direction in ("left", "right") else "dy"
            delta = amount if direction in ("right", "down") else -amount
            for item in self.scene:
                if item.group == var: item.spec[axis] += delta
        elif kind == "move":
            _, target, direction, node, number = stmt
            spec = self.spec_for(target, number)
            amount = self.number_of(node, number)
            axis = "dx" if direction in ("left", "right") else "dy"
            spec[axis] += amount if direction in ("right", "down") else -amount
        elif kind == "change":
            _, name, prop, idx, node, number = stmt
            if prop is not None:
                if name not in self.env or not isinstance(self.env[name], dict): raise CrimError(f"Line {number}: '{name}' is not a character object.")
                cur = to_number(self.env[name].get(prop))
                if cur is None: cur = 0
                self.env[name][prop] = cur + self.number_of(node, number)
            elif idx is not None:
                if name not in self.env or not isinstance(self.env[name], list): raise CrimError(f"Line {number}: '{name}' is not a list.")
                i = int(self.number_of(idx, number))
                if i < 0 or i >= len(self.env[name]): raise CrimError(f"Line {number}: index {i} is out of bounds for list '{name}'.")
                cur = to_number(self.env[name][i])
                if cur is None: cur = 0
                self.env[name][i] = cur + self.number_of(node, number)
            else:
                if name not in self.env: raise CrimError(f"Line {number}: '{name}' doesn't have a value yet. Start it with 'set {name} to 0'.")
                current = to_number(self.env[name])
                if current is None: raise CrimError(f"Line {number}: I can't change '{name}' because it isn't a number.")
                self.env[name] = current + self.number_of(node, number)
        elif kind == "play":
            _, filename, number = stmt
            self.need_module("sound", number)
            if filename in self.elements and self.elements[filename]["kind"] == "sound":
                snd = self.elements[filename]
                actual_file = snd["sound"]
                path = os.path.join(self.base_dir, actual_file)
                if not os.path.isfile(path): raise CrimError(f"Line {number}: I can't find the sound {actual_file!r}.")
                self.backend.play_sound(path, number, volume=snd["volume"], speed=snd["speed"], pitch=snd["pitch"], reverse=snd["reverse"])
            else:
                path = os.path.join(self.base_dir, filename)
                if not os.path.isfile(path): raise CrimError(f"Line {number}: I can't find the sound {filename!r} (I looked in {os.path.abspath(self.base_dir)}).")
                self.backend.play_sound(path, number)
        elif kind == "loop_sound":
            _, filename, count, number = stmt
            self.need_module("sound", number)
            path = os.path.join(self.base_dir, filename)
            if not os.path.isfile(path): raise CrimError(f"Line {number}: I can't find the sound {filename!r}.")
            self.backend.play_sound(path, number, loops=count - 1)
        elif kind == "make":
            _, count_node, name, number = stmt
            self.need_module("display", number)
            if not self.display_open: raise CrimError(f"Line {number}: the display isn't open. Put 'open display' before this line.")
            if name not in self.elements: raise self.no_such_thing(name, number)
            if self.elements[name].get("kind") == "particles": raise CrimError(f"Line {number}: '{name}' is particles, so I can't make copies of it. Use: burst {name} at ...")
            n = self.number_of(count_node, number)
            if n < 0 or not n.is_integer(): raise CrimError(f"Line {number}: how many copies? That needs to be a whole number, not {show(n)}.")
            for _ in range(int(n)):
                self.copy_counts[name] = self.copy_counts.get(name, 0) + 1
                item = self.make_item(f"{name}#{self.copy_counts[name]}", number, spec=copy.deepcopy(self.elements[name]), base=name, random_place=False)
                self.scene.append(item)
        elif kind == "when_key": self.handlers.append(("key", stmt[1], stmt[2], stmt[3], stmt[4]))
        elif kind == "when_touch": self.handlers.append(("touch", stmt[1], stmt[2], stmt[3], stmt[4]))
        elif kind == "when_click":
            if stmt[1] == "tilemap": self.need_module("tilemap", stmt[4])
            self.handlers.append(("click", stmt[1], stmt[2], stmt[3], stmt[4]))
        elif kind == "define": self.defs[stmt[1]] = (stmt[2], stmt[3] if len(stmt) > 3 else [])
        elif kind == "run":
            name, number = stmt[1], stmt[2]
            args = [self.value(a, number) for a in stmt[3]] if len(stmt) > 3 else []
            self.call(name, args, number)
        elif kind == "return":
            _, node, number = stmt
            raise ReturnSignal(self.value(node, number))
        elif kind == "wait":
            _, node, number = stmt
            seconds = self.number_of(node, number)
            if seconds < 0: raise CrimError(f"Line {number}: you can't wait a negative number of seconds.")
            time.sleep(seconds)
        elif kind == "timer":
            _, tkind, node, body, number = stmt
            self.timers.append({"kind": tkind, "node": node, "body": body, "number": number, "last": None, "done": False})
        elif kind == "set_pos":
            _, target, axis, node, number = stmt
            spec = self.spec_for(target, number)
            value = self.number_of(node, number)
            if target[0] == "that": rect_key = self.bindings[target[1]].name
            else: rect_key = target[1]
            _x, _y, _w, _h, bx, by = self.element_box(spec, rect_key, target[1], number)
            spec["dx" if axis == "x" else "dy"] = value - (bx if axis == "x" else by)
        elif kind == "list_add":
            _, name, parts, number = stmt
            if name not in self.env or not isinstance(self.env[name], list): raise CrimError(f"Line {number}: '{name}' isn't a list. To add to a number, use 'change {name} by ...'.")
            self.env[name].append(self.joined(parts, number))
        elif kind == "list_remove_index":
            _, name, node, number = stmt
            lst = self.list_named(name, number)
            i = int(self.number_of(node, number))
            if i < 0 or i >= len(lst): raise CrimError(f"Line {number}: index {i} is out of bounds for list '{name}'.")
            del lst[i]
        elif kind == "list_remove":
            _, name, parts, number = stmt
            lst = self.list_named(name, number)
            target = show(self.joined(parts, number)).strip().casefold()
            for i, item in enumerate(lst):
                if show(item).strip().casefold() == target: del lst[i]; break
        elif kind == "list_empty": self.list_named(stmt[1], stmt[2]).clear()
        elif kind == "list_sort":
            lst = self.list_named(stmt[1], stmt[2])
            if all(to_number(x) is not None for x in lst): lst.sort(key=lambda x: to_number(x))
            else: lst.sort(key=lambda x: show(x).casefold())
        elif kind == "file_write":
            _, parts, file_node, append, number = stmt
            path = self.file_path(self.value(file_node, number), number, for_write=True)
            text = show(self.joined(parts, number))
            try:
                with open(path, "a" if append else "w", encoding="utf-8") as f: f.write(text + ("\n" if append else ""))
            except OSError as e: raise CrimError(f"Line {number}: I couldn't write that file ({e.strerror}).") from None
        elif kind == "file_read":
            _, file_node, var, as_lines, number = stmt
            name = self.value(file_node, number)
            if not as_lines and show(name).lower().endswith(".cdsl"):
                self.load_cdsl(name, var, number)
                return
            path = self.file_path(name, number)
            try:
                with open(path, encoding="utf-8") as f: data = f.read()
            except FileNotFoundError: raise CrimError(f"Line {number}: I can't find the file {show(name)!r}. Check first with: if file {show(name)!r} exists, then do:") from None
            except OSError as e: raise CrimError(f"Line {number}: I couldn't read that file ({e.strerror}).") from None
            self.env[var] = data.splitlines() if as_lines else data.rstrip("\r\n")
        elif kind == "file_delete":
            _, file_node, number = stmt
            path = self.file_path(self.value(file_node, number), number, for_write=True)
            try: os.remove(path)
            except FileNotFoundError: pass
            except OSError as e: raise CrimError(f"Line {number}: I couldn't delete that file ({e.strerror}).") from None
        elif kind == "folder_create":
            _, folder_node, number = stmt
            name = self.value(folder_node, number)
            path = self.file_path(name, number, for_write=True)
            try: os.makedirs(path, exist_ok=True)
            except FileExistsError: raise CrimError(f"Line {number}: I can't make the folder {show(name)!r} because a file with that name already exists.") from None
            except OSError as e: raise CrimError(f"Line {number}: I couldn't make that folder ({e.strerror}).") from None
        elif kind == "run_file":
            _, file_node, input_node, secs_node, var, number = stmt
            name = self.value(file_node, number)
            answers = self.value(input_node, number) if input_node else ""
            seconds = self.number_of(secs_node, number) if secs_node else 10
            self.env[var] = self.run_crim_file(name, answers, seconds, number)
        elif kind == "change_texture":
            _, name, old, new, number = stmt
            if name not in self.elements: raise self.no_such_thing(name, number)
            spec = self.elements[name]
            if spec["picture"] == old:
                spec["picture"] = new
                for item in self.scene:
                    if item.base == name: item.picture_path = os.path.join(self.base_dir, new)
        elif kind == "patrol":
            _, name, dir1, dir2, number = stmt
            if name not in self.elements: raise self.no_such_thing(name, number)
            self.patrol_states.setdefault(name, {"dir": dir1, "dirs": (dir1, dir2), "timer": 0})
        elif kind == "orbit":
            _, a, b, number = stmt
            if a not in self.elements or b not in self.elements: raise CrimError(f"Line {number}: orbit needs two things that exist.")
            self.orbit_angles.setdefault(a, 0)
            self.orbit_targets[a] = b
        elif kind == "stalk":
            _, a, b, delay, number = stmt
            if a not in self.elements or b not in self.elements: raise CrimError(f"Line {number}: stalk needs two things that exist.")
            self.stalks.append((a, b, delay))
        elif kind == "tween":
            _, target, changes, dur_node, style, number = stmt
            self.start_tween(target, changes, dur_node, style, number)
        elif kind == "burst":
            _, name, anchor, number = stmt
            spec = self.particles_spec(name, number)
            x, y = self.anchor_point(anchor, number)
            self.spawn_particles(spec, x, y, spec["amount"])
        elif kind == "stream":
            _, name, anchor, number = stmt
            self.particles_spec(name, number)
            self.emitters[name] = {"anchor": anchor, "number": number, "carry": 0.0}
        elif kind == "stop_particles":
            _, name, number = stmt
            self.particles_spec(name, number)
            self.emitters.pop(name, None)
        elif kind == "stop": raise StopSignal(stmt[1])
        elif kind == "group_put":
            _, items, group_name, number = stmt
            for item in items:
                if item not in self.elements: raise self.no_such_thing(item, number)
            self.groups[group_name] = items
        elif kind == "group_add":
            _, items, group_name, number = stmt
            members = self.group_members(group_name, number)
            for item in items:
                if item not in self.elements: raise self.no_such_thing(item, number)
            for item in items:
                if item not in members: members.append(item)
        elif kind == "group_remove":
            _, items, group_name, number = stmt
            members = self.group_members(group_name, number)
            for item in items:
                if item not in self.elements: raise self.no_such_thing(item, number)
            for item in items:
                if item in members: members.remove(item)
        elif kind == "group_hide":
            _, group_name, number = stmt
            for item_name in self.group_members(group_name, number):
                if item_name in self.elements: self.elements[item_name]["opacity"] = 0.0
        elif kind == "group_show":
            _, group_name, number = stmt
            for item_name in self.group_members(group_name, number):
                if item_name in self.elements: self.elements[item_name]["opacity"] = 1.0
        elif kind == "hide_all_shapes":
            for name, spec in self.elements.items():
                if spec["kind"] == "shape": spec["opacity"] = 0.0
        elif kind == "show_all_shapes":
            for name, spec in self.elements.items():
                if spec["kind"] == "shape": spec["opacity"] = 1.0
        elif kind == "group_color":
            _, group_name, color, number = stmt
            color = self.color_text(color, number)
            for item_name in self.group_members(group_name, number):
                if item_name in self.elements and "color" in self.elements[item_name]: self.elements[item_name]["color"] = color
        else:
            raise CrimError(f"Something is wrong inside Crim+ itself: it doesn't know how to run a '{kind}' step.")

    def run_chain(self, stmt):
        _, clauses, subject, _ = stmt
        for cond, needs_number, body, number in clauses:
            if cond is None:
                if needs_number and to_number(self.value(subject, number)) is None: continue
                self.run_block(body)
                return
            if self.holds(cond, number):
                self.run_block(body)
                return

    def run_handler(self, body, bindings):
        saved = self.bindings
        self.bindings = dict(bindings)
        try: self.run_block(body)
        except StopSignal as e: raise CrimError(f"Line {e.number}: 'stop' only works inside a loop.") from None
        except ReturnSignal: pass
        finally: self.bindings = saved

    def run_always(self):
        try:
            self.frame += 1
            for name, state in self.patrol_states.items():
                spec = self.elements[name]
                amount = 3
                state["timer"] += 1
                if state["timer"] > 120:
                    state["timer"] = 0
                    first, second = state["dirs"]
                    state["dir"] = second if state["dir"] == first else first
                axis = "dx" if state["dir"] in ("left", "right") else "dy"
                spec[axis] += amount if state["dir"] in ("right", "down") else -amount
            for a_name, angle in self.orbit_angles.items():
                self.orbit_angles[a_name] = (angle + 2) % 360
                radians = math.radians(self.orbit_angles[a_name])
                ra, rb = self.rects.get(a_name), self.rects.get(self.orbit_targets.get(a_name))
                if not ra or not rb: continue
                spec = self.elements[a_name]
                win = (self.window["width"], self.window["height"])
                base_x, base_y = place(spec["position"], (ra[2], ra[3]), win)
                cx = rb[0] + rb[2] / 2 + math.cos(radians) * 150
                cy = rb[1] + rb[3] / 2 + math.sin(radians) * 150
                spec["dx"] = round(cx - ra[2] / 2 - base_x)
                spec["dy"] = round(cy - ra[3] / 2 - base_y)
            for a_base, b_base, delay in self.stalks:
                if b_base not in self.elements: continue
                key = (a_base, b_base)
                history = self.paths.setdefault(key, deque(maxlen=600))
                target_spec = self.elements[b_base]
                history.append((target_spec["dx"], target_spec["dy"]))
                frames_back = max(0, int(round(delay * 60)))
                if len(history) > frames_back: tx, ty = history[-1 - frames_back]
                else: tx, ty = history[0]
                stalker_spec = self.elements[a_base]
                stalker_spec["dx"] = tx
                stalker_spec["dy"] = ty
            now = time.monotonic()
            for t in self.timers:
                if t["done"]: continue
                if t["last"] is None:
                    t["last"] = now
                    continue
                interval = self.number_of(t["node"], t["number"])
                if interval < 0 or (t["kind"] == "every" and interval == 0): raise CrimError(f"Line {t['number']}: '{t['kind']}' needs a time greater than zero seconds.")
                if now - t["last"] >= interval:
                    if t["kind"] == "every": t["last"] = now
                    else: t["done"] = True
                    self.run_block(t["body"])
            for block in self.always_blocks: self.run_block(block)
        except StopSignal: pass
        self.apply_position_exprs()

    def watched_keys(self): return {name for h in self.handlers if h[0] == "key" for name in key_names(h[1])}

    @staticmethod
    def key_holds(cond, down, pressed):
        kind = cond[0]
        if kind == "key": return cond[1] in (pressed if cond[2] == "pressed" else down)
        if kind == "or": return any(Interpreter.key_holds(c, down, pressed) for c in cond[1])
        edge = any(t[2] == "pressed" and t[1] in pressed for t in cond[1])
        for t in cond[1]:
            if t[2] == "pressed":
                if not (t[1] in pressed or (edge and t[1] in down)): return False
            elif t[1] not in down: return False
        return True

    def update_keys(self, down, pressed):
        for h in list(self.handlers):
            if h[0] == "key" and self.key_holds(h[1], down, pressed): self.run_handler(h[3], {})

    def handle_key(self, key, mode): self.update_keys({key}, {key} if mode == "pressed" else set())
    def handle_click(self, item, button="left", pos=None):
        if pos is not None: self.mouse = (int(pos[0]), int(pos[1]))
        self.run_handler(item.spec[CLICK_KEYS[button]], {item.base: item})

    def handle_display_click(self, button, pos):
        self.mouse = (int(pos[0]), int(pos[1]))
        for h in list(self.handlers):
            if h[0] != "click" or h[2] != button: continue
            if h[1] == "tilemap" and self.tilemap is None:
                raise CrimError(f"Line {h[4]}: the tilemap isn't plugged in yet. Put this before it: plug tilemap to display")
            self.run_handler(h[3], {})

    def handle_touches(self, rects):
        self.rects = rects
        by_name = {item.name: item for item in self.scene if item.name in rects}
        current = set()
        for i, h in enumerate(self.handlers):
            if h[0] != "touch": continue
            for a in by_name.values():
                if a.base != h[1]: continue
                for b in by_name.values():
                    if (b.base == h[2] and a is not b and polygons_overlap(self.collision_polygon(a, rects[a.name]), self.collision_polygon(b, rects[b.name]))): current.add((i, a.name, b.name))
        fresh = sorted(current - self.touching)
        self.touching = current
        for i, a_name, b_name in fresh:
            h = self.handlers[i]
            self.run_handler(h[3], {h[1]: by_name[a_name], h[2]: by_name[b_name]})

    def finish(self):
        if not self.display_open:
            if self.timers: raise CrimError(f"Line {self.timers[0]['number']}: '{self.timers[0]['kind']}' blocks need an open display ('open display').")
            if self.handlers: raise CrimError(f"Line {self.handlers[0][4]}: 'when' blocks need an open display ('open display').")
            return
        for h in self.handlers:
            if h[0] == "touch":
                for name in (h[1], h[2]):
                    if name not in self.elements: raise self.no_such_thing(name, h[4])
        self.backend.run(self.window, self.scene, self, self.open_line)
        self.display_open = False

HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Crim+ Game</title>
<style>
    body { margin: 0; background: #14101c; display: flex; justify-content: center; align-items: center; height: 100vh; overflow: hidden; }
    canvas { box-shadow: 0 0 20px rgba(0,0,0,0.8); }
</style>
</head>
<body>
<canvas id="gameCanvas" width="{width}" height="{height}"></canvas>
<script>
const WINDOW_W = {width}; const WINDOW_H = {height}; const BG_COLOR = "{background}"; const BG_IMAGE_SRC = "{bg_image}"; const BG_PICTURE = BG_IMAGE_SRC ? Object.assign(new Image(), { src: BG_IMAGE_SRC }) : null; const ASSETS = {assets};
const SCENE_DATA = {scene_data}; const HANDLERS = {handlers}; const ALWAYS_BLOCKS = {always_blocks};
const STALKS = {stalks}; const PATROLS = {patrols}; const ORBITS = {orbits}; const DEFS = {defs};
const INITIAL_ENV = {initial_env}; const POSITIONS = {positions}; const SOUND_ELEMENTS = {sound_elements};
const canvas = document.getElementById('gameCanvas'); const ctx = canvas.getContext('2d');
window.addEventListener('keydown', function(e) { if([" ", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].indexOf(e.key) > -1) { e.preventDefault(); } }, false);
let env = Object.assign({}, INITIAL_ENV); let scene = []; let frame = 0; let touching = new Set(); let stalkPaths = {};
let patrolStates = {}; let orbitAngles = {}; let keysDown = new Set(); let keysPressed = new Set(); let bindings = {};
let orbitTargets = {}; let copyCounts = {}; let loadedImages = {};
class ReturnSignal extends Error { constructor(value) { super(); this.value = value; } }
function show(val) { if (typeof val === 'number' && Number.isInteger(val)) return val.toString(); if (typeof val === 'number') return val.toPrecision(10).replace(/\\.?0+$/, ""); return String(val); }
function toNumber(val) { if (typeof val === 'number') return val; if (typeof val === 'string' && /^-?\\d+(\\.\\d+)?$/.test(val.trim())) return parseFloat(val); return null; }
function getColor(c) { const colors = {color_table}; if (c.startsWith('#')) return c; return colors[c.toLowerCase()] || "#ffffff"; }
function resolvePos(pos, w, h) { const p = POSITIONS[pos] || POSITIONS["center"]; return [Math.round(p[0] * (WINDOW_W - w)), Math.round(p[1] * (WINDOW_H - h))]; }
function keyHolds(cond) { if (cond[0] === "key") { return cond[2] === "pressed" ? keysPressed.has(cond[1]) : keysDown.has(cond[1]); } if (cond[0] === "or") return cond[1].some(c => keyHolds(c)); const terms = cond[1]; const edge = terms.some(t => t[2] === "pressed" && keysPressed.has(t[1])); return terms.every(t => t[2] === "pressed" ? (keysPressed.has(t[1]) || (edge && keysDown.has(t[1]))) : keysDown.has(t[1])); }
function targetItems(t) { if (t[0] === "that") return bindings[t[1]] ? [bindings[t[1]]] : []; return scene.filter(i => i.base === t[1]); }
function evalNode(node) { if (!node) return 0; if (node[0] === "num" || node[0] === "text") { if (typeof node[1] === 'string') return node[1].replace(/\\n/g, "\\n"); return node[1]; } if (node[0] === "var") { if (node[1] in env) return env[node[1]]; throw new Error("Unknown variable: " + node[1]); } if (node[0] === "prop") { const obj = env[node[1]]; if (!obj) throw new Error("Unknown object: " + node[1]); return obj[node[2]] !== undefined ? obj[node[2]] : 0; } if (node[0] === "index") { const base = node[1]; const idx = toNumber(evalNode(node[2])); if (!(base in env)) throw new Error("Unknown list: " + base); return env[base][idx]; } if (node[0] === "index2") { const base = node[1]; const i = toNumber(evalNode(node[2])); const j = toNumber(evalNode(node[3])); return env[base][i][j]; } if (node[0] === "neg") return -toNumber(evalNode(node[1])); if (node[0] === "random") { const min = Math.ceil(node[1]), max = Math.floor(node[2]); return Math.floor(Math.random() * (max - min + 1)) + min; } if (node[0] === "func") { const n = toNumber(evalNode(node[2])); if (node[1] === "sqrt") return Math.sqrt(n); if (node[1] === "3rt") return Math.cbrt(n); if (node[1] === "sin") return Math.sin(n * Math.PI / 180); if (node[1] === "cos") return Math.cos(n * Math.PI / 180); if (node[1] === "tan") return Math.tan(n * Math.PI / 180); } if (node[0] === "bin") { const a = toNumber(evalNode(node[2])); const b = toNumber(evalNode(node[3])); if (node[1] === "+") return a + b; if (node[1] === "-") return a - b; if (node[1] === "*") return a * b; if (node[1] === "/") return b === 0 ? 0 : a / b; if (node[1] === "^") return Math.pow(a, b); } return 0; }
function evalJoined(parts) { const vals = parts.map(evalNode); if (vals.length === 1) return vals[0]; return vals.map(show).join(""); }
function holdsCond(cond) { if (!cond) return false; if (cond[0] === "not") return !holdsCond(cond[1]); if (cond[0] === "and") return cond[1].every(holdsCond); if (cond[0] === "or") return cond[1].some(holdsCond); if (cond[0] === "touching") { const [_, a, b, neg] = cond; const res = checkTouch(a, b); return neg ? !res : res; } if (cond[0] === "compare") { const [_, op, left, right] = cond; const a = evalNode(left); const b = evalNode(right); const na = toNumber(a), nb = toNumber(b); if (na !== null && nb !== null) { if (op === "<") return na < nb; if (op === ">") return na > nb; if (op === "=" || op === "is") return na === nb; if (op === "<=" || op === "<or=") return na <= nb; if (op === ">=" || op === ">or=") return na >= nb; if (op === "!=" || op === "isnot") return na !== nb; } if (op === "=" || op === "is") return show(a) === show(b); if (op === "!=" || op === "isnot") return show(a) !== show(b); return false; } return false; }
function buildScene() { for (const item of SCENE_DATA) { scene.push({ name: item.name, base: item.base, spec: item.spec, img: null, path: item.path }); } SCENE_DATA.forEach(item => { if (item.spec.kind === "image" && item.path) { let img = new Image(); img.src = ASSETS[item.path] || item.path; loadedImages[item.name] = img; } }); }
function getRects() { let rects = {}; for (const item of scene) { const spec = item.spec; if (spec.opacity <= 0) continue; let w = 0, h = 0; if (spec.kind === "text") { ctx.font = `${spec.size}px sans-serif`; w = ctx.measureText(getText(item)).width; h = spec.size; } else if (spec.kind === "shape") { w = spec.width; h = spec.height; } else if (spec.kind === "image") { let img = loadedImages[item.name]; w = spec.width || (img && img.complete && img.naturalWidth ? img.naturalWidth : 50); h = spec.height || (img && img.complete && img.naturalHeight ? img.naturalHeight : 50); } const [bx, by] = resolvePos(spec.position, w, h); const x = Math.max(0, Math.min(bx + spec.dx, WINDOW_W - w)); const y = Math.max(0, Math.min(by + spec.dy, WINDOW_H - h)); rects[item.name] = [x, y, w, h]; spec.dx = x - bx; spec.dy = y - by; } return rects; }
function checkTouch(a, b) { const rects = getRects(); const itemsA = targetItems(a); const itemsB = targetItems(b); for (const x of itemsA) { for (const y of itemsB) { if (x.name === y.name) continue; if (rects[x.name] && rects[y.name]) { const ra = rects[x.name], rb = rects[y.name]; if (ra[0] < rb[0] + rb[2] && rb[0] < ra[0] + ra[2] && ra[1] < rb[1] + rb[3] && rb[1] < ra[1] + ra[3]) return true; } } } return false; }
function getText(item) { if (item.spec.text[0] === "expr") { return String(evalJoined(item.spec.text[1])); } else if (item.spec.text[0] === "time") { let d = new Date(); let h = d.getHours(), m = d.getMinutes(), s = d.getSeconds(); let ampm = h >= 12 ? " PM" : " AM"; h = h % 12 || 12; let str = `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`; if (item.spec.text[1].milliseconds) str += `.${d.getMilliseconds().toString().padStart(3, '0')}`; return str + ampm; } return ""; }
let audioCtx = null; function getAudioContext() { if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)(); return audioCtx; }
async function playSoundJS(path, volume, speed, pitch, reverse) { try { let ctx = getAudioContext(); if (ctx.state === 'suspended') { await ctx.resume(); } let response = await fetch(path); let arrayBuffer = await response.arrayBuffer(); let audioBuffer = await ctx.decodeAudioData(arrayBuffer); if (reverse) { for (let i = 0; i < audioBuffer.numberOfChannels; i++) { audioBuffer.getChannelData(i).reverse(); } } let source = ctx.createBufferSource(); source.buffer = audioBuffer; source.playbackRate.value = speed; if (pitch !== 1.0) { source.detune.value = (pitch - 1.0) * 1200; } let gainNode = ctx.createGain(); gainNode.gain.value = volume; source.connect(gainNode); gainNode.connect(ctx.destination); source.start(0); } catch (e) { console.error("Audio error:", e); } }
class StopSignal extends Error {}
function runBlock(stmts) { for (const stmt of stmts) runStmt(stmt); }
function runStmt(stmt) { const kind = stmt[0]; if (kind === "say") { const str = show(evalJoined(stmt[1])); console.log(str); if (stmt[2]) { let val = prompt(str) || ""; let n = toNumber(val); env[stmt[3]] = n !== null ? n : val; } } else if (kind === "set") { const name = stmt[1], idx = stmt[2], parts = stmt[3]; const val = evalJoined(parts); if (idx !== null) { if (!Array.isArray(env[name])) throw new Error(`'${name}' is not a list.`); env[name][toNumber(evalNode(idx))] = val; } else { env[name] = val; } } else if (kind === "chain") { let matched = false; for (const [cond, needsNum, body] of stmt[1]) { if (cond === null) { if (needsNum && toNumber(evalNode(stmt[2])) === null) continue; runBlock(body); matched = true; break; } if (holdsCond(cond)) { runBlock(body); matched = true; break; } } } else if (kind === "for_each") { const varName = stmt[1], listName = stmt[2], body = stmt[3]; if (!Array.isArray(env[listName])) throw new Error(`'${listName}' is not a list.`); const saved = env[varName]; try { for (const item of env[listName]) { env[varName] = item; runBlock(body); } } catch (e) { if (!(e instanceof StopSignal)) throw e; } finally { if (saved !== undefined) env[varName] = saved; else delete env[varName]; } } else if (kind === "repeat") { const n = toNumber(evalNode(stmt[1])); try { for (let i=0; i<n; i++) runBlock(stmt[2]); } catch (e) { if (!(e instanceof StopSignal)) throw e; } } else if (kind === "forever") { try { while (true) runBlock(stmt[1]); } catch (e) { if (!(e instanceof StopSignal)) throw e; } } else if (kind === "while") { try { while (holdsCond(stmt[1])) runBlock(stmt[2]); } catch (e) { if (!(e instanceof StopSignal)) throw e; } } else if (kind === "set_opacity") { let val = toNumber(evalNode(stmt[2])); let items = targetItems(stmt[1]); for (const item of items) item.spec.opacity = Math.max(0, Math.min(100, val)) / 100; } else if (kind === "set_color") { let items = targetItems(stmt[1]); for (const item of items) item.spec.color = (typeof stmt[2] === "string") ? stmt[2] : show(evalJoined(stmt[2])); } else if (kind === "set_shape") { let items = targetItems(stmt[1]); for (const item of items) item.spec.shape = stmt[2]; } else if (kind === "move") { let amt = toNumber(evalNode(stmt[3])); let items = targetItems(stmt[1]); for (const item of items) { if (stmt[2] === "right") item.spec.dx += amt; if (stmt[2] === "left") item.spec.dx -= amt; if (stmt[2] === "down") item.spec.dy += amt; if (stmt[2] === "up") item.spec.dy -= amt; } } else if (kind === "change") { const name = stmt[1], prop = stmt[2], idx = stmt[3], amountNode = stmt[4]; if (prop !== null) { if (typeof env[name] !== 'object' || env[name] === null) throw new Error(`'${name}' is not a character object.`); const cur = toNumber(env[name][prop]) || 0; env[name][prop] = cur + toNumber(evalNode(amountNode)); } else if (idx !== null) { if (!Array.isArray(env[name])) throw new Error(`'${name}' is not a list.`); const i = toNumber(evalNode(idx)); const cur = toNumber(env[name][i]) || 0; env[name][i] = cur + toNumber(evalNode(amountNode)); } else { const cur = toNumber(env[name]); if (cur !== null) env[name] = cur + toNumber(evalNode(amountNode)); } } else if (kind === "play") { const filename = stmt[1]; if (SOUND_ELEMENTS[filename]) { const snd = SOUND_ELEMENTS[filename]; playSoundJS(ASSETS[snd.sound] || snd.sound, snd.volume, snd.speed, snd.pitch, snd.reverse); } else { playSoundJS(ASSETS[filename] || filename, 1.0, 1.0, 1.0, false); } } else if (kind === "loop_sound") { let audio = new Audio(ASSETS[stmt[1]] || stmt[1]); audio.loop = true; audio.play().catch(e => console.log("Audio error:", e)); } else if (kind === "make") { const count = toNumber(evalNode(stmt[1])); const name = stmt[2]; for (let i=0; i<count; i++) { let copy = scene.find(s => s.base === name); if (copy) { let newItem = JSON.parse(JSON.stringify(copy)); copyCounts[name] = (copyCounts[name] || 0) + 1; newItem.name = `${name}#${copyCounts[name]}`; if (loadedImages[copy.name]) loadedImages[newItem.name] = loadedImages[copy.name]; newItem.spec.dx = 0; newItem.spec.dy = 0; scene.push(newItem); } } } else if (kind === "run") { if (DEFS[stmt[1]]) { try { runBlock(DEFS[stmt[1]]); } catch (e) { if (e instanceof ReturnSignal) { return e.value; } throw e; } } } else if (kind === "return") { throw new ReturnSignal(evalNode(stmt[1])); } else if (kind === "stop") { throw new StopSignal(); } else if (kind === "patrol") { patrolStates[stmt[1]] = { dir: stmt[2], dirs: [stmt[2], stmt[3]], timer: 0 }; } else if (kind === "orbit") { orbitAngles[stmt[1]] = 0; orbitTargets[stmt[1]] = stmt[2]; } }
function gameLoop() { frame++; for (const h of HANDLERS) { if (h[0] === "key" && keyHolds(h[1])) runBlock(h[3]); } keysPressed.clear(); for (const block of ALWAYS_BLOCKS) runBlock(block); for (const name in patrolStates) { let state = patrolStates[name]; let items = scene.filter(i => i.base === name); state.timer++; if (state.timer > 120) { state.timer = 0; state.dir = (state.dir === state.dirs[0]) ? state.dirs[1] : state.dirs[0]; } for (const item of items) { let amt = 3; if (state.dir === "right") item.spec.dx += amt; else if (state.dir === "left") item.spec.dx -= amt; else if (state.dir === "down") item.spec.dy += amt; else if (state.dir === "up") item.spec.dy -= amt; } } for (const name in orbitAngles) { orbitAngles[name] = (orbitAngles[name] + 2) % 360; const rad = orbitAngles[name] * Math.PI / 180; const orbitRects = getRects(); const target = scene.find(i => i.base === orbitTargets[name]); const rb = target ? orbitRects[target.name] : null; if (!rb) continue; for (const item of scene.filter(i => i.base === name)) { const ra = orbitRects[item.name]; if (!ra) continue; const cx = rb[0] + rb[2] / 2 + Math.cos(rad) * 150; const cy = rb[1] + rb[3] / 2 + Math.sin(rad) * 150; const bp = resolvePos(item.spec.position, ra[2], ra[3]); item.spec.dx = Math.round(cx - ra[2] / 2 - bp[0]); item.spec.dy = Math.round(cy - ra[3] / 2 - bp[1]); } } for (const [a, b, delay] of STALKS) { let aItems = scene.filter(i => i.base === a); let bItems = scene.filter(i => i.base === b); if (!bItems.length) continue; let key = a + "|" + b; if (!stalkPaths[key]) stalkPaths[key] = []; stalkPaths[key].push([bItems[0].spec.dx, bItems[0].spec.dy]); if (stalkPaths[key].length > 600) stalkPaths[key].shift(); let framesBack = Math.max(0, Math.round(delay * 60)); let target = stalkPaths[key][Math.max(0, stalkPaths[key].length - 1 - framesBack)]; for (const item of aItems) { if (target) { item.spec.dx = target[0]; item.spec.dy = target[1]; } } } for (const item of scene) { const pe = item.spec.pos_expr; if (!pe) continue; for (const axis in pe) { item.spec[axis] = pe[axis][0] * toNumber(evalNode(pe[axis][1])); } } ctx.fillStyle = BG_COLOR; ctx.fillRect(0, 0, WINDOW_W, WINDOW_H); if (BG_PICTURE && BG_PICTURE.complete && BG_PICTURE.naturalWidth) ctx.drawImage(BG_PICTURE, 0, 0, WINDOW_W, WINDOW_H); const rects = getRects(); for (const item of scene) { const spec = item.spec; if (spec.opacity <= 0) continue; const [x, y, w, h] = rects[item.name] || [0,0,0,0]; ctx.globalAlpha = spec.opacity; if (spec.kind === "shape") { ctx.fillStyle = getColor(spec.color); if (spec.shape[0] === "circle") { ctx.beginPath(); ctx.ellipse(x + w/2, y + h/2, w/2, h/2, 0, 0, Math.PI * 2); ctx.fill(); } else if (spec.shape[1] === 4) { ctx.fillRect(x, y, w, h); } else { const pts = []; for (let i=0; i<spec.shape[1]; i++) { const ang = -Math.PI/2 + 2*Math.PI*i/spec.shape[1]; pts.push([Math.cos(ang), Math.sin(ang)]); } const minX = Math.min(...pts.map(p=>p[0])), maxX = Math.max(...pts.map(p=>p[0])); const minY = Math.min(...pts.map(p=>p[1])), maxY = Math.max(...pts.map(p=>p[1])); ctx.beginPath(); pts.forEach((p, i) => { const px = x + (p[0]-minX)/(maxX-minX)*w; const py = y + (p[1]-minY)/(maxY-minY)*h; if (i===0) ctx.moveTo(px, py); else ctx.lineTo(px, py); }); ctx.closePath(); ctx.fill(); } } else if (spec.kind === "text") { ctx.fillStyle = getColor(spec.color); ctx.font = `${spec.size}px sans-serif`; ctx.textBaseline = "top"; ctx.fillText(getText(item), x, y); } else if (spec.kind === "image") { let img = loadedImages[item.name]; if (img && img.complete) { ctx.drawImage(img, x, y, w, h); } } } ctx.globalAlpha = 1.0; let currentTouches = new Set(); for (let i=0; i<HANDLERS.length; i++) { const h = HANDLERS[i]; if (h[0] === "touch") { let aItems = scene.filter(x => x.base === h[1]); let bItems = scene.filter(x => x.base === h[2]); for (const a of aItems) { for (const b of bItems) { if (a.name !== b.name && rects[a.name] && rects[b.name]) { const ra = rects[a.name], rb = rects[b.name]; if (ra[0] < rb[0]+rb[2] && rb[0] < ra[0]+ra[2] && ra[1] < rb[1]+rb[3] && rb[1] < ra[1]+ra[3]) { currentTouches.add(`${i}|${a.name}|${b.name}`); } } } } } } for (const t of currentTouches) { if (!touching.has(t)) { const [idx, aName, bName] = t.split('|'); const h = HANDLERS[parseInt(idx)]; const savedBindings = bindings; bindings = {}; bindings[h[1]] = scene.find(x => x.name === aName); bindings[h[2]] = scene.find(x => x.name === bName); try { runBlock(h[3]); } finally { bindings = savedBindings; } } } touching = currentTouches; requestAnimationFrame(gameLoop); }
function normKey(e) { const k = e.key.toLowerCase(); const names = {arrowright: "right arrow", arrowleft: "left arrow", arrowup: "up arrow", arrowdown: "down arrow", " ": "space", control: "ctrl"}; return names[k] || k; }
window.addEventListener('keydown', e => { const k = normKey(e); if (!keysDown.has(k)) { keysDown.add(k); keysPressed.add(k); } });
window.addEventListener('keyup', e => { keysDown.delete(normKey(e)); });
canvas.addEventListener('mousedown', e => { const box = canvas.getBoundingClientRect(); const mx = (e.clientX - box.left) * (canvas.width / box.width); const my = (e.clientY - box.top) * (canvas.height / box.height); const rects = getRects(); for (let i = scene.length - 1; i >= 0; i--) { const item = scene[i], r = rects[item.name]; if (!item.spec.on_click || item.spec.opacity <= 0 || !r) continue; if (mx >= r[0] && mx < r[0] + r[2] && my >= r[1] && my < r[1] + r[3]) { const savedBindings = bindings; bindings = {}; bindings[item.base] = item; try { runBlock(item.spec.on_click); } finally { bindings = savedBindings; } break; } } });
window.focus(); buildScene();
for (const [pn, d1, d2] of PATROLS) patrolStates[pn] = { dir: d1, dirs: [d1, d2], timer: 0 };
for (const [oa, ob] of ORBITS) { orbitAngles[oa] = 0; orbitTargets[oa] = ob; }
gameLoop();
</script>
</body>
</html>
"""

def clean_for_json(obj):
    if isinstance(obj, tuple):
        res = []
        for item in obj:
            if callable(item):
                for op_str, op_func in COMPARATORS.items():
                    if item == op_func: res.append(op_str); break
            else: res.append(clean_for_json(item))
        return tuple(res)
    elif isinstance(obj, list): return [clean_for_json(x) for x in obj]
    elif isinstance(obj, dict): return {k: clean_for_json(v) for k, v in obj.items()}
    return obj

def serialize_js(obj): return json.dumps(clean_for_json(obj))

HTML_UNSUPPORTED = {
    "list_add": "add ... to a list", "list_remove_index": "remove item", "list_remove": "remove ... from a list",
    "list_empty": "empty a list", "list_sort": "sort a list", "file_write": "writing files", "file_read": "reading files",
    "file_delete": "deleting files", "folder_create": "creating folders", "run_file": "running other Crim+ files", "call": "instructions that give back a value", "textfn": "length/uppercase/lowercase/trim",
    "split": "split", "join": "join", "random_item": "random item from", "contains": "contains", "not contains": "does not contain",
    "starts": "starts with", "ends": "ends with", "file exists": "file exists",
    "field": "reading data files (name of player of settings)", "at": "reading data files (item 0 of list of settings)", "timer": "every / after timers", "set_pos": "set x / y of", "set_rotation": "setting rotation", "set_size": "set width / height of", "random_expr": "random number between with variables",
    "agg": "sum / average / smallest / largest", "read_level": "level files (CDSL)", "build_level": "level files (CDSL)", "move_level": "level files (CDSL)", "plug": "tilemaps", "when_click": "mouse click handlers (when the display is clicked)", "mouse": "mouse position (mouse x)", "tile_at": "tile at (x, y)", "place_tile": "tilemaps", "remove_tile": "tilemaps", "window_size": "display width / height as a value",
    "group_put": "groups", "group_add": "groups", "group_remove": "groups", "group_hide": "groups", "group_show": "groups",
    "burst": "particles", "stream": "particles", "stop_particles": "particles", "tween": "tweens",
    "hide_all_shapes": "groups", "show_all_shapes": "groups", "group_color": "groups",
}

def find_unsupported(node, found=None):
    found = set() if found is None else found
    if isinstance(node, (tuple, list)):
        if node and isinstance(node[0], str):
            if node[0] in HTML_UNSUPPORTED: found.add(HTML_UNSUPPORTED[node[0]])
            elif node[0] == "bin" and len(node) > 1 and node[1] in ("%", "mod"): found.add("remainder (% / mod)")
            elif node[0] == "func" and len(node) > 1 and node[1] in ("abs", "round", "floor", "ceil"): found.add("abs / round / floor / ceil")
            elif node[0] == "prop" and len(node) > 2 and node[2] in GEOMETRY_PROPS: found.add("reading positions (x of ...)")
            elif node[0] == "element" and len(node) > 2 and isinstance(node[2], dict) and (node[2].get("on_click_right") or node[2].get("on_click_middle")): found.add("right / middle click handlers")
            elif node[0] == "uses" and len(node) > 1 and node[1] not in MODULES and (read_rose_bundle(node[1]) or {}).get("python"): found.add("Python modules (CrimCobra)")
            elif node[0] == "run" and len(node) > 3 and node[3]: found.add("instructions with inputs (using ...)")
            elif node[0] == "define" and len(node) > 3 and node[3]: found.add("instructions with inputs (using ...)")
        for child in node: find_unsupported(child, found)
    return found

def convert_to_html(script_path, out_path):
    set_script_dir(script_path)
    with open(script_path, encoding="utf-8") as f: source = f.read()
    lines = load_lines(source)
    program = expand_rose_uses(parse_program(lines), os.path.dirname(os.path.abspath(script_path)))
    unsupported = find_unsupported(program)
    if unsupported:
        print("Heads up: the web version doesn't support these yet, so they'll be skipped or may not work there:")
        for item in sorted(unsupported): print(f"  - {item}")
    game = Interpreter(base_dir=os.path.dirname(os.path.abspath(script_path)))
    game.display_open = True 
    scene_data, handlers, always_blocks, patrols, orbits, stalks, defs, sound_elements = [], [], [], [], [], [], {}, {}
    try:
        for stmt in program:
            k = stmt[0]
            if k == "uses": game.modules.add(stmt[1])
            elif k == "element":
                if stmt[3] == "list": game.env[stmt[1]] = list(stmt[2]["items"])
                elif stmt[3] == "character": game.env[stmt[1]] = dict(stmt[2])
                elif stmt[3] == "grid": game.elements[stmt[1]] = stmt[2]
                elif stmt[3] == "sound":
                    game.elements[stmt[1]] = stmt[2]
                    sound_elements[stmt[1]] = stmt[2]
                else: game.elements[stmt[1]] = stmt[2]
            elif k in ("group_put", "group_add", "group_remove"): game.run_stmt(stmt)
            elif k == "show":
                if stmt[1] in game.groups: game.run_stmt(stmt)
                elif stmt[1] not in game.elements: raise game.no_such_thing(stmt[1], stmt[2])
                elif game.elements[stmt[1]]["kind"] == "grid": game.run_stmt(stmt)
                elif game.elements[stmt[1]]["kind"] != "sound":
                    item = game.make_item(stmt[1], stmt[2])
                    scene_data.append({"name": item.name, "base": item.base, "spec": item.spec, "path": item.picture_path})
            elif k == "when_key": handlers.append(("key", stmt[1], stmt[2], stmt[3], stmt[4]))
            elif k == "when_touch": handlers.append(("touch", stmt[1], stmt[2], stmt[3], stmt[4]))
            elif k == "always": always_blocks.append(stmt[1])
            elif k == "patrol": patrols.append(stmt[1:4])
            elif k == "orbit": orbits.append(stmt[1:3])
            elif k == "stalk": stalks.append(stmt[1:4])
            elif k == "define": defs[stmt[1]] = stmt[2]
            elif k in ("set", "set_opacity", "set_color", "set_shape", "window", "change"): game.run_stmt(stmt)
    except Exception as e:
        print(f"Error while processing for HTML: {e}")
        sys.exit(1)
    for item in game.scene:
        scene_data.append({"name": item.name, "base": item.base, "spec": item.spec, "path": item.picture_path})
    assets = {}
    for item in scene_data:
        if item["path"] and os.path.isfile(item["path"]):
            with open(item["path"], "rb") as af:
                b64 = base64.b64encode(af.read()).decode("utf-8")
                ext = item["path"].split(".")[-1].lower()
                mime = "image/png" if ext == "png" else "audio/wav" if ext == "wav" else "application/octet-stream"
                assets[item["path"]] = f"data:{mime};base64,{b64}"
            if item["spec"]["kind"] == "image":
                try:
                    import pygame
                    w, h = pygame.image.load(item["path"]).get_size()
                    want_w, want_h = item["spec"].get("width"), item["spec"].get("height")
                    if want_w and not want_h: item["spec"]["height"] = max(1, round(h * want_w / w))
                    elif want_h and not want_w: item["spec"]["width"] = max(1, round(w * want_h / h))
                except Exception: pass
    for stmt in program:
        if stmt[0] in ("play", "loop_sound"):
            fname = os.path.join(game.base_dir, stmt[1])
            if os.path.isfile(fname) and fname not in assets:
                with open(fname, "rb") as af:
                    b64 = base64.b64encode(af.read()).decode("utf-8")
                    assets[fname] = f"data:audio/wav;base64,{b64}"
            elif stmt[1] not in assets: assets[stmt[1]] = stmt[1]
    for snd_name, snd_spec in sound_elements.items():
        snd_file = snd_spec["sound"]
        if snd_file:
            fname = os.path.join(game.base_dir, snd_file)
            if os.path.isfile(fname) and fname not in assets:
                with open(fname, "rb") as af:
                    b64 = base64.b64encode(af.read()).decode("utf-8")
                    ext = snd_file.split(".")[-1].lower()
                    mime = "audio/mpeg" if ext == "mp3" else "audio/wav"
                    assets[fname] = f"data:{mime};base64,{b64}"
            elif snd_file not in assets: assets[snd_file] = snd_file
    bg_image = ""
    if game.window.get("background_image"):
        bg_path = os.path.join(game.base_dir, game.window["background_image"])
        if os.path.isfile(bg_path):
            with open(bg_path, "rb") as bf:
                bg_ext = bg_path.rsplit(".", 1)[-1].lower()
                bg_mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "bmp": "image/bmp", "webp": "image/webp"}.get(bg_ext, "image/png")
                bg_image = f"data:{bg_mime};base64," + base64.b64encode(bf.read()).decode("utf-8")
    html = HTML_TEMPLATE
    replacements = {
        "{width}": str(game.window["width"]), "{height}": str(game.window["height"]), "{background}": game.window["background"], "{bg_image}": bg_image,
        "{assets}": serialize_js(assets), "{scene_data}": serialize_js(scene_data), "{handlers}": serialize_js(handlers),
        "{always_blocks}": serialize_js(always_blocks), "{stalks}": serialize_js(stalks), "{patrols}": serialize_js(patrols),
        "{orbits}": serialize_js(orbits), "{defs}": serialize_js(defs), "{initial_env}": serialize_js(game.env),
        "{positions}": serialize_js(POSITIONS), "{sound_elements}": serialize_js(sound_elements),
        "{color_table}": json.dumps({k: "#%02x%02x%02x" % v for k, v in COLORS.items()}),
    }
    for k, v in replacements.items(): html = html.replace(k, v)
    with open(out_path, "w", encoding="utf-8") as f: f.write(html)
    print(f"Successfully converted {script_path} to {out_path}!")

def report_error(error, source):
    print(error, file=sys.stderr)
    m = re.match(r"Line (\d+):", str(error))
    if m and source:
        lines = source.splitlines()
        n = int(m.group(1))
        if 1 <= n <= len(lines): print(f"  {n:>4} | {lines[n - 1].strip()}", file=sys.stderr)

def main():
    if os.name == "nt": os.system("")
    if len(sys.argv) >= 2 and sys.argv[1] == "rose":
        import rose
        sys.exit(rose.main(sys.argv[2:]))
    if len(sys.argv) >= 2 and sys.argv[1] == "--vscode-check":
        try:
            import check
        except ImportError:
            print(json.dumps({"fatal": "check.py is missing from this copy of Crim+."}))
            return
        check.main(sys.argv[2:], mod=sys.modules[__name__])
        return
    if len(sys.argv) == 2 and sys.argv[1] in ("--version", "-v"):
        print(f"Crim+ interpreter v{VERSION}")
        return
    if len(sys.argv) == 4 and sys.argv[1] == "--convert":
        convert_to_html(sys.argv[2], sys.argv[3])
        return
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        source = ""
        set_script_dir(sys.argv[2])
        try:
            with open(sys.argv[2], encoding="utf-8") as f: source = f.read()
            parse_program(load_lines(source))
        except FileNotFoundError:
            print(f"I can't find the file {sys.argv[2]!r}.")
            sys.exit(1)
        except CrimError as e:
            report_error(e, source)
            sys.exit(1)
        print("No problems found.")
        return
    if len(sys.argv) != 2 or sys.argv[1] in ("--help", "-h"):
        print("Usage:\n  crim program.crim\n  crim --check program.crim\n  crim --convert program.crim output.html\n  crim --version\n  crim rose <command>   (the package manager; same as the rose command)")
        sys.exit(0 if len(sys.argv) == 2 and sys.argv[1] in ("--help", "-h") else 1)
    source = ""
    set_script_dir(sys.argv[1])
    try:
        with open(sys.argv[1], encoding="utf-8") as f: source = f.read()
        program = parse_program(load_lines(source))
        interpreter = Interpreter(base_dir=os.path.dirname(os.path.abspath(sys.argv[1])))
        interpreter.run_block(program)
        interpreter.finish()
    except FileNotFoundError:
        print(f"I can't find the file {sys.argv[1]!r}.")
        sys.exit(1)
    except CrimError as e:
        report_error(e, source)
        sys.exit(1)
    except StopSignal as e:
        print(f"Line {e.number}: 'stop' only works inside a loop.", file=sys.stderr)
        sys.exit(1)
    except ReturnSignal:
        print("'give back' only works inside an instruction.", file=sys.stderr)
        sys.exit(1)
    except RecursionError:
        print("A definition keeps running itself forever.", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt: print()

if __name__ == "__main__":
    main()