"""Tests for 'use' (module syntax), richer rose modules and computed colors. python tests/test_modules.py"""
import contextlib, io, json, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_pygame"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
HOME = tempfile.mkdtemp(prefix="rose_test_")
os.environ["ROSE_HOME"] = HOME
import CrimInterpreter as ci
import rose

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails += 1
def parse(src): return ci.parse_program(ci.load_lines(src))
def make_module(name, source, version="1.0"):
    os.makedirs(os.path.join(HOME, "modules"), exist_ok=True)
    bundle = {"rose_format": 1, "name": name, "version": version, "files": [{"name": name + ".crim", "source": source}]}
    with open(os.path.join(HOME, "modules", name + ".rose"), "w", encoding="utf-8") as f: json.dump(bundle, f)
def game(src, **kw):
    g = ci.Interpreter(rng=random.Random(1)); g.use_color = kw.get("color", False)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): g.run_block(parse(src))
    g.out = buf.getvalue(); return g
def error_of(src):
    try:
        g = ci.Interpreter(rng=random.Random(1))
        with contextlib.redirect_stdout(io.StringIO()): g.run_block(parse(src))
    except ci.CrimError as e: return str(e)
    return None

# ---------------------------------------------------------------- the 'use' line
def used(src): return [s[1] for s in parse(src) if s[0] == "uses"]
ok(used("use display") == ["display"], "use display")
ok(used("use time and sound") == ["time", "sound"], "use a and b")
ok(used("use time, sound and random") == ["time", "sound", "random"], "use a, b and c")
ok(used("use time, sound") == ["time", "sound"], "use a, b")
ok(used("use time, and sound") == ["time", "sound"], "use a, and b")
ok(used("this script uses: random") == ["random"], "the older 'this script uses:' still works")
ok(used("this script uses: time, sound") == ["time", "sound"], "the older form takes a list too")
ok([s[2] for s in parse("use time, sound and random")] == [1, 1, 1], "every module in a list keeps the line number")
e = error_of("use displya")
ok(e and "I don't know a module called 'displya'" in e and "display" in e, "unknown module: error with a suggestion")
e = error_of("use mathtoolz")
ok(e and "rose download mathtoolz" in e, "unknown module: points at rose download")
e = error_of("say \"hi\"\nuse")
ok(e is not None, "a bare 'use' is an error, not silently ignored")

# ---------------------------------------------------------------- modules can bring things, variables, instructions, handlers
make_module("uipack", '''# a module with more than instructions
instruction to ui_double using x:
    give back x * 2
end instruction

ui_panel is shape, details are:
    shape is 4 sides
    width is 100
    height is 20
    color is gray
    position is top
end ui_panel details

ui_names is list, details are:
    items are ["a", "b"]
end ui_names details

ui_hero is character, details are:
    name is "Ann"
    hp is 5
end ui_hero details

set ui_level to 3
put ui_panel into a group called "ui_group"

when space is pressed, do:
    set ui_hit to 1
end when

say "this must NOT run when the module loads"
wait 5 seconds
''')
g = game("use uipack\nset y to run ui_double using ui_level\n")
ok(g.env.get("y") == 6, "module instruction and module variable both work")
ok("ui_panel" in g.elements and g.elements["ui_panel"]["color"] == "gray", "module shape is created")
ok(g.env.get("ui_names") == ["a", "b"], "module list is created")
ok(isinstance(g.env.get("ui_hero"), dict) and g.env["ui_hero"]["hp"] == 5, "module character is created")
ok(g.groups.get("ui_group") is not None, "module group is created")
ok(len(g.handlers) == 1, "module 'when' handler is registered")
ok(g.out == "", "statements that do something (say, wait) are not run when a module loads")
g = game("use uipack\nuse uipack\nuse uipack and uipack\n")
ok(True, "using the same module again (or twice in one line) is harmless")
make_module("outerpack", "use innerpack\ninstruction to outer_one:\n    give back run inner_one\nend instruction\n")
make_module("innerpack", "instruction to inner_one:\n    give back 11\nend instruction\n")
g = game("use outerpack\nset v to run outer_one\n")
ok(g.env.get("v") == 11, "a module can use another module")
g = game("use outerpack and innerpack\nset v to run inner_one\n")
ok(g.env.get("v") == 11, "using an inner module you already got through another is fine")

# ---------------------------------------------------------------- friendly collisions
e = error_of("ui_panel is text, details are:\n    text says \"mine\"\nend ui_panel details\nuse uipack\n")
ok(e and "'ui_panel'" in e and "your program already has one" in e, "your own thing with a module's name: clear error")
e = error_of("set ui_level to 9\nuse uipack\n")
ok(e and "variable 'ui_level'" in e, "your own variable with a module's name: clear error")
e = error_of("instruction to ui_double using x:\n    give back x\nend instruction\nuse uipack\n")
ok(e and "instruction 'ui_double'" in e, "your own instruction with a module's name: clear error")
make_module("uipack2", "ui_panel is text, details are:\n    text says \"x\"\nend ui_panel details\n")
e = error_of("use uipack\nuse uipack2\n")
ok(e and "the module 'uipack' already has one" in e, "two modules with the same thing: error names the first module")
g = game("use uipack\ninstruction to ui_double using x:\n    give back x + 100\nend instruction\nset y to run ui_double using 1\n")
ok(g.env.get("y") == 101, "an instruction you write AFTER 'use' is yours and wins")

# ---------------------------------------------------------------- computed colors
HERO = 'hero is shape, details are:\n    shape is 4 sides\n    width is 50\n    height is 50\n    position is center\n    color is red\nend hero details\n'
g = game(HERO + "set c to \"blue\"\nset color of hero to c\n"); ok(g.elements["hero"]["color"] == "blue", "set color of ... to a variable")
g = game(HERO + "set color of hero to \"#00ff00\"\n"); ok(g.elements["hero"]["color"] == "#00ff00", "typed-out hex still works")
g = game(HERO + "set color of hero to gold\n"); ok(g.elements["hero"]["color"] == "gold", "typed-out color name still works")
g = game(HERO + "set color of hero to \"purple\"\n"); ok(g.elements["hero"]["color"] == "purple", "quoted color name still works")
make_module("hues", 'instruction to warm:\n    give back "#ff8800"\nend instruction\n')
g = game(HERO + "use hues\nset color of hero to run warm\n"); ok(g.elements["hero"]["color"] == "#ff8800", "set color of ... to an instruction result")
g = game(HERO + "set part to \"ff\"\nset color of hero to \"#\", then part, then \"8800\"\n"); ok(g.elements["hero"]["color"] == "#ff8800", "set color of ... to joined pieces")
g = game(HERO + "set c to \"  Teal \"\nset color of hero to c\n"); ok(g.elements["hero"]["color"].strip() == "Teal", "spaces around a computed color are ignored")
e = error_of(HERO + "set color of hero to purpel\n")
ok(e and "isn't a color I know" in e and "purple" in e and "Line 8" in e, "typo in a color name: error with a suggestion")
e = error_of(HERO + "set c to \"notacolor\"\nset color of hero to c\n")
ok(e and "I don't know the color 'notacolor'" in e, "a variable holding a bad color: clear error")
e = error_of(HERO + "set c to 5\nset color of hero to c\n")
ok(e and "I don't know the color '5'" in e, "a number is not a color")
g = game(HERO + 'put hero into a group called "team"\nset c to "green"\nchange color of team to c\n')
ok(g.elements["hero"]["color"] == "green", "change color of <group> to a variable")
g = game(HERO + 'put hero into a group called "team"\nchange color of team to blue\n')
ok(g.elements["hero"]["color"] == "blue", "change color of <group> to a typed-out color still works")
g = game('set c to "red"\nsay "hi" in c\n', color=True)
ok("\x1b[38;2;255;0;0mhi" in g.out, "say ... in <variable>")
g = game('say "hi" in red\n', color=True); ok("\x1b[38;2;255;0;0mhi" in g.out, "say ... in red still works")
e = error_of('say "hi" in nothingthere\n'); ok(e and "isn't a color I know" in e, "say ... in <unknown>: clear error")
g = game('set c to "#00ff00"\ntext color is c\nsay "x"\n', color=True); ok("\x1b[38;2;0;255;0mx" in g.out, "text color is <variable> still works")

# ---------------------------------------------------------------- calling instructions without 'run'
make_module("calls", '''instruction to dbl using x:
    give back x * 2
end instruction
instruction to add3 using a and b and c:
    give back a + b + c
end instruction
instruction to answer:
    give back 42
end instruction
instruction to warm:
    give back "#ff8800"
end instruction
instruction to shout using message:
    say message
end instruction
instruction to beep:
    say "beep!"
end instruction
''')
g = game("use calls\nset a to dbl with 21\nset b to answer\nset c to add3 with 1 and 2 and 3\n")
ok(g.env["a"] == 42 and g.env["b"] == 42 and g.env["c"] == 6, "name with inputs / bare name (no inputs) as a value / several inputs")
g = game("use calls\nsay answer\nsay dbl with 4\n"); ok(g.out == "42\n8\n", "works inside say")
g = game("use calls\nset n to 3\nset t to dbl with n + 1\n"); ok(g.env["t"] == 8, "inputs can be expressions")
g = game("use calls\nshout with \"hi there\"\nbeep\nrun beep\nrun shout using \"old\"\n"); ok(g.out == "hi there\nbeep!\nbeep!\nold\n", "as a line: name with inputs / lone name / old run form still works")
g = game("use calls\nset answer to 7\nset v to answer\n"); ok(g.env["v"] == 7, "a variable with the same name wins over the instruction")
g = game("instruction to mine using x:\n    give back x + 1\nend instruction\nset y to mine with 1\n"); ok(g.env["y"] == 2, "your own instructions work without run too")
g = game(HERO + "use calls\nset color of hero to warm\n"); ok(g.elements["hero"]["color"] == "#ff8800", "a no-input instruction can be a color")
g = game("use calls\nset items to \"a\"\nx is list, details are:\n    items are [\"a\", \"b\"]\nend x details\nset j to join x with \"-\"\n"); ok(g.env["j"] == "a-b", "join ... with ... is not mistaken for a call")
g = game("set s to \"hello\"\nif s starts with \"he\", then do:\n    say \"yes\"\nend if\n"); ok(g.out == "yes\n", "starts with is not mistaken for a call")
e = error_of("use calls\nset x to nosuchthing with 3\n"); ok(e and "I don't know an instruction called 'nosuchthing'" in e, "unknown instruction with inputs: clear error")
e = error_of("use calls\nset x to dbl\n"); ok(e and "takes 1 value(s)" in e and "you gave 0" in e, "an instruction that needs inputs, used bare: clear error")
e = error_of("use calls\nset x to dbl with 1 and 2\n"); ok(e and "takes 1 value(s)" in e, "wrong number of inputs: clear error")
e = error_of("use calls\nset x to shout with \"a\"\n"); ok(e and "didn't give anything back" in e, "using a no-answer instruction as a value: clear error")
e = error_of("use calls\nsay nothere\n"); ok(e and "I don't know what 'nothere' is yet" in e, "unknown plain name: same helpful error as before")
e = error_of("use calls\nsya \"hi\"\n"); ok(e and "I don't understand" in e and "say" in e, "typo of a statement still gets 'did you mean'")
e = error_of("use calls\nbepp\n"); ok(e and "I don't know an instruction called 'bepp'" in e and "beep" in e, "a lone unknown word: suggests the instruction you meant")
g = game("instruction to celebrate:\n    say \"hooray\"\nend instruction\ncelebrate\ncelebrate\n"); ok(g.out == "hooray\nhooray\n", "a lone name works for an instruction defined earlier in the file, even if it looks like a keyword (celebrate ~ delete)")
g = game("instruction to greet:\n    say \"hi\"\nend instruction\ninstruction to twice:\n    greet\n    greet\nend instruction\ntwice\n"); ok(g.out == "hi\nhi\n", "...also inside other instructions")
e = error_of("celebrate\n"); ok(e and "I don't understand" in e and "delete" in e, "a lone word that is not a defined instruction and looks like a keyword still gets 'did you mean'")

# ---------------------------------------------------------------- the web version
tmp = tempfile.mkdtemp(prefix="crim_html_")
src = os.path.join(tmp, "game.crim")
open(src, "w", encoding="utf-8").write(
    "use uipack and hues\nthis script uses: display\ndisplay width is 400\ndisplay height is 300\n"
    + HERO + "hero is shape, details are:\n    shape is 4 sides\n    width is 50\n    height is 50\n    position is center\n    color is red\nend hero details\n"
    .replace("hero is shape", "badge is shape").replace("end hero details", "end badge details") +
    "open display\ndisplay badge\ndisplay ui_panel\nwhen space is pressed, do:\n    set color of badge to run warm\nend when\n")
out = os.path.join(tmp, "game.html")
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf): ci.convert_to_html(src, out)
except SystemExit: pass
html = open(out, encoding="utf-8").read() if os.path.isfile(out) else ""
ok("ui_panel" in html, "web version: a module's shape ends up in the page")
ok('typeof stmt[2] === "string"' in html, "web version: computed colors are understood by the page's script")
node = shutil.which("node")
if node and html:
    script = html[html.index("<script>") + 8:html.rindex("</script>")]
    js = os.path.join(tmp, "page.js"); open(js, "w", encoding="utf-8").write(script)
    r = subprocess.run([node, "--check", js], capture_output=True, text=True)
    ok(r.returncode == 0, "web version: the generated script is valid JavaScript" + ("" if r.returncode == 0 else " -> " + r.stderr[:200]))

# ---------------------------------------------------------------- rose cm warnings
def cm(source):
    d = tempfile.mkdtemp(prefix="rose_cm_"); path = os.path.join(d, "tmpmod.crim")
    open(path, "w", encoding="utf-8").write(source)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf): rose.cmd_cm([path, "-o", d])
    return buf.getvalue()
o = cm('ui_x is text, details are:\n    text says "x"\nend ui_x details\nset ui_n to 1\ninstruction to f:\n    give back 1\nend instruction\n')
ok("Heads up" not in o, "rose cm: instructions, things and variables don't trigger a warning")
o = cm('instruction to f:\n    give back 1\nend instruction\nsay "hi"\n')
ok("do something when run" in o and "1 statement" in o, "rose cm: warns about statements that would be ignored")
o = cm('say "just this"\n')
ok("won't do anything" in o, "rose cm: warns about an empty module")
ok("use tmpmod" in o, "rose cm: tells you how to use it ('use name')")

shutil.rmtree(HOME, ignore_errors=True)
print("all passed" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
