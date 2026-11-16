"""Pixel-logo toolkit: bitmap glyphs -> layered grid -> SVG rects / PNG previews."""
from PIL import Image, ImageDraw

INK = "#1f1a16"
CREAM = "#fbf7ef"
YELLOW = "#ffd43b"
RED = "#c8302a"
LIGHT_BG = "#efe8dc"
DARK_BG = "#1b1714"

N8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]


def parse(rows, keymap=None):
    """Char map -> {(x,y): key}. '.' and ' ' are empty."""
    out = {}
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch not in ". ":
                out[(x, y)] = keymap.get(ch, ch) if keymap else ch
    return out


def dilate(cells):
    s = set(cells)
    for (x, y) in list(cells):
        for dx, dy in N8:
            s.add((x + dx, y + dy))
    return s


def shift(cells, dx, dy):
    return {(x + dx, y + dy) for (x, y) in cells}


def compose(fill, outline=INK, shadow=None, mode="clean", sdx=1, sdy=1, shadow_for=None):
    """fill: {(x,y): colour}. Returns {(x,y): colour} with outline + hard shadow.

    mode 'outer': ink outline hugs the fill, shadow is the outlined silhouette
                  offset by (sdx, sdy) (shows outside the outline).
    mode 'inner': shadow is the fill offset (an extrusion touching the fill),
                  then one ink outline wraps fill + extrusion.
    """
    F = set(fill)
    grid = {}
    if mode == "outer":
        D = dilate(F)
        if shadow:
            for p in shift(D, sdx, sdy) - D:
                grid[p] = shadow
        for p in D - F:
            grid[p] = outline
    else:
        S = (shift(F, sdx, sdy) - F) if shadow else set()
        if mode == "clean" and S:
            S = clean_shadow(F, S, sdx, sdy)
        body = F | S
        for p in dilate(body) - body:
            grid[p] = outline
        for (x, y) in S:
            src = fill[(x - sdx, y - sdy)]
            grid[(x, y)] = (shadow_for or {}).get(src, shadow)
    grid.update(fill)
    return grid


def components(F):
    """8-connected components of a cell set -> {cell: component id}."""
    comp = {}
    n = 0
    for c in F:
        if c in comp:
            continue
        stack = [c]
        comp[c] = n
        while stack:
            x, y = stack.pop()
            for dx, dy in N8:
                q = (x + dx, y + dy)
                if q in F and q not in comp:
                    comp[q] = n
                    stack.append(q)
        n += 1
    return comp


def holes(F):
    """Empty cells enclosed by F (not 4-connected to the outside)."""
    xs = [x for x, _ in F]
    ys = [y for _, y in F]
    x0, x1, y0, y1 = min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1
    outside = set()
    stack = [(x0, y0)]
    while stack:
        p = stack.pop()
        if p in outside or p in F:
            continue
        x, y = p
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            continue
        outside.add(p)
        stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)} - outside - F


def clean_shadow(F, S, sdx, sdy):
    """Drop extrusion cells that would fill a counter or bridge to another
    stroke group (next letter, i-dot), so 1px ink gaps survive."""
    comp = components(F)
    H = holes(F)
    keep = set()
    for (x, y) in S:
        if (x, y) in H:
            continue
        src = (x - sdx, y - sdy)
        cid = comp.get(src)
        bad = False
        for dx, dy in N8:
            q = (x + dx, y + dy)
            if q in F and comp[q] != cid:
                bad = True
                break
        if not bad:
            keep.add((x, y))
    return keep


def normalize(grid, pad=0):
    xs = [x for x, _ in grid]
    ys = [y for _, y in grid]
    mx, my = min(xs) - pad, min(ys) - pad
    g = {(x - mx, y - my): c for (x, y), c in grid.items()}
    w = max(xs) - min(xs) + 1 + 2 * pad
    h = max(ys) - min(ys) + 1 + 2 * pad
    return g, w, h


def runs(grid, w, h):
    """Horizontal same-colour runs, then stack identical runs on consecutive rows."""
    rows = []
    for y in range(h):
        x = 0
        while x < w:
            c = grid.get((x, y))
            if c is None:
                x += 1
                continue
            x0 = x
            while x < w and grid.get((x, y)) == c:
                x += 1
            rows.append([x0, y, x - x0, 1, c])
    # vertical merge of identical spans
    merged = []
    open_ = {}
    for r in rows:
        key = (r[0], r[2], r[4])
        prev = open_.get(key)
        if prev is not None and prev[1] + prev[3] == r[1]:
            prev[3] += 1
        else:
            open_[key] = r
            merged.append(r)
    return merged


def to_svg(grid, w, h, title="Pullfolio", vw=None, vh=None, ox=0, oy=0):
    vw = vw or w
    vh = vh or h
    rs = runs(grid, w, h)
    by_colour = {}
    for x, y, rw, rh, c in rs:
        by_colour.setdefault(c, []).append((x + ox, y + oy, rw, rh))
    # draw order: paint bigger colour groups first is irrelevant (no overlaps)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}" '
        f'width="{vw * 4}" height="{vh * 4}" shape-rendering="crispEdges" role="img">',
        f"<title>{title}</title>",
    ]
    for c, rects in by_colour.items():
        inner = "".join(
            f'<rect x="{x}" y="{y}" width="{rw}" height="{rh}"/>' if rh > 1 else
            f'<rect x="{x}" y="{y}" width="{rw}" height="1"/>'
            for x, y, rw, rh in rects
        )
        parts.append(f'<g fill="{c}">{inner}</g>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def svg_to_grid(svg):
    """Parse our own SVG back into a grid (round-trip check)."""
    import re
    grid = {}
    m = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
    vw, vh = int(m.group(1)), int(m.group(2))
    for gm in re.finditer(r'<g fill="(#[0-9a-f]{6})">(.*?)</g>', svg):
        c = gm.group(1)
        for rm in re.finditer(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"/>', gm.group(2)):
            x, y, rw, rh = map(int, rm.groups())
            for yy in range(y, y + rh):
                for xx in range(x, x + rw):
                    assert (xx, yy) not in grid, "overlap"
                    grid[(xx, yy)] = c
    return grid, vw, vh


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def render(grid, w, h, scale, bg=None):
    im = Image.new("RGBA", (w * scale, h * scale), hex2rgb(bg) + (255,) if bg else (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for (x, y), c in grid.items():
        d.rectangle([x * scale, y * scale, (x + 1) * scale - 1, (y + 1) * scale - 1], fill=hex2rgb(c))
    return im


def sheet(tests, S, out, bgs=(LIGHT_BG, DARK_BG), pad=12, margin=None):
    """tests: [(label, grid, w, h)] -> one PNG, each row = label + one box per bg."""
    m = S * 2 if margin is None else margin
    rows = []
    for lab, grid, w, h in tests:
        im = render(grid, w, h, S)
        boxes = []
        for bg in bgs:
            b = Image.new("RGB", (w * S + 2 * m, h * S + 2 * m), hex2rgb(bg))
            b.paste(im, (m, m), im)
            boxes.append(b)
        rows.append((lab, boxes))
    W = max(sum(b.width for b in bx) + pad * (len(bx) + 1) for _, bx in rows)
    H = sum(bx[0].height + 14 + pad for _, bx in rows) + pad
    sh = Image.new("RGB", (W, H), (120, 120, 120))
    d = ImageDraw.Draw(sh)
    y = pad
    for lab, bx in rows:
        d.text((pad, y), lab, fill=(255, 255, 255))
        x = pad
        for b in bx:
            sh.paste(b, (x, y + 14))
            x += b.width + pad
        y += bx[0].height + 14 + pad
    sh.save(out)
    return sh.size


def paint(cells, base, hi=None, shade=None, band=None):
    """Colour a fill mask: top edge -> hi, bottom edge -> shade, row y==band -> hi."""
    out = {}
    for (x, y) in cells:
        c = base
        if shade and (x, y + 1) not in cells:
            c = shade
        if hi and (x, y - 1) not in cells:
            c = hi
        if band is not None and y in (band if isinstance(band, (set, tuple, list)) else {band}):
            c = hi
        out[(x, y)] = c
    return out


def paint_band(cells, base, hi, rows=(0, 3)):
    """Highlight only top-facing cells on the cap line and the x-height line."""
    out = {}
    for (x, y) in cells:
        out[(x, y)] = hi if (y in rows and (x, y - 1) not in cells) else base
    return out
