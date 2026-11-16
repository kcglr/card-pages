"""Build the Pullfolio pixel logos: logo-N.svg, icon-N.svg, compare.png."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from PIL import Image, ImageDraw, ImageFont
from pix import (INK, CREAM, YELLOW, RED, LIGHT_BG, DARK_BG, compose, normalize,
                 paint, paint_band, holes, to_svg, svg_to_grid, render, hex2rgb)
from glyphs import X6, word

OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIEW = os.path.join(HERE, "preview")
os.makedirs(OUT, exist_ok=True)
os.makedirs(PREVIEW, exist_ok=True)

GOLD = "#e9a91c"      # yellow in shadow (card text bar)
RED_DEEP = "#8f2420"  # extrusion under red surfaces
CHAR = "#3c3c3a"      # binder charcoal
SCALE = 4             # CSS px per grid unit in the top bar


# ---- icons (fill layer; outline + extrusion added by compose) ----------------
def from_rows(rows, pal):
    return {(x, y): pal[ch] for y, r in enumerate(rows) for x, ch in enumerate(r) if ch != "."}


def card(frame, window, shine, bar):
    """9x11 trading card: frame, art window with a 4-point shine, text bar."""
    return from_rows([
        "fffffffff",
        "fwwwwwwwf",
        "fwwwswwwf",
        "fwwssswwf",
        "fwssssswf",
        "fwwssswwf",
        "fwwwswwwf",
        "fwwwwwwwf",
        "fffffffff",
        "fbbbbbfff",
        "fffffffff",
    ], {"f": frame, "w": window, "s": shine, "b": bar})


def pull(frame, window, shine, pack, sheen):
    """The 'pull': a card rising out of a crimped foil pack."""
    return from_rows([
        ".fffffffff.",
        ".fwwwwwwwf.",
        ".fwwwswwwf.",
        ".fwwssswwf.",
        ".fwssssswf.",
        ".fwwssswwf.",
        ".fwwwswwwf.",
        "pfpwpwpwpfp",
        "phppppppppp",
        "pphpppppppp",
        "ppppppppppp",
    ], {"f": frame, "w": window, "s": shine, "p": pack, "h": sheen})


# ---- variants ---------------------------------------------------------------
cells, offs = word(X6, gap=2)
# The f crossbar nubs are only 2px tall; on ink letters a highlight on their top
# row leaves a 1px ink sliver that reads as a stray dot, so keep them plain.
fx = offs["Pullfolio".index("f")]
F_NUBS = {(fx + dx, 3) for dx in (0, 1, 4, 5)}


def band_except(base, hi, skip):
    out = paint_band(cells, base, hi)
    for p in skip:
        out[p] = base
    return out


VARIANTS = [
    dict(
        n=1, name="Sticker yellow",
        word=paint_band(cells, YELLOW, CREAM),
        icon=pull(YELLOW, INK, CREAM, RED, CREAM),
        outline=INK, shadow=RED, shadow_for={RED: RED_DEEP},
    ),
    dict(
        n=2, name="Cream label",
        word=paint(cells, CREAM),
        icon=card(YELLOW, RED, CREAM, GOLD),
        outline=INK, shadow=RED, shadow_for={},
    ),
    dict(
        n=3, name="Ink + gold",
        word=band_except(INK, YELLOW, F_NUBS),
        icon=card(INK, RED, YELLOW, YELLOW),
        outline=CREAM, shadow=RED, shadow_for={},
    ),
]

GAP = 2  # empty grid columns between icon and wordmark


def sealed(fill, v):
    """Compose, then plug any background pixel the outline encloses (a 1px
    speck between two letters would show the page colour through the outline)."""
    g = compose(fill, v["outline"], v["shadow"], "clean", shadow_for=v["shadow_for"])
    for p in holes(set(g)):
        g[p] = v["outline"]
    if CLOSE_SLITS:
        # 1px background slits between two outlines (under the narrow f stem)
        # read as cracks in the outline: close them.
        changed = True
        while changed:
            changed = False
            xs = [x for x, _ in g]
            ys = [y for _, y in g]
            for x in range(min(xs), max(xs) + 1):
                for y in range(min(ys), max(ys) + 1):
                    if (x, y) in g:
                        continue
                    if ((x - 1, y) in g and (x + 1, y) in g) or ((x, y - 1) in g and (x, y + 1) in g):
                        g[(x, y)] = v["outline"]
                        changed = True
    return normalize(g)


CLOSE_SLITS = "--open" not in sys.argv


def build(v):
    ig, iw, ih = sealed(v["icon"], v)
    wg, ww, wh = sealed(v["word"], v)
    oy = (ih - wh) // 2
    g = dict(ig)
    for (x, y), c in wg.items():
        g[(x + iw + GAP, y + oy)] = c
    lg, lw, lh = normalize(g)
    return (ig, iw, ih), (lg, lw, lh)


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


results = []
for v in VARIANTS:
    (ig, iw, ih), (lg, lw, lh) = build(v)
    logo_svg = to_svg(lg, lw, lh, "Pullfolio")
    # favicon: centre the icon in a 16x16 square
    side = 16
    ox, oy = (side - iw) // 2, (side - ih) // 2
    icon_svg = to_svg(ig, iw, ih, "Pullfolio", vw=side, vh=side, ox=ox, oy=oy)
    icon_svg = icon_svg.replace(f'width="{side * 4}" height="{side * 4}"', f'width="{side * 2}" height="{side * 2}"')
    lp = os.path.join(OUT, f"logo-{v['n']}.svg")
    ip = os.path.join(OUT, f"icon-{v['n']}.svg")
    write(lp, logo_svg)
    write(ip, icon_svg)
    # round-trip check: the SVG rects rebuild the exact pixel grid
    rg, rw, rh = svg_to_grid(logo_svg)
    assert (rw, rh) == (lw, lh) and rg == lg, "logo round trip failed"
    rg, rw, rh = svg_to_grid(icon_svg)
    assert rg == {(x + ox, y + oy): c for (x, y), c in ig.items()}, "icon round trip failed"
    fav = {(x + ox, y + oy): c for (x, y), c in ig.items()}
    results.append(dict(v=v, logo=(lg, lw, lh), fav=(fav, side, side),
                        sizes=(os.path.getsize(lp), os.path.getsize(ip)),
                        rects=(logo_svg.count("<rect"), icon_svg.count("<rect"))))
    print(f"logo-{v['n']}: viewBox 0 0 {lw} {lh}, {results[-1]['rects'][0]} rects, {results[-1]['sizes'][0]} B; "
          f"icon-{v['n']}: viewBox 0 0 {side} {side} (icon {iw}x{ih}), {results[-1]['rects'][1]} rects, {results[-1]['sizes'][1]} B")


# ---- compare sheet ----------------------------------------------------------
def font(sz):
    for f in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(f, sz)
        except OSError:
            pass
    return ImageFont.load_default()


F_H = font(18)
F_L = font(13)
PAD = 20
lw_max = max(r["logo"][1] for r in results)
lh = results[0]["logo"][2]


def panel(bg, w, h):
    return Image.new("RGB", (w, h), hex2rgb(bg))


real_w, real_h = lw_max * SCALE, lh * SCALE          # 1x top-bar size
zoom = SCALE * 3                                       # 3x zoom row
zoom_w, zoom_h = lw_max * zoom, lh * zoom
col_w = zoom_w + 2 * PAD
sheet_w = 2 * col_w + 3 * PAD
blocks = []

for r in results:
    v = r["v"]
    lg, lw, lh_ = r["logo"]
    fav, fs, _ = r["fav"]
    rows = []
    # row 1: real size + favicons, light | dark
    real = render(lg, lw, lh_, SCALE)
    z = render(lg, lw, lh_, zoom)
    f16 = render(fav, fs, fs, 1)
    f32 = render(fav, fs, fs, 2)
    cols = []
    for bg in (LIGHT_BG, DARK_BG):
        p_real = panel(bg, col_w, real_h + 2 * PAD)
        p_real.paste(real, (PAD, PAD), real)
        x = PAD + real.width + 40
        for im in (f16, f32):
            p_real.paste(im, (x, PAD + (real_h - im.height) // 2), im)
            x += im.width + 18
        p_zoom = panel(bg, col_w, zoom_h + 2 * PAD)
        p_zoom.paste(z, (PAD, PAD), z)
        cols.append((p_real, p_zoom))
    blocks.append((v, r, cols))

title_h = 60
block_h = 34 + (real_h + 2 * PAD) + 22 + (zoom_h + 2 * PAD) + PAD
sheet_h = title_h + block_h * len(blocks) + PAD
sheet = Image.new("RGB", (sheet_w, sheet_h), (92, 86, 80))
d = ImageDraw.Draw(sheet)
d.text((PAD, 16), "Pullfolio pixel logo  -  top bar = 4 CSS px per grid unit "
       f"({real_h} px tall), zoom = 3x, favicons at 16 and 32 px", font=F_H, fill=(251, 247, 239))
y = title_h
for v, r, cols in blocks:
    lg, lw, lh_ = r["logo"]
    d.text((PAD, y + 6), f"{v['n']}. {v['name']}   logo-{v['n']}.svg  viewBox 0 0 {lw} {lh_}  "
           f"-> {lw * SCALE}x{lh_ * SCALE} px", font=F_H, fill=(255, 212, 59))
    yy = y + 34
    for i, (p_real, p_zoom) in enumerate(cols):
        x = PAD + i * (col_w + PAD)
        sheet.paste(p_real, (x, yy))
        d.text((x, yy + p_real.height + 3), ("light #efe8dc" if i == 0 else "dark #1b1714") + "  -  3x zoom",
               font=F_L, fill=(220, 210, 196))
        sheet.paste(p_zoom, (x, yy + p_real.height + 22))
    y += block_h

cp = os.path.join(OUT, "compare.png")
sheet.save(cp, optimize=True)
print(cp, sheet.size)

# favicon-only check sheet (scratch): 16 and 32 px at 1:1 plus 8x
fs_rows = []
for r in results:
    fav, fs, _ = r["fav"]
    fs_rows.append(fav)
chk = Image.new("RGB", (40 + 3 * (16 + 32 + 128 + 60) * 2, 200), (92, 86, 80))
x = 20
for fav in fs_rows:
    for bg in (LIGHT_BG, DARK_BG):
        for s in (1, 2, 8):
            im = render(fav, 16, 16, s)
            p = panel(bg, im.width + 8, im.height + 8)
            p.paste(im, (4, 4), im)
            chk.paste(p, (x, 20))
            x += p.width + 6
        x += 10
chk.save(os.path.join(PREVIEW, "favicons.png"))
