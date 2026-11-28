# tofucheck

**English** | [한국어](README.ko.md)

An agent skill that stops charts, images and PDFs from shipping tofu boxes. When text with Korean, Chinese, Japanese or emoji renders as empty squares, the agent runs scripts that read the cmap (character map) table of your installed fonts, picks fonts that really cover the text, prints exact setup code for matplotlib, Pillow, reportlab or fpdf2, and then checks the finished PDF or log for dropped characters and empty boxes.

![fontcover.py finds a fallback chain for reportlab and the two characters no usable font covers](docs/images/coverage-reportlab.png)
*A reportlab check on the practice "brand" fonts: two fonts together cover the text, one CFF font is left out, and U+203B and U+20000 cannot be drawn.*

## What is "tofu"?

Tofu is the empty box (□) a renderer draws when the font has no glyph for a character. Think of a printer's type case: before printing you check that every letter you need is in the case, and after printing you proofread for blank spaces. This skill does both checks for fonts, by reading facts from the font files instead of guessing.

Terms used below:

- **cmap**: the table inside a font file that maps a code point (such as `U+B9E4` for 매) to a glyph. No entry means glyph 0.
- **Glyph 0 (`.notdef`)**: the empty box a font draws for a character it does not have.
- **`.ttc`**: a collection file that holds several fonts ("faces") with face numbers 0, 1, 2 and so on.
- **LastResort**: a placeholder font that "has" almost every character but draws only a box.

## Why a skill

An agent without these scripts tends to fall into four traps. The scripts take each one out of the agent's hands:

1. **Guessing by font name.** A brand font called "Brand Sans" says nothing about Hangul. Only the cmap does. `fontcover.py` reads it.
2. **Wrong face in a `.ttc`.** Face 0 is often the wrong one, and some faces are hidden system faces. `chain[].face` carries the right number.
3. **Fonts the renderer cannot use.** reportlab cannot load CFF (`.otf`) outlines, and LastResort covers everything while drawing boxes. `--renderer` removes such fonts from the chain. reportlab also reads only one of a font's cmap tables (the last Windows one): a character listed only in a `(0,4)` table can be drawn by Pillow and still vanish in reportlab. `--renderer reportlab` reads the same table and reports the font under `held_by` with the reason `reportlab_cmap`.
4. **"The text copies fine, so the PDF is fine."** A PDF can keep the characters in its text layer and still draw glyph 0, or silently delete characters. `verify.py pdf` looks at what is drawn.

## Install

**Claude Code**

```
/plugin marketplace add LeeGyeongPil/tofucheck
/plugin install tofucheck@tofucheck-skill
```

**Other agents that read the Agent Skills standard** — copy `skills/tofucheck` into the agent's skills folder (for example `.agents/skills/` in a project).

The scripts need only Python 3.9+ and the standard library (the `python3` that ships with macOS works): font tables are read by a built-in parser, and PDFs by a built-in reader. Nothing else is imported, so plain `python3` needs no install and no network (`uv run` works as well; install uv with `curl -LsSf https://astral.sh/uv/install.sh | sh`). The scripts read installed fonts only.

## Quick start

Ask your agent in plain words. Requests like these start the skill:

- "My matplotlib chart shows empty boxes instead of the Korean axis labels. Fix it."
- "The PDF I made with fpdf2 is missing some Hangul characters — find out which ones."
- 한국어로도 됩니다: "fpdf2로 만든 PDF에서 빠진 글자가 있는지 검사해 줘." (Korean requests work too: "Check whether the PDF made with fpdf2 has missing characters.")

To try the scripts yourself, clone this repository and run from its root. The `tests/fixtures/brand` folder holds practice fonts whose names say nothing about their contents, so every machine gives the same result (real runs scan your OS fonts):

```
python3 skills/tofucheck/scripts/fontcover.py --font-dir tests/fixtures/brand --text "매출 ① ＡＢ ㎡ ※ № 𠀀" --renderer reportlab --format text
```

```
tofucheck coverage — renderer: reportlab
Characters checked: 9 (ignored: 1)
Fonts that cover everything: none
Fallback chain (first match wins):
  1. Brand Gothic [glyf] face 0 — …/tests/fixtures/brand/BrandGothic-Regular.ttf — covers U+2116 U+2460 U+B9E4 U+CD9C
  2. Brand Pack Text [glyf] face 0 — …/tests/fixtures/brand/BrandPack.ttc — covers U+33A1 U+FF21 U+FF22
Characters no usable font covers:
  U+203B ※ REFERENCE MARK — only held by fonts that cannot be used: Brand Sans (cff_outlines), LastResort (last_resort)
  U+20000 𠀀 CJK UNIFIED IDEOGRAPH-20000 — only held by fonts that cannot be used: LastResort (last_resort)
Result: MISSING — 2 character(s) cannot be drawn.
```

(Paths are shortened here; real output has absolute paths. The exit code is 1.) What it says:

- No single font has every character, so the chain uses two. The first font that has a character draws it.
- `※` (U+203B) exists only in Brand Sans, a CFF font reportlab cannot load, and in LastResort, so it is reported as missing instead of being "covered".
- `𠀀` (U+20000) exists only in LastResort. Install a CJK Extension B font to fix this; the skill never downloads fonts.
- With `--renderer pil` the same folder gives a different chain, because Pillow can use the CFF font. The renderer decides which fonts count.

Exit code 0 means covered, 1 means some characters are missing, 2 means the input could not be used.

## Workflow

```mermaid
flowchart LR
  A[Agent reads SKILL.md] --> B[fontcover.py]
  B -->|reads| C[(Installed fonts: cmap, outlines, faces)]
  B --> D[coverage.json: chain + uncovered]
  D --> E[snippet.py: setup code]
  E --> F[Render chart or PDF]
  F --> G[verify.py: PDF or log check]
  G -->|exit 1| B
```

1. `SKILL.md` tells the agent when to start. Its first section, "Quick path", maps a question to one command: the agent runs it, answers from the output and does not search the disk. If a named file does not exist, it quotes the `error: file not found:` line and asks for the path. The long list of traps lives in `skills/tofucheck/references/pitfalls.md`, which the agent reads only when needed.
2. `fontcover.py` (using `fontindex.py`) reads the cmap of every font face and finds a font or a chain that covers the text.
3. `snippet.py` turns that result into code for the chosen renderer, with exact paths and face numbers.
4. After rendering, `verify.py` checks the PDF or log. On exit 1 the agent goes back to step 2 with the failing characters.

**Where to run the scripts.** Run them from your project folder, by the absolute path of the script:

```
python3 /abs/path/to/skills/tofucheck/scripts/snippet.py --renderer pil --font-dir fonts --text "매출 ① ＡＢ" --out draw_setup.py
```

```
wrote: /…/project/draw_setup.py
```

`snippet.py --font-dir DIR --text TEXT` picks the chain with the same rules as `fontcover.py` and writes the code in one step. If some characters still cannot be drawn, it writes the code anyway, prints a warning on stderr and exits 1. The two-step form gives byte-identical code and keeps `coverage.json` for review:

```
python3 /abs/path/to/skills/tofucheck/scripts/fontcover.py --font-dir fonts --text "매출 ① ＡＢ" --renderer pil --out coverage.json
python3 /abs/path/to/skills/tofucheck/scripts/snippet.py --renderer pil --from coverage.json --out draw_setup.py
```

```
wrote: /…/project/coverage.json
wrote: /…/project/draw_setup.py
```

With `--out FILE` the script prints `wrote: <absolute path>` on stderr, so you can see where the file went. If you start a script from inside the skill folder, relative paths such as `fonts` or `report.json` would point into the skill folder, so the script refuses (exit 2, nothing is written):

![Running a script from the skill folder stops with exit 2 and shows the right command form](docs/images/wrong-folder.png)
*The guard message names the fix: `cd` to the project folder and use the absolute script path.*

A `.ttc` needs the right face number. Here `BrandType.ttc` has face 0 "Brand Type Text", a hidden face 1, and face 2 "Brand Type Display", which is the one that holds the Hangul. `snippet.py` writes the number into the code:

![snippet.py writes BrandType.ttc with face number 2 into the Pillow setup code](docs/images/ttc-face.png)
*The generated `FONTS` list: `('…/BrandType.ttc', 2)`, passed to Pillow as `index=face`.*

## Quick path

The first section of `SKILL.md`. It maps one question to one command: the agent picks the matching row of the table, runs that command once, answers from the output, and neither searches the disk nor re-checks the result with other tools. If a named file does not exist, it quotes the `error: file not found:` line and asks for the path. Most questions take three steps: load the skill, run one command, answer. The long list of traps lives in `skills/tofucheck/references/pitfalls.md`, which the agent reads only when needed.

## Checking a PDF

A finished PDF can go wrong in two ways that text extraction hides or shows differently:

**Glyph 0 (an empty box) with a perfect text layer.** The writer drew code 0 but kept the right character in the text, so copying looks fine:

```
python3 skills/tofucheck/scripts/verify.py pdf tests/fixtures/brand/pdf/boxes.pdf --format text
```

![verify.py reports a character drawn as glyph 0 although the PDF text is intact](docs/images/verify-notdef.png)
*Exit 1: `출` (U+CD9C) is drawn as an empty box on page 1.*

```
tofucheck PDF check — tests/fixtures/brand/pdf/boxes.pdf (1 page(s))
  page 1: BrandGothic (Type0, embedded)
Drawn as glyph 0 (an empty box) although the text may copy fine — page 1, BrandGothic, 1 time(s): U+CD9C 출
Result: PROBLEM — see above.
```

**Characters that were deleted.** fpdf2 removes a character it cannot draw. Pass the text the PDF should show with `--expect-text`:

```
python3 skills/tofucheck/scripts/verify.py pdf tests/fixtures/brand/pdf/brand_dropped.pdf --expect-text "매출 2026 ① ＡＢ ※ №" --format text
```

![verify.py lists the characters fpdf2 dropped from a PDF](docs/images/verify-dropped.png)
*Exit 1: `※`, `Ａ` and `Ｂ` are expected but absent from the PDF text.*

```
tofucheck PDF check — tests/fixtures/brand/pdf/brand_dropped.pdf (1 page(s))
  page 1: BrandGothic (Type0, embedded)
Characters expected but absent from the PDF text: U+203B ※ U+FF21 Ａ U+FF22 Ｂ
Result: PROBLEM — see above.
```

Detection range for glyph 0: Type0 (CID) fonts with an Identity-H or Identity-V encoding, which is what fpdf2 and matplotlib with `pdf.fonttype: 42` write. In a test with matplotlib 3.11.2 and `pdf.fonttype: 42`, characters the font lacks were drawn as glyph 0 while the text layer kept them, so only `notdef_glyphs` showed the problem. One-byte fonts (reportlab TrueType, matplotlib `pdf.fonttype: 3`) are not checked; they are named in `notes`. Use `fontcover.py` before drawing and `--expect-text` after.

For run logs, `verify.py log run.log` (or `-` for stdin) turns matplotlib and fpdf2 "missing glyph" warnings into code points. Pillow draws boxes without any warning, so use `fontcover.py` before drawing.

## Renderer notes

| Renderer | Fonts left out of the chain | What `snippet.py` writes |
|---|---|---|
| `matplotlib` | LastResort, hidden, colour bitmap, no outlines, `.ttc` faces after face 0 | `addfont` per file, `font.family` list, `font.enable_last_resort = False` on 3.11+ |
| `pil` | LastResort, hidden, colour bitmap, no outlines | `FONTS` list of (path, face), `draw_runs()` |
| `reportlab` | the above plus every CFF font | `TTFont(..., subfontIndex=face)`, `draw_runs()`, `paragraph_markup()` |
| `fpdf2` | the above plus faces with EBDT/EBLC bitmap tables | `configure(pdf)` with `add_font` and `set_fallback_fonts` |

Example of the reportlab cmap trap, on `evals/fixtures/task-names-reportlab/` (`fonts/Ilse-Sans.ttf` lists U+29E3D in a `(0,4)` table only):

```
python3 skills/tofucheck/scripts/fontcover.py --file evals/fixtures/task-names-reportlab/customers.csv --renderer reportlab --font-dir evals/fixtures/task-names-reportlab/fonts --format uncovered
```

```
U+246C
U+321C
U+3231
U+FA11
U+29E3D
```

With `--renderer pil` the same command prints `none` and exits 0. In `--format text --lang en`, the last line of the list reads `U+29E3D 𩸽 … only held by fonts that cannot be used: Ilse Sans (reportlab_cmap), LastResort (last_resort)`.

More detail is in `skills/tofucheck/references/renderers.md` and `pitfalls.md`.

## Scripts reference

All scripts take `--lang en|ko`, `--format json|text` (`snippet.py`: `text` is the code) and `--out FILE`. JSON is the default and the same input gives byte-identical JSON.

| Script | Purpose | Main keys in the JSON |
|---|---|---|
| `fontindex.py [--font-dir DIR] [--format unreadable]` | list every face with its code points and flags, or the unreadable files | faces with `hidden`, `last_resort`, outline type; `errors[].path` |
| `fontcover.py --text/--file/--stdin [--renderer R] [--font-dir DIR] [--font PATH[:FACE]]` | fonts that cover the text, a fallback chain, uncovered characters | `chain[].path`, `chain[].face`, `uncovered[].cp`, `uncovered[].reason`, `errors`, `notes` |
| `snippet.py --renderer R (--from coverage.json \| --font-dir DIR --text TEXT)` | setup code with exact paths and face numbers | code on stdout, or `--format json` |
| `verify.py pdf FILE [--expect-text TEXT]` | embedded fonts, LastResort use, missing text, glyph 0 | `last_resort_fonts`, `missing_in_text[].cp`, `notdef_glyphs[].chars[].cp`, `notes` |
| `verify.py log FILE` | parse missing-glyph warnings | `missing[]` |

Exit codes: 0 clean, 1 problems found, 2 the input could not be used. A result file written with `--out` is announced by `wrote: <absolute path>` on stderr.

**One command per answer.** Some `--format` values make the script print the answer itself, one value per line (`none` when there is nothing), so nobody has to copy values out of JSON by hand. With `--out FILE` the script writes the same lines to the file.

| Question | Command | Output |
|---|---|---|
| Which fonts (and face numbers) draw the text? | `fontcover.py … --format fonts` | `<font file> <face>` per line, in chain order |
| Which characters can no usable font draw? | `fontcover.py … --format uncovered` | `U+XXXX` per line |
| Which single fonts can draw all of the text alone? | `fontcover.py … --format full` | `<font file> <face>` per line (`--top` is ignored; `none` if no font can) |
| Which font files cannot be read at all? | `fontindex.py --font-dir DIR --format unreadable` | one file per line, `none` if all are readable (exit 0) |
| Can the given font draw the text (or the text file)? | `fontcover.py --font FILE --text … --format verdict` (`--file TEXTFILE` for a file) | `yes` or `no`, then a reason line (follows `--lang`) |
| Which expected characters are missing from the PDF? | `verify.py pdf FILE --expect-text … --format missing` | `U+XXXX` per line (without `--expect-text` or `--expect-file`: exit 2) |
| Which characters are drawn as glyph 0? | `verify.py pdf FILE --format boxes` | `U+XXXX` per line |
| Which expected characters does the printed PDF not show (dropped, or drawn as an empty box)? | `verify.py pdf FILE --expect-text … --format unprinted` | `U+XXXX` per line, code point order (without `--expect-text` or `--expect-file`: exit 2) |

```
python3 skills/tofucheck/scripts/fontcover.py --font-dir tests/fixtures/brand --text "매출 ① ＡＢ" --renderer reportlab --format fonts
```

```
tests/fixtures/brand/BrandGothic-Regular.ttf 0
tests/fixtures/brand/BrandPack.ttc 0
```

```
python3 skills/tofucheck/scripts/fontcover.py --font-dir tests/fixtures/brand --text "매출 ① ＡＢ ㎡ ※ № 𠀀" --renderer reportlab --format uncovered
```

```
U+203B
U+20000
```

```
python3 skills/tofucheck/scripts/fontcover.py --font tests/fixtures/brand/BrandGothic-Regular.ttf --text "매출 ＡＢ" --format verdict --lang en
```

```
no
no usable font draws: U+FF21 U+FF22
```

```
python3 skills/tofucheck/scripts/verify.py pdf tests/fixtures/brand/pdf/boxes.pdf --format boxes
```

```
U+CD9C
```

Two more answers, run on the practice folders under `evals/fixtures/`. `--format full` lists every font that draws all the text alone, per renderer (for reportlab, the `.ttc` face `Quill.ttc 1` and the CFF font `Sable-Text.ttf` are not valid answers; with `--renderer pil` the same folder also lists both):

```
python3 skills/tofucheck/scripts/fontcover.py --text "봄 한정 𠮷野家 ② 5㎡ ＡＢ" --renderer reportlab --font-dir evals/fixtures/task-faces-reportlab/fonts --format full
```

```
evals/fixtures/task-faces-reportlab/fonts/Orrin.ttc 2
evals/fixtures/task-faces-reportlab/fonts/Tovah-Regular.otf 0
```

```
python3 skills/tofucheck/scripts/fontindex.py --font-dir evals/fixtures/task-error-broken-fonts/fonts --format unreadable
```

```
evals/fixtures/task-error-broken-fonts/fonts/Halden-Light.ttf
evals/fixtures/task-error-broken-fonts/fonts/Odile-Medium.ttf
evals/fixtures/task-error-broken-fonts/fonts/Vesna-Regular.ttf
evals/fixtures/task-error-broken-fonts/fonts/Wren-Medium.otf
```

![fontindex.py lists four font files that cannot be read](docs/images/broken-fonts.png)
*`--format unreadable`: two truncated files (one cut inside `cmap`, one inside `glyf`) and two with a bad header. `Odile-Medium.ttf` still opens in `fc-query` and Pillow, but draws nothing.*

When the text lives in a file (a CSV, a document), pass `--file customers.csv` instead of `--text`.

If input files do not exist, the script names all of them in one line (exit 2) instead of stopping at the first, so one run shows what is missing:

```
python3 skills/tofucheck/scripts/fontcover.py --font NotoSans-Regular.ttf --file customers.csv --format verdict --lang en
```

```
error: file not found: customers.csv, NotoSans-Regular.ttf
```

Exit codes stay the same (0 or 1 by the result). In `boxes`, when a LastResort font is used, a drawn code is unknown to the PDF's ToUnicode map (shown as `unknown (…)`), or a one-byte font could not be checked, the output says so on a line instead of printing `none`, because "nothing found" would be a wrong claim there. For `--format verdict`, a font file that cannot be read is an error (exit 2): stdout stays empty, and with `--out FILE` the file gets `no` followed by the error lines. If a script fails (exit 2) with `--out`, the answer file gets the error line instead of keeping an old answer.

**When a script fails (exit 2).** stdout is empty and the last stderr line is an English `error:` line. Examples: empty input is an error, never "OK" (`--text ""` or spaces only); a damaged font stops with

```
python3 skills/tofucheck/scripts/fontcover.py --font tests/fixtures/brand-damaged/BrandGothic-Regular.ttf --text "매출"
error: not a font file: …/tests/fixtures/brand-damaged/BrandGothic-Regular.ttf (table 'cmap' lies outside the file (truncated?)) — it is not a TrueType/OpenType font or it is damaged; pass a .ttf, .otf or .ttc file
```

An encrypted PDF or an unsupported stream filter gives `error: cannot read the PDF: …`. With `--out FILE` and JSON output, a failure overwrites the file with `{"schema": "tofucheck.error/1", "error": {"code", "message", "details"}}` instead of leaving an old result. In a non-English locale the localized line comes first and the English line follows.

When `fontcover.py --font-dir` meets files that are not fonts, it skips them and lists them under `errors` (and as "Skipped, not readable as a font" in text output).

## Language

Use `--lang en|ko`, or set `TOFUCHECK_LANG=ko`. Order: `--lang`, then `TOFUCHECK_LANG`, then `LC_ALL`/`LC_MESSAGES`/`LANG` (a value starting with `ko` gives Korean, anything else English). JSON keys and values do not change with language. Python's own `usage:`/`options:` headings stay English.

Other setting: `TOFUCHECK_CACHE_DIR` sets the font index cache folder (default: OS cache folder; without write access the scripts run without a cache).

## Limits

- The check reads the cmap only. Ligatures, ZWJ emoji sequences, variation selectors and conjoining Hangul jamo can still fail to combine; the result carries a note when such characters appear.
- It does not install, convert or subset fonts and never downloads anything.
- It does not look at PNG pixels: an image with boxes in it is not detected. Check the text with `fontcover.py` before drawing.
- Glyph 0 is not checked for one-byte simple fonts or fonts with an embedded CMap (see "Checking a PDF").
- Out of scope: web and app font stacks, text encoding (mojibake), Unicode normalization of file names, look-alike characters.

## Verified behavior

<!-- skill-eval:start -->
| Check | Result |
|---|---|
| Triggers when it should | 14/14 |
| Stays quiet when it should not | 14/14 |
| Tasks solved with the skill | 6/6 |
| Tasks solved without it (baseline) | 3/6 |
| Mean score gain (Δ) | +0.38 |
| Tasks that catch a broken script | 6/6 |
| Codex CLI | not verified |

Measured 2026-11-27 with Claude Code 2.1.332 · sonnet · 3 runs per case · codex-cli 0.154.0
<!-- skill-eval:end -->


## When to use it

Use it when generated charts, images or PDFs contain CJK text or emoji and you want fonts chosen from data, then confirmed after rendering. For font subsetting or conversion, see [fontTools](https://github.com/fonttools/fonttools); for the rendering rules of each library, see its own documentation.

## Development

```
uv sync && uv run pytest
```

`pyproject.toml` already sets `-q`, so a plain `uv run pytest` ends with a line such as `474 passed`. Adding `-q` again (`-qq`) hides that line.

The `evals/` folder holds 14 trigger, 14 no-trigger and 6 task cases with fixtures (each task combines several independent traps and is graded by an exact match; `task-pdf-lost-chars` asks for the 10 characters a printed PDF does not show, `task-error-broken-fonts` for the 4 unreadable files, `task-memo-reportlab` for the 5 memo characters reportlab cannot draw with a folder whose fonts look usable or unusable by their names, extensions and tables), laid out for `claude plugin eval`. Fixtures are generated by `uv run python tests/make_fixtures.py`.

## License

MIT
