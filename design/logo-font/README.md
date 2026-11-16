# Pullfolio font logo (variant 4)

Logo options with the wordmark set in Bricolage Grotesque, the site's heading
font. They use weight 800, `opsz` 96, `wdth` 100 and the headings' -0.03em
tracking. The letters are converted to outlines, so the SVGs work in `<img>`.
Each SVG contains only filled `<path>`s, with no fonts, strokes or filters.

| Option | Logo | Favicon | Size at 56 px tall |
|---|---|---|---|
| 4a. Name label | `logo-4a.svg` | `icon-4a.svg` | 184 × 56 |
| 4b. Sticker wordmark | `logo-4b.svg` | `icon-4b.svg` | 208 × 56 |
| 4c. Pixel card + wordmark | `logo-4c.svg` | `icon-4c.svg` | 252 × 56 |

- **4a**: an ink wordmark with a red i dot on a cream label. The label has the
  notched 4 px ink frame and the hard drop shadow (black, 55% opacity) of the
  site's search label.
- **4b**: a cream wordmark with a red extrusion down and to the right, inside
  one 4 px ink outline. This is the pixel logo's look, set in the font.
- **4c**: the pixel card from the logo in use, next to the 4b wordmark.
  `icon-4c.svg` is the same as `design/logo-pixel/icon-2.svg`.

Every logo's width is a multiple of 4 px, so it is a whole number of pixels
at 56, 42 and 28 px tall. The frames and the pixel card sit on whole pixels at
those sizes too.

`compare.png` shows the pixel logo in use (variant 2) and the three options
at 1:1 on the light and the dark page backgrounds. It shows each logo at the
56 px header size and the 42 px phone size, the favicons at 16 and 32 px, and
the header at 2x.

## Regenerating

`src/build.py` writes all six SVGs and `compare.png`. Run it with the project
venv, which has Pillow. It also needs fontTools, skia-pathops and uharfbuzz,
which are kept outside the project:

```
set PIP_USER=0
py -3.11 -m pip install --target %TEMP%\pullfolio-pylib fonttools skia-pathops uharfbuzz
.venv\Scripts\python.exe design\logo-font\src\build.py
```

If the font isn't in `%TEMP%\pullfolio-font\`, the script downloads it there
from google/fonts (`ofl/bricolagegrotesque/`) at a pinned commit and checks it.
Use `--font` and `--pylib` to point it at other locations.

## Font license

Bricolage Grotesque is copyright 2022 The Bricolage Grotesque Project Authors
(https://github.com/ateliertriay/bricolage) and is licensed under the SIL Open
Font License 1.1 (https://openfontlicense.org). The font files are not stored
in this project. Only the glyph outlines of "Pullfolio" are in the SVGs, as
artwork.
