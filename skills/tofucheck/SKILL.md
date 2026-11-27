---
name: tofucheck
description: Reads the cmap tables of installed font files to find which fonts can really draw every character of a text, builds a fallback chain for matplotlib, Pillow, reportlab or fpdf2, prints setup code with exact font paths and face numbers, lists font files that cannot be read, and checks PDFs and run logs for missing glyphs, LastResort boxes and dropped characters. Use when text renders as empty boxes or tofu, when matplotlib warns Glyph N missing from font(s), when asked if a font covers every character of a text (names, addresses, Korean, Chinese, Japanese, emoji) before generating charts, images or PDFs, which font a text needs or which characters no font has, which font files in a folder are damaged or not really fonts, when reportlab rejects a font with postscript outlines, or when a PDF might be missing characters. Not for web or app font stacks (CSS, Flutter, Android, iOS), converting or subsetting fonts, text encoding (mojibake), Unicode normalization of file names, or look-alike character detection.
license: MIT
compatibility: Python 3.9+ (the macOS system python3 works), standard library only (fonts and PDFs are read by built-in parsers). Run the scripts with plain python3. Reads installed fonts only and needs no network access.
---

# Font glyph coverage check

A font name is a guess; the cmap table inside the font file is the fact. These scripts read it with plain `python3` (3.9+, standard library only, nothing to install, no network). Do not write your own cmap or PDF parser and do not pip install anything.

## Quick path

1. Pick the one row of the table below that matches the question and run that one command. Most questions take three steps: load this skill, run one command, answer.
2. Answer from its output: an answer list (the row's `--format`, with `--out <file>` when the user wants a file) is the answer; for a summary in chat use `--format text` (it ends in a `Result:` line). Do not rerun a command that gave a result, cross-check it (`fc-query`, `fc-list`, `pdftotext`, `pdffonts`, `file` or your own parser show what a file contains, not what the renderer draws) or read the scripts or references. Use the row's command even when the question looks easy.
3. A file the user named is not there: do not search the disk (`find`, `mdfind`, `locate`, font folders) and do not pick another file. Run the command as given once; it names every missing file on one `error: file not found:` line. Quote that line and ask for the path.
4. No file and no text given: at most one `ls` of the current folder. If the input is still not obvious, ask in one sentence. Never invent sample text, fonts or PDFs.

## How to run

- Stay in the user's project folder. Never `cd` into the skill folder. Run `python3 <skill folder>/scripts/<name>.py ...` by absolute path, where `<skill folder>` is the base directory this skill was loaded from; `<r>` below is `pil`, `reportlab`, `fpdf2` or `matplotlib`.
- Pass the user's paths exactly as given (`--font-dir fonts`, `pdf/out.pdf`; `--file <path>` instead of `--text "<text>"` when the text is in a file). With `--out FILE` the file holds exactly the computed values, one per line (`none` if there are none), and stderr shows `wrote: <absolute path>`: that line is the confirmation, do not open the file again.
- Without `--font-dir` the OS font folders are used. Exit 0 clean, 1 problems found, 2 no result (below). If `python3` cannot open the script itself (`can't open file`, `Operation not permitted`), quote that line to the user and do not guess an answer.

## One command per answer

| Question | Command | Output |
|---|---|---|
| does this font draw every character of this text or file? | `scripts/fontcover.py --font <font file> --file <text file> --format verdict` (`--text "<text>"` for a sentence) | `yes`/`no`, then the reason |
| which fonts, in order | `scripts/fontcover.py --text "<text>" --renderer <r> --font-dir <folder> --format fonts` | `<font file> <face>` lines |
| characters no font can draw | same, `--format uncovered` | `U+XXXX` lines |
| every font that draws all of it alone | same, `--format full` | `<font file> <face>` lines |
| which installed fonts draw a text, in chat | `scripts/fontcover.py --text "<text>" --renderer <r> --format text` | summary |
| font files that cannot be read at all | `scripts/fontindex.py --font-dir <folder> --format unreadable` | file lines |
| setup code with exact paths and faces | `scripts/snippet.py --renderer <r> --font-dir <folder> --text "<text>" --out <file>.py` | code |
| characters missing from a PDF's text | `scripts/verify.py pdf <file.pdf> --expect-text "<text>" --format missing` | `U+XXXX` lines |
| characters a PDF draws as empty boxes | `scripts/verify.py pdf <file.pdf> --format boxes` | `U+XXXX` lines |
| expected characters a printed PDF does not show (dropped or empty boxes) | same as missing, `--format unprinted` | `U+XXXX` lines |
| is anything wrong with this PDF, in chat | `scripts/verify.py pdf <file.pdf> --format text` | summary |

Without `--format` the result is JSON; copy its fields as they are: `chain[].path` and `chain[].face`, `full_cover[]`, `uncovered[].cp`, `errors[].path`, `missing_in_text[].cp`, glyph 0 boxes `notdef_glyphs[].chars[].cp`, `last_resort_fonts`.

## Traps

- Never pick a font by its name, and never count LastResort: it "has" every character but draws boxes. A PDF whose text copies fine can still print boxes or lose characters.
- Always pass the real `--renderer`: reportlab cannot use CFF outlines (even in a `.ttf`) and reads only one cmap table. In a `.ttc` use the face number the script gives. More (optional; the table's commands need neither): [renderer rules](references/renderers.md), [pitfalls, glyph 0](references/pitfalls.md).

## Exit 2

There is no result; the last stderr line is the English `error:` line (with `--out`, the file holds it too). Quote it, then (for `file not found`, ask the user for the path; do not search for it):
- `not a font file`: the file is damaged, truncated or not a font, so it cannot draw any text. Answer no and give that reason (`--format verdict` writes exactly that); do not parse, repair or rename it.
- `run the scripts from the user's project folder`: go back to the project folder and rerun with the absolute script path. Any other `error:` line says how to fix the input: fix it and rerun once.
