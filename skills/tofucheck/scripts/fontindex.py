#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Index every installed font face by its cmap (which code points it can draw).

The index is the ground truth the other tofucheck scripts work from: instead of guessing a
font name, ask which faces really contain the characters. Output is JSON on stdout.

Exit codes: 0 ok, 2 usage error (for example no font files found).
"""

from __future__ import annotations

import bisect
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Sequence

from _sfnt import SfntError, read_font_file
from _common import (
    EXIT_OK,
    ToolError,
    add_common_options,
    answer_lines,
    dump_json,
    emit,
    make_parser,
    parse_font_spec,
    project_path,
    run_main,
    t,
)

SCHEMA = "tofucheck.index/1"
FONT_SUFFIXES = (".ttf", ".otf", ".ttc", ".otc")
CACHE_VERSION = 2
READER_VERSION = "sfnt-2"  # bump when _sfnt.py changes what it reports
CACHE_MAX_ENTRIES = 50_000
ENV_CACHE_DIR = "TOFUCHECK_CACHE_DIR"
_LAST_RESORT_RE = re.compile(r"last\s*resort", re.I)


class FontReadError(Exception):
    """A file that is not a readable font."""


# --- folders -------------------------------------------------------------------

def default_font_dirs(platform: str | None = None, env: dict[str, str] | None = None) -> list[str]:
    """OS system folders plus the per-user folder(s)."""
    platform = sys.platform if platform is None else platform
    env = dict(os.environ) if env is None else env
    home = env.get("HOME") or str(Path.home())
    if platform == "darwin":
        return ["/System/Library/Fonts", "/Library/Fonts", f"{home}/Library/Fonts"]
    if platform.startswith("win"):
        windir = env.get("WINDIR") or env.get("SystemRoot") or r"C:\Windows"
        local = env.get("LOCALAPPDATA") or f"{home}\\AppData\\Local"
        return [f"{windir}\\Fonts", f"{local}\\Microsoft\\Windows\\Fonts"]
    xdg = env.get("XDG_DATA_HOME") or f"{home}/.local/share"
    return ["/usr/share/fonts", "/usr/local/share/fonts", f"{xdg}/fonts", f"{home}/.fonts"]


def find_font_files(dirs: Sequence[str]) -> list[str]:
    """Real paths of all font files under ``dirs`` (symlinks resolved, duplicates dropped, sorted)."""
    found: set[str] = set()
    for top in dirs:
        seen_dirs: set[str] = set()
        for root, subdirs, files in os.walk(top, followlinks=True, onerror=lambda _e: None):
            real_root = os.path.realpath(root)
            if real_root in seen_dirs:
                subdirs[:] = []  # symlink loop
                continue
            seen_dirs.add(real_root)
            subdirs.sort()
            for name in files:
                if name.lower().endswith(FONT_SUFFIXES):
                    found.add(os.path.realpath(os.path.join(root, name)))
    return sorted(found)


# --- reading one file ----------------------------------------------------------

def _ranges(codes: Sequence[int]) -> list[list[int]]:
    out: list[list[int]] = []
    for cp in sorted(codes):
        if out and cp == out[-1][1] + 1:
            out[-1][1] = cp
        else:
            out.append([cp, cp])
    return out


def ranges_contain(ranges: Sequence[Sequence[int]], cp: int) -> bool:
    """True when ``cp`` falls inside one of the sorted [start, end] ranges."""
    i = bisect.bisect_right([r[0] for r in ranges], cp) - 1
    return i >= 0 and ranges[i][0] <= cp <= ranges[i][1]


def ranges_cover(ranges: Sequence[Sequence[int]], cps: Sequence[int]) -> list[int]:
    """The code points of ``cps`` (order kept) that fall inside the sorted ranges.

    Builds the list of range starts once, so checking a long text costs one bisect per character.
    """
    starts = [r[0] for r in ranges]
    found = []
    for cp in cps:
        i = bisect.bisect_right(starts, cp) - 1
        if i >= 0 and ranges[i][0] <= cp <= ranges[i][1]:
            found.append(cp)
    return found


def face_record(path: str, index: int, info: dict[str, Any]) -> dict[str, Any]:
    full = info["full"] or Path(path).stem
    family = info["family"] or full
    postscript = info["postscript"]
    ranges = info["ranges"]
    return {
        "path": path,
        "face": index,
        "full_name": full,
        "family": family,
        "postscript_name": postscript,
        "hidden": any(n.startswith(".") for n in (full, family, postscript)),
        "last_resort": any(_LAST_RESORT_RE.search(n) for n in (full, family, postscript)),
        "outline": info["outline"],
        "color": info["color"],
        "bitmap_tables": info["bitmap_tables"],
        "count": sum(b - a + 1 for a, b in ranges),
        "ranges": ranges,
        "reportlab_ranges": info["reportlab_ranges"],
    }


def read_faces(path: str) -> list[dict[str, Any]]:
    """Parse every face of one font file. Raises FontReadError for anything that is not a font."""
    try:
        return [face_record(path, i, info) for i, info in enumerate(read_font_file(path))]
    except SfntError as exc:
        raise FontReadError(str(exc)[:200]) from exc


# --- cache ---------------------------------------------------------------------

def default_cache_file(platform: str | None = None, env: dict[str, str] | None = None) -> Path:
    platform = sys.platform if platform is None else platform
    env = dict(os.environ) if env is None else env
    if env.get(ENV_CACHE_DIR):
        return Path(env[ENV_CACHE_DIR]) / "index.json"
    home = env.get("HOME") or str(Path.home())
    if platform == "darwin":
        base = Path(home) / "Library" / "Caches"
    elif platform.startswith("win"):
        base = Path(env.get("LOCALAPPDATA") or Path(home) / "AppData" / "Local")
    else:
        base = Path(env.get("XDG_CACHE_HOME") or Path(home) / ".cache")
    return base / "tofucheck" / "index.json"


def _tool_version() -> str:
    return READER_VERSION


def load_cache(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("version") != CACHE_VERSION or data.get("reader") != _tool_version():
        return {}
    entries = data.get("entries")
    return entries if isinstance(entries, dict) else {}


def save_cache(path: Path | None, entries: dict[str, Any]) -> None:
    """Best effort: a read-only home folder or sandbox just means no cache."""
    if path is None:
        return
    if len(entries) > CACHE_MAX_ENTRIES:
        entries = dict(list(entries.items())[-CACHE_MAX_ENTRIES:])
    payload = {"version": CACHE_VERSION, "reader": _tool_version(), "entries": entries}
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


# --- the index -----------------------------------------------------------------

def build_index(
    font_dirs: Sequence[str] = (),
    font_specs: Sequence[str] = (),
    cache_file: Path | None = None,
) -> dict[str, Any]:
    """Index faces from folders and explicit files.

    ``font_dirs``/``font_specs`` replace the OS defaults when either is given.
    A spec is ``PATH`` or ``PATH:FACE``. Unreadable files found by scanning go to ``errors``;
    an explicitly named file that is not a font raises ToolError.
    """
    explicit: dict[str, int | None] = {}
    for spec in font_specs:
        path, face = parse_font_spec(spec)
        if not Path(path).is_file():
            raise ToolError("err_file_not_found", path=path)
        explicit[os.path.realpath(path)] = face
    if font_dirs or font_specs:
        dirs = list(font_dirs)
        for d in dirs:
            if not Path(d).is_dir():
                raise ToolError("err_dir_not_found", path=d)
    else:
        dirs = [d for d in default_font_dirs() if Path(d).is_dir()]
    files = sorted(set(find_font_files(dirs)) | set(explicit))

    cache = load_cache(cache_file)
    entries: dict[str, Any] = {}
    faces: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for path in files:
        try:
            stat = os.stat(path)
        except OSError as exc:
            errors.append({"path": path, "error": str(exc)})
            continue
        hit = cache.get(path)
        if isinstance(hit, dict) and hit.get("size") == stat.st_size and hit.get("mtime_ns") == stat.st_mtime_ns:
            entry = hit
        else:
            try:
                entry = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns, "faces": read_faces(path)}
            except FontReadError as exc:
                entry = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns, "error": str(exc)}
        entries[path] = entry
        if "error" in entry:
            if path in explicit:
                raise ToolError("err_not_font", path=path, detail=entry["error"])
            errors.append({"path": path, "error": entry["error"]})
            continue
        wanted = explicit.get(path)
        file_faces = entry["faces"]
        if wanted is not None:
            if wanted >= len(file_faces):
                raise ToolError("err_bad_face", face=wanted, path=path, count=len(file_faces))
            file_faces = [file_faces[wanted]]
        faces.extend(file_faces)
    if cache_file is not None:
        merged = {p: e for p, e in {**cache, **entries}.items() if p in entries or os.path.exists(p)}
        save_cache(cache_file, merged)
    if not files:
        raise ToolError("err_no_fonts", dirs=", ".join(dirs) or "(none)")
    return {"schema": SCHEMA, "dirs": dirs, "faces": faces, "errors": errors}


def render_text(index: dict[str, Any], lang: str) -> str:
    files = len({f["path"] for f in index["faces"]})
    lines = [t(lang, "t_idx_title", faces=len(index["faces"]), files=files, errors=len(index["errors"]))]
    for f in index["faces"]:
        flags = " ".join(
            x for x, on in (("hidden", f["hidden"]), ("last_resort", f["last_resort"]), (f["color"] or "", f["color"])) if on
        )
        lines.append(
            t(lang, "t_idx_item", name=f["full_name"], outline=f["outline"], face=f["face"], flags=flags, count=f["count"], path=f["path"])
        )
    lines += [t(lang, "t_idx_error", path=e["path"], error=e["error"]) for e in index["errors"]]
    return "\n".join(lines) + "\n"


def add_font_options(parser: Any, lang: str) -> None:
    parser.add_argument("--font-dir", action="append", default=[], metavar="DIR", help=t(lang, "opt_font_dir"))
    parser.add_argument("--font", action="append", default=[], metavar="PATH[:FACE]", help=t(lang, "opt_font"))
    parser.add_argument("--cache", metavar="FILE", default=None, help=t(lang, "opt_cache"))
    parser.add_argument("--no-cache", action="store_true", help=t(lang, "opt_no_cache"))


def cache_from_args(args: Any) -> Path | None:
    if args.no_cache:
        return None
    return Path(args.cache) if args.cache else default_cache_file()


INDEX_ANSWERS = ("unreadable",)


def render(index: dict[str, Any], fmt: str, lang: str) -> str:
    if fmt == "text":
        return render_text(index, lang)
    if fmt == "unreadable":
        # 글꼴로 아예 읽을 수 없는 파일(손상·잘림·글꼴 아님)을 사용자가 친 경로 그대로 한 줄씩
        return answer_lines([project_path(e["path"]) for e in index["errors"]])
    return dump_json(index)


def _main(argv: list[str], lang: str) -> int:
    parser = make_parser(lang, "fontindex_desc", prog="fontindex.py")
    add_common_options(parser, lang, answers=INDEX_ANSWERS, format_help="opt_format_index")
    add_font_options(parser, lang)
    args = parser.parse_args(argv)
    lang = args.lang or lang
    index = build_index(args.font_dir, args.font, cache_from_args(args))
    emit(render(index, args.format, lang), args.out, lang)
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    return run_main(_main, None if argv is None else list(argv))


if __name__ == "__main__":
    raise SystemExit(main())
