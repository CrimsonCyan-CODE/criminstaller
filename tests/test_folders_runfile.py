"""Tests for 'create folder', 'run file' and the runner module. python tests/test_folders_runfile.py"""
import contextlib, io, json, os, random, shutil, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_pygame"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
HOME = tempfile.mkdtemp(prefix="rose_rt_")
os.environ["ROSE_HOME"] = HOME
os.environ.pop("CRIM_SAVE_DIR", None)
os.environ.pop("CRIM_RUN_DEPTH", None)
import CrimInterpreter as ci
import rose

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails += 1
def parse(src): return ci.parse_program(ci.load_lines(src))
def fresh():
    d = tempfile.mkdtemp(prefix="crim_rt_"); return d
def put(folder, name, text):
    path = os.path.join(folder, name); os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f: f.write(text)
def game(src, base):
    g = ci.Interpreter(rng=random.Random(1), base_dir=base); buf = io.StringIO()
    with contextlib.redirect_stdout(buf): g.run_block(parse(src))
    g.out = buf.getvalue(); return g
def error_of(src, base):
    try: game(src, base)
    except ci.CrimError as e: return str(e)
    return None

# ---------------------------------------------------------------- create folder
d = fresh()
game('create folder "lessons"\n', d); ok(os.path.isdir(os.path.join(d, "lessons")), "create folder makes the folder")
game('create folder "a/b/c"\n', d); ok(os.path.isdir(os.path.join(d, "a", "b", "c")), "folders above it are made too")
e = error_of('create folder "lessons"\ncreate folder "lessons"\ncreate folder "a/b"\n', d); ok(e is None, "a folder that already exists is fine")
game('set name to "week"\ncreate folder name\n', d); ok(os.path.isdir(os.path.join(d, "week")), "the folder name can come from a variable")
g = game('create folder "notes"\nwrite "hello" to file "notes/one.txt"\nread file "notes/one.txt" into t\n', d); ok(g.env["t"] == "hello", "you can write into a folder you just made, and read it back")
e = error_of('write "x" to file "plain.txt"\ncreate folder "plain.txt"\n', d); ok(e and "because a file with that name already exists" in e and "Line 2" in e, "a file with that name: clear error")
e = error_of('create folder "../outside"\n', d); ok(e and "for safety" in e, "can't leave the program's folder with ..")
e = error_of('create folder "/tmp/outside_crim"\n', d); ok(e and "for safety" in e and not os.path.exists("/tmp/outside_crim"), "absolute paths are refused")
e = error_of('create folder ""\n', d); ok(e and "which file" in e.lower(), "an empty name is refused")
save = fresh(); os.environ["CRIM_SAVE_DIR"] = save
game('create folder "saves"\n', d)
ok(os.path.isdir(os.path.join(save, "saves")) and not os.path.isdir(os.path.join(d, "saves")), "folders go in the save folder when CRIM_SAVE_DIR is set (like files)")
os.environ.pop("CRIM_SAVE_DIR")
e = error_of('creat folder "x"\n', d); ok(e and "I don't understand" in e and "create" in e, "a typo of 'create' still gets 'did you mean'")
e = error_of('create folder\n', d); ok(e and "I don't understand" in e, "'create folder' with no name is an error")
program = parse('create folder "x"\n'); ok(any("creating folders" in str(x) for x in ci.find_unsupported(program)), "the web version says it can't do this")

# ---------------------------------------------------------------- run file
d = fresh()
put(d, "hello.crim", 'say 40 + 2\n')
put(d, "lines.crim", 'say "one"\nsay "two"\n')
put(d, "broken.crim", 'say "oops\n')
put(d, "runtime.crim", 'say nothere\n')
put(d, "ask.crim", 'say "Name?" and wait for input, store input in who\nsay "Hi ", then who\n')
put(d, "ask2.crim", 'say "A?" and wait for input, store input in a\nsay "B?" and wait for input, store input in b\nsay a, then "+", then b\n')
put(d, "forever.crim", 'set n to 0\nas long as 1 is 1, do:\n    change n by 1\nend while\n')
put(d, "setter.crim", 'set x to 99\nsay "child set x"\n')
put(d, "writer.crim", 'write "made by the child" to file "child_out.txt"\n')
put(d, "unicode.crim", 'say "h\u00e9llo \u2713"\n')
put(d, "selfrun.crim", 'run file "selfrun.crim" into r\nsay output of r\nsay "ok=", then ok of r\nsay errors of r\n')
t0 = time.time()
g = game('run file "hello.crim" into r\n', d); r = g.env["r"]
ok(r == {"ok": 1, "output": "42", "errors": "", "exit_code": 0, "timed_out": 0}, f"a file that works: ok, its output, no errors ({r})")
g = game('run file "hello.crim" into r\nsay output of r\nsay ok of r\n', d); ok(g.out == "42\n1\n", "'output of r' and 'ok of r' read the results")
g = game('run file "lines.crim" into r\n', d); ok(g.env["r"]["output"] == "one\ntwo", "several lines of output are kept")
g = game('run file "broken.crim" into r\n', d); r = g.env["r"]
ok(r["ok"] == 0 and r["exit_code"] == 1 and "Line 1" in r["errors"] and r["output"] == "", "a file with a mistake: not ok, and its error message")
g = game('run file "runtime.crim" into r\n', d); ok("I don't know what 'nothere' is yet" in g.env["r"]["errors"], "an error that happens while running is captured too")
g = game('run file "ask.crim" with input "Sam" into r\n', d); ok(g.env["r"]["output"] == "Name? Hi Sam" or g.env["r"]["output"].endswith("Hi Sam"), "with input \"Sam\": the file's question is answered")
g = game('xs is list, details are:\n    items are ["3", "4"]\nend xs details\nrun file "ask2.crim" with input xs into r\n', d); ok(g.env["r"]["output"].endswith("3+4"), "with input a list: one answer per item")
g = game('run file "ask.crim" into r\n', d); ok(g.env["r"]["ok"] == 0 and "no answer came" in g.env["r"]["errors"], "a file that asks a question with no input given: clear error, no hanging")
t1 = time.time()
g = game('run file "forever.crim" within 1 seconds into r\n', d); r = g.env["r"]
ok(r["timed_out"] == 1 and r["ok"] == 0 and r["exit_code"] == -1 and "Stopped after 1 seconds" in r["errors"], "a file that never finishes is stopped, and says so")
ok(time.time() - t1 < 8, f"...in about the time you asked for ({time.time() - t1:.1f}s)")
g = game('set x to 1\nrun file "setter.crim" into r\n', d); ok(g.env["x"] == 1 and g.env["r"]["output"] == "child set x", "the file runs on its own: it can't change your variables")
g = game('run file "writer.crim" into r\n', d); ok(os.path.isfile(os.path.join(d, "child_out.txt")) and g.env["r"]["ok"] == 1, "the file works in its own folder")
g = game('run file "unicode.crim" into r\n', d); ok(g.env["r"]["output"] == "h\u00e9llo \u2713", "non-English letters and symbols come through")
g = game('run file "selfrun.crim" into r\n', d)
ok("too many levels deep" in g.env["r"]["output"], "a file that runs itself is stopped a few levels down (no runaway)")
e = error_of('run file "hello.txt" into r\n', d); ok(e and "only runs Crim+ files" in e, "only .crim files can be run")
e = error_of('run file "nothere.crim" into r\n', d); ok(e and "I can't find the file" in e, "a missing file: clear error")
e = error_of('run file "../hello.crim" into r\n', d); ok(e and "for safety" in e, "can't run files outside the program's folder")
e = error_of('run file "hello.crim" within 0 seconds into r\n', d); ok(e and "between 0 and 300" in e, "within 0 seconds: clear error")
e = error_of('run file "hello.crim" within 999 seconds into r\n', d); ok(e and "between 0 and 300" in e, "within 999 seconds: clear error")
g = game('set secs to 5\nrun file "hello.crim" within secs seconds into r\n', d); ok(g.env["r"]["ok"] == 1, "the number of seconds can be a variable")
g = game('run file "hello.crim" with input "x" within 5 seconds into r\n', d); ok(g.env["r"]["ok"] == 1, "with input ... within ... together")
g = game('set which to "hello"\nrun file which, then ".crim" into r\n', d) if False else None
program = parse('run file "x.crim" into r\n'); ok(any("running other Crim+ files" in str(x) for x in ci.find_unsupported(program)), "the web version says it can't do this")
sys.frozen = True
e = error_of('run file "hello.crim" into r\n', d); del sys.frozen
ok(e and "isn't available in a shared standalone game" in e, "inside a shared standalone game it explains it isn't available")
g = game('instruction to greet using who:\n    say "Hi ", then who\nend instruction\nrun greet using "Ann"\nrun greet using "Bo"\n', d); ok(g.out == "Hi Ann\nHi Bo\n", "the older 'run name using ...' is not affected")

# ---------------------------------------------------------------- the runner module
def install(name, source_path, version="1.0"):
    os.makedirs(os.path.join(HOME, "modules"), exist_ok=True)
    with open(source_path, encoding="utf-8") as f: source = f.read()
    bundle = {"rose_format": 1, "name": name, "version": version, "files": [{"name": name + ".crim", "source": source}]}
    with open(os.path.join(HOME, "modules", name + ".rose"), "w", encoding="utf-8") as f: json.dump(bundle, f)
install("runner", os.path.join(HERE, "modules", "runner.crim"))
put(d, "exp.crim", 'say "Hello"\n')
g = game('use runner\nset a to crim_output\nset b to crim_error\nset c to crim_timed_out\nset e to crim_exit_code\n', d)
ok((g.env["a"], g.env["b"], g.env["c"], g.env["e"]) == ("", "", 0, 0), "before any run: crim_output / crim_error are empty, crim_timed_out and crim_exit_code are 0")
g = game('use runner\nset n to run_crim with "hello.crim"\nset out to crim_output\nset err to crim_error\nset slow to crim_timed_out\nset code to crim_exit_code\n', d)
ok((g.env["n"], g.env["out"], g.env["err"], g.env["slow"], g.env["code"]) == (1, "42", "", 0, 0), "run_crim: gives back 1 and fills crim_output ...")
g = game('use runner\nset n to run_crim with "broken.crim"\nset err to crim_error\nset code to crim_exit_code\n', d)
ok(g.env["n"] == 0 and "Line 1" in g.env["err"] and g.env["code"] == 1, "run_crim on a broken file: 0, crim_error, crim_exit_code")
g = game('use runner\nset a to run_crim with "broken.crim"\nset b to run_crim with "hello.crim"\nset err to crim_error\nset out to crim_output\n', d)
ok(g.env["b"] == 1 and g.env["err"] == "" and g.env["out"] == "42", "a good run after a bad one clears the old error")
g = game('use runner\nset a to run_crim_expect with "hello.crim" and "42"\nset b to run_crim_expect with "hello.crim" and "43"\nset c to run_crim_expect with "broken.crim" and "42"\nset e to run_crim_expect with "exp.crim" and "Hello"\nset f to run_crim_expect with "exp.crim" and "hello"\n', d)
ok((g.env["a"], g.env["b"], g.env["c"], g.env["e"]) == (1, 0, 0, 1), "run_crim_expect: 1 only when it ran fine and printed that text")
g = game('use runner\nset a to run_crim_expect with "lines.crim" and "one"\nread file "lines.crim" into raw\nset w to run_crim_expect with "lines.crim" and raw\n', d)
ok(g.env["a"] == 0, "run_crim_expect: a different amount of output doesn't match")
g = game('use runner\nset n to run_crim_input with "ask.crim" and "Sam"\nset out to crim_output\n', d); ok(g.env["n"] == 1 and g.env["out"].endswith("Hi Sam"), "run_crim_input with text")
g = game('use runner\nxs is list, details are:\n    items are ["7", "8"]\nend xs details\nset n to run_crim_input with "ask2.crim" and xs\nset out to crim_output\n', d); ok(g.env["n"] == 1 and g.env["out"].endswith("7+8"), "run_crim_input with a list of answers")
t1 = time.time()
g = game('use runner\nset n to run_crim_within with "forever.crim" and 1\nset slow to crim_timed_out\nset err to crim_error\n', d)
ok(g.env["n"] == 0 and g.env["slow"] == 1 and "Stopped after" in g.env["err"] and time.time() - t1 < 8, "run_crim_within: a file that never finishes is stopped")
g = game('use runner\nif run_crim with "hello.crim" is 1, then do:\n    say "worked: ", then crim_output\nend if\n', d); ok(g.out == "worked: 42\n", "works right inside an if")
o = io.StringIO()
with contextlib.redirect_stdout(o): rose.cmd_cm([os.path.join(HERE, "modules", "runner.crim"), "-o", fresh()])
ok("Heads up" not in o.getvalue(), "rose cm: the runner module packages with no warnings")

print(f"(finished in {time.time() - t0:.0f}s)")
shutil.rmtree(HOME, ignore_errors=True)
print("all passed" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
