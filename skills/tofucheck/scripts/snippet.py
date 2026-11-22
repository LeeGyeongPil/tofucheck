#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Print renderer setup code with exact font paths and face numbers.

Input is a coverage result (``--from coverage.json``), font folders plus the text
(``--font-dir DIR --text TEXT``: the coverage step runs here, same rules as fontcover.py),
or explicit fonts (``--font PATH[:FACE]`` in fallback order, plus ``--text`` for Pillow and
reportlab). Fonts the renderer cannot use are refused with a message that says why.

Exit codes: 0 ok, 1 code written but some characters no usable font draws (--font-dir),
2 usage error (including a font the renderer cannot use).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Sequence

from _common import (
    EXIT_FOUND,
    EXIT_OK,
    RENDERERS,
    ToolError,
    add_common_options,
    dump_json,
    emit,
    extract_chars,
    make_parser,
    parse_cp,
    parse_font_spec,
    read_text_file,
    require_files,
    run_main,
    t,
)
from fontcover import SCHEMA as COVERAGE_SCHEMA
from fontcover import analyze, exclusion_reason, renderer_view
from fontindex import FontReadError, build_index, default_cache_file, ranges_cover, read_faces

DEFAULT_SIZE = 12


# --- collecting the fonts ------------------------------------------------------

def _face_record(path: str, face: int) -> dict[str, Any]:
    if not Path(path).is_file():
        raise ToolError("err_file_not_found", path=path)
    try:
        faces = read_faces(path)
    except FontReadError as exc:
        raise ToolError("err_not_font", path=path, detail=str(exc)) from exc
    if face >= len(faces):
        raise ToolError("err_bad_face", face=face, path=path, count=len(faces))
    return faces[face]


def _check(face: dict[str, Any], renderer: str) -> None:
    reason = exclusion_reason(face, renderer)
    if reason == "cff_outlines":
        raise ToolError("err_reportlab_cff", path=face["path"])
    if reason:
        raise ToolError("err_renderer_excluded", renderer=renderer, path=face["path"], face=face["face"], reason=reason)


def fonts_from_coverage(path: str, renderer: str) -> list[dict[str, Any]]:
    """Chain entries of a fontcover.py result: [{path, face, name, assign: [cp...]}]."""
    if not Path(path).is_file():
        raise ToolError("err_file_not_found", path=path)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ToolError("err_bad_coverage", path=path) from exc
    if not isinstance(data, dict) or data.get("schema") != COVERAGE_SCHEMA or not isinstance(data.get("chain"), list):
        raise ToolError("err_bad_coverage", path=path)
    if not data["chain"]:
        raise ToolError("err_no_chain")
    fonts = []
    for item in data["chain"]:
        face = _face_record(item["path"], int(item["face"]))
        _check(face, renderer)
        fonts.append({"path": face["path"], "face": face["face"], "name": face["full_name"],
                      "assign": [parse_cp(c) for c in item.get("covers", [])]})
    return fonts


def fonts_from_specs(specs: Sequence[str], renderer: str, text: str | None) -> list[dict[str, Any]]:
    """Explicit fonts in the order given; a .ttc without :FACE means face 0."""
    faces = []
    for spec in specs:
        path, face = parse_font_spec(spec)
        index = build_index([], [f"{path}:{face or 0}"], None)
        record = index["faces"][0]
        _check(record, renderer)
        faces.append(record)
    chars = [parse_cp(c["cp"]) for c in extract_chars(text or "")[0]]
    fonts = []
    taken: set[int] = set()
    for record in faces:
        # reportlab 은 자기가 고른 cmap 표만 읽는다 — fontcover.py 와 같은 규칙
        mine = ranges_cover(renderer_view(record, renderer)["ranges"], [cp for cp in chars if cp not in taken])
        taken.update(mine)
        fonts.append({"path": record["path"], "face": record["face"], "name": record["full_name"], "assign": mine})
    return fonts


def fonts_from_folders(dirs: Sequence[str], renderer: str, text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Run the coverage step here (same rules as fontcover.py) and use its chain.

    Returns the fonts and the code points no usable font draws.
    """
    chars, ignored = extract_chars(text)
    if not chars:
        raise ToolError("err_no_chars", options="--text, --file")
    index = build_index(dirs, [], default_cache_file())
    result = analyze(chars, ignored, index["faces"], renderer)
    if not result["chain"]:
        raise ToolError("err_no_chain")
    fonts = [
        {"path": item["path"], "face": item["face"], "name": item["name"], "assign": [parse_cp(c) for c in item["covers"]]}
        for item in result["chain"]
    ]
    return fonts, [item["cp"] for item in result["uncovered"]]


# --- code generation -----------------------------------------------------------

# Generated code is code, not UI: every comment in it is English in every language, so the
# output is the same bytes for any locale (--lang only changes help and error messages).
HEADER = "# Generated by tofucheck snippet.py for {renderer}. Paths and face numbers come from the font index.\n"


def _header(lang: str, renderer: str) -> str:
    return HEADER.format(renderer=renderer)


def _one_line(name: str) -> str:
    return " ".join(name.split())


def _assign_block(fonts: list[dict[str, Any]]) -> str:
    rows = sorted((cp, i) for i, f in enumerate(fonts) for cp in f["assign"])
    body = "".join(f"    0x{cp:04X}: {i},  # {chr(cp)}\n" for cp, i in rows)
    return (
        "# Code point -> index in FONTS (from the coverage result). Spaces and joiners are not listed:\n"
        "# they stay with the previous run's font. A character listed nowhere is drawn by font 0.\n"
        f"ASSIGN = {{\n{body}}}\n"
    )


_SPLIT_RUNS = '''

def split_runs(text):
    """Split text into (font_index, substring) runs, one font per run."""
    runs = []
    current = 0
    for ch in text:
        current = ASSIGN.get(ord(ch), current)
        if runs and runs[-1][0] == current:
            runs[-1] = (current, runs[-1][1] + ch)
        else:
            runs.append((current, ch))
    return runs
'''


def gen_matplotlib(fonts: list[dict[str, Any]], size: int | None, lang: str) -> str:
    files = "".join(f"    {f['path']!r},  # {_one_line(f['name'])} (face {f['face']})\n" for f in fonts)
    code = _header(lang, "matplotlib") + f'''import re

import matplotlib
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties

# Fallback chain: for each character, the first font in the list that has it draws it.
FONT_FILES = [
{files}]

if len(FONT_FILES) > 1 and tuple(int(n) for n in re.findall(r"\\d+", matplotlib.__version__)[:2]) < (3, 6):
    raise RuntimeError("matplotlib < 3.6 cannot fall back between fonts: upgrade matplotlib, or use one font that covers everything")

families = []
for path in FONT_FILES:
    font_manager.fontManager.addfont(path)
    name = FontProperties(fname=path).get_name()
    if name not in families:
        families.append(name)

matplotlib.rcParams["font.family"] = families + ["DejaVu Sans"]
try:
    # matplotlib 3.11+: report missing glyphs as warnings instead of drawing LastResort placeholder boxes.
    matplotlib.rcParams["font.enable_last_resort"] = False
except KeyError:
    pass
'''
    if size is not None:
        code += f'matplotlib.rcParams["font.size"] = {size}\n'
    return code


def gen_pil(fonts: list[dict[str, Any]], size: int, lang: str) -> str:
    rows = "".join(f"    ({f['path']!r}, {f['face']}),  # {_one_line(f['name'])}\n" for f in fonts)
    return (
        _header(lang, "pil")
        + f"from PIL import Image, ImageDraw, ImageFont  # noqa: F401\n\nSIZE = {size}\n\n"
        + f"# (path, face number): pass the face number as ImageFont.truetype(..., index=face).\nFONTS = [\n{rows}]\n\n"
        + _assign_block(fonts)
        + _SPLIT_RUNS
        + '''

_loaded = {}


def load_font(index, size=SIZE):
    key = (index, size)
    if key not in _loaded:
        path, face = FONTS[index]
        _loaded[key] = ImageFont.truetype(path, size, index=face)
    return _loaded[key]


def draw_runs(draw, xy, text, size=SIZE, fill="black"):
    """Draw text run by run, each run with the font that has its characters. Returns the end x."""
    x, y = xy
    for index, run in split_runs(text):
        font = load_font(index, size)
        draw.text((x, y), run, font=font, fill=fill)
        x += font.getlength(run)
    return x
'''
    )


def gen_reportlab(fonts: list[dict[str, Any]], size: int, lang: str) -> str:
    rows = "".join(
        f"    ({'TofuFont' + str(i)!r}, {f['path']!r}, {f['face']}),  # {_one_line(f['name'])}\n" for i, f in enumerate(fonts)
    )
    return (
        _header(lang, "reportlab")
        + f"from xml.sax.saxutils import escape\n\nfrom reportlab.pdfbase import pdfmetrics\nfrom reportlab.pdfbase.ttfonts import TTFont\n\nSIZE = {size}\n\n"
        + f"# (registered name, path, subfontIndex)\nFONTS = [\n{rows}]\n"
        + "for font_name, font_path, face in FONTS:\n    pdfmetrics.registerFont(TTFont(font_name, font_path, subfontIndex=face))\n\n"
        + _assign_block(fonts)
        + _SPLIT_RUNS
        + '''

def draw_runs(canvas, x, y, text, size=SIZE):
    """canvas.drawString for mixed text: switches font per run. Returns the end x."""
    for index, run in split_runs(text):
        font_name = FONTS[index][0]
        canvas.setFont(font_name, size)
        canvas.drawString(x, y, run)
        x += pdfmetrics.stringWidth(run, font_name, size)
    return x


def paragraph_markup(text):
    """Markup for reportlab Paragraph: one <font name=...> element per run."""
    return "".join('<font name="%s">%s</font>' % (FONTS[i][0], escape(run)) for i, run in split_runs(text))
'''
    )


def gen_fpdf2(fonts: list[dict[str, Any]], size: int, lang: str) -> str:
    rows = "".join(
        f"    ({'TofuFont' + str(i)!r}, {f['path']!r}, {f['face']}),  # {_one_line(f['name'])}\n" for i, f in enumerate(fonts)
    )
    return _header(lang, "fpdf2") + f'''SIZE = {size}

# (registered name, path, face number). The first font is the main one; the rest are fallbacks.
FONTS = [
{rows}]


def configure(pdf, size=SIZE):
    """Register the chain on an FPDF object and select the main font."""
    for font_name, font_path, face in FONTS:
        if face:
            pdf.add_font(font_name, fname=font_path, collection_font_number=face)
        else:
            pdf.add_font(font_name, fname=font_path)
    pdf.set_font(FONTS[0][0], size=size)
    pdf.set_fallback_fonts([font_name for font_name, _path, _face in FONTS[1:]])
'''


GENERATORS = {"matplotlib": gen_matplotlib, "pil": gen_pil, "reportlab": gen_reportlab, "fpdf2": gen_fpdf2}


def generate(renderer: str, fonts: list[dict[str, Any]], size: int | None, lang: str) -> str:
    if renderer == "matplotlib":
        return gen_matplotlib(fonts, size, lang)
    return GENERATORS[renderer](fonts, size or DEFAULT_SIZE, lang)


# --- command line --------------------------------------------------------------

def _main(argv: list[str], lang: str) -> int:
    parser = make_parser(lang, "snippet_desc", prog="snippet.py")
    parser.add_argument("--renderer", choices=RENDERERS, required=True, help=t(lang, "opt_snip_renderer"))
    parser.add_argument("--from", dest="from_file", default=None, metavar="coverage.json", help=t(lang, "opt_from"))
    parser.add_argument("--font", action="append", default=[], metavar="PATH[:FACE]", help=t(lang, "opt_snip_font"))
    parser.add_argument("--font-dir", action="append", default=[], metavar="DIR", help=t(lang, "opt_snip_font_dir"))
    parser.add_argument("--size", type=int, default=None, metavar="PT", help=t(lang, "opt_size"))
    parser.add_argument("--text", default=None, help=t(lang, "opt_snip_text"))
    parser.add_argument("--file", default=None, metavar="PATH", help=t(lang, "opt_snip_file"))
    parser.add_argument("--format", choices=("text", "json"), default="text", help=t(lang, "opt_snip_format"))
    add_common_options(parser, lang, with_format=False)
    args = parser.parse_args(argv)
    lang = args.lang or lang

    # 실제로 쓸 입력 파일(--from 또는 --file, 그리고 --font)이 없으면 한 줄에 모두 알리고 끝낸다
    text_file = args.file if args.text is None else None  # --text 가 있으면 --file 은 읽지 않는다
    if args.from_file:
        require_files(text_paths=[args.from_file])
    elif args.font_dir:
        require_files(text_paths=[text_file])
    elif args.font:
        require_files(text_paths=[text_file], font_specs=args.font)

    uncovered: list[str] = []
    if args.from_file:
        fonts = fonts_from_coverage(args.from_file, args.renderer)
    elif args.font_dir:
        text = args.text if args.text is not None else (read_text_file(args.file) if args.file else None)
        if text is None:
            raise ToolError("err_snippet_text", renderer=args.renderer)
        fonts, uncovered = fonts_from_folders(args.font_dir, args.renderer, text)
    elif args.font:
        text = args.text if args.text is not None else (read_text_file(args.file) if args.file else None)
        if text is None and args.renderer in ("pil", "reportlab"):
            raise ToolError("err_snippet_text", renderer=args.renderer)
        if text is not None and args.renderer in ("pil", "reportlab") and not extract_chars(text)[0]:
            # 빈 텍스트면 글꼴에 배정할 글자가 없어 뒤쪽 글꼴이 조용히 안 쓰인다
            raise ToolError("err_no_chars", options="--text, --file")
        fonts = fonts_from_specs(args.font, args.renderer, text)
    else:
        raise ToolError("err_snippet_input")

    code = generate(args.renderer, fonts, args.size, lang)
    if args.format == "json":
        summary = [{"path": f["path"], "face": f["face"], "name": f["name"]} for f in fonts]
        emit(dump_json({"renderer": args.renderer, "fonts": summary, "code": code}), args.out, lang)
    else:
        emit(code, args.out, lang)
    if uncovered:
        # 코드는 썼지만 어떤 글꼴도 못 그리는 글자가 남았다 — 조용히 넘어가지 않는다
        sys.stderr.write(t(lang, "warn_snip_uncovered", cps=" ".join(uncovered)) + "\n")
        return EXIT_FOUND
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    return run_main(_main, None if argv is None else list(argv), json_by_default=False)


if __name__ == "__main__":
    raise SystemExit(main())
