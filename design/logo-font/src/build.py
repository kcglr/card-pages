"""Build the Pullfolio font logos (variant 4): logo-4x.svg, icon-4x.svg, compare.png.

The wordmark is set in Bricolage Grotesque 800 (opsz 96, wdth 100), the site's
heading font, with the site's -0.03em tracking. An <img> cannot load web fonts,
so the letters are converted to outlines: the variable font is subset to the
glyphs of "Pullfolio", instanced with fontTools.varLib.instancer, shaped with
HarfBuzz (for kerning), and the glyphs are penned into skia-pathops paths. The
outline, shadow and label shapes are boolean operations on those paths, so
every SVG is a handful of plain filled <path>s with no strokes or filters.

compare.png is drawn by this script too: a small rasteriser reads the written
SVG files, fills their paths at 6x and box-filters them down, which is close to
what a browser does. The pixel logo in use comes from design/logo-pixel/.

Usage (Windows, from the project root):

  set PIP_USER=0
  py -3.11 -m pip install --target %TEMP%\\pullfolio-pylib fonttools skia-pathops uharfbuzz
  .venv\\Scripts\\python.exe design\\logo-font\\src\\build.py

The packages must match the venv's Python (3.11); uharfbuzz is optional (without
it the word is set without kerning). Options:
  --pylib DIR   where the packages above are (default %TEMP%\\pullfolio-pylib,
                or the PULLFOLIO_PYLIB environment variable)
  --font FILE   the variable font (default %TEMP%\\pullfolio-font\\...ttf; it is
                downloaded there from google/fonts at a pinned commit if missing)

Nothing is downloaded into the project, and the font is not kept in it.
"""
import argparse
import hashlib
import io
import math
import os
import re
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
PIXEL_DIR = os.path.join(os.path.dirname(OUT), "logo-pixel")

FONT_COMMIT = "6ce172f74aa355ea43eb964fa4a91570a4d3064d"
FONT_FILE = "BricolageGrotesque[opsz,wdth,wght].ttf"
FONT_URL = ("https://raw.githubusercontent.com/google/fonts/" + FONT_COMMIT +
            "/ofl/bricolagegrotesque/BricolageGrotesque%5Bopsz%2Cwdth%2Cwght%5D.ttf")
FONT_BLOB = "9a4ca271ff84357bb8f8830ce71b85ea3571f731"  # git blob id of that file
AXES = {"wght": 800, "opsz": 96, "wdth": 100}
TRACKING = -0.03  # em, as the site's headings
TEXT = "Pullfolio"

INK = "#1f1a16"
CREAM = "#fbf7ef"
RED = "#c8302a"
LIGHT_BG = "#eee5d3"   # theme.css :root --bg
DARK_BG = "#1b1714"    # theme.css dark --bg
DESK_DOT = {LIGHT_BG: (74, 52, 30, .14), DARK_BG: (255, 238, 215, .06)}

H = 56  # logo viewBox height = CSS px at header size


# ---- setup ------------------------------------------------------------------
def parse_args():
    tmp = tempfile.gettempdir()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pylib", default=os.environ.get("PULLFOLIO_PYLIB", os.path.join(tmp, "pullfolio-pylib")))
    ap.add_argument("--font", default=os.path.join(tmp, "pullfolio-font", FONT_FILE))
    return ap.parse_args()


def git_blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def load_font_bytes(path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"downloading {FONT_URL}\n  -> {path}")
        with urllib.request.urlopen(FONT_URL) as r:
            data = r.read()
        if git_blob_id(data) != FONT_BLOB:
            sys.exit("downloaded font does not match the pinned google/fonts file")
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        data = f.read()
    if git_blob_id(data) != FONT_BLOB:
        print(f"note: {path} is not the pinned google/fonts file; outlines may differ")
    return data


ARGS = parse_args()
sys.dont_write_bytecode = True  # no __pycache__ next to design/logo-pixel/src/pix.py
if os.path.isdir(ARGS.pylib):
    sys.path.insert(0, ARGS.pylib)
sys.path.insert(0, os.path.join(PIXEL_DIR, "src"))

import pathops  # noqa: E402
from fontTools.pens.basePen import BasePen  # noqa: E402
from fontTools.pens.svgPathPen import SVGPathPen  # noqa: E402
from fontTools.pens.transformPen import TransformPen  # noqa: E402
from fontTools.subset import Options, Subsetter  # noqa: E402
from fontTools.svgLib.path import parse_path  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402
from fontTools.varLib import instancer  # noqa: E402
from PIL import Image, ImageChops, ImageDraw, ImageFont  # noqa: E402
from pix import normalize, runs, svg_to_grid  # noqa: E402  (design/logo-pixel/src)

UNION = pathops.PathOp.UNION
DIFF = pathops.PathOp.DIFFERENCE
MITER = pathops.LineJoin.MITER_JOIN
BUTT = pathops.LineCap.BUTT_CAP


# ---- font -------------------------------------------------------------------
def load_font(data):
    """Subset to the glyphs we draw, then pin the variable font at 800 / opsz 96."""
    font = TTFont(io.BytesIO(data))
    opts = Options()
    opts.layout_features = ["kern"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = False
    sub = Subsetter(opts)
    sub.populate(text=TEXT)
    sub.subset(font)
    font = instancer.instantiateVariableFont(font, AXES)
    buf = io.BytesIO()
    font.save(buf)
    buf.seek(0)
    return TTFont(buf), buf.getvalue()


def shape(font, data, text):
    """[(glyph name, advance)] in font units, kerning applied, plus CSS tracking."""
    order = font.getGlyphOrder()
    upm = font["head"].unitsPerEm
    try:
        import uharfbuzz as hb
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        # A browser drops optional ligatures once letter-spacing is set.
        hb.shape(hb.Font(hb.Face(data)), buf, {"liga": False})
        out = [(order[i.codepoint], p.x_advance) for i, p in zip(buf.glyph_infos, buf.glyph_positions)]
    except ImportError:
        print("note: uharfbuzz not found, setting the word without kerning")
        cmap = font.getBestCmap()
        out = [(cmap[ord(c)], font["hmtx"][cmap[ord(c)]][0]) for c in text]
    return [(g, adv + TRACKING * upm) for g, adv in out]


# ---- path helpers -------------------------------------------------------------
def union(*paths):
    b = pathops.OpBuilder(fix_winding=True, keep_starting_points=False)
    for p in paths:
        b.add(p, UNION)
    return b.resolve()


def minus(a, b):
    return pathops.op(a, b, DIFF, fix_winding=True, keep_starting_points=False)


def moved(p, dx, dy):
    return p.transform(1, 0, 0, 1, dx, dy)


def poly(pts):
    p = pathops.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    return p


def rect(x, y, w, h):
    return poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])


def notched(x, y, w, h, n):
    """Rectangle with an n x n square left out of each corner (the pixel frame)."""
    return poly([(x + n, y), (x + w - n, y), (x + w - n, y + n), (x + w, y + n),
                 (x + w, y + h - n), (x + w - n, y + h - n), (x + w - n, y + h),
                 (x + n, y + h), (x + n, y + h - n), (x, y + h - n), (x, y + n), (x + n, y + n)])


def band(p, r, limit=2.0):
    q = pathops.Path(p)
    q.stroke(2 * r, BUTT, MITER, limit)
    return q


def dilate(p, r):
    return union(p, band(p, r))


def contours(p):
    return [c for c in p.contours]


def solid(p):
    """Drop the counters: keep the contours wound like the biggest one."""
    q = pathops.Path(p)
    q.simplify(fix_winding=True, keep_starting_points=False)
    cs = contours(q)
    if not cs:
        return p
    outer = max(cs, key=lambda c: c.area).clockwise
    return union(*[c for c in cs if c.clockwise == outer])


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _split(pts, t):
    """de Casteljau: one Bezier (2-4 points) -> two at t."""
    left, right, cur = [pts[0]], [pts[-1]], list(pts)
    while len(cur) > 1:
        cur = [_lerp(cur[i], cur[i + 1], t) for i in range(len(cur) - 1)]
        left.append(cur[0])
        right.append(cur[-1])
    return left, right[::-1]


def _turns(pts, v):
    """Parameters in (0, 1) where the Bezier's tangent is parallel to v."""
    cr = [(pts[i + 1][0] - pts[i][0]) * v[1] - (pts[i + 1][1] - pts[i][1]) * v[0] for i in range(len(pts) - 1)]
    if len(cr) == 2:                                   # quadratic: linear in t
        a, b = cr
        ts = [a / (a - b)] if a != b else []
    elif len(cr) == 3:                                 # cubic: quadratic in t
        a, b, c = cr
        qa, qb, qc = a - 2 * b + c, 2 * (b - a), a
        if abs(qa) < 1e-12:
            ts = [-qc / qb] if qb else []
        else:
            disc = qb * qb - 4 * qa * qc
            ts = [] if disc < 0 else [(-qb + s * math.sqrt(disc)) / (2 * qa) for s in (1, -1)]
    else:
        ts = []
    return sorted(t for t in ts if 1e-6 < t < 1 - 1e-6)


def _segments(p):
    """Every edge of p as a Bezier point list (line = 2 points)."""
    out = []
    for c in contours(p):
        start = cur = None
        for verb, pts in c.segments:
            if verb == "moveTo":
                start = cur = pts[0]
            elif verb == "lineTo":
                out.append([cur, pts[0]])
                cur = pts[0]
            elif verb == "qCurveTo":
                for a, b in pathops.decompose_quadratic_segment((cur,) + tuple(pts)):
                    out.append([cur, a, b])
                    cur = b
            elif verb == "curveTo":
                out.append([cur] + list(pts))
                cur = pts[-1]
            elif verb == "closePath" and cur != start:
                out.append([cur, start])
    return out


def sweep(p, dx, dy):
    """The area p covers while sliding by (dx, dy): a solid extrusion. Each edge,
    split where its tangent is parallel to the slide, sweeps a simple band
    (edge, slide, edge moved back, slide back); p, p moved and the bands union
    to the exact result."""
    parts = [p, moved(p, dx, dy)]
    v = (dx, dy)
    for seg in _segments(p):
        pieces, rest, t0 = [], seg, 0.0
        for t in _turns(seg, v):
            a, rest = _split(rest, (t - t0) / (1 - t0))
            pieces.append(a)
            t0 = t
        pieces.append(rest)
        for pc in pieces:
            q = pathops.Path()
            q.moveTo(*pc[0])
            mv = [(x + dx, y + dy) for x, y in pc]
            if len(pc) == 2:
                q.lineTo(*pc[1])
                q.lineTo(*mv[1])
                q.lineTo(*mv[0])
            elif len(pc) == 3:
                q.quadTo(*pc[1], *pc[2])
                q.lineTo(*mv[2])
                q.quadTo(*mv[1], *mv[0])
            else:
                q.cubicTo(*pc[1], *pc[2], *pc[3])
                q.lineTo(*mv[3])
                q.cubicTo(*mv[2], *mv[1], *mv[0])
            q.close()
            parts.append(q)
    return union(*parts)


def bounds(p):
    return p.bounds  # (xmin, ymin, xmax, ymax)


# ---- the wordmark --------------------------------------------------------------
class Word:
    """'Pullfolio' as paths in CSS px: x from the P's left edge, baseline at y=0."""

    def __init__(self, font, data, size):
        self.size = size
        k = size / font["head"].unitsPerEm
        gs = font.getGlyphSet()
        self.glyphs = []
        x = 0.0
        for name, adv in shape(font, data, TEXT):
            p = pathops.Path()
            gs[name].draw(TransformPen(p.getPen(glyphSet=gs), (k, 0, 0, -k, x * k, 0)))
            self.glyphs.append((name, union(p)))
            x += adv
        x0 = bounds(self.glyphs[0][1])[0]
        self.glyphs = [(n, moved(p, -x0, 0)) for n, p in self.glyphs]
        self.path = union(*[p for _, p in self.glyphs])
        os2 = font["OS/2"]
        self.xh = os2.sxHeight * k
        self.cap = os2.sCapHeight * k
        b = bounds(self.path)
        self.w, self.top, self.bottom = b[2] - b[0], b[1], b[3]

    def split_dot(self):
        """(word without the i's dot, the dot)."""
        dot = None
        rest = []
        for name, p in self.glyphs:
            if name == "i" and dot is None:
                cs = sorted(contours(p), key=lambda c: bounds(c)[1])
                dot = cs[0]
                rest.append(union(*cs[1:]))
            else:
                rest.append(p)
        return union(*rest), dot


def sticker(word_path, t, s):
    """Cream letters, a red extrusion down-right by s, one ink outline t around it all.
    Counters stay ink, as in the pixel logo."""
    body = solid(word_path)
    sil = solid(sweep(dilate(body, t), s, s))
    return [(sil, INK, 1), (minus(sweep(body, s, s), body), RED, 1), (word_path, CREAM, 1)]


# ---- logos and icons --------------------------------------------------------------
class Art:
    def __init__(self, name, w, h, layers, px=None):
        self.name, self.w, self.h, self.layers = name, w, h, layers
        self.px = px  # CSS px size this viewBox is drawn at (width attr)


def place(layers, dx, dy):
    return [(moved(p, dx, dy), c, o, *rest) for p, c, o, *rest in layers]


def logo_label(font, data):
    """4a: the binder's name label. Notched 4px ink frame, cream, hard shadow,
    ink wordmark with a red i dot."""
    fr, sh = 4, 4
    word = Word(font, data, 44)
    pad = 12
    w = fr + pad + word.w + pad + fr
    total = math.ceil((w + sh) / 4) * 4          # whole px at 56, 42 and 28
    w = total - sh
    lh = H - sh
    frame = notched(0, 0, w, lh, fr)
    inner = rect(fr, fr, w - 2 * fr, lh - 2 * fr)
    base = round(lh / 2 + word.cap / 2)          # cap height centred in the label
    x = (w - word.w) / 2
    rest, dot = word.split_dot()
    layers = [
        (moved(frame, sh, sh), "#000000", .55, "crisp"),
        (frame, INK, 1, "crisp"),
        (inner, CREAM, 1, "crisp"),
        (moved(rest, x, base), INK, 1),
        (moved(dot, x, base), RED, 1),
    ]
    return Art("4a", total, H, layers)


def sticker_word(font, data, xh, t=4, s=4):
    """Sticker wordmark sized by its x-height, centred in 0..56 with the baseline
    on a whole pixel and its left edge at x=0. Returns (layers, width, (top, bottom))."""
    word = Word(font, data, xh / .528)
    layers = sticker(word.path, t, s)
    b = bounds(layers[0][0])
    # centre the silhouette in 0..56, baseline on a whole pixel
    top, bottom = b[1], b[3]
    base = math.floor((H - bottom - top) / 2 + .5)
    base = min(base, math.floor(H - bottom))
    base = max(base, math.ceil(-top))
    layers = place(layers, -b[0], base)
    return layers, b[2] - b[0], (top + base, bottom + base)


def logo_sticker(font, data):
    """4b: plain wordmark, cream with an ink outline and a red offset shadow."""
    layers, w, (top, bottom) = sticker_word(font, data, 31)
    total = math.ceil(w / 4) * 4
    layers = place(layers, (total - w) / 2, 0)
    assert top >= -.05 and bottom <= H + .05, (top, bottom)
    return Art("4b", total, H, layers)


def pixel_icon():
    """The pixel card from the logo in use (design/logo-pixel/icon-2.svg)."""
    with open(os.path.join(PIXEL_DIR, "icon-2.svg"), encoding="utf-8") as f:
        grid, _, _ = svg_to_grid(f.read())
    return normalize(grid)


def grid_layers(grid, w, h, unit, dx=0, dy=0):
    """Pixel grid -> one path per colour, merged runs, as crisp layers."""
    by = {}
    for x, y, rw, rh, c in runs(grid, w, h):
        by.setdefault(c, []).append(rect(dx + x * unit, dy + y * unit, rw * unit, rh * unit))
    return [(union(*ps), c, 1, "crisp") for c, ps in by.items()]


def logo_card(font, data):
    """4c: the pixel card from the current logo next to the sticker wordmark."""
    g, gw, gh = pixel_icon()
    unit = H // gh                                # 4px per pixel at 56px
    icon = grid_layers(g, gw, gh, unit)
    gap = 2 * unit
    layers, w, (top, bottom) = sticker_word(font, data, 29)
    x = gw * unit + gap
    total = math.ceil((x + w) / 4) * 4
    return Art("4c", total, H, icon + place(layers, x + (total - x - w) / 2, 0))


def monogram(font, data, cap):
    """The 'P' with its cap height `cap` (32-unit favicon grid), top-left at 0,0.
    Even cap heights and even offsets keep its flat edges on whole px at 16."""
    p = Word(font, data, cap / .66).glyphs[0][1]
    b = bounds(p)
    return moved(p, -b[0], -b[1]), b[2] - b[0]


def even(v):
    return 2 * round(v / 2)


def icon_label(font, data):
    """4a favicon: an ink 'P' on the little notched label."""
    S, fr, sh, cap = 32, 2, 2, 22
    p, pw = monogram(font, data, cap)
    w = S - sh
    layers = [
        (notched(sh, sh, w, w, fr), "#000000", .55, "crisp"),
        (notched(0, 0, w, w, fr), INK, 1, "crisp"),
        (rect(fr, fr, w - 2 * fr, w - 2 * fr), CREAM, 1, "crisp"),
        (moved(p, even((w - pw) / 2), (w - cap) / 2), INK, 1),
    ]
    return Art("4a", S, S, layers)


def icon_sticker(font, data):
    """4b favicon: the sticker 'P' (1px outline and shadow at 16px)."""
    S, t, s, cap = 32, 2, 2, 22
    p, pw = monogram(font, data, cap)
    layers = sticker(p, t, s)
    x = even((S - (pw + 2 * t + s)) / 2) + t
    y = (S - (cap + 2 * t + s)) / 2 + t
    return Art("4b", S, S, place(layers, x, y))


def icon_card():
    """4c favicon: the pixel card, as the favicon in use."""
    g, gw, gh = pixel_icon()
    side = 16
    ox, oy = (side - gw) // 2, (side - gh) // 2
    return Art("4c", side, side, grid_layers(g, gw, gh, 1, ox, oy), px=32)


# ---- SVG -------------------------------------------------------------------------
def num(v):
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def path_d(p):
    pen = SVGPathPen(None, ntos=num)
    p.draw(pen)
    return pen.getCommands()


def to_svg(art):
    px = art.px or art.w
    py = art.h * px / art.w
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {num(art.w)} {num(art.h)}" '
           f'width="{num(px)}" height="{num(py)}" role="img">', "<title>Pullfolio</title>"]
    crisp = False
    for p, c, o, *flags in art.layers:
        want = "crisp" in flags
        if want != crisp:
            out.append('<g shape-rendering="crispEdges">' if want else "</g>")
            crisp = want
        op = f' fill-opacity="{o:g}"'.replace('"0.', '".') if o < 1 else ""
        out.append(f'<path fill="{c}"{op} d="{path_d(p)}"/>')
    if crisp:
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


# ---- raster preview ------------------------------------------------------------
class FlattenPen(BasePen):
    def __init__(self, k):
        super().__init__(None)
        self.k, self.polys, self.cur = k, [], []

    def _pt(self, p):
        return (p[0] * self.k, p[1] * self.k)

    def _moveTo(self, p):
        self.cur = [self._pt(p)]

    def _lineTo(self, p):
        self.cur.append(self._pt(p))

    def _qCurveToOne(self, p1, p2):
        p0 = self._getCurrentPoint()
        for i in range(1, 13):
            t = i / 12
            a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
            self.cur.append(self._pt((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1])))

    def _curveToOne(self, p1, p2, p3):
        p0 = self._getCurrentPoint()
        for i in range(1, 17):
            t = i / 16
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
            self.cur.append(self._pt((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                                      a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1])))

    def _closePath(self):
        if len(self.cur) > 2:
            self.polys.append(self.cur)
        self.cur = []

    _endPath = _closePath


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def render(svg, height, ss=6):
    """Draw one of our SVG files at `height` CSS px (1 image px = 1 CSS px) on
    transparent. It reads the written file, so the preview shows what ships."""
    w, h = map(float, re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
    k = height / h
    W, Hh = round(w * k), round(h * k)
    img = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    for m in re.finditer(r'<path fill="(#[0-9a-f]{6})"(?: fill-opacity="([\d.]+)")? d="([^"]+)"/>', svg):
        c, o = m.group(1), float(m.group(2) or 1)
        pen = FlattenPen(k * ss)
        parse_path(m.group(3), pen)
        mask = Image.new("1", (W * ss, Hh * ss), 0)
        for poly_ in pen.polys:   # paths are simplified, so even-odd == non-zero
            one = Image.new("1", mask.size, 0)
            ImageDraw.Draw(one).polygon(poly_, fill=1)
            mask = ImageChops.logical_xor(mask, one)
        alpha = mask.convert("L").reduce(ss)
        if o < 1:
            alpha = alpha.point(lambda v: round(v * o))
        layer = Image.new("RGBA", (W, Hh), hex2rgb(c) + (0,))
        layer.putalpha(alpha)
        img = Image.alpha_composite(img, layer)
    return img


def render_grid(grid, w, h, scale):
    im = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for (x, y), c in grid.items():
        d.rectangle([x * scale, y * scale, (x + 1) * scale - 1, (y + 1) * scale - 1], fill=hex2rgb(c))
    return im


def page_bg(color, w, h, scale=1):
    """The page background with its dot grid (22px, as body in theme.css)."""
    ss = 4
    im = Image.new("RGB", (w * ss, h * ss), hex2rgb(color))
    r, g, b, a = DESK_DOT[color]
    dot = Image.new("RGBA", im.size, (r, g, b, 0))
    d = ImageDraw.Draw(dot)
    step, rad = 22 * scale * ss, 1.35 * scale * ss
    for y in range(0, h * ss + step, step):
        for x in range(0, w * ss + step, step):
            d.ellipse([x + step / 2 - rad, y + step / 2 - rad, x + step / 2 + rad, y + step / 2 + rad],
                      fill=(r, g, b, round(255 * a)))
    im = Image.alpha_composite(im.convert("RGBA"), dot).convert("RGB")
    return im.resize((w, h), Image.BOX)


def font_ui(sz):
    for f in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(f, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def compare(rows, path):
    """rows: [(title, {56: img, 42: img, '2x': img}, {16: img, 32: img})]"""
    F_H, F_L = font_ui(17), font_ui(12)
    PAD, GAP = 20, 24
    lw = max(r[1][56].width for r in rows)
    pw = PAD + lw + GAP + max(r[1][42].width for r in rows) + GAP + 16 + 14 + 32 + PAD
    zw = max(r[1]["2x"].width for r in rows)
    pw = max(pw, PAD + zw + PAD)
    ph1 = PAD + 56 + PAD
    ph2 = PAD + max(r[1]["2x"].height for r in rows) + PAD
    sheet_w = PAD + 2 * pw + PAD + PAD
    head = 62
    block = 30 + ph1 + 18 + ph2 + 26
    sheet = Image.new("RGB", (sheet_w, head + block * len(rows)), (92, 86, 80))
    d = ImageDraw.Draw(sheet)
    d.text((PAD, 14), "Pullfolio font logo (variant 4) vs the pixel logo in use (2)", font=F_H, fill=(251, 247, 239))
    d.text((PAD, 37), "Top: 1 image px = 1 CSS px - header 56 px, phone header 42 px, favicons 16 and 32 px.   "
           "Below: the 56 px header on a 2x (retina) screen.", font=F_L, fill=(220, 210, 196))
    y = head
    for title, logos, favs in rows:
        d.text((PAD, y + 6), title, font=F_H, fill=(255, 212, 59))
        yy = y + 30
        for i, bg in enumerate((LIGHT_BG, DARK_BG)):
            x0 = PAD + i * (pw + PAD)
            p1 = page_bg(bg, pw, ph1)
            p1.paste(logos[56], (PAD, PAD), logos[56])
            x = PAD + lw + GAP
            im = logos[42]
            p1.paste(im, (x, PAD + 56 - 42), im)
            x += max(r[1][42].width for r in rows) + GAP
            for s in (16, 32):
                im = favs[s]
                p1.paste(im, (x, PAD + (56 - s) // 2), im)
                x += s + 14
            sheet.paste(p1, (x0, yy))
            d.text((x0, yy + ph1 + 3), ("light " + LIGHT_BG if i == 0 else "dark " + DARK_BG) +
                   "  -  56 px | 42 px | favicon 16 + 32", font=F_L, fill=(220, 210, 196))
            p2 = page_bg(bg, pw, ph2, 2)
            im = logos["2x"]
            p2.paste(im, (PAD, PAD), im)
            sheet.paste(p2, (x0, yy + ph1 + 18))
        y += block
    sheet.save(path, optimize=True)
    return sheet.size


# ---- main ------------------------------------------------------------------------
def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    font, data = load_font(load_font_bytes(ARGS.font))
    logos = [logo_label(font, data), logo_sticker(font, data), logo_card(font, data)]
    icons = [icon_label(font, data), icon_sticker(font, data), icon_card()]
    names = {"4a": "4a. Name label", "4b": "4b. Sticker wordmark", "4c": "4c. Pixel card + wordmark"}
    rows = []
    # the logo in use, for reference
    with open(os.path.join(PIXEL_DIR, "logo-2.svg"), encoding="utf-8") as f:
        g2, w2, h2 = svg_to_grid(f.read())
    with open(os.path.join(PIXEL_DIR, "icon-2.svg"), encoding="utf-8") as f:
        i2, iw2, ih2 = svg_to_grid(f.read())
    rows.append((f"2. Pixel logo in use   logo-2.svg  -> {w2 * 4}x56",
                 {56: render_grid(g2, w2, h2, 4), 42: render_grid(g2, w2, h2, 3), "2x": render_grid(g2, w2, h2, 8)},
                 {16: render_grid(i2, iw2, ih2, 1), 32: render_grid(i2, iw2, ih2, 2)}))
    for lg, ic in zip(logos, icons):
        lp = os.path.join(OUT, f"logo-{lg.name}.svg")
        ip = os.path.join(OUT, f"icon-{ic.name}.svg")
        ls, is_ = to_svg(lg), to_svg(ic)
        write(lp, ls)
        write(ip, is_)
        print(f"logo-{lg.name}.svg  {num(lg.w)}x{lg.h} at 56px, {num(lg.w * .75)}x42, {os.path.getsize(lp)} B;  "
              f"icon-{ic.name}.svg {os.path.getsize(ip)} B")
        rows.append((f"{names[lg.name]}   logo-{lg.name}.svg  -> {num(lg.w)}x56",
                     {56: render(ls, 56), 42: render(ls, 42), "2x": render(ls, 112)},
                     {16: render(is_, 16), 32: render(is_, 32)}))
    cp = os.path.join(OUT, "compare.png")
    print(cp, compare(rows, cp))


if __name__ == "__main__":
    main()
