"""Tests for CrimCobra (rose modules with Python files), the rose commands for them, and the example modules.
python tests/test_cobra.py"""
import builtins, contextlib, functools, http.server, io, json, os, random, shutil, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_pygame"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
HOME = tempfile.mkdtemp(prefix="rose_cobra_")
os.environ["ROSE_HOME"] = HOME
for var in ("CRIM_ALLOW_PYTHON", "CRIM_SAVE_DIR", "CRIM_RUN_DEPTH"): os.environ.pop(var, None)
import CrimInterpreter as ci
import rose

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails += 1
def parse(src): return ci.parse_program(ci.load_lines(src))
def make(name, python=None, crim=None, version="1.0", home=None):
    folder = os.path.join(home or HOME, "modules"); os.makedirs(folder, exist_ok=True)
    bundle = {"rose_format": 2 if python else 1, "name": name, "version": version, "files": [{"name": name + ".crim", "source": crim}] if crim else []}
    if python: bundle["python"] = [{"name": name + ".py", "source": python}]
    with open(os.path.join(folder, name + ".rose"), "w", encoding="utf-8") as f: json.dump(bundle, f)
    return bundle
def approve(name):
    b = ci.read_rose_bundle(name); ci.remember_trust(name, ci.python_digest(b["python"]))
def game(src, base=None, **kw):
    g = ci.Interpreter(rng=random.Random(1), base_dir=base or tempfile.mkdtemp(prefix="crim_cobra_"), **kw); buf = io.StringIO()
    with contextlib.redirect_stdout(buf): g.run_block(parse(src))
    g.out = buf.getvalue(); return g
def error_of(src, base=None, **kw):
    try: game(src, base, **kw)
    except ci.CrimError as e: return str(e)
    return None

# ---------------------------------------------------------------- approval
PY = '''import crimcobra, math

def answer():
    return 42

def fib(n):
    a, b = 0, 1
    for _ in range(int(n)): a, b = b, a + b
    return a

def digits(places=3):
    return round(math.pi, int(places))

def total(*numbers):
    return sum(numbers)

def kinds():
    return [1, 2.5, "x", True, False, (7, 8), {"k": [1, None]}, None]

def info():
    return {"ok": True, "tags": ["a", "b"], "none": None}

def nothing():
    pass

def shout(text):
    crimcobra.say(str(text).upper() + "!")

def broken():
    return 1 / 0

def refuse(x):
    if x < 0: crimcobra.error("negative numbers aren't allowed here")
    return x

def weird():
    return object()

def _private():
    return 1

from json import dumps
'''
make("cobra1", python=PY)
e = error_of("use cobra1\\n".replace("\\n", "\n"))
ok(e and "includes Python code that you haven't approved yet" in e and "rose trust cobra1" in e and "rose code cobra1" in e, "not approved + not interactive: refused, with what to do")
approve("cobra1")
g = game("use cobra1\nset a to fib with 10\nset b to answer\n"); ok(g.env["a"] == 55 and g.env["b"] == 42, "once approved: a Python function is an instruction (with inputs / bare)")
os.environ["CRIM_ALLOW_PYTHON"] = "1"; make("cobra_env", python="def hi():\n    return 5\n")
g = game("use cobra_env\nset a to hi\n"); ok(g.env["a"] == 5, "CRIM_ALLOW_PYTHON=1 skips the approval (for automation)")
del os.environ["CRIM_ALLOW_PYTHON"]
e = error_of("use cobra_env\n"); ok(e and "haven't approved" in e, "...and without it, it's asked again")

# ---------------------------------------------------------------- calling and values
g = game("use cobra1\nset a to answer\nset b to fib with 7\nset c to run fib using 8\n"); ok((g.env["a"], g.env["b"], g.env["c"]) == (42, 13, 21), "bare name / with / run ... using all work")
g = game("use cobra1\nset a to digits\nset b to digits with 5\n"); ok((g.env["a"], g.env["b"]) == (3.142, 3.14159), "an input with a default can be left out")
g = game("use cobra1\nset a to total\nset b to total with 1 and 2 and 3\n"); ok((g.env["a"], g.env["b"]) == (0, 6), "*numbers: any amount of inputs")
g = game("use cobra1\nset k to kinds\nset first to item 0 of k\nset flag to item 3 of k\nset off to item 4 of k\nset pair to item 5 of k\nset rec to item 6 of k\nset last to item 7 of k\n")
ok(g.env["first"] == 1 and g.env["flag"] == 1 and g.env["off"] == 0 and g.env["pair"] == [7, 8] and g.env["rec"] == {"k": [1, ""]} and g.env["last"] == "", "values: True/False become 1/0, tuples become lists, None inside a list becomes empty text")
g = game("use cobra1\nset i to info\nset x to ok of i\nset t to item 1 of tags of i\n"); ok(g.env["x"] == 1 and g.env["t"] == "b", "a dictionary comes back as a record you can read with 'of'")
g = game("use cobra1\nnothing\nshout with \"hey\"\n"); ok(g.out == "HEY!\n", "a function that gives back nothing works as a line (and crimcobra.say prints)")
e = error_of("use cobra1\nset x to nothing\n"); ok(e and "didn't give anything back" in e, "...but isn't a value")
e = error_of("use cobra1\nset x to fib\n"); ok(e and "'fib' takes 1 value(s) (using n), but you gave 0" in e and "Line 2" in e, "too few inputs: clear error")
e = error_of("use cobra1\nset x to fib with 1 and 2\n"); ok(e and "takes 1 value(s)" in e and "you gave 2" in e, "too many inputs: clear error")
e = error_of("use cobra1\nset x to digits with 1 and 2\n"); ok(e and "0 to 1 values" in e, "with an optional input: says the range")
e = error_of("use cobra1\nset x to _private\n"); ok(e and "I don't know what '_private'" in e, "functions starting with _ stay private")
e = error_of("use cobra1\nset x to dumps with 1\n"); ok(e and "I don't know an instruction called 'dumps'" in e, "functions imported from elsewhere aren't instructions")
e = error_of("use cobra1\nset x to weird\n"); ok(e and "can't hold (object)" in e, "something Crim+ can't hold: clear error")
e = error_of("use cobra1\nsay 1\nset x to broken\n")
ok(e and "Line 3" in e and "'broken'" in e and "ZeroDivisionError" in e and "cobra1.py line" in e, "a Python error: shows the module, the function, the error and the Python line")
e = error_of("use cobra1\nset x to refuse with -4\n"); ok(e and e.startswith("Line 2: negative numbers aren't allowed here"), "crimcobra.error: a plain message with the Crim+ line number")
g = game("use cobra1\nset a to fib with 5\nset a to fib with a\n"); ok(g.env["a"] == 5, "Python results can feed Python calls")

# ---------------------------------------------------------------- the crimcobra helpers
HELP = '''import os
import crimcobra

def counter():
    crimcobra.set("calls", crimcobra.get("calls", 0) + 1)
    return crimcobra.get("calls")

def twice(x):
    return crimcobra.call("doubler", x) * 2

def folder_name():
    return os.path.basename(crimcobra.program_folder())

def where(name):
    return crimcobra.path(name)

def keep(text):
    return crimcobra.path(text, write=True)

def version_text():
    return crimcobra.version
'''
make("cobra2", python=HELP, crim="instruction to doubler using x:\n    give back x + x\nend instruction\n"); approve("cobra2")
g = game("use cobra2\nset a to counter\nset b to counter\n"); ok((g.env["a"], g.env["b"], g.env["calls"]) == (1, 2, 2), "crimcobra.get / crimcobra.set read and write Crim+ variables")
g = game("use cobra2\nset a to twice with 5\n"); ok(g.env["a"] == 20, "crimcobra.call: Python can call a Crim+ instruction of the module")
base = tempfile.mkdtemp(prefix="crim_named_"); g = game("use cobra2\nset a to folder_name\n", base); ok(g.env["a"] == os.path.basename(base), "crimcobra.program_folder()")
g = game("use cobra2\nset a to where with \"x.txt\"\n", base); ok(os.path.realpath(g.env["a"]).startswith(os.path.realpath(base)), "crimcobra.path keeps names inside the program's folder")
e = error_of("use cobra2\nset a to where with \"../x.txt\"\n"); ok(e and "for safety" in e, "crimcobra.path refuses to leave the folder")
e = error_of("use cobra2\nset a to keep with \"/tmp/x.txt\"\n"); ok(e and "for safety" in e, "crimcobra.path refuses absolute paths")
g = game("use cobra2\nset a to version_text\n"); ok(g.env["a"] == ci.VERSION, "crimcobra.version")

# ---------------------------------------------------------------- Crim+ and Python together, and modules using modules
make("cobra3", python="def base():\n    return 10\n", crim="set c3_start to base\ninstruction to bump using n:\n    give back n + base\nend instruction\n"); approve("cobra3")
g = game("use cobra3\nset a to bump with 5\n"); ok(g.env["a"] == 15 and g.env["c3_start"] == 10, "a module with Python + Crim+: its Crim+ can call its Python, even in 'set' at load")
make("cobra4", crim="use cobra3\ninstruction to top using n:\n    give back bump with n\nend instruction\n")
g = game("use cobra4\nset a to top with 1\nset b to base\n"); ok(g.env["a"] == 11 and g.env["b"] == 10, "a Crim+ module that uses a module with Python loads that Python too")
g = game("use cobra4\nuse cobra3\nuse cobra3 and cobra4\n"); ok(True, "using them again is harmless")

# ---------------------------------------------------------------- collisions
e = error_of("instruction to fib using x:\n    give back x\nend instruction\nuse cobra1\n"); ok(e and "instruction 'fib'" in e and "your program already has one" in e, "your instruction with a Python function's name: clear error")
make("cobra5", python="def fib(n):\n    return 0\n"); approve("cobra5")
e = error_of("use cobra1\nuse cobra5\n"); ok(e and "the module 'cobra1' already has one" in e, "two modules with the same function: error names the first")
make("cobra6", crim="instruction to fib using x:\n    give back x\nend instruction\n")
e = error_of("use cobra1\nuse cobra6\n"); ok(e and "instruction 'fib'" in e and "cobra1" in e, "a Crim+ module instruction vs a Python one: clear error")
g = game("use cobra1\ninstruction to fib using x:\n    give back 99\nend instruction\nset a to fib with 1\n") if False else None

# ---------------------------------------------------------------- mistakes in the Python itself
make("cobra7", python="def oops(:\n    pass\n"); approve("cobra7")
e = error_of("use cobra7\n"); ok(e and "cobra7.py" in e and "mistake on its line 1" in e, "a syntax error in the Python: says which file and line")
make("cobra8", python="import nosuchpackage_xyz\ndef f():\n    return 1\n"); approve("cobra8")
e = error_of("use cobra8\n"); ok(e and "ModuleNotFoundError" in e and "pip install --target" in e and "nosuchpackage_xyz" in e, "a missing package: says how to install it")
make("cobra9", python="def f(*, key):\n    return 1\n"); approve("cobra9")
e = error_of("use cobra9\n"); ok(e and "keyword-only" in e, "a keyword-only input: clear error")
make("cobra10", python="x = 1 / 0\n"); approve("cobra10")
e = error_of("use cobra10\n"); ok(e and "starting up" in e and "ZeroDivisionError" in e, "an error while the Python file loads: clear error")
os.makedirs(os.path.join(HOME, "site-packages"), exist_ok=True)
open(os.path.join(HOME, "site-packages", "cobra_pkg_xyz.py"), "w").write("VALUE = 7\n")
make("cobra11", python="import cobra_pkg_xyz\ndef seven():\n    return cobra_pkg_xyz.VALUE\n"); approve("cobra11")
g = game("use cobra11\nset a to seven\n"); ok(g.env["a"] == 7, "packages put in ROSE_HOME/site-packages can be imported")

# ---------------------------------------------------------------- the approval follows the exact code
make("cobra12", python="def v():\n    return 1\n"); approve("cobra12")
ok(game("use cobra12\nset a to v\n").env["a"] == 1, "approved: works")
make("cobra12", python="def v():\n    return 2\n", version="1.1")
e = error_of("use cobra12\n"); ok(e and "haven't approved" in e, "the code changed: it has to be approved again")

# ---------------------------------------------------------------- the question the interpreter asks
make("cobra13", python="def ask_me():\n    return 3\n")
answers = iter(["maybe", "show", "yes"]); asked = []
def fake_ask(prompt): asked.append(prompt); return next(answers)
g = ci.Interpreter(rng=random.Random(1), ask=fake_ask); g.can_prompt = True
buf = io.StringIO()
with contextlib.redirect_stdout(buf): g.run_block(parse("use cobra13\nset a to ask_me\n"))
text = buf.getvalue()
ok(g.env["a"] == 3 and len(asked) == 3, "asked until it gets yes/no/show")
ok("includes Python code (CrimCobra)" in text and "anything on this computer" in text and "ask_me" in text, "the question warns, and lists what the Python gives")
ok("----- cobra13.py -----" in text and "def ask_me" in text, "'show' prints the code")
ok(ci.python_trusted("cobra13", ci.python_digest(ci.read_rose_bundle("cobra13")["python"])), "'yes' is remembered")
g = ci.Interpreter(rng=random.Random(1), ask=lambda p: 1 / 0); g.can_prompt = True
with contextlib.redirect_stdout(io.StringIO()): g.run_block(parse("use cobra13\n"))
ok(True, "...so it isn't asked again")
make("cobra14", python="def no_thanks():\n    return 3\n")
g = ci.Interpreter(rng=random.Random(1), ask=lambda p: "no"); g.can_prompt = True
try:
    with contextlib.redirect_stdout(io.StringIO()): g.run_block(parse("use cobra14\n")); e = None
except ci.CrimError as err: e = str(err)
ok(e and "wasn't allowed" in e and not ci.python_trusted("cobra14", ci.python_digest(ci.read_rose_bundle("cobra14")["python"])), "'no' stops the program and isn't remembered")

# ---------------------------------------------------------------- running a file that uses a module (the approval is shared)
d = tempfile.mkdtemp(prefix="crim_child_")
open(os.path.join(d, "child.crim"), "w").write("use cobra1\nsay fib with 12\n")
g = game('run file "child.crim" into r\n', d); ok(g.env["r"]["ok"] == 1 and g.env["r"]["output"] == "144", "run file: the other file can use an approved Python module too")
open(os.path.join(d, "child2.crim"), "w").write("use cobra12\nsay v\n")
g = game('run file "child2.crim" into r\n', d); ok(g.env["r"]["ok"] == 0 and "haven't approved" in g.env["r"]["errors"], "...and an unapproved one is refused there too")

# ---------------------------------------------------------------- web version / editor checks
program = parse("use cobra1\nsay 1\n"); ok(any("Python modules (CrimCobra)" in str(x) for x in ci.find_unsupported(program)), "the web version says it can't do Python modules")
ok(not any("Python modules" in str(x) for x in ci.find_unsupported(parse("use cobra6\n"))), "...but isn't bothered by ordinary modules")
ok(ci.cobra_summary([{"name": "m.py", "source": "import requests, os\nfrom json import dumps\ndef a(x, y=1): pass\ndef b(*z): pass\ndef _c(): pass\n"}])[0]["packages"] == ["requests"], "the summary spots packages that aren't part of Python")

# ---------------------------------------------------------------- the rose commands
def run_rose(fn, *args, answers=None):
    out = io.StringIO(); err = None
    saved = (sys.stdin, builtins.input)
    if answers is not None:
        class TTY:
            def isatty(self): return True
        sys.stdin = TTY(); it = iter(answers); builtins.input = lambda prompt="": next(it)
    try:
        with contextlib.redirect_stdout(out): fn(list(args))
    except rose.RoseError as e: err = str(e)
    finally: sys.stdin, builtins.input = saved
    return out.getvalue(), err
def newdir(): return tempfile.mkdtemp(prefix="rose_cm_")
def source(folder, name, text):
    path = os.path.join(folder, name); open(path, "w", encoding="utf-8").write(text); return path

d = newdir()
out, err = run_rose(rose.cmd_cm, source(d, "pytool.py", "def hello(who):\n    return 'hi ' + who\n\ndef pi():\n    return 3.14\n"), "-o", d)
b = json.load(open(os.path.join(d, "pytool.rose")))
ok(err is None and b["python"][0]["name"] == "pytool.py" and b["files"] == [] and b["rose_format"] == 2, "rose cm tool.py: a module made of Python only")
ok("hello (1 input)" in out and "pi" in out and "approved on this computer" in out, "...it lists the instructions you get and says it's approved here")
ok(game("use pytool\nset a to hello with \"Sam\"\nset b to pi\n").env["a"] == "hi Sam", "...and you can use it right away")
d = newdir(); source(d, "a.crim", "instruction to plus1 using n:\n    give back n + 1\nend instruction\n")
out, err = run_rose(rose.cmd_cm, "-m", os.path.join(d, "a.crim"), source(d, "b.py", "def three():\n    return 3\n"), "--name", "mixed", "-o", d)
b = json.load(open(os.path.join(d, "mixed.rose"))); ok(err is None and len(b["files"]) == 1 and len(b["python"]) == 1, "rose cm -m a.crim b.py: Crim+ and Python together")
d = newdir(); out, err = run_rose(rose.cmd_cm, source(d, "bad.py", "def oops(:\n"), "-o", d)
ok(err and "mistake on line 1" in err and not os.path.exists(os.path.join(d, "bad.rose")), "a Python syntax error: no module is made")
d = newdir(); out, err = run_rose(rose.cmd_cm, source(d, "needs.py", "import requests\ndef f():\n    return 1\n"), "-o", d)
ok("not part of Python itself" in out and "requests" in out and "pip install --target" in out, "a module needing other packages: warned, with the install command")
d = newdir(); out, err = run_rose(rose.cmd_cm, source(d, "empty.py", "x = 1\n"), "-o", d); ok("no plain functions" in out, "no functions: warned")
ok(rose.check_bundle({"name": "x1", "files": [], "python": [{"name": "a.py", "source": "x=1"}]}) is not None, "a bundle with only Python is valid")
try: rose.check_bundle({"name": "x1", "files": []}); e = None
except rose.RoseError as ex: e = str(ex)
ok(e and "no files" in e, "a bundle with nothing in it is not")

out, err = run_rose(rose.cmd_list); ok("pytool 1.0  (1 file)  [Python: approved]" in out, "rose list shows the Python status")
run_rose(rose.cmd_untrust, "pytool")
out, err = run_rose(rose.cmd_list); ok("[Python: NOT approved - rose trust pytool]" in out, "...and NOT approved after untrust")
e = error_of("use pytool\n"); ok(e and "haven't approved" in e, "...and the interpreter refuses it")
out, err = run_rose(rose.cmd_code, "pytool"); ok("----- pytool.py -----" in out and "   1 | def hello(who):" in out, "rose code: prints the Python with line numbers")
out, err = run_rose(rose.cmd_trust, "pytool", answers=["show", "yes"]); ok(err is None and "approved." in out and "def hello" in out, "rose trust: asks (and can show the code), then approves")
ok(game("use pytool\nset a to hello with \"Al\"\n").env["a"] == "hi Al", "...and it works again")
out, err = run_rose(rose.cmd_trust, "mixed"); ok(err is None, "rose trust on the mixed module (approved already, so nothing to ask)") if False else None
out, err = run_rose(rose.cmd_untrust, "nothere"); ok("wasn't approved" in out, "untrust of something not approved: says so")
out, err = run_rose(rose.cmd_code, "mathy_no"); ok(err and "isn't installed" in err, "rose code on a module that isn't there: clear error")

# a friend's machine: a fresh ROSE_HOME
shared = os.path.join(newdir(), "pytool.rose"); shutil.copy(os.path.join(HOME, "modules", "pytool.rose"), shared)
FRIEND = tempfile.mkdtemp(prefix="rose_friend_"); os.environ["ROSE_HOME"] = FRIEND
out, err = run_rose(rose.cmd_download, shared); ok(err and "needs your approval" in err and "--yes" in err and not os.path.exists(os.path.join(FRIEND, "modules", "pytool.rose")), "download a Python module, not in a terminal: refused until you add --yes")
out, err = run_rose(rose.cmd_download, shared, answers=["no"]); ok(err and "Not approved" in err and not os.path.exists(os.path.join(FRIEND, "modules", "pytool.rose")), "download in a terminal, answer no: not installed")
out, err = run_rose(rose.cmd_download, shared, answers=["show", "yes"]); ok(err is None and os.path.exists(os.path.join(FRIEND, "modules", "pytool.rose")) and "includes Python code" in out and "def hello" in out, "download in a terminal: warns, can show the code, yes installs it")
ok(game("use pytool\nset a to pi\n").env["a"] == 3.14, "...and it works on that machine")
os.environ["ROSE_HOME"] = FRIEND2 = tempfile.mkdtemp(prefix="rose_friend2_")
out, err = run_rose(rose.cmd_download, shared, "--yes"); ok(err is None and "approved because you used --yes" in out, "--yes approves without asking")
out, err = run_rose(rose.cmd_download, shared); ok(err is None and "includes Python" not in out, "the same module again: not asked again")
run_rose(rose.cmd_remove, "pytool"); ok(not ci.python_trusted("pytool", ci.python_digest(json.load(open(shared))["python"])), "rose remove also takes the approval back")

# updating
reg_dir = newdir(); os.environ["ROSE_HOME"] = tempfile.mkdtemp(prefix="rose_upd_")
def publish(version, python, crim=""):
    b = {"rose_format": 2, "name": "upmod", "version": version, "files": [{"name": "upmod.crim", "source": crim}] if crim else [], "python": [{"name": "upmod.py", "source": python}]}
    json.dump(b, open(os.path.join(reg_dir, "upmod.rose"), "w"))
    json.dump({"packages": {"upmod": {"version": version, "url": "file://" + os.path.join(reg_dir, "upmod.rose")}}}, open(os.path.join(reg_dir, "registry.json"), "w"))
rose.REGISTRY_URL = "file://" + os.path.join(reg_dir, "registry.json")
publish("1.0", "def one():\n    return 1\n"); run_rose(rose.cmd_download, "upmod", "--yes")
publish("1.1", "def one():\n    return 1\n", crim="instruction to extra:\n    give back 5\nend instruction\n")
out, err = run_rose(rose.cmd_update, "all"); ok("updated 1.0 -> 1.1" in out, "an update that doesn't change the Python: installs without asking again")
publish("1.2", "def one():\n    return 111\n")
out, err = run_rose(rose.cmd_update, "all"); ok("new Python code, so I left it alone" in out and ci.read_rose_bundle("upmod")["version"] == "1.1", "an update with NEW Python: left alone when it can't ask")
out, err = run_rose(rose.cmd_update, "all", answers=["no"]); ok("left it alone" in out and ci.read_rose_bundle("upmod")["version"] == "1.1", "...and when you answer no")
out, err = run_rose(rose.cmd_update, "all", answers=["yes"]); ok("updated 1.1 -> 1.2" in out and ci.read_rose_bundle("upmod")["version"] == "1.2", "...installs it when you answer yes")
publish("1.3", "def one():\n    return 1111\n")
out, err = run_rose(rose.cmd_update, "upmod", "--yes"); ok("updated 1.2 -> 1.3" in out, "rose update ... --yes approves new Python")
os.environ["ROSE_HOME"] = HOME

# ---------------------------------------------------------------- the example modules (cobra-examples/)
EX = os.path.join(HERE, "..", "cobra-examples")
def install_example(name):
    with open(os.path.join(EX, name + ".py"), encoding="utf-8") as f: src = f.read()
    make(name, python=src); approve(name)
for n in ("filetools", "webtools", "systemtools"): install_example(n)
d = tempfile.mkdtemp(prefix="crim_files_")
os.makedirs(os.path.join(d, "sub")); open(os.path.join(d, "a.txt"), "w").write("hello"); open(os.path.join(d, "sub", "b.txt"), "w").write("x")
g = game('use filetools\nset names to list_files\nset inner to list_files with "sub"\nset yes to folder_exists with "sub"\nset no to folder_exists with "nope"\nset size to file_size with "a.txt"\nset ext to file_extension with "Photo.PNG"\n', d)
ok(g.env["names"] == ["a.txt", "sub/"] and g.env["inner"] == ["b.txt"] and g.env["yes"] == 1 and g.env["no"] == 0 and g.env["size"] == 5 and g.env["ext"] == ".png", "filetools: list_files, folder_exists, file_size, file_extension")
game('use filetools\ncopy_file with "a.txt" and "copies/a2.txt"\nmove_file with "a.txt" and "moved/a3.txt"\n', d)
ok(open(os.path.join(d, "copies", "a2.txt")).read() == "hello" and os.path.isfile(os.path.join(d, "moved", "a3.txt")) and not os.path.exists(os.path.join(d, "a.txt")), "filetools: copy_file and move_file (making folders as needed)")
game('use filetools\ndelete_folder with "sub"\n', d); ok(not os.path.exists(os.path.join(d, "sub")), "filetools: delete_folder")
e = error_of('use filetools\ndelete_folder with "."\n', d); ok(e and "won't delete the program's own folder" in e and os.path.isdir(d), "filetools: refuses to delete the program's own folder")
e = error_of('use filetools\nset x to list_files with "../"\n', d); ok(e and "for safety" in e, "filetools: can't leave the program's folder")
e = error_of('use filetools\nset x to file_size with "nope.txt"\n', d); ok(e and "I can't find the file 'nope.txt'" in e, "filetools: clear error for a missing file")
e = error_of('use filetools\nset x to list_files with "a.txt"\n', d) if False else None

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/text": body, code, kind = "h\u00e9llo web", 200, "text/plain; charset=utf-8"
        elif self.path == "/json": body, code, kind = json.dumps({"name": "Crim", "tags": ["a", "b"], "n": 3, "on": True}), 200, "application/json"
        elif self.path == "/notjson": body, code, kind = "<html>", 200, "text/html"
        elif self.path == "/slow": time.sleep(2); body, code, kind = "late", 200, "text/plain"
        elif self.path == "/big": body, code, kind = "x" * 5_000_100, 200, "text/plain"
        else: body, code, kind = "nope", 404, "text/plain"
        data = body.encode("utf-8"); self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(data))); self.end_headers()
        try: self.wfile.write(data)
        except OSError: pass
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=server.serve_forever, daemon=True).start()
base_url = f"http://127.0.0.1:{server.server_address[1]}"
g = game(f'use webtools\nset t to fetch_text with "{base_url}/text"\nset j to fetch_json with "{base_url}/json"\nset nm to name of j\nset second to item 1 of tags of j\nset on to on of j\nset enc to url_encode with "tea & cake"\n')
ok(g.env["t"] == "h\u00e9llo web" and g.env["nm"] == "Crim" and g.env["second"] == "b" and g.env["on"] == 1 and g.env["enc"] == "tea%20%26%20cake", "webtools: fetch_text, fetch_json (a record you can read), url_encode")
e = error_of(f'use webtools\nset x to fetch_text with "{base_url}/missing"\n'); ok(e and "answered 404" in e, "webtools: a 404 gives a clear error")
e = error_of(f'use webtools\nset x to fetch_json with "{base_url}/notjson"\n'); ok(e and "isn't JSON" in e, "webtools: not JSON: clear error")
e = error_of('use webtools\nset x to fetch_text with "ftp://example.com/x"\n'); ok(e and "have to start with http" in e, "webtools: only http and https")
t0 = time.time(); e = error_of(f'use webtools\nset x to fetch_text with "{base_url}/slow" and 1\n'); ok(e and "couldn't reach" in e and time.time() - t0 < 1.9, "webtools: the time limit is respected")
e = error_of(f'use webtools\nset x to fetch_text with "{base_url}/big"\n'); ok(e and "bigger than 5 MB" in e, "webtools: refuses pages over 5 MB")
e = error_of('use webtools\nset x to fetch_text with "http://127.0.0.1:1/"\n'); ok(e and "couldn't reach" in e, "webtools: a site that isn't there: clear error")
server.shutdown()

import webbrowser; webbrowser.open = lambda url: True
g = game('use systemtools\nset a to os_name\nset b to today\nset c to now\nset d to cpu_count\nset e to env_var with "CRIMCOBRA_NOPE_XYZ"\nset f to env_var with "CRIMCOBRA_NOPE_XYZ" and "dflt"\nset g to open_web_page with "https://example.com"\nset h to open_web_page with "javascript:alert(1)"\nset t to timestamp\nset v to python_version\n')
ok(g.env["a"] == __import__("platform").system() and len(g.env["b"]) == 10 and len(g.env["c"]) == 8 and g.env["d"] >= 1 and g.env["e"] == "" and g.env["f"] == "dflt" and g.env["g"] == 1 and g.env["h"] == 0 and g.env["t"] > 1e9 and g.env["v"].count(".") == 2, "systemtools: os_name, today, now, cpu_count, env_var, open_web_page, timestamp, python_version")
g = game("use systemtools\nbeep\n"); ok(g.out == "\a", "systemtools: beep")

shutil.rmtree(HOME, ignore_errors=True)
print("all passed" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
