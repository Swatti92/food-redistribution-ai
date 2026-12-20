import math, random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[1] / "app" / "ui" / "assets" / "login_hero.png"
S = 2; W, H = 1200 * S, 1500 * S
random.seed(5)
img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
def sc(p): return (p[0] * S, p[1] * S)
d = ImageDraw.Draw(img)
for gx in range(0, 1200, 30):
    for gy in range(0, 1500, 30):
        d.ellipse([gx*S-S, gy*S-S, gx*S+S, gy*S+S], fill=(255, 255, 255, 30))
try:
    mono = ImageFont.truetype("consola.ttf", 15 * S)
except OSError:
    mono = ImageFont.load_default()
for cx in list(range(40, 200, 26)) + list(range(1000, 1170, 26)):
    y = random.randint(1000, 1400)
    for k in range(random.randint(4, 12)):
        d.text((cx*S, (y+k*20)*S), random.choice("01"), font=mono, fill=(255, 255, 255, random.randint(25, 70)))

shield = [(600,170),(990,285),(990,700),(935,915),(600,1270),(265,915),(210,700),(210,285)]
sh = [sc(p) for p in shield]
mask = Image.new("L", (W, H), 0); ImageDraw.Draw(mask).polygon(sh, fill=255)
mesh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); md = ImageDraw.Draw(mesh)
r = 46 * S; hh = math.sqrt(3) * r
for row in range(-2, 30):
    for col in range(-2, 30):
        cx = col * 1.5 * r; cy = row * hh + (hh / 2 if col % 2 else 0)
        pts = [(cx + r*math.cos(math.radians(60*i)), cy + r*math.sin(math.radians(60*i))) for i in range(6)]
        md.polygon(pts, outline=(255, 255, 255, 48))
clip = Image.new("RGBA", (W, H), (0, 0, 0, 0)); clip.paste(mesh, (0, 0), mask)
img = Image.alpha_composite(img, clip)

cx0, cy0 = 600, 830
donors = [(95,380),(70,640),(95,900),(130,1130)]
ngos = [(1105,380),(1130,640),(1105,900),(1070,1130)]
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
lines = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lines)
def dashed(dr, a, b, dash=14, gap=10, w=2, fill=(255, 255, 255, 200)):
    L = math.dist(a, b); n = int(L / (dash + gap))
    for i in range(n + 1):
        t0 = i*(dash+gap)/L; t1 = min(1, (i*(dash+gap)+dash)/L)
        p0 = (a[0]+(b[0]-a[0])*t0, a[1]+(b[1]-a[1])*t0)
        p1 = (a[0]+(b[0]-a[0])*t1, a[1]+(b[1]-a[1])*t1)
        dr.line([sc(p0), sc(p1)], fill=fill, width=w*S)
for p in donors:
    dashed(ld, p, (cx0-105, cy0+10)); dashed(gd, p, (cx0-105, cy0+10), w=6, fill=(255,255,255,70))
for p in ngos:
    dashed(ld, (cx0+105, cy0+10), p); dashed(gd, (cx0+105, cy0+10), p, w=6, fill=(255,255,255,70))
glow = glow.filter(ImageFilter.GaussianBlur(8 * S))
img = Image.alpha_composite(img, glow); img = Image.alpha_composite(img, lines)
d = ImageDraw.Draw(img)

d.line(sh + [sh[0]], fill=(255,255,255,255), width=5*S, joint="curve")
inner = [((x-600)*0.94+600, (y-720)*0.94+720) for x, y in shield]
d.line([sc(p) for p in inner] + [sc(inner[0])], fill=(255,255,255,110), width=2*S, joint="curve")

def node_circle(p, rr=22):
    x, y = sc(p); R = rr * S
    d.ellipse([x-R, y-R, x+R, y+R], fill=(0,0,0,255), outline=(255,255,255,255), width=3*S)
    d.ellipse([x-6*S, y-6*S, x+6*S, y+6*S], fill=(255,255,255,255))
def node_hex(p, rr=26):
    x, y = sc(p); R = rr * S
    pts = [(x+R*math.cos(math.radians(60*i+30)), y+R*math.sin(math.radians(60*i+30))) for i in range(6)]
    d.polygon(pts, fill=(0,0,0,255), outline=(255,255,255,255), width=3*S)
    d.polygon([(x+9*S*math.cos(math.radians(60*i+30)), y+9*S*math.sin(math.radians(60*i+30))) for i in range(6)], fill=(255,255,255,255))
for p in donors: node_circle(p)
for p in ngos: node_hex(p)

def iso(x, y, z): return (cx0+(x-y)*0.866*105, cy0+(x+y)*0.5*105-z*105)
off_x = cx0 - iso(0.5,0.5,0.5)[0]; off_y = cy0 - iso(0.5,0.5,0.5)[1]
def A(x, y, z):
    p = iso(x, y, z); return ((p[0]+off_x)*S, (p[1]+off_y)*S)
faces = {
    "top":   [A(0,0,1), A(1,0,1), A(1,1,1), A(0,1,1)],
    "left":  [A(0,1,1), A(1,1,1), A(1,1,0), A(0,1,0)],
    "right": [A(1,0,1), A(1,1,1), A(1,1,0), A(1,0,0)],
}
d.polygon(faces["left"], fill=(0,0,0,255))
d.polygon(faces["right"], fill=(255,255,255,235))
d.polygon(faces["top"], fill=(0,0,0,255))
for f in faces.values(): d.line(f + [f[0]], fill=(255,255,255,255), width=4*S, joint="curve")
for t in (0.33, 0.66):
    d.line([A(0,1,1-t), A(1,1,1-t)], fill=(255,255,255,200), width=3*S)
    d.line([A(1,0,1-t), A(1,1,1-t)], fill=(0,0,0,255), width=3*S)
for t in (0.25, 0.5, 0.75):
    d.line([A(t,0,1), A(t,1,1)], fill=(255,255,255,120), width=2*S)

lx, ly = 600*S, 500*S; bw, bh = 170*S, 130*S
d.arc([lx-62*S, ly-150*S, lx+62*S, ly-10*S], 180, 360, fill=(255,255,255,255), width=14*S)
d.line([(lx-62*S, ly-80*S), (lx-62*S, ly-2*S)], fill=(255,255,255,255), width=14*S)
d.line([(lx+62*S, ly-80*S), (lx+62*S, ly-2*S)], fill=(255,255,255,255), width=14*S)
d.rounded_rectangle([lx-bw/2, ly-4*S, lx+bw/2, ly-4*S+bh], radius=18*S, fill=(255,255,255,255))
kx, ky = lx, ly + 55*S
d.ellipse([kx-14*S, ky-14*S, kx+14*S, ky+14*S], fill=(0,0,0,255))
d.polygon([(kx-8*S, ky+6*S), (kx+8*S, ky+6*S), (kx+12*S, ky+46*S), (kx-12*S, ky+46*S)], fill=(0,0,0,255))

for (x, y, sx, sy) in [(40,40,1,1),(1160,40,-1,1),(40,1460,1,-1),(1160,1460,-1,-1)]:
    d.line([(x*S, (y+70*sy)*S), (x*S, y*S), ((x+70*sx)*S, y*S)], fill=(255,255,255,255), width=4*S)
for i in range(41):
    x = 300 + i*15; hgt = 18 if i % 5 == 0 else 9
    d.line([(x*S, 1400*S), (x*S, (1400+hgt)*S)], fill=(255,255,255,150), width=2*S)

OUT.parent.mkdir(parents=True, exist_ok=True)
img.convert("RGB").resize((1200, 1500), Image.LANCZOS).save(OUT, optimize=True)
print("Saved", OUT)
