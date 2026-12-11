"""Tests for 'set width of' / 'set height of' (and top-left text placement). python tests/test_resize.py"""
import contextlib, io, os, random, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "fake_pygame"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
import CrimInterpreter as ci

fails = 0
def ok(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond: fails += 1
def run(src):
    g = ci.Interpreter(rng=random.Random(1))
    with contextlib.redirect_stdout(io.StringIO()): g.run_block(ci.parse_program(ci.load_lines(src)))
    return g
def error_of(src):
    try: run(src)
    except ci.CrimError as e: return str(e)
    return None

BAR = 'bar is shape, details are:\n    shape is 4 sides\n    width is 100\n    height is 10\n    position is top left\n    color is green\nend bar details\n'
g = run(BAR + "set width of bar to 50\n");           ok(g.elements["bar"]["width"] == 50, "set width of a shape")
g = run(BAR + "set height of bar to 25\n");          ok(g.elements["bar"]["height"] == 25, "set height of a shape")
g = run(BAR + "set hp to 30\nset width of bar to hp * 2\n"); ok(g.elements["bar"]["width"] == 60, "the number can be a sum with variables")
g = run(BAR + "set width of bar to 40 pixels\n");    ok(g.elements["bar"]["width"] == 40, "'pixels' after the number is allowed")
g = run(BAR + "set width of bar to 33.6\n");         ok(g.elements["bar"]["width"] == 34, "decimals are rounded to whole pixels")
g = run(BAR + "set width of bar to -5\n");           ok(g.elements["bar"]["width"] == 0, "a shape can shrink to nothing but not below")
g = run(BAR + "set width of bar to 0\nset height of bar to 0\n"); ok(g.elements["bar"]["width"] == 0 and g.elements["bar"]["height"] == 0, "width and height can both be 0 (an empty bar)")
g = run(BAR + "set width of bar to 70\nset w to width of bar\n"); ok(g.env["w"] == 70, "'width of bar' reads the new size")
g = run(BAR + "set width of bar to 70\nset x of bar to 20\nset width of bar to 30\nset left to x of bar\n"); ok(g.env["left"] == 20, "a left-anchored bar keeps its left edge when it resizes")
g = run('pic is image, details are:\n    picture is "none.png"\n    position is center\n    width is 64\nend pic details\nset width of pic to 0\n'); ok(g.elements["pic"]["width"] == 1, "an image keeps at least 1 pixel (0 means 'work it out')")
g = run(BAR + 'when space is pressed, do:\n    set width of bar to 5\nend when\n'); ok(len(g.handlers) == 1, "works inside a when block")
e = error_of('label is text, details are:\n    text says "hi"\n    position is center\nend label details\nset width of label to 5\n')
ok(e and "only change the width or height of a shape or an image" in e, "text can't be resized: clear error")
e = error_of(BAR + "set width of nothere to 5\n"); ok(e and "nothere" in e, "unknown thing: clear error")
e = error_of(BAR + "set width of bar to wide\n"); ok(e and "wide" in e, "a width that isn't a number or variable: clear error")
e = error_of(BAR + "set size of bar to 5\n"); ok(e and "'width', 'height'" in e, "the 'I can change ...' message lists width and height")
e = error_of(BAR + "set width of that bar to 5\n"); ok(e and "only works inside" in e, "'that bar' outside a handler: same helpful error as the other set statements")
program = ci.parse_program(ci.load_lines(BAR + "set width of bar to 5\n"))
ok(any("set width / height of" in str(x) for x in ci.find_unsupported(program)), "the web version says it can't do this yet")

# ---- top-left text can be placed before it is first drawn (the ui button label relies on this)
TXT = 'label is text, details are:\n    text says "hi"\n    position is top left\n    color is white\nend label details\n'
g = run(TXT + "set x of label to 50\nset y of label to 20\n"); ok(g.elements["label"]["dx"] == 50 and g.elements["label"]["dy"] == 20, "top-left text can be moved before it has been drawn")
e = error_of(TXT.replace("top left", "center") + "set x of label to 50\n"); ok(e and "until the display is running" in e, "centered text still needs the display running first (its size matters)")

# ---- the real display loop (with the fake pygame): the drawn size follows 'set width of'
import pygame
LOOP = '''use display
display width is 400
display height is 300
''' + BAR.replace("width is 100", "width is 100").replace("height is 10", "height is 10") + '''
open display
display bar
set frames to 0
always, do:
    change frames by 1
    if frames is 4, then do:
        set width of bar to 40
    end if
    if frames is 8, then do:
        set width of bar to 0
    end if
end always
'''
g = ci.Interpreter(rng=random.Random(1))
with contextlib.redirect_stdout(io.StringIO()):
    g.run_block(ci.parse_program(ci.load_lines(LOOP))); g.finish()
frames, cur = [], []
for b in pygame.screens[-1].blits:
    if b[0] == "FRAME": frames.append(cur); cur = []
    else: cur.append(b)
sizes = [[b[1] for b in f if b[0] != "FRAME" and b[1] in ((100, 10), (40, 10), (1, 10))] for f in frames]
ok(len(frames) >= 10, f"the display loop ran ({len(frames)} frames)")
ok(sizes[1] == [(100, 10)], "before resizing: the bar is drawn 100 wide")
ok(any(sz == [(40, 10)] for sz in sizes[4:8]), "after 'set width of bar to 40': the bar is drawn 40 wide")
ok(any(sz == [(1, 10)] for sz in sizes[8:]), "a width of 0 draws an empty (transparent) surface instead of crashing")

print("all passed" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
