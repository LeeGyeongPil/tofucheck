#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Check the rendered result, because "the text extracts fine" does not mean the glyphs were drawn.

  verify.py pdf FILE [--expect-text S | --expect-file PATH]
      lists the fonts embedded per page, flags LastResort fonts (placeholder boxes), reports
      expected characters that are absent from the PDF text (fpdf2 silently drops them), and
      finds characters drawn as glyph 0 (the empty .notdef box) even when the text extracts fine.
      --format missing|boxes|unprinted lists one U+XXXX per line; unprinted = expected characters
      that are absent from the text or drawn as glyph 0 (what the printout does not show).
  verify.py log FILE|-
      parses matplotlib and fpdf2 "missing glyph" warnings from a run log.

Exit codes: 0 clean, 1 problems found, 2 usage error.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Sequence

import _minipdf as minipdf
from _common import (
    EXIT_FOUND,
    EXIT_OK,
    LocalizedParser,
    ToolError,
    add_common_options,
    answer_lines,
    cap_rows,
    char_entry,
    dump_json,
    emit,
    extract_chars,
    join_capped,
    make_parser,
    parse_cp,
    read_stdin_text,
    read_text_file,
    require_files,
    run_main,
    t,
)

PDF_SCHEMA = "tofucheck.verify/1"
_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")
_LAST_RESORT = re.compile(r"last\s*resort", re.I)


# --- PDF -----------------------------------------------------------------------

def _clean_name(raw: Any) -> str:
    name = str(raw or "").lstrip("/")
    return _SUBSET_PREFIX.sub("", name)


def _read_with_builtin(path: str, data: bytes) -> minipdf.PdfReport:
    try:
        return minipdf.inspect(data)
    except minipdf.PdfError as exc:
        raise ToolError("err_pdf_read", path=path, detail=str(exc)[:200]) from exc


def inspect_pdf(path: str, expected: str | None) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise ToolError("err_file_not_found", path=path)
    data = p.read_bytes()
    if b"%PDF" not in data[:1024]:
        raise ToolError("err_not_pdf", path=path)
    # 표준 라이브러리 리더만 쓴다: 어떤 환경에서 돌려도 같은 PDF 는 같은 결과가 된다
    page_fonts, pieces, page_zeros, unchecked = _read_with_builtin(path, data)
    fonts: list[dict[str, Any]] = []
    for number, found in enumerate(page_fonts, 1):
        seen: set[tuple[str, str, bool]] = set()
        for font in found:
            key = (font["name"], font["subtype"], font["embedded"])
            if key not in seen:
                seen.add(key)
                fonts.append({"page": number, **font})
    pages = len(page_fonts)

    present = {ord(c) for c in "".join(pieces)}
    missing: list[dict[str, str]] = []
    if expected is not None:
        wanted, _ignored = extract_chars(expected)
        missing = [{"cp": c["cp"], "char": c["char"]} for c in wanted if parse_cp(c["cp"]) not in present]
    # 글리프 0(빈 상자)으로 그려진 글자: 텍스트 추출은 멀쩡해도 종이에는 □ 가 찍힌다
    notdef = [{"page": number, **row} for number, rows in enumerate(page_zeros, 1) for row in rows]
    notes = [{"code": "notdef_not_checked", "fonts": unchecked}] if unchecked else []
    return {
        "schema": PDF_SCHEMA,
        "file": path,
        "pages": pages,
        "fonts": fonts,
        "last_resort_fonts": sorted({f["name"] for f in fonts if _LAST_RESORT.search(f["name"])}),
        "not_embedded": sorted({f["name"] for f in fonts if not f["embedded"]}),
        "missing_in_text": missing,
        "notdef_glyphs": notdef,
        "notes": notes,
    }


def render_pdf_text(result: dict[str, Any], lang: str) -> str:
    lines = [t(lang, "t_pdf_title", path=result["file"], pages=result["pages"])]
    for f in result["fonts"]:
        state = t(lang, "t_pdf_embedded" if f["embedded"] else "t_pdf_not_embedded")
        lines.append(t(lang, "t_pdf_font", page=f["page"], name=f["name"] or t(lang, "t_any_font"), subtype=f["subtype"], embedded=state))
    if result["last_resort_fonts"]:
        lines.append(t(lang, "t_pdf_lastresort", names=", ".join(result["last_resort_fonts"])))
    if result["missing_in_text"]:
        lines.append(t(lang, "t_pdf_missing", cps=join_capped([f"{m['cp']} {m['char']}" for m in result["missing_in_text"]], lang)))
    rows = []
    for row in result["notdef_glyphs"]:
        chars = join_capped([f"{c['cp']} {c['char']}" for c in row["chars"]], lang) or t(lang, "t_pdf_notdef_unknown")
        rows.append(t(lang, "t_pdf_notdef", page=row["page"], font=row["font"] or t(lang, "t_any_font"), count=row["count"], chars=chars))
    lines += cap_rows(rows, lang)
    for note in result["notes"]:
        lines.append(t(lang, "note_notdef_unchecked", fonts=", ".join(note["fonts"])))
    lines.append(t(lang, "t_pdf_fail" if _pdf_problem(result) else "t_pdf_pass"))
    return "\n".join(lines) + "\n"


def _pdf_problem(result: dict[str, Any]) -> bool:
    return bool(result["last_resort_fonts"] or result["missing_in_text"] or result["notdef_glyphs"])


# --- answer lists --------------------------------------------------------------

PDF_ANSWERS = ("missing", "boxes", "unprinted")


def _box_cps(result: dict[str, Any]) -> set[str]:
    return {c["cp"] for row in result["notdef_glyphs"] for c in row["chars"]}


def render_boxes(result: dict[str, Any], lang: str, only: set[str] | None = None, extra: Sequence[str] = ()) -> str:
    """Characters drawn as glyph 0, one ``U+XXXX`` per line (``none`` only if every font was checked).

    ``only`` keeps just those code points (the expected text); ``extra`` adds code points (the missing ones).
    """
    boxes = _box_cps(result)
    if only is not None:
        boxes &= only
    cps = sorted(boxes | set(extra), key=parse_cp)
    lines = list(cps)
    for row in result["notdef_glyphs"]:
        if not row["chars"]:
            # 글리프 0 은 찍혔는데 ToUnicode 가 그 코드를 말하지 않는 경우 — 숨기지 않는다
            font = row["font"] or t(lang, "t_any_font")
            lines.append(t(lang, "a_boxes_unknown", page=row["page"], font=font, count=row["count"]))
    if result["last_resort_fonts"]:
        # LastResort 글꼴은 모든 글자를 자리 표시 상자로 그린다 — 이것도 빈 상자다
        lines.append(t(lang, "a_boxes_lastresort", names=", ".join(result["last_resort_fonts"])))
    for note in result["notes"]:
        # 검사하지 못한 글꼴이 있으면 "none" 이라고 단정하지 않는다
        lines.append(t(lang, "a_boxes_unchecked", fonts=", ".join(note["fonts"])))
    return answer_lines(lines)


def render_pdf(result: dict[str, Any], fmt: str, lang: str, expected: str | None = None) -> str:
    if fmt == "text":
        return render_pdf_text(result, lang)
    if fmt == "missing":
        return answer_lines([m["cp"] for m in result["missing_in_text"]])
    if fmt == "boxes":
        return render_boxes(result, lang)
    if fmt == "unprinted":
        # 인쇄물에 제 글자로 안 찍히는 글자 = 텍스트에서 빠진 글자 ∪ 글리프 0(빈 상자)으로 찍힌 기대 글자
        wanted = {c["cp"] for c in extract_chars(expected or "")[0]}
        return render_boxes(result, lang, only=wanted, extra=[m["cp"] for m in result["missing_in_text"]])
    return dump_json(result)


# --- logs ----------------------------------------------------------------------

_MPL_NEW = re.compile(r"Glyph (\d+) \(\\N\{[^}]*\}\) missing from font\(s\) (.*?)\.?\s*$")
_MPL_OLD = re.compile(r"Glyph (\d+)(?: \(\\N\{[^}]*\}\))? missing from current font")
_FPDF = re.compile(r"Font (\S+) is missing the following glyphs: (.*)$")
_FPDF_GLYPH = re.compile(r"'(.)' \(")


def parse_log(text: str) -> list[dict[str, Any]]:
    """Missing-glyph warnings from matplotlib (3.11 and older wording) and fpdf2 logs."""
    found: dict[tuple[str, int], list[str]] = {}

    def add(source: str, cp: int, fonts: Sequence[str]) -> None:
        names = found.setdefault((source, cp), [])
        names += [f for f in fonts if f not in names]

    for line in text.splitlines():
        if (m := _MPL_NEW.search(line)):
            add("matplotlib", int(m.group(1)), [x.strip() for x in m.group(2).split(", ") if x.strip()])
        elif (m := _MPL_OLD.search(line)):
            add("matplotlib-legacy", int(m.group(1)), [])
        elif (m := _FPDF.search(line)):
            font = _clean_name(m.group(1))
            for glyph in _FPDF_GLYPH.finditer(m.group(2)):
                add("fpdf2", ord(glyph.group(1)), [font])
    rows = [{**char_entry(cp), "fonts": fonts, "source": source} for (source, cp), fonts in found.items()]
    for row in rows:
        row.pop("name")
    return sorted(rows, key=lambda r: (parse_cp(r["cp"]), r["source"]))


def render_log_text(missing: list[dict[str, Any]], lang: str) -> str:
    lines = [t(lang, "t_log_title", count=len(missing))]
    rows = [t(lang, "t_log_item", cp=m["cp"], char=m["char"], fonts=", ".join(m["fonts"]) or t(lang, "t_any_font"), source=m["source"]) for m in missing]
    lines += cap_rows(rows, lang)
    lines.append(t(lang, "t_log_fail" if missing else "t_log_pass"))
    return "\n".join(lines) + "\n"


# --- command line --------------------------------------------------------------

def _main(argv: list[str], lang: str) -> int:
    parser = make_parser(lang, "verify_desc", prog="verify.py")
    subs = parser.add_subparsers(dest="command", required=True, parser_class=LocalizedParser)

    pdf = subs.add_parser("pdf", help=t(lang, "verify_pdf_help"), description=t(lang, "verify_pdf_help"))
    pdf.lang = lang
    pdf.add_argument("file", metavar="FILE", help=t(lang, "opt_pdf_file"))
    pdf.add_argument("--expect-text", default=None, metavar="TEXT", help=t(lang, "opt_expect_text"))
    pdf.add_argument("--expect-file", default=None, metavar="PATH", help=t(lang, "opt_expect_file"))
    add_common_options(pdf, lang, answers=PDF_ANSWERS, format_help="opt_format_pdf")

    log = subs.add_parser("log", help=t(lang, "verify_log_help"), description=t(lang, "verify_log_help"))
    log.lang = lang
    log.add_argument("file", metavar="FILE", help=t(lang, "opt_log_file"))
    add_common_options(log, lang)

    args = parser.parse_args(argv)
    lang = args.lang or lang

    if args.command == "pdf":
        if args.expect_text is not None and args.expect_file is not None:
            raise ToolError("err_expect_one")
        # 기대 텍스트 파일과 PDF 가 없으면 읽기 전에 한 줄에 모두 알린다
        require_files(text_paths=[args.expect_file], pdf_paths=[args.file])
        expected = args.expect_text if args.expect_text is not None else (read_text_file(args.expect_file) if args.expect_file else None)
        if expected is not None and not extract_chars(expected)[0]:
            # 기대 텍스트가 비면 "빠진 글자 없음"이 거짓 통과가 된다
            raise ToolError("err_no_expected")
        if args.format in ("missing", "unprinted") and expected is None:
            # 무엇이 빠졌는지는 "있어야 할 텍스트"와 비교해야만 안다
            raise ToolError("err_missing_needs_expected", fmt=args.format)
        result = inspect_pdf(args.file, expected)
        emit(render_pdf(result, args.format, lang, expected), args.out, lang)
        return EXIT_FOUND if _pdf_problem(result) else EXIT_OK

    text = read_stdin_text() if args.file == "-" else read_text_file(args.file)
    missing = parse_log(text)
    if args.format == "text":
        emit(render_log_text(missing, lang), args.out, lang)
    else:
        emit(dump_json({"schema": PDF_SCHEMA, "missing": missing}), args.out, lang)
    return EXIT_FOUND if missing else EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    return run_main(_main, None if argv is None else list(argv))


if __name__ == "__main__":
    raise SystemExit(main())
