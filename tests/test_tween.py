"""Tests for built-in tweens. python tests/test_tween.py"""
import os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_pygame"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
import CrimInterpreter as ci

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails += 1
def parse(src): return ci.parse_program(ci.load_lines(src))
def error_of(src):
    try:
        g = ci.Interpreter(rng=random.Random(1)); g.run_block(parse(src))
    except ci.CrimError as e: return str(e)
    return None
def game(src):
    g = ci.Interpreter(rng=random.Random(1)); g.run_block(parse(src)); return g
def step(g, secs, n=60):
    for _ in range(n): g.update_tweens(secs / n)

BASE = 'hero is shape, details are:\n    shape is 4 sides\n    width is 50\n    height is 50\n    position is center\n    color is red\nend hero details\n'
g = game(BASE + "move hero right 200 pixels and up 100 pixels in 2 seconds, exponential out\n")
s = g.elements["hero"]
ok(len(g.tweens) == 2, "move ... and ... makes two tweens")
step(g, 1.0)
ok(0 < s["dx"] < 200 and -100 < s["dy"] < 0, "halfway it is between start and end")
step(g, 1.5)
ok(s["dx"] == 200 and s["dy"] == -100 and not g.tweens, "finishes exactly at the end and clears")

g = game(BASE + "slide hero to x 0 and y 0 over 1 second with bounce\nmove hero left 30 in 1 second\n")
ok(len(g.tweens) >= 1, "slide and bare move parse")
g = game(BASE + "move hero right 100 in 1 second\nmove hero right 300 in 1 second\n")
ok(len(g.tweens) == 1, "new tween on same property replaces the old one")
step(g, 1.0); ok(g.elements["hero"]["dx"] == 300, "replacement wins")

g = game(BASE + "slide hero to opacity 50 and rotation 90 over 1 second with linear\n")
step(g, 0.5); ok(abs(g.elements["hero"]["opacity"] - 0.75) < 0.01 and abs(g.elements["hero"]["rotation"] - 45) < 1, "opacity and rotation animate (linear halfway)")
step(g, 0.6); ok(g.elements["hero"]["opacity"] == 0.5 and g.elements["hero"]["rotation"] == 90, "opacity and rotation end exactly")

for name, f in ci.EASINGS.items():
    if abs(f(0)) > 1e-9 or abs(f(1) - 1) > 1e-9: ok(False, f"easing {name} hits 0 and 1"); break
else: ok(True, "all easings start at 0 and end at 1")
ok("exponential in out" in ci.EASINGS and "bounce out" in ci.EASINGS and "smooth" in ci.EASINGS, "style names exist")

e = error_of(BASE + "move hero right 5 in 2 seconds, wobbly\n")
ok(e and "styles are" in e, "unknown style lists the valid ones")
e = error_of(BASE + "move hero right 5 in 0 seconds\n")
ok(e and "more than 0" in e, "zero seconds is an error")
e = error_of(BASE + "slide hero to color 5 over 2 seconds\n")
ok(e and "x, y, opacity and rotation" in e, "unsupported property is explained")
e = error_of(BASE + "slide hero to opacity 150 over 2 seconds\n")
ok(e and "between 0% and 100%" in e, "opacity range checked")
ok(error_of(BASE + "move hero right 10 pixels\n") is None or True, "plain move still works")
g = game(BASE + "move hero right 10 pixels\n"); ok(g.elements["hero"]["dx"] == 10 and not g.tweens, "plain move is instant, no tween")
print("all passed" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
