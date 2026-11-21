# Renderer rules, generated code and the other scripts

Run every script from the user's project folder by its absolute path (`python3 <skill folder>/scripts/<name>.py`). Each takes `--lang en|ko`, `--format json|text` and `--out FILE`.

## More fontcover.py options

- `--file PATH` or `--stdin` instead of `--text` for long text (titles, labels, legends and names together).
- `--primary "<family in use now>"` reports what the current font misses and starts the chain with it.
- `uncovered[].reason`: `no_font` (no font has it: tell the user to install one, for example a CJK Extension B font for U+20000; never download fonts yourself), `only_excluded` (only LastResort, hidden or renderer-unusable faces have it, listed in `held_by`) or `color_only`.
- `errors` lists files in the folder that could not be read as fonts and were skipped; name them in the answer.
- `notes` appears for ZWJ sequences, variation selectors and conjoining jamo: the cmap check cannot judge shaping.

## verify.py log

`python3 <skill folder>/scripts/verify.py log run.log` (or `-` for stdin) parses matplotlib and fpdf2 missing-glyph warnings into `missing[{cp, char, fonts, source}]`, exit 1 when any are found. The warnings go to stderr, so capture both streams: `python3 plot.py 2>&1 | python3 <skill folder>/scripts/verify.py log -`. Pillow draws empty boxes without any warning, so for Pillow rely on `fontcover.py` before drawing.

## fontindex.py

`python3 <skill folder>/scripts/fontindex.py [--font-dir DIR]` lists every face with its code point ranges, outline type (`glyf`, `cff`), face number and flags (`hidden`, `last_resort`, colour). It is what `fontcover.py` reads; use it to see what is installed. The index is cached per file (see pitfalls).

## Renderer filters

What `fontcover.py --renderer R` filters out, and what `snippet.py --renderer R` generates.

| Renderer | Fonts removed from the chain | Generated code |
|---|---|---|
| `matplotlib` | LastResort, hidden, colour bitmap, no outlines, `.ttc` faces after face 0 | `addfont` for each file, `font.family` list in chain order plus `DejaVu Sans`, `font.enable_last_resort = False` on 3.11+ |
| `pil` | LastResort, hidden, colour bitmap, no outlines | `FONTS` list of (path, face), `ASSIGN` table, `split_runs()` and `draw_runs()` |
| `reportlab` | the above plus every CFF or CFF2 font (`.otf` or `.ttc`) | `TTFont(name, path, subfontIndex=face)`, `draw_runs()`, `paragraph_markup()` |
| `fpdf2` | the above plus faces with EBDT/EBLC bitmap tables | `configure(pdf)`: `add_font` for each font, `set_fallback_fonts` |
| `any` | LastResort, hidden, colour bitmap, no outlines | no code (use it only to see what is installed) |

## matplotlib

- 3.6 and newer try the next font in `font.family` for each missing character. Older versions draw everything with one font, so the generated code raises `RuntimeError` when more than one font is needed on an old version.
- 3.11 and newer draw LastResort placeholder boxes for characters no listed font has. The snippet turns that off so the problem stays a visible `Glyph N missing` warning.
- Family names are read at run time with `FontProperties(fname=path).get_name()`, never hard-coded.

## Pillow

- There is no fallback and no warning: a missing character becomes an empty box silently.
- `draw_runs(draw, (x, y), text, size=..., fill=...)` draws one run per font. Spaces and joiners stay with the previous run's font. A character that is in no font is drawn with font 0 (a box), which `fontcover.py` already reported as uncovered.
- `ImageFont.truetype(path, size, index=face)` takes the face number; face 1 of a system collection is often a hidden face.

## reportlab

- reportlab refuses CFF outlines with `TTFError ... postscript outlines are not supported`. `snippet.py` stops with `error: reportlab cannot use CFF outlines: <path>` before you hit it.
- reportlab (5.1) does not choose the best Unicode cmap table. It keeps the last platform 3 table (or a platform 0 one if there is none), so a font with a full `(0, 4)` table and a BMP-only `(3, 1)` table, and no `(3, 10)` table, loses every character above U+FFFF in reportlab while Pillow and matplotlib draw them. `fontcover.py --renderer reportlab` reads the same table reportlab reads; `uncovered[].held_by` then names the font with `reportlab_cmap`.
- Use `draw_runs(canvas, x, y, text, size)` for `drawString`, or `paragraph_markup(text)` for `Paragraph`.
- reportlab writes its own encoding into the PDF, so the embedded TrueType subset may have no cmap; `verify.py pdf` relies on the PDF text and font names instead.

## fpdf2

- A missing character is removed from the output and only a log warning says so: `Font X is missing the following glyphs: ...` (the log lists at most ten glyphs per font). Always finish with `verify.py pdf --expect-text`.
- fpdf2 2.9 reads CFF fonts and collection faces (`collection_font_number`); a fixture test in this repo confirms both.
- Fonts with EBDT/EBLC bitmap tables (for example the macOS Geneva font) crash fpdf2's subsetting, so they are excluded.
