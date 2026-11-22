# Pitfalls

## The traps in short

- Never pick a font by its name; brand and system font names do not say which characters they hold.
- LastResort "has" every character but draws boxes, so it never counts as covering anything (details below).
- reportlab cannot use CFF outlines, and the extension does not tell: a `.ttf` can hold CFF and a `.otf` can hold glyf outlines. `--renderer reportlab` checks the outline table, not the name.
- reportlab reads one cmap table per font (the last Windows one), not the best one: a character above U+FFFF can be in the font for Pillow and still missing for reportlab. Always pass the real `--renderer` (see the renderer rules reference).
- In a `.ttc` the face number matters and face 0 is often wrong: use the face the script gives.
- A PDF whose text copies fine can still print boxes or lose characters: always run `verify.py pdf` (glyph 0 below).

## LastResort covers everything and draws nothing useful

LastResort is a fallback font that maps nearly every code point to a placeholder box. A plain "which font covers the most characters" query ranks it first. tofucheck marks a face `last_resort` when its family, full or PostScript name contains `LastResort` or `Last Resort`, and never offers it. `verify.py pdf` reports it as `last_resort_fonts` when it is embedded in a PDF, even if the PDF text extracts perfectly (matplotlib 3.11 does exactly this).

## Glyph 0: the text copies fine, the page shows a box

Glyph 0 (`.notdef`) is the empty box a font draws for a character it does not have. A PDF writer can draw glyph 0 and still write the right character into the text layer (ToUnicode), so copying the text or `grep` shows nothing wrong. `verify.py pdf` reads the content streams and reports every code that draws glyph 0 as `notdef_glyphs[{page, font, count, chars}]` (exit 1); `chars` is what the text layer claims was drawn.

- Checked: Type0 (CID) fonts with an Identity-H or Identity-V encoding, with no CIDToGIDMap, `/Identity`, or a CIDToGIDMap stream (fpdf2 and matplotlib `pdf.fonttype: 42` write these).
- Not checked: one-byte simple fonts (reportlab TrueType, matplotlib `pdf.fonttype: 3`) and fonts with an embedded CMap. They are listed in `notes` as `notdef_not_checked`; use `--expect-text` and the pre-check with `fontcover.py` for them.
- Seen in practice (matplotlib 3.11.2, `pdf.fonttype: 42`, LastResort off): characters the font lacks are drawn as glyph 0 while the text layer keeps them, so `missing_in_text` is empty and only `notdef_glyphs` shows the problem. fpdf2 2.9.0 removes such characters instead (`missing_in_text`), and reportlab 5.1.0 leaves them out of the text layer.
- When the text layer has no character for code 0, `chars` is empty; `--expect-text` then shows which characters are missing.

## Hidden faces and collection numbers

A face whose name starts with a dot is a hidden system face (macOS `.Apple SD Gothic NeoI`). In a `.ttc`, face numbers are not stable across systems, so use the `face` value from the chain instead of guessing 0 or 1.

## Characters nothing covers

`uncovered` entries carry `held_by`: the faces that do have the character and why they were excluded. For CJK Extension B and above (U+20000 and up) the usual answer is `no_font` or `only_excluded`: install a font that includes them, then run again. tofucheck never downloads or copies fonts.

## Colour fonts

Colour bitmap fonts (`sbix`, `CBDT`, such as Apple Color Emoji) are excluded for every renderer. A character only they have is reported as `color_only`. Colour vector fonts (`COLR`) are indexed with `color: "colr"` and allowed.

## What the cmap cannot tell

The check answers whether a code point has a glyph. It does not run shaping, so these can still go wrong even when everything is "covered": ZWJ emoji sequences, variation selectors, conjoining Hangul jamo, Indic and Arabic ligatures. Zero-width joiners, variation selectors and whitespace are listed under `ignored`, and a `notes` entry appears when they are present.

## Text is checked as given

NFD input (`e` plus U+0301) needs both code points, because that is what the renderer will be asked to draw. Add `--normalize nfc` to check the composed form instead, and render the composed form too.

## Fonts the index cannot see

Only these folders are indexed unless you pass `--font-dir`: macOS `/System/Library/Fonts`, `/Library/Fonts`, `~/Library/Fonts`; Linux `/usr/share/fonts`, `/usr/local/share/fonts`, `~/.local/share/fonts`, `~/.fonts`; Windows `%WINDIR%\Fonts` and the per-user fonts folder. Downloaded macOS fonts in other system asset folders and app-bundled fonts need an explicit `--font-dir`.

## Cache

The index is cached per font file (size and modification time) in the OS cache folder, or in `TOFUCHECK_CACHE_DIR`. A folder that cannot be written simply means no cache; use `--no-cache` to skip it.
