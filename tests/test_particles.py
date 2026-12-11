"""Tests for Crim+ particles. Runs without pygame (a fake one in tests/fake_pygame records drawing).
   python tests/test_particles.py"""
import os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_pygame"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
import CrimInterpreter as ci
import pygame

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails += 1

def parse(src): return ci.parse_program(ci.load_lines(src))
def error_of(src):
    try: parse(src)
    except ci.CrimError as e: return str(e)
    return None
def run_error(src):
    g = ci.Interpreter(rng=random.Random(1))
    try: g.run_block(parse(src))
    except ci.CrimError as e: return str(e)
    return None
def game(src, seed=1):
    g = ci.Interpreter(rng=random.Random(seed)); g.run_block(parse(src)); return g

SPARKS = '''
sparks is particles, details are:
    colors are orange, "#ff0000", gold
    size is 2 to 6 pixels
    amount is 25
    rate is 60 per second
    speed is 100 to 200 pixels per second
    lifetime is 0.5 to 1 seconds
    direction is up
    spread is 40 degrees
    gravity is 300
    shape is circle
    fade out
    shrink
end sparks details
'''

# ---- parsing
spec = game(SPARKS).elements["sparks"]
ok(spec["kind"] == "particles" and spec["amount"] == 25 and spec["rate"] == 60.0, "parses amount and rate")
ok(spec["size"] == (2.0, 6.0) and spec["speed"] == (100.0, 200.0) and spec["lifetime"] == (0.5, 1.0), "parses ranges")
ok(len(spec["colors"]) == 3 and spec["colors"][1] == (255, 0, 0), "parses a color list (names and hex)")
ok(spec["direction"] == 0.0 and spec["spread"] == 40.0 and spec["gravity"] == 300.0 and spec["fade"] and spec["shrink"], "parses direction, spread, gravity, fade, shrink")
d = game("p is particles, details are:\nend p details").elements["p"]
ok(d["amount"] == 20 and d["spread"] == 360.0 and not d["fade"], "an empty particles element gets sensible defaults")
d = game("p is particles, details are:\n    direction is 90 degrees\n    shape is square\n    speed is 50\nend p details").elements["p"]
ok(d["direction"] == 90.0 and d["shape"] == ("polygon", 4) and d["speed"] == (50.0, 50.0), "degrees, square, single-number speed")

for label, src, needle in [
    ("unknown detail", "p is particles, details are:\n    wobble is 3\nend p details", "I don't understand this particle detail"),
    ("bad color", "p is particles, details are:\n    color is notacolor\nend p details", "I don't know the color"),
    ("amount too big", "p is particles, details are:\n    amount is 5000\nend p details", "amount should be"),
    ("bad direction", "p is particles, details are:\n    direction is sideways\nend p details", "direction should be"),
    ("bad spread", "p is particles, details are:\n    spread is 400\nend p details", "spread should be"),
    ("never closed", "p is particles, details are:\n    amount is 5", "never gets closed"),
    ("bad anchor", "burst p at a b c d", "where"),
]:
    e = error_of(src); ok(e is not None and needle in e, "error: " + label)

PLAIN = SPARKS + "this script uses: display\nhero is shape, details are:\n    shape is 4 sides\n    width is 20\n    height is 20\n    color is blue\n    position is center\nend hero details\n"
ok("isn't particles" in (run_error(PLAIN + "burst hero at 10 and 10") or ""), "burst on a non-particles element is refused")
ok("isn't particles" in (run_error(PLAIN + "stream hero from center") or ""), "stream on a non-particles element is refused")
ok("know a thing called" in (run_error(PLAIN + "burst nothing at 10 and 10") or ""), "burst of an unknown name is refused")
ok("isn't displayed" in (run_error(PLAIN + "open display\ndisplay sparks") or ""), "'display' on particles gives a helpful error")
ok("copies" in (run_error(PLAIN + "open display\nmake 3 copies of sparks") or ""), "'make copies' of particles is refused")

# ---- simulation
g = game(SPARKS + "burst sparks at 200 and 150")
ok(len(g.particles) == 25 and all(p["x"] == 200 and p["y"] == 150 for p in g.particles), "burst makes 'amount' particles at the point")
ok(all(abs(p["vx"]) <= 200 * 0.35 + 1e-6 and p["vy"] < 0 for p in g.particles), "direction up + 40 degree spread: moves up, only slightly sideways")
for _ in range(10): g.update_particles(1 / 60)
ok(len(g.particles) == 25 and all(p["y"] < 150 for p in g.particles), "particles rise after a few frames")
for _ in range(120): g.update_particles(1 / 60)
ok(len(g.particles) == 0, "particles disappear after their lifetime")

g = game("p is particles, details are:\n    speed is 100\n    gravity is 500\n    lifetime is 5\n    direction is 90\n    spread is 0\nend p details\nburst p at 0 and 0")
g.update_particles(1.0)
q = g.particles[0]
ok(abs(q["x"] - 100) < 1e-6 and abs(q["y"] - 500) < 1e-6 and abs(q["vy"] - 500) < 1e-6, "right at 100 px/s with gravity 500 for 1s -> (100, 500)")
for label, dirn, sign in [("left", "left", (-1, 0)), ("down", "down", (0, 1))]:
    g = game(f"p is particles, details are:\n    speed is 100\n    direction is {dirn}\n    spread is 0\nend p details\nburst p at 50 and 50")
    p = g.particles[0]
    ok((p["vx"] < -50 if sign[0] < 0 else abs(p["vx"]) < 1e-6) and (p["vy"] > 50 if sign[1] > 0 else abs(p["vy"]) < 1e-6), f"direction {label}")

g = game(SPARKS + "stream sparks from 100 and 100")
for _ in range(60): g.update_particles(1 / 60)
ok(g.emitters.get("sparks") is not None and 40 <= len(g.particles) + 0 <= 60 * 1.0 + 1, f"stream makes about 'rate' per second (live: {len(g.particles)})")
total_before = len(g.particles)
g.run_stmt(parse("stop sparks")[0])
ok("sparks" not in g.emitters, "'stop' ends the stream")
for _ in range(120): g.update_particles(1 / 60)
ok(len(g.particles) == 0, "after stopping, the leftovers fade out and nothing new appears")

g = game("p is particles, details are:\n    rate is 1000\n    lifetime is 60\n    speed is 0\nend p details\nstream p from 10 and 10")
for _ in range(200): g.update_particles(0.05)
ok(len(g.particles) <= ci.MAX_PARTICLES, f"live particles are capped at {ci.MAX_PARTICLES} (got {len(g.particles)})")

g = game("this script uses: display\nhero is shape, details are:\n    shape is 4 sides\n    width is 20\n    height is 20\n    color is blue\n    position is top left\nend hero details\n" + SPARKS + "burst sparks at hero")
ok(all(abs(p["x"] - 10) < 1e-6 and abs(p["y"] - 10) < 1e-6 for p in g.particles), "burst at an element uses the middle of that element")
g = game("this script uses: display\n" + SPARKS + "burst sparks at center")
ok(g.particles[0]["x"] == 380 and g.particles[0]["y"] == 160, "burst at 'center' uses the middle of the window (default 760x320)")
g = game("set px to 7\nset py to 9\n" + SPARKS + "burst sparks at px * 2 and py + 1")
ok(g.particles[0]["x"] == 14 and g.particles[0]["y"] == 10, "coordinates can be variables and sums")

# a stream follows its element
g = game("this script uses: display\nhero is shape, details are:\n    shape is 4 sides\n    width is 20\n    height is 20\n    color is blue\n    position is top left\nend hero details\n" + SPARKS + "stream sparks from hero")
g.update_particles(0.1)
g.elements["hero"]["dx"] = 100
g.particles.clear(); g.update_particles(0.1)
ok(g.particles and all(abs(p["x"] - 110) < 25 for p in g.particles), "a stream follows its element when it moves")

# ---- the full pygame loop (with the fake pygame)
PROGRAM = '''
this script uses: display
display width is 400
display height is 300
hero is shape, details are:
    shape is 4 sides
    width is 20
    height is 20
    color is blue
    position is center
end hero details
''' + SPARKS.replace("size is 2 to 6 pixels", "size is 4").replace("amount is 25", "amount is 10").replace("lifetime is 0.5 to 1 seconds", "lifetime is 1 seconds").replace("shrink\n", "") + '''
open display
display hero
set fired to 0
always, do:
    if fired is 0, then do:
        burst sparks at hero
        set fired to 1
    end if
end always
'''
g = ci.Interpreter(rng=random.Random(3)); g.run_block(parse(PROGRAM)); g.finish()
frames, cur = [], []
for b in pygame.screens[-1].blits:
    if b[0] == "FRAME": frames.append(cur); cur = []
    else: cur.append(b)
ok(len(frames) >= 25, f"the display loop ran ({len(frames)} frames)")
dots = [[b for b in f if b[0][0] == "ellipse" and b[1] != (20, 20)] for f in frames]
ok(len(dots[0]) == 10 and len(dots[10]) == 10, "all 10 particles are drawn each frame")
ok(any(b[0] == ("fill", (30, 100, 255)) or b[1] == (20, 20) for b in frames[0]), "the hero is still drawn too")
a0 = [b[3] for b in dots[1]]; a20 = [b[3] for b in dots[20]]
ok(max(a20) < min(a0), f"'fade out' makes them more see-through over time (alpha {max(a0)} -> {max(a20)})")
ok(len(g.particles) == 10, "particles are still alive when the window closes")

print("\nall passed" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
