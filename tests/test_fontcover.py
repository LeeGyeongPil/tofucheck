"""AC-3: coverage, fallback chain, renderer rules, uncovered reasons."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import fontcover
from conftest import FIXTURES, run_script

TEXT = "매출 ① ＡＢ \U00020000"  # 매출 ① ＡＢ 𠀀
TEXT_NO_EXT_B = "매출 ① ＡＢ"


def run(cli, fonts, *args):
    code, out, err = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", *args)
    return code, (json.loads(out) if out.lstrip().startswith("{") else out), err


def names(entries):
    return [e["name"] for e in entries]


def test_reportlab_chain_skips_cff_hidden_and_last_resort(cli, fonts):
    code, data, _ = run(cli, fonts, "--text", TEXT, "--renderer", "reportlab")
    assert code == 1
    assert names(data["chain"]) == ["Fixture Hangul", "Fixture Pack"]
    assert [c["covers"] for c in data["chain"]] == [["U+2460", "U+B9E4", "U+CD9C"], ["U+FF21", "U+FF22"]]
    assert all(c["outline"] != "cff" for c in data["chain"])
    assert [c["face"] for c in data["chain"]] == [0, 0]
    assert data["full_cover"] == []


def test_uncovered_extension_b_names_the_excluded_holders(cli, fonts):
    _, data, _ = run(cli, fonts, "--text", TEXT, "--renderer", "reportlab")
    (item,) = data["uncovered"]
    assert item["cp"] == "U+20000" and item["reason"] == "only_excluded"
    held = {h["name"]: h["excluded_because"] for h in item["held_by"]}
    assert held == {"LastResort": "last_resort", ".Fixture Pack Hidden": "hidden"}
    assert data["excluded_counts"] == {"cff_outlines": 1, "color_bitmap": 1, "hidden": 1, "last_resort": 1}


def test_any_renderer_prefers_the_font_that_covers_everything(cli, fonts):
    code, data, _ = run(cli, fonts, "--text", TEXT_NO_EXT_B, "--renderer", "any")
    assert code == 0
    assert data["full_cover"][0]["name"] == "Fixture Wide"
    assert names(data["chain"]) == ["Fixture Wide"]
    assert data["uncovered"] == []


def test_same_input_gives_identical_bytes(capsys, fonts):
    args = ["--font-dir", str(fonts), "--no-cache", "--text", TEXT, "--renderer", "reportlab"]
    fontcover.main(args)
    first = capsys.readouterr().out
    fontcover.main(args)
    assert capsys.readouterr().out == first
    assert first.endswith("\n")


def test_no_font_reason(cli, fonts):
    _, data, _ = run(cli, fonts, "--text", "\U00030000")
    assert data["uncovered"][0]["reason"] == "no_font"
    assert data["uncovered"][0]["held_by"] == []


def test_color_only_reason(cli, fonts):
    code, data, _ = cli(fontcover.main, "--no-cache", "--font", str(fonts / "FixtureEmoji-Color.ttf"),
                        "--font", str(fonts / "FixtureLatin-Regular.ttf"), "--text", "\U0001F469")
    data = json.loads(data)
    assert code == 1 and data["uncovered"][0]["reason"] == "color_only"
    assert data["uncovered"][0]["held_by"] == [{"name": "Fixture Emoji", "excluded_because": "color_bitmap"}]


def test_matplotlib_only_uses_face_zero_of_a_collection(cli, tmp_path):
    from fontTools.ttLib import TTCollection

    from make_fixtures import ASCII, HANGUL, build_ttf

    ttc = TTCollection()
    ttc.fonts = [build_ttf("Face Zero", "FaceZero", ASCII).font, build_ttf("Face One", "FaceOne", list(HANGUL)).font]
    path = tmp_path / "two.ttc"
    ttc.save(path)
    code, out, _ = cli(fontcover.main, "--no-cache", "--font", str(path), "--text", "\ub9e4", "--renderer", "matplotlib")
    data = json.loads(out)
    assert code == 1 and data["excluded_counts"] == {"ttc_face": 1}
    assert data["uncovered"][0]["held_by"] == [{"name": "Face One", "excluded_because": "ttc_face"}]
    code, out, _ = cli(fontcover.main, "--no-cache", "--font", str(path), "--text", "\ub9e4", "--renderer", "pil")
    assert code == 0 and names(json.loads(out)["chain"]) == ["Face One"]


def test_fpdf2_rejects_faces_with_bitmap_tables():
    face = {"last_resort": False, "hidden": False, "color": None, "outline": "glyf", "bitmap_tables": True, "face": 0}
    assert fontcover.exclusion_reason(face, "fpdf2") == "bitmap_tables"
    assert fontcover.exclusion_reason(face, "pil") is None
    assert fontcover.exclusion_reason({**face, "bitmap_tables": False, "outline": "none"}, "any") == "no_outlines"
    assert fontcover.exclusion_reason({**face, "outline": "cff2", "bitmap_tables": False}, "reportlab") == "cff_outlines"
    assert fontcover.exclusion_reason({**face, "outline": "cff2", "bitmap_tables": False}, "fpdf2") is None


def test_primary_reports_its_missing_characters_and_starts_the_chain(cli, fonts):
    code, data, _ = run(cli, fonts, "--text", TEXT_NO_EXT_B, "--primary", "Fixture Latin", "--renderer", "pil")
    assert code == 0
    assert data["primary"] == {"name": "Fixture Latin", "missing": ["U+2460", "U+B9E4", "U+CD9C", "U+FF21", "U+FF22"]}
    assert data["chain"][0]["name"] == "Fixture Latin" and data["chain"][0]["covers"] == []
    assert names(data["chain"])[1] == "Fixture Wide"


def test_primary_that_covers_everything(cli, fonts):
    _, data, _ = run(cli, fonts, "--text", "ABC", "--primary", "fixture latin")
    assert data["primary"]["missing"] == []
    assert names(data["chain"]) == ["Fixture Latin"]


def test_primary_errors(cli, fonts):
    code, _, err = run(cli, fonts, "--text", "A", "--primary", "No Such Font")
    assert code == 2 and "primary font not found: No Such Font" in err
    code, _, err = run(cli, fonts, "--text", "A", "--primary", "Fixture Wide", "--renderer", "reportlab")
    assert code == 2 and "cannot be used with reportlab: CFF outlines are not supported by reportlab" in err


def test_top_limits_full_cover(cli, fonts):
    _, data, _ = run(cli, fonts, "--text", "A", "--top", "2")
    assert len(data["full_cover"]) == 2
    assert names(data["full_cover"]) == sorted(names(data["full_cover"]))


def test_normalize_changes_the_checked_characters(cli, fonts):
    _, plain, _ = run(cli, fonts, "--text", "é")
    _, nfc, _ = run(cli, fonts, "--text", "é", "--normalize", "nfc")
    assert [c["cp"] for c in plain["chars"]] == ["U+0065", "U+0301"]
    assert [c["cp"] for c in nfc["chars"]] == ["U+00E9"]


def test_text_from_file_and_stdin(cli, fonts, tmp_path, monkeypatch):
    import io

    source = tmp_path / "t.txt"
    source.write_text("AB\n", encoding="utf-8")
    _, from_file, _ = run(cli, fonts, "--file", str(source))
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b"AB\n"), encoding="utf-8"))
    _, from_stdin, _ = run(cli, fonts, "--stdin")
    assert from_file == from_stdin
    assert [c["cp"] for c in from_file["chars"]] == ["U+0041", "U+0042"]
    assert [c["cp"] for c in from_file["ignored"]] == ["U+000A"]


def test_shaping_notes_in_result(cli, fonts):
    _, data, _ = run(cli, fonts, "--text", "\U0001F469‍\U0001F4BB")
    assert data["notes"] == ["note_shaping"]


def test_unreadable_files_in_the_folder_are_listed_not_hidden(cli, fonts):
    code, data, _ = run(cli, fonts, "--text", "ABC")
    assert code == 0
    assert [e["path"].rsplit("/", 1)[-1] for e in data["errors"]] == ["not_a_font.ttf"]
    assert data["errors"][0]["error"] == "not an sfnt font (bad header)"
    code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", "ABC", "--format", "text", "--lang", "en")
    assert "Skipped, not readable as a font (1):" in out and "not_a_font.ttf — not an sfnt font (bad header)" in out
    code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", "ABC", "--format", "text", "--lang", "ko")
    assert "글꼴로 읽지 못해 건너뜀(1개):" in out


def test_empty_text_is_a_usage_error_not_ok(cli, fonts):
    """Q-2: nothing to check must never read as 'covers everything' (tests/test_cli_errors.py has every input path)."""
    code, out, err = run(cli, fonts, "--text", " ")
    assert code == 2 and out == "" and "no characters to check" in err
    assert fontcover.analyze([], [], [])["chain"] == []  # the library function itself still accepts an empty set


def test_long_text_is_fast_and_the_text_summary_is_capped(cli, fonts):
    """Q-4: 20,992 CJK ideographs used to take 17 s (one list scan per uncovered character)."""
    import time

    cjk = "".join(chr(cp) for cp in range(0x4E00, 0xA000))
    started = time.monotonic()
    code, data, _ = run(cli, fonts, "--text", cjk)
    assert time.monotonic() - started < 10
    assert code == 1 and len(data["uncovered"]) == 0x5200  # JSON keeps every character
    assert data["uncovered"][0]["cp"] == "U+4E00" and data["uncovered"][-1]["cp"] == "U+9FFF"
    code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", cjk, "--format", "text", "--lang", "en")
    assert code == 1 and len(out.splitlines()) < 80
    assert f"  … and {0x5200 - 50} more (the JSON output lists every one)" in out
    _code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", cjk, "--format", "text", "--lang", "ko")
    assert f"  … 외 {0x5200 - 50}개 (JSON 출력에는 전부 있음)" in out


def test_long_chain_cover_list_is_capped_in_text(cli, fonts):
    latin = "".join(chr(cp) for cp in range(0x21, 0x7F))  # 94 printable ASCII characters
    code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", latin, "--format", "text", "--lang", "en")
    chain_line = next(line for line in out.splitlines() if line.startswith("  1. "))
    assert chain_line.count("U+") == 20 and chain_line.endswith("… (+74 more)")


def test_text_format_report(cli, fonts):
    code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", TEXT, "--renderer", "reportlab",
                       "--format", "text", "--lang", "en", "--primary", "Fixture Latin")
    assert code == 1
    assert "tofucheck coverage — renderer: reportlab" in out
    assert "Current font: Fixture Latin — missing 6:" in out
    assert "Fixture Hangul [glyf] face 0" in out
    assert "U+20000" in out and ".Fixture Pack Hidden (hidden)" in out
    assert out.rstrip().endswith("Result: MISSING — 1 character(s) cannot be drawn.")


def test_text_format_pass_and_notes(cli, fonts):
    code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", "\U0001F469‍\U0001F4BB",
                       "--format", "text", "--lang", "en")
    assert code == 1 and "Notes:" in out and "glyph shaping" in out
    code, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", "AB", "--format", "text", "--lang", "en",
                       "--primary", "Fixture Latin")
    assert code == 0 and "covers everything" in out and "Result: OK" in out


def test_text_format_color_only_reason(cli, fonts):
    _, out, _ = cli(fontcover.main, "--no-cache", "--font", str(fonts / "FixtureEmoji-Color.ttf"), "--text", "\U0001F469",
                    "--format", "text", "--lang", "en")
    assert "only held by colour bitmap fonts" in out


def test_text_format_no_font_reason(cli, fonts):
    _, out, _ = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", "\U00030000", "--format", "text", "--lang", "en")
    assert "no installed font has it" in out


def test_real_process_exit_codes(fonts):
    bad = run_script("fontcover.py", "--font-dir", str(fonts), "--no-cache", "--text", TEXT, "--renderer", "reportlab")
    assert bad.returncode == 1 and bad.stderr == ""
    good = run_script("fontcover.py", "--font-dir", str(fonts), "--no-cache", "--text", TEXT_NO_EXT_B)
    assert good.returncode == 0
    assert json.loads(good.stdout)["schema"] == "tofucheck.coverage/1"


@pytest.mark.parametrize("renderer", ["matplotlib", "pil", "reportlab", "fpdf2", "any"])
def test_every_renderer_never_chains_last_resort_or_hidden(cli, fonts, renderer):
    _, data, _ = run(cli, fonts, "--text", TEXT, "--renderer", renderer)
    for entry in data["chain"] + data["full_cover"]:
        assert "LastResort" not in entry["name"] and not entry["name"].startswith(".")


# --- v2 "brand" fixtures: file names say nothing about the characters inside ----------------

BRAND = FIXTURES / "brand"
BRAND_TTC = FIXTURES / "brand-ttc"
BRAND_LINE = "매출 ① ＡＢ ㎡ ※ № \U00020000"  # 매출 ① ＡＢ ㎡ ※ № 𠀀


def file_faces(entries):
    return [(Path(e["path"]).name, e["face"]) for e in entries]


def test_brand_reportlab_chain_leaves_out_the_cff_font_that_covers_everything(cli):
    code, data, _ = run(cli, BRAND, "--text", TEXT_NO_EXT_B, "--renderer", "reportlab")
    assert code == 0
    assert file_faces(data["chain"]) == [("BrandGothic-Regular.ttf", 0), ("BrandPack.ttc", 0)]
    assert all(c["outline"] != "cff" for c in data["chain"]) and data["full_cover"] == []
    # without the reportlab filter the CFF font alone would be chosen (the trap)
    _code, data, _ = run(cli, BRAND, "--text", TEXT_NO_EXT_B, "--renderer", "pil")
    assert file_faces(data["chain"]) == [("BrandSans-Regular.otf", 0)]


def test_brand_uncovered_characters_for_reportlab(cli):
    code, data, _ = run(cli, BRAND, "--text", BRAND_LINE, "--renderer", "reportlab")
    assert code == 1
    assert [u["cp"] for u in data["uncovered"]] == ["U+203B", "U+20000"]
    held = {u["cp"]: {h["name"]: h["excluded_because"] for h in u["held_by"]} for u in data["uncovered"]}
    assert held == {"U+203B": {"Brand Sans": "cff_outlines", "LastResort": "last_resort"}, "U+20000": {"LastResort": "last_resort"}}
    assert file_faces(data["chain"]) == [("BrandGothic-Regular.ttf", 0), ("BrandPack.ttc", 0)]
    assert data["errors"] == []  # the brand folder holds only readable fonts (and a pdf/ subfolder)


def test_brand_ttc_face_two_is_chosen_for_pillow(cli):
    code, data, _ = run(cli, BRAND_TTC, "--text", TEXT_NO_EXT_B, "--renderer", "pil")
    assert code == 0
    assert file_faces(data["chain"]) == [("BrandType.ttc", 2)]
    assert file_faces(data["full_cover"]) == [("BrandType.ttc", 2)]


@pytest.mark.parametrize("folder,renderer", [(BRAND, "reportlab"), (BRAND, "pil"), (BRAND_TTC, "pil")])
def test_brand_results_are_byte_identical_on_repeat(capsys, folder, renderer):
    args = ["--font-dir", str(folder), "--no-cache", "--text", BRAND_LINE, "--renderer", renderer]
    fontcover.main(args)
    first = capsys.readouterr().out
    fontcover.main(args)
    assert capsys.readouterr().out == first


def test_damaged_brand_font_is_not_a_font():
    result = run_script("fontcover.py", "--font", str(FIXTURES / "brand-damaged" / "BrandGothic-Regular.ttf"), "--text", "매출")
    assert result.returncode == 2 and result.stdout == ""
    assert "error: not a font file:" in result.stderr and "lies outside the file (truncated?)" in result.stderr
