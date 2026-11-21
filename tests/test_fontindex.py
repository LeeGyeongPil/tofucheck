"""AC-2: face index, flags, de-duplication, error handling, cache."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

import fontindex
from conftest import run_script


@pytest.fixture
def index(fonts):
    return fontindex.build_index([str(fonts)], [], None)


def by_name(index, name):
    return [f for f in index["faces"] if f["full_name"] == name]


def test_collection_has_two_faces_and_hidden_second(index):
    pack = [f for f in index["faces"] if f["path"].endswith("FixturePack.ttc")]
    assert [f["face"] for f in pack] == [0, 1]
    assert [f["hidden"] for f in pack] == [False, True]
    assert pack[1]["full_name"] == ".Fixture Pack Hidden"


def test_flags(index):
    assert by_name(index, "LastResort")[0]["last_resort"] is True
    assert by_name(index, "Fixture Latin")[0]["last_resort"] is False
    assert by_name(index, "Fixture Wide")[0]["outline"] == "cff"
    assert by_name(index, "Fixture Hangul")[0]["outline"] == "glyf"
    assert by_name(index, "Fixture Emoji")[0]["color"] in ("sbix", "cbdt")
    assert by_name(index, "Fixture Latin")[0]["color"] is None
    assert by_name(index, "Fixture Latin")[0]["bitmap_tables"] is False


def test_ranges_and_counts(index):
    latin = by_name(index, "Fixture Latin")[0]
    assert latin["ranges"] == [[0x20, 0x7E]]
    assert latin["count"] == 95
    assert fontindex.ranges_contain(latin["ranges"], 0x41)
    assert not fontindex.ranges_contain(latin["ranges"], 0x7F)
    assert not fontindex.ranges_contain([], 0x41)


def test_format13_last_resort_covers_extension_b(index):
    last = by_name(index, "LastResort")[0]
    assert fontindex.ranges_contain(last["ranges"], 0x20000)
    assert not fontindex.ranges_contain(last["ranges"], 0x30000)


def test_unreadable_file_goes_to_errors_and_run_exits_zero(fonts):
    result = run_script("fontindex.py", "--font-dir", str(fonts), "--no-cache")
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert [Path(e["path"]).name for e in data["errors"]] == ["not_a_font.ttf"]
    assert data["schema"] == "tofucheck.index/1"
    assert result.stderr == ""  # fontTools warnings stay silent


def test_symlink_indexed_once(fonts, tmp_path):
    folder = tmp_path / "fonts"
    folder.mkdir()
    real = folder / "FixtureLatin-Regular.ttf"
    shutil.copy(fonts / "FixtureLatin-Regular.ttf", real)
    other = tmp_path / "links"
    other.mkdir()
    (other / "Alias.ttf").symlink_to(real)
    data = fontindex.build_index([str(folder), str(other)], [], None)
    assert len(data["faces"]) == 1
    assert data["faces"][0]["path"] == os.path.realpath(real)


def test_symlink_loop_terminates(fonts, tmp_path):
    folder = tmp_path / "fonts"
    folder.mkdir()
    shutil.copy(fonts / "FixtureLatin-Regular.ttf", folder / "a.ttf")
    (folder / "loop").symlink_to(folder, target_is_directory=True)
    assert len(fontindex.find_font_files([str(folder)])) == 1


def test_suffix_filter_and_sorted(tmp_path):
    (tmp_path / "b.TTF").write_bytes(b"")
    (tmp_path / "a.otf").write_bytes(b"")
    (tmp_path / "c.woff2").write_bytes(b"")
    found = fontindex.find_font_files([str(tmp_path)])
    assert [Path(p).name for p in found] == ["a.otf", "b.TTF"]


def test_cache_hit_does_not_reparse(fonts, tmp_path, monkeypatch):
    folder = tmp_path / "f"
    shutil.copytree(fonts, folder)
    cache = tmp_path / "idx.json"
    calls = []
    original = fontindex.read_faces
    monkeypatch.setattr(fontindex, "read_faces", lambda p: calls.append(p) or original(p))

    first = fontindex.build_index([str(folder)], [], cache)
    assert len(calls) == 7 and cache.is_file()

    calls.clear()
    second = fontindex.build_index([str(folder)], [], cache)
    assert calls == []
    assert second == first

    target = folder / "FixtureLatin-Regular.ttf"
    stat = target.stat()
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    fontindex.build_index([str(folder)], [], cache)
    assert [Path(c).name for c in calls] == [os.path.realpath(target).rsplit("/", 1)[-1]]


def test_cache_corrupt_or_unwritable_is_ignored(fonts, tmp_path):
    bad = tmp_path / "idx.json"
    bad.write_text("{not json", encoding="utf-8")
    assert fontindex.build_index([str(fonts)], [], bad)["faces"]
    blocker = tmp_path / "blocker"
    blocker.write_text("file, not folder")
    assert fontindex.build_index([str(fonts)], [], blocker / "sub" / "idx.json")["faces"]


def test_cache_entries_for_deleted_files_are_pruned(fonts, tmp_path):
    folder = tmp_path / "f"
    shutil.copytree(fonts, folder)
    cache = tmp_path / "idx.json"
    fontindex.build_index([str(folder)], [], cache)
    (folder / "FixtureLatin-Regular.ttf").unlink()
    fontindex.build_index([str(folder)], [], cache)
    keys = json.loads(cache.read_text())["entries"]
    assert not any(k.endswith("FixtureLatin-Regular.ttf") for k in keys)


def test_explicit_face_selection(fonts):
    data = fontindex.build_index([], [f"{fonts / 'FixturePack.ttc'}:1"], None)
    assert [f["face"] for f in data["faces"]] == [1]


def test_explicit_bad_face_and_missing_file(fonts):
    with pytest.raises(fontindex.ToolError) as bad:
        fontindex.build_index([], [f"{fonts / 'FixturePack.ttc'}:5"], None)
    assert bad.value.key == "err_bad_face"
    with pytest.raises(fontindex.ToolError) as missing:
        fontindex.build_index([], [str(fonts / "nope.ttf")], None)
    assert missing.value.key == "err_file_not_found"


def test_no_fonts_found(tmp_path, cli):
    code, out, err = cli(fontindex.main, "--font-dir", str(tmp_path), "--no-cache")
    assert code == 2 and out == ""
    assert err.startswith("error: no font files found in:")


def test_default_dirs_per_platform():
    env = {"HOME": "/home/u", "WINDIR": "C:\\Windows", "LOCALAPPDATA": "C:\\Users\\u\\AppData\\Local"}
    assert fontindex.default_font_dirs("darwin", env) == ["/System/Library/Fonts", "/Library/Fonts", "/home/u/Library/Fonts"]
    linux = fontindex.default_font_dirs("linux", env)
    assert linux[0] == "/usr/share/fonts" and "/home/u/.local/share/fonts" in linux and "/home/u/.fonts" in linux
    win = fontindex.default_font_dirs("win32", env)
    assert win[0] == "C:\\Windows\\Fonts" and win[1].endswith("Microsoft\\Windows\\Fonts")


def test_cache_location_rules():
    assert fontindex.default_cache_file("linux", {"TOFUCHECK_CACHE_DIR": "/x"}) == Path("/x/index.json")
    assert fontindex.default_cache_file("darwin", {"HOME": "/h"}) == Path("/h/Library/Caches/tofucheck/index.json")
    assert fontindex.default_cache_file("linux", {"HOME": "/h", "XDG_CACHE_HOME": "/c"}) == Path("/c/tofucheck/index.json")
    assert fontindex.default_cache_file("win32", {"HOME": "/h", "LOCALAPPDATA": "/l"}) == Path("/l/tofucheck/index.json")


def test_text_format_lists_faces(fonts, cli):
    code, out, _ = cli(fontindex.main, "--font-dir", str(fonts), "--no-cache", "--format", "text", "--lang", "en")
    assert code == 0
    assert "Fixture Hangul [glyf] face 0" in out
    assert "unreadable:" in out and "not_a_font.ttf" in out


def test_out_file_keeps_stdout_empty(fonts, tmp_path, cli):
    target = tmp_path / "index.json"
    code, out, _ = cli(fontindex.main, "--font-dir", str(fonts), "--no-cache", "--out", str(target))
    assert code == 0 and out == ""
    assert json.loads(target.read_text())["schema"] == "tofucheck.index/1"


def test_font_without_name_table_uses_file_stem(tmp_path):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef"])
    fb.setupCharacterMap({})
    fb.setupGlyf({".notdef": TTGlyphPen(None).glyph()})
    fb.setupHorizontalMetrics({".notdef": (500, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupPost()
    path = tmp_path / "Nameless.ttf"
    fb.save(path)
    face = fontindex.read_faces(str(path))[0]
    assert face["full_name"] == "Nameless" and face["count"] == 0 and face["ranges"] == []
