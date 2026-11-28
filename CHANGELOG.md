# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.4] - 2026-11-28

### Added
- Evaluation: a Korean-language reportlab task case, `task-memo-reportlab` (5 memo characters reportlab cannot draw). Its font folder holds traps in both directions: characters that look drawable and are not (glyph 0 entries, CFF outlines in a `.ttf`, a supplementary character only in a table reportlab does not read) and characters that look undrawable and are drawable (TrueType outlines in a `.otf`, face 1 of a collection, a font with no Windows cmap table). The answer is checked against reportlab 5.1 itself.
- Evaluation: every task case has a `script-wrote` trace grader (with-only, weight 3) that passes only when the script's own `wrote: <answer file>` line is in the session and the agent did not rewrite the file afterwards, so a run with broken scripts no longer passes by solving the question by hand. Scores of the normal with/without comparison are unchanged.

### Changed
- README: the verified-behavior table shows the latest evaluation (tasks 6/6, baseline 3/6, broken-script check 6/6, Δ +0.38).

## [0.1.3] - 2026-11-27

### Changed
- `SKILL.md` description now also covers "does this font cover every character of my text", "which font does this text need" and "which font files in a folder are damaged", so the skill starts for those questions.
- README: the verified-behavior table shows the latest evaluation (triggers 14/14, quiet 14/14, tasks 5/5, baseline 3/5, broken-script check 4/5); Codex CLI is listed as not verified and its install line is removed.

## [0.1.2] - 2026-11-22

### Added
- `verify.py pdf --format unprinted`: lists the expected characters that are dropped from the PDF text or drawn as empty boxes (needs `--expect-text` or `--expect-file`).

### Changed
- `SKILL.md` starts with a "Quick path" (one question, one command, answer from the output; no disk search; ask when a named file is missing); the table's verdict line shows `--font … --file …`; the long list of traps moved to `references/pitfalls.md`.
- A missing input is reported once with every missing path (`error: file not found: a, b`) in `fontcover.py`, `snippet.py`, `verify.py pdf` and `fontindex.py`, instead of stopping at the first.
- Evaluation: `task-pdf-lost-chars` now asks for the 10 characters a printed PDF does not show (embedded fonts, some drawn as glyph 0); `task-error-broken-fonts` adds a font cut off inside its outlines (4 unreadable files).

## [0.1.1] - 2026-11-22

### Added
- `fontcover.py --format full`: every font that draws the whole text alone, one `<font file> <face>` per line.
- `fontindex.py --format unreadable`: lists the files in the font folders that could not be read as fonts.
- `reportlab_cmap`: the reportlab limit entry now names the cmap-table rule that decides which TTF faces reportlab can use.

### Changed
- CI: one Ubuntu job with a pinned uv and Python 3.12 runs the full test suite, the Python 3.9 byte-parity check, `--help` of every script, `skills-ref validate` and the plugin manifest check; the workflow has read-only permissions and cancels superseded runs.
- README: the verified-behavior table shows the latest evaluation (broken-script check 5/5); the development section explains that `-q` is already set in `pyproject.toml`.

## [0.1.0] - 2026-11-21

### Added
- `fontindex.py`: face-level cmap index of installed fonts (`.ttf .otf .ttc .otc`) with hidden, LastResort, outline and colour-bitmap flags, symlink de-duplication and a JSON cache.
- `fontcover.py`: fonts that cover a whole text, a greedy fallback chain, uncovered characters with the reason, and per-renderer limits for matplotlib, Pillow, reportlab and fpdf2.
- `snippet.py`: setup code with exact font paths and face numbers for matplotlib, Pillow, reportlab and fpdf2.
- `verify.py`: PDF check (embedded fonts, LastResort use, expected text) and matplotlib/fpdf2 log parsing.
- English and Korean messages (`--lang`, `TOFUCHECK_LANG`, `LANG`).
- Claude Code plugin manifest and marketplace entry.
- Evaluation set with deterministic fixtures.
- `fontcover.py` results carry `errors`: files in the font folders that could not be read as fonts are listed instead of skipped silently.
- `verify.py pdf` finds characters drawn as glyph 0 (the empty `.notdef` box) even when the PDF text extracts fine: `notdef_glyphs` lists page, font, count and the characters the text layer claims (exit 1). It checks Type0 fonts with an Identity-H/V encoding (fpdf2, matplotlib `pdf.fonttype: 42`); one-byte fonts it cannot check are named in `notes`.
- With `--out FILE`, a successful run prints `wrote: <absolute path>` on stderr.
- Practice "brand" fixtures (`tests/fixtures/brand*`) whose file names say nothing about the characters inside.
- Answer lists, one value per line, so the computed values can be handed over without copying: `fontcover.py --format fonts` (`<font file> <face>` in chain order), `--format uncovered` (`U+XXXX`), `--format verdict` (`yes`/`no` and the reason; `no` with the error when the font file itself cannot be read); `verify.py pdf --format missing` (needs the expected text) and `--format boxes` (glyph 0 characters; LastResort and unchecked fonts are named instead of `none`). With `--out`, a failed run writes the error into the answer file so an old answer cannot survive.
- `snippet.py --font-dir DIR --text TEXT`: picks the fonts with the `fontcover.py` rules and prints the setup code in one step (exit 1 and a warning when some characters no usable font draws).

### Changed
- The scripts run on Python 3.9 and newer (was 3.11), so the macOS system `python3` works; a test runs them on 3.9 and compares the output byte for byte.
- The scripts now run on a bare `python3`: font tables are read with a built-in standard-library parser (`_sfnt.py`) and PDFs with a built-in reader (`_minipdf.py`). `fontTools` and `pypdf` are not used at run time (tests still use them to build fixtures and to cross-check the built-in readers).
- SKILL.md is shorter: run the scripts from the user's project folder by their absolute path, which command comes first, which JSON field answers which question, and what to report when a script fails.
- The scripts stop with exit 2 when the current folder is the skill folder or inside it (`error: run the scripts from the user's project folder, not from the skill folder …`), because relative paths would then point into the skill folder.
- Evaluation set: five task cases (broken fonts, faces and names for reportlab, PDF boxes, lost characters) in `evals/fixtures/<case>/`, each stacking several independent traps; every task grader reads the answer file the prompt names, in the simple format the prompt asks for.
- Errors in a non-English locale print the localized `error:` line followed by the same line in English, so logs and agents can always match it.
- `error: not a font file` now says why the file was rejected (bad header, damaged data) and what to pass instead.
- With `--out FILE` and JSON output, a failed run writes a `tofucheck.error/1` report (`code`, English `message`, `details`) to that file instead of leaving an old result in place. stdout stays empty.

### Fixed
- An empty or blank text (`--text ""`, spaces only, an empty `--file` or `--stdin`) is a usage error (exit 2, `no characters to check`) instead of `Result: OK`. The same applies to an empty `verify.py pdf --expect-text` and to `snippet.py --text` for Pillow and reportlab.
- `fontcover.py` handles very long texts quickly (all 20,992 CJK ideographs: 17 s before, under 1 s now). Text summaries list at most 50 rows and 20 code points per line and say how many more the JSON holds.
- A non-UTF-8 text or log (for example CP949) gets an error that says how to convert it. A leading UTF-8 byte order mark is ignored.
- `verify.py` reads PDFs with the built-in reader only and declares no dependencies, so `uv run verify.py` works offline and gives the same result whether or not `pypdf` happens to be installed.
- The built-in PDF reader stops with an error when a compressed stream unpacks to more than 64 MB.
- Code generated by `snippet.py` has English comments in every language, so it is the same for any locale.
