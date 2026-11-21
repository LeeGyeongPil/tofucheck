---
name: tofucheck
description: Reads the cmap tables of installed font files to find which fonts can really draw every character of a text, builds a fallback chain for matplotlib, Pillow, reportlab or fpdf2, prints setup code with exact font paths and face numbers, and checks finished PDFs and run logs for missing glyphs, LastResort placeholder boxes and silently dropped characters. Use when text renders as empty boxes or tofu, when matplotlib warns Glyph N missing from font(s), when a font must be chosen for Korean, Chinese, Japanese, emoji or mixed-script text in matplotlib, Pillow, reportlab or fpdf2 output, when reportlab rejects a font with postscript outlines, or when a generated chart, image or PDF might be missing characters. Not for web or app font stacks (CSS font-family, Flutter, Android, iOS), converting or subsetting font files, text encoding (mojibake), Unicode normalization of file names, or look-alike character detection.
license: MIT
compatibility: Python 3.9+ (the macOS system python3 works), standard library only (fonts and PDFs are read by built-in parsers). Run the scripts with plain python3. Reads installed fonts only and needs no network access.
---

# Font glyph coverage check

A font name is a guess; the cmap table inside the font file is the fact. These scripts read it with plain `python3` (3.9+, standard library only, nothing to install, no network). Run them before answering; do not write your own cmap or PDF parser and do not pip install anything.

## How to run

- Stay in the user's project folder. Never `cd` into the skill folder. Run each script by its absolute path: `python3 <skill folder>/scripts/<name>.py ...`, where `<skill folder>` is the base directory this skill was loaded from.
- Pass the user's paths exactly as given (`--font-dir fonts`, `pdf/out.pdf`). With `--out FILE` the script prints `wrote: <absolute path>` on stderr; check that it is in the project folder.
- Without `--font-dir` the OS font folders are used; `--font <path>` tests one font file. Exit 0 clean, 1 problems found, 2 the input could not be used.
- If `python3` cannot open the script itself (`can't open file`, `Operation not permitted`), your shell cannot read the skill folder: tell the user, quote that line, and do not guess an answer.

## One command per answer

When the user wants the answer in a file, let the script write that file: add `--out <the file the user named>` and the `--format` below. The file then holds exactly the computed values, one per line (`none` if there are none), so there is nothing to copy by hand; for these questions you need no other file of this skill. Run each command as `python3 <skill folder>/<command>` (`<r>` is `pil`, `reportlab`, `fpdf2` or `matplotlib`). When the text is in a file (a CSV, a document), pass `--file <path>` instead of `--text "<text>"`.

Use the table's command even when the question looks easy (a few damaged files, one font). The script's result is the answer: do not redo or cross-check it with `fc-query`, `fc-list`, `pdftotext`, `pdffonts`, `file`, `strings` or a parser of your own. Those show what a file contains, not what the renderer draws, and they miss the traps below, so a different result from them is not a reason to change the answer.

| Question | Command | File content |
|---|---|---|
| which fonts, in order | `scripts/fontcover.py --text "<text>" --renderer <r> --font-dir <folder> --format fonts` | `<font file> <face>` lines |
| characters no font can draw | same, `--format uncovered` | `U+XXXX` lines |
| every font that draws all of it alone | same, `--format full` | `<font file> <face>` lines |
| font files that cannot be read at all | `scripts/fontindex.py --font-dir <folder> --format unreadable` | file lines |
| can this font draw it? | `scripts/fontcover.py --font <file> --text "<text>" --format verdict` | `yes`/`no`, then the reason |
| setup code with exact paths and faces | `scripts/snippet.py --renderer <r> --font-dir <folder> --text "<text>" --out <file>.py` | code |
| characters missing from a PDF's text | `scripts/verify.py pdf <file.pdf> --expect-text "<text>" --format missing` | `U+XXXX` lines |
| characters a PDF draws as empty boxes | `scripts/verify.py pdf <file.pdf> --format boxes` | `U+XXXX` lines |

Without `--format` the result is JSON. If you answer in your own words, copy these fields as they are; do not recompute, filter or guess: fonts `chain[].path` and `chain[].face` (0 for a single-font file), one font draws it all `full_cover[]`, no font draws `uncovered[].cp`, unreadable files `errors[].path`, absent from the PDF text `missing_in_text[].cp`, drawn as glyph 0 `notdef_glyphs[].chars[].cp`, LastResort boxes `last_resort_fonts`.

## Traps

- Never pick a font by its name; brand and system font names do not say which characters they hold.
- LastResort "has" every character but draws boxes, so it never counts as covering anything.
- reportlab cannot use CFF (`.otf`) fonts; `--renderer reportlab` leaves them out of the chain.
- reportlab reads one cmap table per font (the last Windows one), not the best one: a character above U+FFFF can be in the font for Pillow and still missing for reportlab. Always pass the real `--renderer`.
- In a `.ttc` the face number matters and face 0 is often wrong: use the face the script gives.
- A PDF whose text copies fine can still print boxes or lose characters: always run `verify.py pdf`.

## Exit 2

There is no result; the last stderr line is the English `error:` line (with `--out`, the file holds it too). Quote it, then:
- `not a font file`: the file is damaged, truncated or not a font, so it cannot draw any text. Answer no and give that reason (`--format verdict` writes exactly that); do not parse, repair or rename it.
- `run the scripts from the user's project folder`: go back to the project folder and rerun with the absolute script path.
- Any other `error:` line says how to fix the input: fix it and rerun once.

More (also `scripts/fontindex.py`, `scripts/verify.py log`): [renderer rules](references/renderers.md) and [pitfalls, glyph 0](references/pitfalls.md).
