"""AC-6: error paths end with one error line on stderr, an empty stdout and exit code 2."""

from __future__ import annotations

import sys

import pytest

import _common
import fontcover
import fontindex
import snippet
import verify
from conftest import run_script


def assert_usage_error(result, needle):
    code, out, err = result
    assert code == 2
    assert out == ""
    assert needle in err
    assert err.count("\n") == 1 and err.startswith("error:")


def test_missing_text_file(cli, fonts):
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--file", "/no/such/file.txt"), "error: file not found: /no/such/file.txt")


def test_text_and_file_together(cli, fonts, tmp_path):
    source = tmp_path / "t.txt"
    source.write_text("A", encoding="utf-8")
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--text", "A", "--file", str(source)),
                       "error: give exactly one of --text, --file, --stdin")
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts)), "give exactly one of --text, --file, --stdin")
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--text", "A", "--stdin"), "give exactly one")


def test_pdf_check_on_text_file(cli, tmp_path):
    notes = tmp_path / "notes.pdf"
    notes.write_text("just words\n", encoding="utf-8")
    assert_usage_error(cli(verify.main, "pdf", str(notes)), f"error: not a PDF: {notes}")
    assert_usage_error(cli(verify.main, "pdf", str(tmp_path / "gone.pdf")), "error: file not found:")
    assert_usage_error(cli(verify.main, "log", str(tmp_path / "gone.log")), "error: file not found:")


def test_explicit_font_that_is_not_a_font(cli, fonts):
    bad = fonts / "not_a_font.ttf"
    assert_usage_error(cli(fontcover.main, "--font", str(bad), "--text", "A"), f"error: not a font file: {bad.resolve()}")
    assert_usage_error(cli(fontindex.main, "--font", str(bad)), "error: not a font file:")


def test_not_a_font_says_why_and_what_to_pass(cli, fonts):
    bad = fonts / "not_a_font.ttf"
    _code, _out, err = cli(fontcover.main, "--font", str(bad), "--text", "ABC")
    assert "(not an sfnt font (bad header))" in err and "pass a .ttf, .otf or .ttc file" in err


def test_damaged_font_is_a_clear_error(cli, fonts, tmp_path):
    """A real font cut short or overwritten is reported as 'not a font file', never a traceback."""
    good = (fonts / "FixtureLatin-Regular.ttf").read_bytes()
    damaged = tmp_path / "Damaged.ttf"
    for blob in (good[:40], good[:200], b"", good[:12] + b"\xff" * 400):
        damaged.write_bytes(blob)
        code, out, err = cli(fontcover.main, "--font", str(damaged), "--text", "ABC")
        assert code == 2 and out == "" and err.startswith(f"error: not a font file: {damaged.resolve()} ("), err
        assert err.count("\n") == 1


def test_damaged_bytes_never_escape_as_other_exceptions(fonts, tmp_path):
    import random

    rng = random.Random(7)
    target = tmp_path / "f.ttf"
    for source in sorted(fonts.iterdir()):
        data = source.read_bytes()
        variants = [data[:n] for n in range(0, min(len(data), 1200), 13)]
        for _ in range(60):
            blob = bytearray(data)
            for _ in range(8):
                blob[rng.randrange(len(blob))] = rng.randrange(256)
            variants.append(bytes(blob))
        for blob in variants:
            target.write_bytes(blob)
            try:
                fontindex.read_faces(str(target))
            except fontindex.FontReadError:
                pass


def test_korean_locale_adds_the_english_line(fonts):
    """Root cause of a failed eval run: a Korean locale printed only the Korean line."""
    bad = fonts / "not_a_font.ttf"
    result = run_script("fontcover.py", "--font", str(bad), "--text", "ABC", env={"LANG": "ko_KR.UTF-8"})
    assert result.returncode == 2 and result.stdout == ""
    first, second = result.stderr.splitlines()
    assert first.startswith("오류: 글꼴 파일이 아닙니다: ")
    assert second.startswith(f"error: not a font file: {bad.resolve()} (")


def test_error_report_goes_to_out_file(cli, fonts, tmp_path):
    import json

    bad = fonts / "not_a_font.ttf"
    report = tmp_path / "report.json"
    report.write_text('{"schema": "tofucheck.coverage/1", "chain": ["stale"]}', encoding="utf-8")
    code, out, err = cli(fontcover.main, "--font", str(bad), "--text", "ABC", "--out", str(report), "--lang", "ko")
    assert code == 2 and out == "" and err.startswith("오류:")
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["schema"] == "tofucheck.error/1"
    assert data["error"]["code"] == "not_font"
    assert data["error"]["message"].startswith(f"error: not a font file: {bad.resolve()} (")  # always English
    assert data["error"]["details"] == {"detail": "not an sfnt font (bad header)", "path": str(bad.resolve())}


def test_error_report_respects_format_and_snippet_code(cli, fonts, tmp_path):
    bad = str(fonts / "not_a_font.ttf")
    text_out = tmp_path / "summary.txt"
    assert cli(fontcover.main, "--font", bad, "--text", "A", "--format", "text", "--out", str(text_out))[0] == 2
    assert not text_out.exists()
    code_out = tmp_path / "font_setup.py"
    assert cli(snippet.main, "--renderer", "pil", "--font", bad, "--text", "A", "--out", str(code_out))[0] == 2
    assert not code_out.exists()  # never JSON inside a .py file
    json_out = tmp_path / "snip.json"
    assert cli(snippet.main, "--renderer", "pil", "--font", bad, "--text", "A", "--format", "json", "--out", str(json_out))[0] == 2
    assert '"tofucheck.error/1"' in json_out.read_text(encoding="utf-8")
    verify_out = tmp_path / "verify.json"
    assert cli(verify.main, "pdf", str(tmp_path / "gone.pdf"), "--out", str(verify_out))[0] == 2
    assert '"code": "file_not_found"' in verify_out.read_text(encoding="utf-8")


def test_missing_font_folder_and_file(cli, tmp_path):
    assert_usage_error(cli(fontindex.main, "--font-dir", str(tmp_path / "nope")), "error: font folder not found:")
    assert_usage_error(cli(fontindex.main, "--font", str(tmp_path / "nope.ttf")), "error: file not found:")


# --- plan v4 (AC-5): every missing input on one line, before any work ---------------------------------
# An agent that sees only the first missing file goes searching the disk and runs again; one line that
# names all of them is a complete answer ("these files are not there") after one command.

def test_missing_inputs_fontcover_one_line_before_indexing(cli, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def no_index(*_args, **_kwargs):  # the check must end the run before the font index or an OS folder scan
        raise AssertionError("build_index called")

    monkeypatch.setattr(fontcover, "build_index", no_index)
    args = ("--font", "NotoSans-Regular.ttf", "--file", "customers.csv", "--format", "verdict")
    code, out, err = cli(fontcover.main, *args)
    assert (code, out, err) == (2, "", "error: file not found: customers.csv, NotoSans-Regular.ttf\n")
    # text file first, then every font in argument order; a face suffix is not part of the path
    code, out, err = cli(fontcover.main, "--font", "b.otf", "--font", "a.ttc:2", "--font-dir", ".", "--file", "names.txt")
    assert (code, err) == (2, "error: file not found: names.txt, b.otf, a.ttc\n")
    # with --out the answer file holds the same line (no stale answer survives)
    answer = tmp_path / "answer.txt"
    answer.write_text("yes\nstale\n", encoding="utf-8")
    assert cli(fontcover.main, *args, "--out", "answer.txt")[0] == 2
    assert answer.read_text(encoding="utf-8") == "error: file not found: customers.csv, NotoSans-Regular.ttf\n"


def test_missing_inputs_korean_locale_two_lines(tmp_path):
    result = run_script("fontcover.py", "--font", "NotoSans-Regular.ttf", "--file", "customers.csv", "--format", "verdict",
                        "--out", "answer.txt", cwd=tmp_path, env={"LANG": "ko_KR.UTF-8"})
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr == ("오류: 파일이 없습니다: customers.csv, NotoSans-Regular.ttf\n"
                             "error: file not found: customers.csv, NotoSans-Regular.ttf\n")
    assert (tmp_path / "answer.txt").read_text(encoding="utf-8") == result.stderr


def test_missing_inputs_snippet_one_line(cli, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, out, err = cli(snippet.main, "--renderer", "pil", "--font", "a.ttf", "--font", "b.ttc:1", "--file", "t.txt")
    assert (code, out, err) == (2, "", "error: file not found: t.txt, a.ttf, b.ttc\n")
    assert cli(snippet.main, "--renderer", "pil", "--from", "coverage.json")[2] == "error: file not found: coverage.json\n"
    # --text wins over --file, so an unused --file is not reported
    code, _out, err = cli(snippet.main, "--renderer", "pil", "--font", "a.ttf", "--text", "A", "--file", "t.txt")
    assert (code, err) == (2, "error: file not found: a.ttf\n")


def test_missing_inputs_snippet_existing_font_is_not_listed(cli, fonts, tmp_path, monkeypatch):
    good = str(fonts / "FixtureLatin-Regular.ttf")
    monkeypatch.chdir(tmp_path)
    code, _out, err = cli(snippet.main, "--renderer", "pil", "--font", good, "--font", "gone.ttf", "--file", "t.txt")
    assert (code, err) == (2, "error: file not found: t.txt, gone.ttf\n")


def test_missing_inputs_verify_pdf_one_line(cli, pdfs, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, out, err = cli(verify.main, "pdf", "x.pdf", "--expect-file", "e.txt")
    assert (code, out, err) == (2, "", "error: file not found: e.txt, x.pdf\n")
    # the PDF exists: only the expected-text file is named
    (tmp_path / "e.txt").write_text("A", encoding="utf-8")
    pdf = str(next(pdfs.glob("*.pdf")))
    assert cli(verify.main, "pdf", pdf, "--expect-file", "gone.txt")[2] == "error: file not found: gone.txt\n"


def test_missing_inputs_fontindex_one_line(cli, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, out, err = cli(fontindex.main, "--font", "a.ttf", "--font", "b.ttc:3", "--font", "a.ttf")
    assert (code, out, err) == (2, "", "error: file not found: a.ttf, b.ttc\n")


@pytest.mark.parametrize("script, args", [
    ("fontcover.py", ["--font-dir", ".", "--file", "gone.txt"]),
    ("fontcover.py", ["--font", "gone.ttf", "--text", "A"]),
    ("snippet.py", ["--renderer", "pil", "--font", "gone.ttf", "--text", "A"]),
    ("verify.py", ["pdf", "gone.pdf"]),
    ("verify.py", ["log", "gone.txt"]),
    ("fontindex.py", ["--font", "gone.ttf"]),
])
def test_missing_single_path_message_is_unchanged(script, args, tmp_path):
    """One missing path: exactly the v3 line, so anything that matched it still does."""
    gone = next(a for a in args if a.startswith("gone"))
    result = run_script(script, *args, cwd=tmp_path)
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr == f"error: file not found: {gone}\n"


def test_scripts_need_no_third_party_package(cli, fonts, pdfs, monkeypatch):
    """Font and PDF checks run on a bare interpreter: fontTools and pypdf are never required."""
    monkeypatch.setitem(sys.modules, "fontTools", None)
    monkeypatch.setitem(sys.modules, "pypdf", None)
    code, out, _err = cli(fontcover.main, "--font-dir", str(fonts), "--text", "A")
    assert code == 0 and '"schema": "tofucheck.coverage/1"' in out
    code, out, _err = cli(verify.main, "pdf", str(pdfs / "good.pdf"), "--expect-text", "매출 2026 ① ＡＢ")
    assert code == 0 and '"missing_in_text": []' in out


def test_old_python_is_refused():
    with pytest.raises(_common.ToolError) as caught:
        _common.check_python("en", (3, 8, 18))
    assert caught.value.key == "err_python" and caught.value.fields["found"] == "3.8.18"
    _common.check_python("en", (3, 9, 0))


def test_old_python_message_via_main(cli, monkeypatch):
    monkeypatch.setattr(_common.sys, "version_info", (3, 8, 10, "final", 0))
    code, out, err = cli(fontindex.main)
    assert code == 2 and out == "" and "Python 3.9 or newer is required (found 3.8.10)" in err


@pytest.mark.parametrize(
    "args",
    [
        ("--renderer", "word"),
        ("--top", "0"),
        ("--top", "many"),
        ("--normalize", "nfd"),
        ("--format", "xml"),
        ("--lang", "fr"),
        ("--bogus",),
    ],
)
def test_bad_options(cli, fonts, args):
    code, out, err = cli(fontcover.main, "--font-dir", str(fonts), "--text", "A", *args)
    assert code == 2 and out == "" and err.startswith("error:")


def test_primary_errors_are_usage_errors(cli, fonts):
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--text", "A", "--primary", "Nope"), "primary font not found")


def test_unwritable_out(cli, fonts, tmp_path):
    assert_usage_error(cli(fontindex.main, "--font-dir", str(fonts), "--no-cache", "--out", str(tmp_path / "no" / "dir" / "x.json")),
                       "error: cannot write")


def test_non_utf8_input(cli, fonts, tmp_path, monkeypatch):
    import io

    blob = tmp_path / "latin1.txt"
    blob.write_bytes("caf\xe9".encode("latin-1"))
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--file", str(blob)), "as UTF-8 text")
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b"caf\xe9"), encoding="latin-1"))
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--stdin"), "as UTF-8 text")


def test_non_utf8_error_says_how_to_convert(cli, fonts, tmp_path, logs):
    """Q-8: a CP949 Windows log gets the fix (iconv, --stdin / -) in the message, in both languages."""
    blob = tmp_path / "windows.log"
    blob.write_bytes("Glyph 47588 missing from font(s) DejaVu Sans. 매출".encode("cp949"))
    code, out, err = cli(verify.main, "log", str(blob), "--lang", "en")
    assert code == 2 and out == ""
    assert "cannot read" in err and "iconv -f cp949 -t utf-8" in err and "--stdin" in err
    code, out, err = cli(fontcover.main, "--font-dir", str(fonts), "--file", str(blob), "--lang", "ko")
    first, second = err.splitlines()
    assert code == 2 and "UTF-8 텍스트로 읽을 수 없습니다" in first and "iconv -f cp949 -t utf-8" in first
    assert second.startswith("error: cannot read") and "iconv" in second


def test_utf8_byte_order_mark_is_not_a_character(cli, fonts, tmp_path):
    """Windows Notepad writes a BOM (U+FEFF); it is not text that will be drawn."""
    source = tmp_path / "bom.txt"
    source.write_bytes("﻿ABC".encode("utf-8"))
    code, out, _err = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--file", str(source))
    import json

    assert code == 0 and [c["cp"] for c in json.loads(out)["chars"]] == ["U+0041", "U+0042", "U+0043"]


EMPTY_TEXTS = ["", "   ", "‍‍", " \t\n"]


@pytest.mark.parametrize("lang", ["en", "ko"])
@pytest.mark.parametrize("text", EMPTY_TEXTS)
def test_empty_text_is_an_error_not_a_pass(cli, fonts, text, lang):
    """Q-2: an empty or blank text used to print 'Result: OK — the chain covers every character' with exit 0."""
    code, out, err = cli(fontcover.main, "--font-dir", str(fonts), "--no-cache", "--text", text, "--lang", lang, "--format", "text")
    assert code == 2 and out == ""
    english = err.splitlines()[-1]
    assert english == (
        "error: no characters to check (the text is empty or only spaces/joiners) — "
        "pass the strings that will be drawn with one of --text, --file, --stdin"
    )
    if lang == "ko":
        assert err.splitlines()[0].startswith("오류: 점검할 글자가 없습니다")


def test_empty_file_and_empty_stdin_are_errors(cli, fonts, tmp_path, monkeypatch):
    import io

    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--file", str(empty)), "error: no characters to check")
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b" \n"), encoding="utf-8"))
    assert_usage_error(cli(fontcover.main, "--font-dir", str(fonts), "--stdin"), "error: no characters to check")


def test_empty_text_real_process_both_locales_and_error_report(fonts, tmp_path):
    report = tmp_path / "report.json"
    for env in (None, {"LANG": "ko_KR.UTF-8"}):
        result = run_script("fontcover.py", "--font-dir", str(fonts), "--text", "", "--out", str(report), env=env)
        assert result.returncode == 2 and result.stdout == ""
        assert result.stderr.splitlines()[-1].startswith("error: no characters to check")
        import json

        data = json.loads(report.read_text(encoding="utf-8"))
        assert data["schema"] == "tofucheck.error/1" and data["error"]["code"] == "no_chars"


def test_empty_expected_text_in_pdf_check_is_an_error(cli, pdfs, tmp_path):
    """Same kind of false pass: an empty --expect-text would report 'nothing missing'."""
    assert_usage_error(cli(verify.main, "pdf", str(pdfs / "fpdf_bad.pdf"), "--expect-text", " "),
                       "error: the expected text has no characters to check")
    empty = tmp_path / "expected.txt"
    empty.write_text("", encoding="utf-8")
    assert_usage_error(cli(verify.main, "pdf", str(pdfs / "fpdf_bad.pdf"), "--expect-file", str(empty)), "expected text has no characters")
    code, _out, _err = cli(verify.main, "pdf", str(pdfs / "good.pdf"))  # leaving the text out still checks fonts only
    assert code == 0


def test_empty_text_for_snippet_assignment_is_an_error(cli, fonts):
    """Pillow/reportlab code needs characters to assign; an empty text would silently leave fallbacks unused."""
    for renderer in ("pil", "reportlab"):
        assert_usage_error(cli(snippet.main, "--renderer", renderer, "--font", str(fonts / "FixtureHangul-Regular.ttf"), "--text", " "),
                           "error: no characters to check")


def test_snippet_without_input(cli):
    assert_usage_error(cli(snippet.main, "--renderer", "pil"), "give --from coverage.json, --font-dir DIR with --text, or at least one --font")


def test_real_process_error(tmp_path):
    result = run_script("fontcover.py", "--text", "A", "--file", "x.txt")
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr.strip() == "error: give exactly one of --text, --file, --stdin"
    result = run_script("verify.py", "pdf", str(tmp_path / "x.pdf"))
    assert result.returncode == 2 and result.stdout == ""


@pytest.mark.parametrize("script", ["fontindex.py", "fontcover.py", "snippet.py", "verify.py"])
def test_every_script_answers_help(script):
    result = run_script(script, "--help")
    assert result.returncode == 0 and "usage:" in result.stdout and result.stderr == ""
