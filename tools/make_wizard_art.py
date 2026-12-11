"""Draws the red/black Crim+ setup wizard images (BMP) into the installer folder.
usage: make_wizard_art.py <logo.png> <out_dir>"""
import sys, os
from PIL import Image, ImageDraw, ImageFont

logo_path, out_dir = sys.argv[1], sys.argv[2]
FONT = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"
BLACK, RED, DARKRED, WHITE = (10, 10, 12), (224, 17, 43), (92, 8, 20), (240, 240, 240)
logo = Image.open(logo_path).convert("RGBA")

def sidebar(w, h):
    S = 3  # draw big, then shrink for smooth edges
    W, H = w * S, h * S
    img = Image.new("RGB", (W, H), BLACK)
    d = ImageDraw.Draw(img)
    # diagonal red stripes fading toward the bottom
    for i in range(-8, 14):
        x = int(i * W * 0.22)
        shade = DARKRED if i % 2 else (50, 5, 14)
        d.polygon([(x, H), (x + int(W * 0.12), H), (x + int(W * 0.12) + H, 0),
                   (x + H, 0)], fill=shade)
    # black fade over the top so the logo/text sit on solid black
    fade = Image.new("L", (1, H))
    for y in range(H):
        fade.putpixel((0, y), int(255 * max(0, min(1, 1.15 - y / (H * 0.62)))))
    img.paste(Image.new("RGB", (W, H), BLACK), (0, 0), fade.resize((W, H)))
    d = ImageDraw.Draw(img)
    # logo
    lw = int(W * 0.62)
    lg = logo.resize((lw, lw), Image.LANCZOS)
    img.paste(lg, ((W - lw) // 2, int(H * 0.08)), lg)
    # wordmark
    f1 = ImageFont.truetype(FONT, int(W * 0.25))
    t1 = "Crim"
    t2 = "+"
    w1 = d.textlength(t1, font=f1); w2 = d.textlength(t2, font=f1)
    x0 = (W - (w1 + w2)) / 2
    y0 = int(H * 0.08) + lw + int(H * 0.03)
    d.text((x0, y0), t1, font=f1, fill=WHITE)
    d.text((x0 + w1, y0), t2, font=f1, fill=RED)
    f2 = ImageFont.truetype(FONT, int(W * 0.075))
    sub = "SETUP"
    d.text(((W - d.textlength(sub, font=f2)) / 2, y0 + int(W * 0.30)), sub, font=f2, fill=(160, 160, 165))
    # red bar at the bottom
    d.rectangle([0, H - int(H * 0.035), W, H], fill=RED)
    return img.resize((w, h), Image.LANCZOS)

def small(w, h):
    S = 4
    img = Image.new("RGB", (w * S, h * S), BLACK)
    side = int(min(w, h) * S * 0.86)
    lg = logo.resize((side, side), Image.LANCZOS)
    img.paste(lg, ((w * S - side) // 2, (h * S - side) // 2), lg)
    return img.resize((w, h), Image.LANCZOS)

os.makedirs(out_dir, exist_ok=True)
for w, h, tag in ((164, 314, "1"), (246, 459, "2"), (328, 604, "3")):
    sidebar(w, h).save(os.path.join(out_dir, f"wizard-large-{tag}.bmp"), "BMP")
for w, h, tag in ((55, 55, "1"), (83, 80, "2"), (110, 106, "3")):
    small(w, h).save(os.path.join(out_dir, f"wizard-small-{tag}.bmp"), "BMP")
print("ok")
