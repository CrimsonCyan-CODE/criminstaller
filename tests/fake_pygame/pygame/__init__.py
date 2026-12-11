"""A tiny stand-in for pygame, just enough to run Crim+'s display loop with no screen.
It records every blit so tests can check what would have been drawn."""
SRCALPHA, QUIT, KEYDOWN, MOUSEBUTTONDOWN = 65536, 256, 768, 1025
FRAMES_BEFORE_QUIT = 30
frame = 0
screens = []

class error(Exception): pass

def __getattr__(name):  # K_a, K_SPACE, ... any keyboard constant
    if name.startswith("K_"): return sum(map(ord, name))
    raise AttributeError(name)

def init(): pass
def quit(): pass

class Surface:
    def __init__(self, size=(1, 1), flags=0, tag=None):
        self.size, self.alpha, self.tag, self.blits = tuple(size), 255, tag, []
    def get_size(self): return self.size
    def fill(self, color): self.tag = ("fill", color)
    def set_alpha(self, a): self.alpha = a
    def blit(self, other, pos): self.blits.append((other.tag, other.size, pos, other.alpha))
    def convert_alpha(self): return self

class _Display:
    @staticmethod
    def set_mode(size):
        s = Surface(size, tag="screen"); screens.append(s); return s
    @staticmethod
    def set_caption(text): pass
    @staticmethod
    def flip():
        global frame
        frame += 1
        screens[-1].blits.append(("FRAME", None, None, None))
display = _Display

class _Event:
    @staticmethod
    def get():
        class E: type = QUIT
        return [E] if frame >= FRAMES_BEFORE_QUIT else []
event = _Event

class _Key:
    @staticmethod
    def get_pressed():
        class Keys:
            def __getitem__(self, k): return False
        return Keys()
key = _Key

class _Clock:
    def tick(self, fps): return 16
class _Time:
    Clock = _Clock
time = _Time

class _Draw:
    @staticmethod
    def ellipse(surface, color, rect): surface.tag = ("ellipse", color)
    @staticmethod
    def polygon(surface, color, points): surface.tag = ("polygon", color, len(points))
draw = _Draw

class _Transform:
    @staticmethod
    def rotate(surface, angle): return surface
transform = _Transform

class _Font:
    class SysFont:
        def __init__(self, *a): pass
        def render(self, text, aa, color): return Surface((10, 10), tag=("text", text))
font = _Font
