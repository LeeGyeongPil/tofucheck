#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Which installed fonts can draw every character of a text?

Reads the font index (see fontindex.py), drops faces the chosen renderer cannot use
(LastResort, hidden, colour bitmap, no outlines, plus per-renderer limits), then reports:
fonts that cover everything, a greedy fallback chain, characters nothing can draw, and
files in the font folders that could not be read as fonts (``errors``).

Exit codes: 0 the chain covers every character, 1 some characters are uncovered, 2 usage error.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Sequence

from _common import (
    EXIT_FOUND,
    EXIT_OK,
    RENDERERS,
    ToolError,
    add_common_options,
    answer_lines,
    cap_rows,
    dump_json,
    emit,
    extract_chars,
    fmt_cp,
    join_capped,
    make_parser,
    parse_cp,
    project_path,
    read_stdin_text,
    read_text_file,
    require_files,
    run_main,
    shaping_notes,
    t,
)
from fontindex import add_font_options, build_index, cache_from_args, ranges_cover

SCHEMA = "tofucheck.coverage/1"
HELD_BY_LIMIT = 10


# --- renderer rules ------------------------------------------------------------

def exclusion_reason(face: dict[str, Any], renderer: str = "any") -> str | None:
    """Why ``renderer`` cannot (or should not) use this face, or None when it can.

    Codes are stable identifiers; the human text lives in _messages.py as ``reason_<code>``.
    """
    if face["last_resort"]:
        return "last_resort"
    if face["hidden"]:
        return "hidden"
    if face["color"] in ("sbix", "cbdt"):
        return "color_bitmap"
    if face["outline"] == "none":
        return "no_outlines"
    if renderer == "reportlab" and face["outline"] in ("cff", "cff2"):
        return "cff_outlines"
    if renderer == "fpdf2" and face["bitmap_tables"]:
        return "bitmap_tables"
    if renderer == "matplotlib" and face["face"] > 0:
        return "ttc_face"
    return None


def renderer_view(face: dict[str, Any], renderer: str) -> dict[str, Any]:
    """The face as ``renderer`` sees it: reportlab reads its own choice of cmap subtable.

    ``reportlab_ranges`` is only set when that subtable differs from the best Unicode one
    (see _sfnt.reportlab_cmap_ranges), for example a BMP-only (3, 1) table next to a full (0, 4) one.
    """
    if renderer == "reportlab" and face.get("reportlab_ranges") is not None:
        return {**face, "ranges": face["reportlab_ranges"]}
    return face


def _sort_key(face: dict[str, Any]) -> tuple[str, str, int]:
    return (face["full_name"], face["path"], face["face"])


def _covered(face: dict[str, Any], needed: Sequence[int]) -> list[int]:
    return ranges_cover(face["ranges"], needed)


def _entry(face: dict[str, Any], covers: Sequence[int] | None = None) -> dict[str, Any]:
    entry = {"path": face["path"], "face": face["face"], "name": face["full_name"], "outline": face["outline"]}
    if covers is not None:
        entry["covers"] = [fmt_cp(cp) for cp in covers]
    return entry


def find_primary(faces: Sequence[dict[str, Any]], name: str, renderer: str) -> dict[str, Any]:
    wanted = name.casefold()
    matches = sorted(
        (f for f in faces if wanted in (f["family"].casefold(), f["full_name"].casefold())),
        key=lambda f: (f["face"], _sort_key(f)),
    )
    if not matches:
        raise ToolError("err_primary_missing", name=name)
    for face in matches:
        if exclusion_reason(face, renderer) is None:
            return face
    reason = exclusion_reason(matches[0], renderer) or ""
    raise ToolError("err_primary_excluded", name=name, renderer=renderer, reason=reason)


# --- the analysis --------------------------------------------------------------

def analyze(
    chars: list[dict[str, str]],
    ignored: list[dict[str, str]],
    faces: Sequence[dict[str, Any]],
    renderer: str = "any",
    primary: str | None = None,
    top: int | None = 5,
) -> dict[str, Any]:
    needed = [parse_cp(c["cp"]) for c in chars]
    by_cp = {parse_cp(c["cp"]): c for c in chars}
    # 렌더러가 실제로 읽는 cmap 표로 바꿔 본다(reportlab 은 가장 좋은 유니코드 표를 고르지 않는다)
    originals = list(faces)
    faces = [renderer_view(f, renderer) for f in originals]
    reasons = {id(f): exclusion_reason(f, renderer) for f in faces}
    eligible = sorted((f for f in faces if reasons[id(f)] is None), key=_sort_key)
    needed_set = set(needed)
    # 글꼴마다 덮는 글자를 한 번만 계산한다(긴 텍스트에서도 글자 수 × 글꼴 수 번의 이진 탐색)
    cover = {id(f): _covered(f, needed) for f in eligible}

    full = []
    if needed:
        full = [f for f in eligible if len(cover[id(f)]) == len(needed)][:top]

    remaining = set(needed_set)
    chain: list[dict[str, Any]] = []
    primary_info = None
    used: set[int] = set()
    if primary:
        face = find_primary(faces, primary, renderer)
        got = _covered(face, needed)
        got_set = set(got)
        primary_info = {"name": face["full_name"], "missing": [fmt_cp(cp) for cp in needed if cp not in got_set]}
        chain.append(_entry(face, got))
        used.add(id(face))
        remaining -= set(got)
    while remaining:
        best, best_gain = None, []
        for face in eligible:
            if id(face) in used:
                continue
            gain = [cp for cp in cover[id(face)] if cp in remaining]
            if len(gain) > len(best_gain):  # eligible is sorted, so the first of equal gains wins
                best, best_gain = face, gain
        if best is None:
            break
        chain.append(_entry(best, best_gain))
        used.add(id(best))
        remaining -= set(best_gain)

    # 남은 글자를 가진(그러나 쓸 수 없는) 글꼴을 글자별로 모은다 — 글꼴마다 한 번만 훑는다
    left = sorted(remaining)
    holders_of: dict[int, list[dict[str, Any]]] = {cp: [] for cp in left}
    for face, original in sorted(zip(faces, originals), key=lambda pair: _sort_key(pair[0])):
        # 원래 cmap 에는 있는데 이 렌더러가 읽는 표에는 없는 글자도 "가진 글꼴" 로 알려 준다
        for cp in _covered(original, left):
            holders_of[cp].append(face)

    uncovered = []
    for cp in left:
        holders = holders_of[cp]
        if not holders:
            reason = "no_font"
        elif all(reasons[id(f)] == "color_bitmap" for f in holders):
            reason = "color_only"
        else:
            reason = "only_excluded"
        uncovered.append(
            {
                **by_cp[cp],
                "reason": reason,
                "held_by": [
                    {"name": f["full_name"], "excluded_because": reasons[id(f)] or "reportlab_cmap"} for f in holders[:HELD_BY_LIMIT]
                ],
            }
        )

    counts = Counter(r for r in reasons.values() if r)
    return {
        "schema": SCHEMA,
        "renderer": renderer,
        "chars": chars,
        "ignored": ignored,
        "notes": shaping_notes(chars, ignored),
        "primary": primary_info,
        "full_cover": [_entry(f) for f in full],
        "chain": chain,
        "uncovered": uncovered,
        "excluded_counts": dict(sorted(counts.items())),
    }


def _holder_names(item: dict[str, Any]) -> str:
    return ", ".join(f"{h['name']} ({h['excluded_because']})" for h in item["held_by"])


def render_text(result: dict[str, Any], lang: str) -> str:
    lines = [
        t(lang, "t_cov_title", renderer=result["renderer"]),
        t(lang, "t_cov_chars", count=len(result["chars"]), ignored=len(result["ignored"])),
    ]
    primary = result["primary"]
    if primary:
        if primary["missing"]:
            lines.append(t(lang, "t_cov_primary", name=primary["name"], count=len(primary["missing"]), cps=join_capped(primary["missing"], lang)))
        else:
            lines.append(t(lang, "t_cov_primary_ok", name=primary["name"]))
    if result["full_cover"]:
        lines.append(t(lang, "t_cov_full"))
        lines += [f"  {f['name']} [{f['outline']}] face {f['face']} — {f['path']}" for f in result["full_cover"]]
    else:
        lines.append(t(lang, "t_cov_full_none"))
    if result["chain"]:
        lines.append(t(lang, "t_cov_chain"))
        for n, item in enumerate(result["chain"], 1):
            lines.append(
                t(lang, "t_cov_chain_item", n=n, name=item["name"], outline=item["outline"], face=item["face"], path=item["path"], cps=join_capped(item["covers"], lang) or "-")
            )
    if result["uncovered"]:
        lines.append(t(lang, "t_cov_uncovered"))
        rows = []
        for item in result["uncovered"]:
            why = {
                "no_font": lambda: t(lang, "t_cov_why_no_font"),
                "only_excluded": lambda: t(lang, "t_cov_why_only_excluded", holders=_holder_names(item)),
                "color_only": lambda: t(lang, "t_cov_why_color_only", holders=_holder_names(item)),
            }[item["reason"]]()
            rows.append(t(lang, "t_cov_uncovered_item", cp=item["cp"], char=item["char"], name=item["name"], why=why))
        # 글자가 수만 개여도 사람용 요약은 짧게(JSON 은 전부 담는다)
        lines += cap_rows(rows, lang)
    if result.get("errors"):
        lines.append(t(lang, "t_cov_unreadable", count=len(result["errors"])))
        lines += cap_rows([f"  {e['path']} — {e['error']}" for e in result["errors"]], lang)
    if result["notes"]:
        lines.append(t(lang, "t_cov_notes"))
        lines += [f"  {t(lang, code)}" for code in result["notes"]]
    lines.append(t(lang, "t_cov_fail", count=len(result["uncovered"])) if result["uncovered"] else t(lang, "t_cov_pass"))
    return "\n".join(lines) + "\n"


# --- answer lists --------------------------------------------------------------

COVERAGE_ANSWERS = ("fonts", "uncovered", "verdict", "full")


def render_verdict(result: dict[str, Any], lang: str) -> str:
    """``yes``/``no`` on the first line (can these fonts draw every character?), the reason next."""
    if result["uncovered"]:
        cps = join_capped([u["cp"] for u in result["uncovered"]], lang)
        return f"no\n{t(lang, 'v_no', cps=cps)}\n"
    fonts = ", ".join(f"{item['name']} ({project_path(item['path'])} face {item['face']})" for item in result["chain"])
    return f"yes\n{t(lang, 'v_yes', fonts=fonts)}\n"


def render(result: dict[str, Any], fmt: str, lang: str) -> str:
    if fmt == "text":
        return render_text(result, lang)
    if fmt == "fonts":
        # 체인 순서 그대로 "<글꼴 파일> <face 번호>" — 사람이 옮겨 적다 face 를 틀리는 일을 없앤다
        return answer_lines([f"{project_path(item['path'])} {item['face']}" for item in result["chain"]])
    if fmt == "uncovered":
        return answer_lines([item["cp"] for item in result["uncovered"]])
    if fmt == "verdict":
        return render_verdict(result, lang)
    if fmt == "full":
        # 혼자서 텍스트 전체를 그리는 글꼴·face 전부(글꼴 하나만 쓰는 Pillow·fpdf2 용)
        return answer_lines([f"{project_path(item['path'])} {item['face']}" for item in result["full_cover"]])
    return dump_json(result)


# --- command line --------------------------------------------------------------

def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise ValueError(value)
    return number


def _main(argv: list[str], lang: str) -> int:
    parser = make_parser(lang, "coverage_desc", prog="fontcover.py")
    parser.add_argument("--text", default=None, help=t(lang, "opt_text"))
    parser.add_argument("--file", default=None, metavar="PATH", help=t(lang, "opt_file"))
    parser.add_argument("--stdin", action="store_true", help=t(lang, "opt_stdin"))
    parser.add_argument("--renderer", choices=(*RENDERERS, "any"), default="any", help=t(lang, "opt_renderer"))
    parser.add_argument("--primary", default=None, metavar="FAMILY", help=t(lang, "opt_primary"))
    parser.add_argument("--normalize", choices=("nfc",), default=None, help=t(lang, "opt_normalize"))
    parser.add_argument("--top", type=_positive_int, default=5, metavar="N", help=t(lang, "opt_top"))
    add_font_options(parser, lang)
    add_common_options(parser, lang, answers=COVERAGE_ANSWERS, format_help="opt_format_cover")
    args = parser.parse_args(argv)
    lang = args.lang or lang

    given = [args.text is not None, args.file is not None, args.stdin]
    if sum(given) != 1:
        raise ToolError("err_exactly_one")
    # 글꼴 색인·OS 폴더 탐색보다 먼저: 없는 --file·--font 를 한 줄에 모두 알리고 끝낸다
    require_files(text_paths=[args.file], font_specs=args.font)
    if args.text is not None:
        text = args.text
    elif args.file is not None:
        text = read_text_file(args.file)
    else:
        text = read_stdin_text()

    chars, ignored = extract_chars(text, args.normalize)
    if not chars:
        # 빈 텍스트를 "다 덮음(OK)"으로 보고하면 안 된다 — 점검할 것이 없다는 사용 오류
        raise ToolError("err_no_chars", options="--text, --file, --stdin")
    index = build_index(args.font_dir, args.font, cache_from_args(args))
    # --format full 은 --top 과 무관하게 전부를 낸다(답 목록이 잘리면 "전부" 라는 질문에 틀린 답이 된다)
    top = None if args.format == "full" else args.top
    result = analyze(chars, ignored, index["faces"], args.renderer, args.primary, top)
    # 폴더 스캔 중 글꼴로 읽지 못한 파일도 결과에 남긴다(조용히 빠지지 않게)
    result["errors"] = index["errors"]
    emit(render(result, args.format, lang), args.out, lang)
    return EXIT_FOUND if result["uncovered"] else EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    return run_main(_main, None if argv is None else list(argv))


if __name__ == "__main__":
    raise SystemExit(main())
