"""Answer lists (--format fonts|uncovered|verdict|full|unreadable|missing|boxes), one-step snippet, Python 3.9.

The answer lists hold exactly the values of the JSON result, one per line, so a person or an
agent can hand the file over as it is. They are the deterministic step SKILL.md points to when
the user names an answer file.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import fontcover
import fontindex
import pytest
import snippet
import verify

from conftest import FIXTURES, LANG_VARS, SCRIPTS, run_script

BRAND = FIXTURES / "brand"
BRAND_TTC = FIXTURES / "brand-ttc"
DAMAGED = FIXTURES / "brand-damaged" / "BrandGothic-Regular.ttf"


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    """A user project folder holding a copy of the brand fonts and PDFs; the current folder."""
    work = tmp_path / "project"
    shutil.copytree(BRAND, work / "fonts", ignore=shutil.ignore_patterns("pdf"))
    shutil.copytree(BRAND / "pdf", work / "pdf")
    monkeypatch.chdir(work)
    return work


# --- fontcover ------------------------------------------------------------------------------

def test_fonts_lists_the_chain_as_typed_paths_and_faces(cli, project):
    code, out, err = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ① ＡＢ", "--renderer", "reportlab", "--format", "fonts")
    assert code == 0 and err == ""
    assert out == "fonts/BrandGothic-Regular.ttf 0\nfonts/BrandPack.ttc 0\n"


def test_fonts_keeps_absolute_paths_outside_the_current_folder(cli, project):
    code, out, _ = cli(fontcover.main, "--font-dir", str(BRAND_TTC), "--text", "매출 ① ＡＢ", "--renderer", "pil", "--format", "fonts")
    assert code == 0 and out == f"{(BRAND_TTC / 'BrandType.ttc').resolve()} 2\n"


def test_uncovered_lists_code_points_or_none(cli, project):
    code, out, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ① ＡＢ ㎡ ※ № 𠀀", "--renderer", "reportlab", "--format", "uncovered")
    assert code == 1 and out == "U+203B\nU+20000\n"
    code, out, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출", "--renderer", "reportlab", "--format", "uncovered")
    assert code == 0 and out == "none\n"


def test_answer_lists_are_the_json_values(cli, project):
    args = ("--font-dir", "fonts", "--text", "매출 ① ＡＢ ㎡ ※ № 𠀀", "--renderer", "reportlab")
    _, raw, _ = cli(fontcover.main, *args)
    data = json.loads(raw)
    _, fonts_out, _ = cli(fontcover.main, *args, "--format", "fonts")
    _, unc_out, _ = cli(fontcover.main, *args, "--format", "uncovered")
    assert [line.rsplit(" ", 1) for line in fonts_out.splitlines()] == [
        [Path(c["path"]).resolve().relative_to(project.resolve()).as_posix(), str(c["face"])] for c in data["chain"]
    ]
    assert unc_out.splitlines() == [u["cp"] for u in data["uncovered"]]


def test_full_lists_every_face_that_draws_the_text_alone(cli, project):
    """--format full: all of full_cover as `<file> <face>`, same values and order as the JSON."""
    args = ("--font-dir", "fonts", "--text", "매출 ①", "--renderer", "pil")
    code, raw, _ = cli(fontcover.main, *args)
    data = json.loads(raw)
    code_full, out, err = cli(fontcover.main, *args, "--format", "full")
    assert code_full == code == 0 and err == ""
    expected = [f"{Path(f['path']).resolve().relative_to(project.resolve()).as_posix()} {f['face']}" for f in data["full_cover"]]
    assert out.splitlines() == expected == ["fonts/BrandGothic-Regular.ttf 0", "fonts/BrandSans-Regular.otf 0"]


def test_full_ignores_top_and_follows_the_renderer(cli, project):
    code, out, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ①", "--renderer", "pil", "--top", "1", "--format", "full")
    assert code == 0 and out.splitlines() == ["fonts/BrandGothic-Regular.ttf 0", "fonts/BrandSans-Regular.otf 0"]
    _, raw, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ①", "--renderer", "pil", "--top", "1")
    assert len(json.loads(raw)["full_cover"]) == 1  # JSON keeps honouring --top
    # reportlab cannot use the CFF font, so only the TrueType one draws it alone
    code, out, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ①", "--renderer", "reportlab", "--format", "full")
    assert code == 0 and out == "fonts/BrandGothic-Regular.ttf 0\n"


def test_full_says_none_and_keeps_the_exit_code(cli, project):
    code, out, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ①", "--renderer", "reportlab", "--format", "uncovered")
    assert code == 0
    code, out, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ① ＡＢ", "--renderer", "reportlab", "--format", "full")
    assert code == 0 and out == "none\n"  # the chain draws everything, but no single font does
    code, out, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 𠀀", "--renderer", "reportlab", "--format", "full")
    assert code == 1 and out == "none\n"


def test_full_keeps_ttc_face_numbers(cli, project):
    code, out, _ = cli(fontcover.main, "--font-dir", str(BRAND_TTC), "--text", "매출 ① ＡＢ", "--renderer", "pil", "--format", "full")
    assert code == 0 and out == f"{(BRAND_TTC / 'BrandType.ttc').resolve()} 2\n"


# --- fontindex --format unreadable ----------------------------------------------------------

def test_unreadable_lists_files_that_are_not_fonts(cli, project):
    shutil.copy(DAMAGED, project / "fonts" / "Cut-Regular.ttf")
    (project / "fonts" / "page.otf").write_text("<html>404</html>\n", encoding="utf-8")
    code, raw, _ = cli(fontindex.main, "--font-dir", "fonts")
    data = json.loads(raw)
    code_list, out, err = cli(fontindex.main, "--font-dir", "fonts", "--format", "unreadable")
    assert code == code_list == 0 and err == ""
    assert out.splitlines() == ["fonts/Cut-Regular.ttf", "fonts/page.otf"]
    assert out.splitlines() == [Path(e["path"]).resolve().relative_to(project.resolve()).as_posix() for e in data["errors"]]


def test_unreadable_says_none_for_a_clean_folder(cli, project):
    code, out, _ = cli(fontindex.main, "--font-dir", "fonts", "--format", "unreadable")
    assert code == 0 and out == "none\n"


def test_unreadable_keeps_absolute_paths_outside_the_current_folder(cli, project):
    code, out, _ = cli(fontindex.main, "--font-dir", str(DAMAGED.parent), "--format", "unreadable")
    assert code == 0 and out == f"{DAMAGED.resolve()}\n"


def test_unreadable_failure_writes_the_error_line(tmp_path):
    target = tmp_path / "broken.txt"
    target.write_text("fonts/stale.ttf\n", encoding="utf-8")
    r = run_script("fontindex.py", "--font-dir", str(tmp_path / "nope"), "--format", "unreadable", "--out", str(target))
    assert r.returncode == 2 and r.stdout == ""
    assert target.read_text(encoding="utf-8").startswith("error: ")
    assert "stale" not in target.read_text(encoding="utf-8")


@pytest.mark.parametrize("lang, word", [("en", "unreadable (one font file per line"), ("ko", "unreadable(글꼴로 아예 읽을 수 없는")])
def test_unreadable_help_is_localised(cli, lang, word):
    code, out, _ = cli(fontindex.main, "--help", "--lang", lang)
    assert code == 0 and word in " ".join(out.split())


@pytest.mark.parametrize("lang, word", [("en", "full (every <font file> <face>"), ("ko", "full(혼자서 텍스트 전체를")])
def test_full_help_is_localised(cli, lang, word):
    code, out, _ = cli(fontcover.main, "--help", "--lang", lang)
    assert code == 0 and word in " ".join(out.split())


@pytest.mark.parametrize("lang, yes_word, no_word", [("en", "every character is drawn by", "no usable font draws"), ("ko", "모든 글자를 그리는 글꼴", "그리지 못하는 글자")])
def test_verdict_yes_and_no(cli, project, lang, yes_word, no_word):
    code, out, _ = cli(fontcover.main, "--font", "fonts/BrandGothic-Regular.ttf", "--text", "매출", "--format", "verdict", "--lang", lang)
    first, reason = out.splitlines()
    assert code == 0 and first == "yes" and yes_word in reason and "fonts/BrandGothic-Regular.ttf face 0" in reason
    code, out, _ = cli(fontcover.main, "--font", "fonts/BrandGothic-Regular.ttf", "--text", "매출 ＡＢ", "--format", "verdict", "--lang", lang)
    first, reason = out.splitlines()
    assert code == 1 and first == "no" and no_word in reason and "U+FF21 U+FF22" in reason


@pytest.mark.parametrize("locale", [None, "ko_KR.UTF-8"])
def test_verdict_for_a_damaged_font_is_no_with_the_error(tmp_path, locale):
    """The font file itself cannot be used, so the answer to "can it draw this?" is no."""
    target = tmp_path / "answer.txt"
    target.write_text("yes\nstale answer from an earlier run\n", encoding="utf-8")
    r = run_script("fontcover.py", "--font", str(DAMAGED), "--text", "매출", "--format", "verdict", "--out", str(target),
                   env={"LANG": locale} if locale else None)
    assert r.returncode == 2 and r.stdout == ""
    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "no"
    assert lines[-1].startswith("error: not a font file:") and "truncated" in lines[-1]
    assert "stale" not in target.read_text(encoding="utf-8")


def test_other_errors_replace_a_stale_answer_list_without_a_verdict(tmp_path):
    target = tmp_path / "missing.txt"
    target.write_text("U+0041\n", encoding="utf-8")
    r = run_script("fontcover.py", "--font-dir", str(BRAND), "--text", "  ", "--format", "uncovered", "--out", str(target))
    assert r.returncode == 2
    assert target.read_text(encoding="utf-8").startswith("error: no characters to check")
    verdict = tmp_path / "answer.txt"
    run_script("fontcover.py", "--font-dir", str(BRAND), "--text", "  ", "--format", "verdict", "--out", str(verdict))
    assert not verdict.read_text(encoding="utf-8").startswith(("yes", "no"))  # the question was not answered


def test_text_format_failure_still_writes_nothing(tmp_path):
    target = tmp_path / "summary.txt"
    r = run_script("fontcover.py", "--font", str(DAMAGED), "--text", "a", "--format", "text", "--out", str(target))
    assert r.returncode == 2 and not target.exists()


# --- verify pdf -----------------------------------------------------------------------------

def test_missing_lists_characters_absent_from_the_text(cli, project):
    code, out, _ = cli(verify.main, "pdf", "pdf/brand_dropped.pdf", "--expect-text", "매출 2026 ① ＡＢ ※ №", "--format", "missing")
    assert code == 1 and out == "U+203B\nU+FF21\nU+FF22\n"
    code, out, _ = cli(verify.main, "pdf", "pdf/boxes.pdf", "--expect-text", "매출 2026 ① №", "--format", "missing")
    assert code == 1 and out == "none\n"  # the text is complete; the problem is a box (see boxes)


@pytest.mark.parametrize("lang, word", [("en", "--format missing compares"), ("ko", "--format missing 은")])
def test_missing_needs_the_expected_text(cli, project, lang, word):
    code, out, err = cli(verify.main, "pdf", "pdf/brand_dropped.pdf", "--format", "missing", "--lang", lang)
    assert code == 2 and out == "" and word in err


@pytest.mark.parametrize("lang, word", [("en", "--format unprinted compares"), ("ko", "--format unprinted 은")])
def test_unprinted_needs_the_expected_text(cli, project, lang, word):
    code, out, err = cli(verify.main, "pdf", "pdf/boxes.pdf", "--format", "unprinted", "--lang", lang)
    assert code == 2 and out == "" and word in err


def test_unprinted_joins_the_dropped_and_the_boxed_expected_characters(cli, project):
    # boxes.pdf: the text is complete, 출 is drawn as glyph 0; ※ is expected but not in the PDF at all
    code, out, _ = cli(verify.main, "pdf", "pdf/boxes.pdf", "--expect-text", "매출 2026 ① № ※", "--format", "unprinted")
    assert code == 1 and out == "U+203B\nU+CD9C\n"
    # a box is listed only when the expected text has that character (the question is about that text)
    code, out, _ = cli(verify.main, "pdf", "pdf/boxes.pdf", "--expect-text", "매 2026 ①", "--format", "unprinted")
    assert code == 1 and out == "none\n"
    code, out, _ = cli(verify.main, "pdf", "pdf/brand_dropped.pdf", "--expect-text", "매출 2026 ① ＡＢ ※ №", "--format", "unprinted")
    assert code == 1 and out == "U+203B\nU+FF21\nU+FF22\n"  # no boxes there: the same as missing


def test_boxes_lists_glyph_zero_characters(cli, project):
    code, out, _ = cli(verify.main, "pdf", "pdf/boxes.pdf", "--format", "boxes")
    assert code == 1 and out == "U+CD9C\n"
    code, out, _ = cli(verify.main, "pdf", "pdf/brand_dropped.pdf", "--format", "boxes")
    assert out == "none\n"


def test_boxes_never_says_none_for_lastresort_or_unchecked_fonts(cli, pdfs, fonts, tmp_path):
    _, out, _ = cli(verify.main, "pdf", str(pdfs / "lastresort.pdf"), "--format", "boxes", "--lang", "en")
    assert out != "none\n" and "placeholder boxes from LastResort fonts" in out
    _, out, _ = cli(verify.main, "pdf", str(pdfs / "good.pdf"), "--format", "boxes")
    assert out == "none\n"

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("FixHangulAnswers", str(fonts / "FixtureHangul-Regular.ttf")))
    target = tmp_path / "rl.pdf"
    pdf = canvas.Canvas(str(target))
    pdf.setFont("FixHangulAnswers", 18)
    pdf.drawString(72, 700, "매출")
    pdf.save()
    _, out, _ = cli(verify.main, "pdf", str(target), "--format", "boxes", "--lang", "ko")
    assert out.startswith("검사하지 못함") and "FixtureHangul-Regular" in out


def test_log_keeps_json_and_text_only(cli, logs):
    code, _out, err = cli(verify.main, "log", str(logs / "clean.txt"), "--format", "boxes")
    assert code == 2 and "invalid choice" in err


# --- snippet --font-dir ---------------------------------------------------------------------

def test_snippet_font_dir_is_the_same_code_as_the_two_step_route(cli, project):
    code, _, _ = cli(fontcover.main, "--font-dir", "fonts", "--text", "매출 ① ＡＢ", "--renderer", "reportlab", "--out", "coverage.json")
    assert code == 0
    _, two_step, _ = cli(snippet.main, "--renderer", "reportlab", "--from", "coverage.json")
    code, one_step, err = cli(snippet.main, "--renderer", "reportlab", "--font-dir", "fonts", "--text", "매출 ① ＡＢ")
    assert code == 0 and err == "" and one_step == two_step


def test_snippet_font_dir_picks_the_ttc_face(cli, project):
    code, out, _ = cli(snippet.main, "--renderer", "pil", "--font-dir", str(BRAND_TTC), "--text", "매출 ① ＡＢ")
    assert code == 0 and re.search(r"BrandType\.ttc', 2\)", out)


@pytest.mark.parametrize("lang, word", [("en", "warning: no usable font draws"), ("ko", "경고:")])
def test_snippet_font_dir_warns_about_uncovered_characters(cli, project, lang, word):
    code, out, err = cli(snippet.main, "--renderer", "reportlab", "--font-dir", "fonts", "--text", "매출 ※", "--lang", lang)
    assert code == 1 and "BrandGothic-Regular.ttf" in out and word in err and "U+203B" in err


def test_snippet_font_dir_needs_text(cli, project):
    code, out, err = cli(snippet.main, "--renderer", "matplotlib", "--font-dir", "fonts")
    assert code == 2 and out == "" and "needs to know which characters" in err
    code, out, err = cli(snippet.main, "--renderer", "pil", "--font-dir", "fonts", "--text", " ")
    assert code == 2 and "no characters to check" in err


# --- Python 3.9 -----------------------------------------------------------------------------

def _old_python() -> str | None:
    """A 3.9/3.10 interpreter to run the scripts with: TOFUCHECK_OLD_PYTHON, else a system one."""
    candidates = [os.environ.get("TOFUCHECK_OLD_PYTHON"), "/usr/bin/python3", shutil.which("python3.9"), shutil.which("python3.10")]
    for exe in candidates:
        if not exe or not Path(exe).exists():
            continue
        try:
            out = subprocess.run([exe, "-c", "import sys; print(sys.version_info[:2] >= (3, 9) and sys.version_info[:2] < (3, 11))"],
                                 capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
        if out == "True":
            return exe
    return None


OLD_PYTHON = _old_python()

PARITY_RUNS = [
    ("fontcover.py", "--font-dir", "fonts", "--text", "매출 ① ＡＢ ㎡ ※ № 𠀀", "--renderer", "reportlab"),
    ("fontcover.py", "--font-dir", "fonts", "--text", "매출 ① ＡＢ", "--renderer", "reportlab", "--format", "fonts"),
    ("fontcover.py", "--font", "fonts/BrandGothic-Regular.ttf", "--text", "매출 ＡＢ", "--format", "verdict"),
    ("fontindex.py", "--font-dir", "fonts", "--format", "text"),
    ("snippet.py", "--renderer", "pil", "--font-dir", "fonts", "--text", "매출 ① ＡＢ"),
    ("verify.py", "pdf", "pdf/boxes.pdf", "--format", "boxes"),
    ("verify.py", "pdf", "pdf/brand_dropped.pdf", "--expect-text", "매출 2026 ① ＡＢ ※ №"),
]


@pytest.mark.skipif(OLD_PYTHON is None, reason="no Python 3.9/3.10 interpreter on this machine (CI sets TOFUCHECK_OLD_PYTHON)")
@pytest.mark.parametrize("argv", PARITY_RUNS, ids=lambda a: " ".join(a[:3]))
def test_scripts_give_the_same_bytes_on_python_3_9(argv, tmp_path):
    """macOS ships python3 3.9: the scripts must run there and answer exactly as on new Pythons."""
    work = tmp_path / "project"
    shutil.copytree(BRAND, work / "fonts", ignore=shutil.ignore_patterns("pdf"))
    shutil.copytree(BRAND / "pdf", work / "pdf")
    env = {k: v for k, v in os.environ.items() if k not in LANG_VARS}
    env["TOFUCHECK_CACHE_DIR"] = str(tmp_path / "cache")
    script, *args = argv
    runs = [subprocess.run([exe, str(SCRIPTS / script), *args], capture_output=True, text=True, env=env, cwd=work, timeout=120)
            for exe in (OLD_PYTHON, sys.executable)]
    old, new = runs
    assert (old.returncode, old.stdout, old.stderr) == (new.returncode, new.stdout, new.stderr)
    assert old.returncode in (0, 1)
