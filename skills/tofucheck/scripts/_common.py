# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Shared helpers for the tofucheck scripts: language, character sets, output, exit codes."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, NoReturn, Sequence

from _messages import MESSAGES

EXIT_OK = 0
EXIT_FOUND = 1  # missing glyphs / LastResort found
EXIT_USAGE = 2

ENV_LANG = "TOFUCHECK_LANG"
RENDERERS = ("matplotlib", "pil", "reportlab", "fpdf2")

# Characters that never need a glyph of their own (spacing, controls, joiners, selectors).
ZWJ, ZWNJ = 0x200D, 0x200C
_VS_RANGES = ((0xFE00, 0xFE0F), (0xE0100, 0xE01EF))
_JAMO_RANGES = ((0x1100, 0x11FF), (0xA960, 0xA97F), (0xD7B0, 0xD7FF))


class ToolError(Exception):
    """A usage or environment problem. Printed as one line on stderr, exit code 2."""

    def __init__(self, key: str, **fields: Any) -> None:
        super().__init__(key)
        self.key = key
        self.fields = fields


# --- language ----------------------------------------------------------------

def _lang_from_locale(value: str | None) -> str | None:
    if not value:
        return None
    return "ko" if value.lower().startswith("ko") else "en"


def resolve_lang(cli: str | None = None, env: dict[str, str] | None = None) -> str:
    """Pick ``en`` or ``ko``: --lang, then TOFUCHECK_LANG, then LC_ALL, LC_MESSAGES, LANG."""
    env = os.environ if env is None else env
    if cli in MESSAGES:
        return cli
    for key in (ENV_LANG, "LC_ALL", "LC_MESSAGES", "LANG"):
        raw = env.get(key)
        if raw:
            return _lang_from_locale(raw) or "en"
    return "en"


def pre_option(argv: Sequence[str], name: str) -> str | None:
    """Find ``--name VALUE`` or ``--name=VALUE`` in argv before (or without) the real parser."""
    args = list(argv)
    for i, arg in enumerate(args):
        if arg == name and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return None


def pre_lang(argv: Sequence[str]) -> str | None:
    """Find --lang in argv before the real parser exists (so --help can be translated)."""
    return pre_option(argv, "--lang")


def t(lang: str, key: str, **fields: Any) -> str:
    return MESSAGES[lang][key].format(**fields)


# --- runtime checks ----------------------------------------------------------

def check_python(lang: str, version: tuple[int, ...] | None = None) -> None:
    found = tuple(sys.version_info[:3]) if version is None else version
    if found < (3, 9):
        raise ToolError("err_python", found=".".join(str(x) for x in found[:3]))


# The skill folder: scripts/ and its parent (where SKILL.md lives).
SKILL_DIR = Path(__file__).resolve().parent.parent


def _script_path(main_impl: Any) -> Path:
    """Absolute path of the script whose ``_main`` is running (for the error hint)."""
    module = sys.modules.get(getattr(main_impl, "__module__", ""), None)
    file = getattr(module, "__file__", None)
    return Path(file).resolve() if file else Path(__file__).resolve().parent / "<script>.py"


def check_run_location(script: Path, cwd: Path | None = None) -> None:
    """Refuse to run with the skill folder (or a folder inside it) as the current folder.

    Relative paths the user gave (``fonts/``, ``report.json``) would then point into the
    skill folder: the fonts are not found, or the report lands where nobody looks.
    """
    if cwd is None:
        try:
            cwd = Path.cwd().resolve()
        except OSError:
            return  # 현재 폴더가 지워졌으면 판단하지 않는다
    if cwd == SKILL_DIR or SKILL_DIR in cwd.parents:
        raise ToolError("err_run_from_skill_dir", cwd=str(cwd), script=str(script))


# --- characters --------------------------------------------------------------

def fmt_cp(cp: int) -> str:
    return f"U+{cp:04X}"


def parse_cp(label: str) -> int:
    return int(label[2:], 16)


def is_ignorable(cp: int) -> bool:
    """True for characters tofucheck reports separately instead of checking a glyph for."""
    if cp in (ZWJ, ZWNJ):
        return True
    if any(a <= cp <= b for a, b in _VS_RANGES):
        return True
    return unicodedata.category(chr(cp)) in ("Zs", "Cc", "Zl", "Zp")


def char_entry(cp: int) -> dict[str, str]:
    return {"cp": fmt_cp(cp), "char": chr(cp), "name": unicodedata.name(chr(cp), "")}


def extract_chars(text: str, normalize: str | None = None) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Return (chars to check, ignored chars), each sorted by code point and de-duplicated.

    The text is used exactly as given: a decomposed ``e`` + U+0301 needs both code points,
    because that is what the renderer will be asked to draw.
    """
    if normalize:
        text = unicodedata.normalize(normalize.upper(), text)
    cps = sorted({ord(c) for c in text})
    chars = [char_entry(cp) for cp in cps if not is_ignorable(cp)]
    ignored = [char_entry(cp) for cp in cps if is_ignorable(cp)]
    return chars, ignored


def shaping_notes(chars: list[dict[str, str]], ignored: list[dict[str, str]]) -> list[str]:
    """Codes for things the cmap alone cannot judge (shaping)."""
    notes: list[str] = []
    if any(parse_cp(e["cp"]) in (ZWJ, ZWNJ) or any(a <= parse_cp(e["cp"]) <= b for a, b in _VS_RANGES) for e in ignored):
        notes.append("note_shaping")
    if any(a <= parse_cp(e["cp"]) <= b for e in chars for a, b in _JAMO_RANGES):
        notes.append("note_jamo")
    return notes


def decode_text(data: bytes, path: str) -> str:
    """UTF-8 text; a leading byte order mark (Windows Notepad) is dropped, not checked as a character."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        # CP949 등 다른 인코딩의 로그·텍스트: 변환 방법까지 알려 준다
        raise ToolError("err_read_text", path=path, detail=str(exc)) from exc


def read_text_file(path: str) -> str:
    p = Path(path)
    if not p.is_file():
        raise ToolError("err_file_not_found", path=path)
    try:
        data = p.read_bytes()
    except OSError as exc:
        raise ToolError("err_read_file", path=path, detail=str(exc)) from exc
    return decode_text(data, path)


def read_stdin_text() -> str:
    data = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read().encode("utf-8")
    return decode_text(data, "<stdin>")


def parse_font_spec(spec: str) -> tuple[str, int | None]:
    """Split ``PATH`` or ``PATH:FACE``. A trailing ``:digits`` only counts when PATH itself is not a file."""
    if ":" in spec and not Path(spec).exists():
        head, _, tail = spec.rpartition(":")
        if tail.isdigit() and head:
            return head, int(tail)
    return spec, None


def require_files(
    text_paths: Sequence[str | None] = (),
    pdf_paths: Sequence[str | None] = (),
    font_specs: Sequence[str] = (),
) -> None:
    """Check every input file before any work starts; name all missing ones on one line.

    Order: text files, then PDFs, then fonts, each group in argument order (``PATH:FACE`` is
    reported as ``PATH``). One missing path gives exactly the old single-file message, so
    ``error: file not found: <path>`` stays the line to match. ``None`` and ``-`` (stdin) are skipped.
    """
    # 에이전트가 첫 오류만 보고 디스크를 뒤지다 다시 실행하는 일을 막는다: 없는 입력을 한 번에 모두 알린다
    wanted = [p for p in (*text_paths, *pdf_paths) if p and p != "-"]
    wanted += [parse_font_spec(spec)[0] for spec in font_specs]
    missing: list[str] = []
    for path in wanted:
        if path not in missing and not Path(path).is_file():
            missing.append(path)
    if missing:
        raise ToolError("err_file_not_found", path=", ".join(missing))


# --- output ------------------------------------------------------------------

_PAIR_RE = re.compile(r"\[\n\s+(-?\d+),\n\s+(-?\d+)\n\s+\]")
_CP_LIST_RE = re.compile(r'\[\n(?:\s+"U\+[0-9A-F]{4,6}",?\n)+\s+\]')


def dump_json(data: Any) -> str:
    """Pretty JSON with stable key order; [start, end] pairs and U+XXXX lists stay on one line."""
    text = _PAIR_RE.sub(r"[\1, \2]", json.dumps(data, ensure_ascii=False, indent=2))
    text = _CP_LIST_RE.sub(lambda m: "[" + ", ".join(re.findall(r'"U\+[0-9A-F]+"', m.group(0))) + "]", text)
    return text + "\n"


# Human summaries (--format text) stay short on huge inputs; the JSON output is always complete.
TEXT_ITEM_LIMIT = 20
TEXT_ROW_LIMIT = 50


def join_capped(items: Sequence[str], lang: str, limit: int = TEXT_ITEM_LIMIT) -> str:
    """``a b c … (+N more)`` — at most ``limit`` items on one line of a text summary."""
    shown = " ".join(items[:limit])
    if len(items) > limit:
        shown += " " + t(lang, "t_more_items", count=len(items) - limit)
    return shown


def cap_rows(rows: list[str], lang: str, limit: int = TEXT_ROW_LIMIT) -> list[str]:
    """At most ``limit`` rows of a text summary, then one ``… and N more`` row."""
    if len(rows) <= limit:
        return rows
    return rows[:limit] + [t(lang, "t_more_rows", count=len(rows) - limit)]


WROTE_PREFIX = "wrote: "


def emit(text: str, out: str | None, lang: str) -> None:
    """Write to --out FILE (nothing on stdout) or to stdout.

    With --out, one ``wrote: <absolute path>`` line goes to stderr (same words in every
    language), so whoever ran the script can see exactly where the result landed.
    """
    if out:
        target = Path(out)
        try:
            target.write_text(text, encoding="utf-8")
        except OSError as exc:
            raise ToolError("err_out_write", path=out, detail=str(exc)) from exc
        # 결과 파일의 절대 경로: 에이전트가 엉뚱한 폴더에 쓴 실수를 바로 알아챈다
        sys.stderr.write(f"{WROTE_PREFIX}{target.resolve()}\n")
        return
    sys.stdout.write(text)


def add_common_options(
    parser: argparse.ArgumentParser,
    lang: str,
    *,
    with_format: bool = True,
    answers: Sequence[str] = (),
    format_help: str = "opt_format",
) -> None:
    """--lang, --format (json, text, plus this script's answer lists) and --out."""
    parser.add_argument("--lang", choices=sorted(MESSAGES), default=None, help=t(lang, "opt_lang"))
    if with_format:
        parser.add_argument("--format", choices=("json", "text", *answers), default="json", help=t(lang, format_help))
    parser.add_argument("--out", metavar="FILE", default=None, help=t(lang, "opt_out"))


# --- answer lists (--format fonts|uncovered|verdict|full|unreadable|missing|boxes) ------------------------
# One plain value per line, the shape people paste into a config, a ticket or a CI check:
# ``U+XXXX`` lines, ``<font file> <face>`` lines, or ``yes``/``no`` plus a reason line.
# The values are exactly the ones in the JSON result, so nobody has to copy them by hand.

ANSWER_FORMATS = ("fonts", "uncovered", "verdict", "full", "unreadable", "missing", "boxes")
NONE_LINE = "none"
# 이 오류는 "글꼴이 그 글자를 그릴 수 있나?"에 대한 답이 곧 no 다(글꼴 파일 자체를 쓸 수 없음)
FONT_UNUSABLE_ERRORS = ("err_not_font", "err_bad_face")


def answer_lines(values: Sequence[str]) -> str:
    """One value per line; ``none`` when there is nothing to list."""
    return "\n".join(values or [NONE_LINE]) + "\n"


def project_path(path: str) -> str:
    """A path as the user would type it: relative to the current folder when it is inside it."""
    try:
        return Path(path).resolve().relative_to(Path.cwd().resolve()).as_posix()
    except (ValueError, OSError):
        return path


class LocalizedParser(argparse.ArgumentParser):
    """ArgumentParser whose usage errors are one ``error:`` line with exit code 2."""

    lang = "en"

    def error(self, message: str) -> NoReturn:  # argparse API
        sys.stderr.write(t(self.lang, "usage_error", detail=message) + "\n")
        raise SystemExit(EXIT_USAGE)


def make_parser(lang: str, description_key: str, prog: str | None = None) -> LocalizedParser:
    parser = LocalizedParser(prog=prog, description=t(lang, description_key))
    parser.lang = lang
    return parser


ERROR_SCHEMA = "tofucheck.error/1"


def error_line(exc: ToolError, lang: str) -> str:
    """The human ``error:`` line for ``exc`` in ``lang`` (a raw exclusion code becomes text)."""
    fields = dict(exc.fields)
    reason_key = f"reason_{fields.get('reason')}"
    if reason_key in MESSAGES[lang]:
        fields["reason"] = t(lang, reason_key)
    return t(lang, exc.key, **fields)


def error_report(exc: ToolError) -> dict[str, Any]:
    """Language-independent JSON for a failed run: stable code, English line, raw fields."""
    return {
        "schema": ERROR_SCHEMA,
        "error": {
            "code": exc.key.removeprefix("err_"),
            "message": error_line(exc, "en"),
            "details": {k: v if isinstance(v, (int, str)) else str(v) for k, v in sorted(exc.fields.items())},
        },
    }


def failure_text(exc: ToolError, fmt: str, lang: str) -> str | None:
    """What an ``--out`` file holds when the run failed, or None to leave it alone.

    - json: the ``tofucheck.error/1`` report.
    - answer lists: the error line(s), so a stale answer from an earlier run cannot survive.
      ``verdict`` starts with ``no`` when the font file itself cannot be used — that is the
      answer to "can this font draw the text?".
    - text: nothing (a human summary is not a data file).
    """
    if fmt == "json":
        return dump_json(error_report(exc))
    if fmt not in ANSWER_FORMATS:
        return None
    lines = [error_line(exc, lang)]
    if lang != "en":
        lines.append(error_line(exc, "en"))
    if fmt == "verdict" and exc.key in FONT_UNUSABLE_ERRORS:
        lines.insert(0, "no")
    return "\n".join(lines) + "\n"


def _write_error_report(args: Sequence[str], exc: ToolError, json_by_default: bool, lang: str) -> None:
    """With ``--out FILE`` and a data format, the file holds the error instead of a result.

    This keeps a stale result from an earlier run from looking like the answer, and gives
    whoever reads the file the error. stdout stays empty either way.
    """
    out = pre_option(args, "--out")
    fmt = pre_option(args, "--format") or ("json" if json_by_default else "text")
    if not out or exc.key in ("err_out_write", "err_run_from_skill_dir"):
        return  # 스킬 폴더 안에서 실행한 경우에는 그 폴더에 아무것도 쓰지 않는다
    text = failure_text(exc, fmt, lang)
    if text is None:
        return
    try:
        Path(out).write_text(text, encoding="utf-8")
    except OSError:
        pass  # the stderr line already says what went wrong


def run_main(main_impl, argv: Sequence[str] | None, *, json_by_default: bool = True) -> int:
    """Run ``main_impl(argv, lang)`` and turn ToolError into an ``error:`` message on stderr.

    The first line follows the chosen language. When that language is not English, the
    English line follows as a second line, so logs, scripts and agents can always match
    ``error: <problem>: <path>`` no matter the user's locale. Exit code 2, stdout empty.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    lang = resolve_lang(pre_lang(args))
    try:
        check_python(lang)
        check_run_location(_script_path(main_impl))
        return main_impl(args, lang)
    except ToolError as exc:
        # 사람이 읽는 문구(선택 언어) + 언어와 무관한 영어 문구(로그·에이전트가 그대로 인용)
        sys.stderr.write(error_line(exc, lang) + "\n")
        if lang != "en":
            sys.stderr.write(error_line(exc, "en") + "\n")
        _write_error_report(args, exc, json_by_default, lang)
        return EXIT_USAGE
