"""AC-1: where the scripts run and where their results land.

An agent that ``cd``s into the skill folder makes the user's relative paths (``fonts/``,
``report.json``) point into the skill folder. The scripts refuse that with exit 2 and the
right command, and every ``--out FILE`` run names the absolute path it wrote.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

import _common
from conftest import FIXTURES, ROOT, SCRIPTS, run_script

SKILL_DIR = SCRIPTS.parent
GUARD_EN = "error: run the scripts from the user's project folder, not from the skill folder"
HANGUL = re.compile("[가-힣]")

# one ordinary invocation per script (relative paths, as an agent would type them)
RUNS = {
    "fontcover.py": ["--text", "매출", "--font-dir", "fonts", "--no-cache"],
    "fontindex.py": ["--font-dir", "fonts", "--no-cache"],
    "snippet.py": ["--renderer", "pil", "--font", "fonts/BrandGothic-Regular.ttf", "--text", "매출"],
    "verify.py": ["pdf", "pdf/boxes.pdf"],
}


@pytest.fixture
def project(tmp_path) -> Path:
    """A user project folder with fonts/ and pdf/ next to each other."""
    work = tmp_path / "project"
    shutil.copytree(FIXTURES / "brand", work / "fonts", ignore=shutil.ignore_patterns("pdf"))
    shutil.copytree(FIXTURES / "brand" / "pdf", work / "pdf")
    return work


@pytest.mark.parametrize("inside", [SKILL_DIR, SKILL_DIR / "scripts", SKILL_DIR / "references"])
@pytest.mark.parametrize("script", sorted(RUNS))
def test_running_inside_the_skill_folder_is_refused(script, inside):
    before = sorted(p.name for p in inside.iterdir())
    result = run_script(script, *RUNS[script], "--out", "report.json", cwd=inside)
    assert result.returncode == 2
    assert result.stdout == ""
    (line,) = result.stderr.splitlines()
    assert line.startswith(GUARD_EN) and f"({inside})" in line
    # the hint is a command that works: the absolute path of this very script
    assert f"python3 {SCRIPTS / script} …" in line
    # nothing was written into the skill folder, not even an error report
    assert sorted(p.name for p in inside.iterdir()) == before


@pytest.mark.parametrize("script", sorted(RUNS))
def test_guard_message_in_a_korean_locale_ends_with_the_english_line(script):
    result = run_script(script, *RUNS[script], cwd=SKILL_DIR, env={"LANG": "ko_KR.UTF-8"})
    assert result.returncode == 2 and result.stdout == ""
    first, second = result.stderr.splitlines()
    assert first.startswith("오류:") and HANGUL.search(first) and str(SKILL_DIR) in first
    assert second.startswith(GUARD_EN)


def test_guard_also_stops_help():
    result = run_script("fontcover.py", "--help", cwd=SKILL_DIR)
    assert result.returncode == 2 and result.stdout == "" and result.stderr.startswith(GUARD_EN)


def test_guard_covers_only_the_skill_folder():
    script = SCRIPTS / "fontcover.py"
    with pytest.raises(_common.ToolError) as caught:
        _common.check_run_location(script, SKILL_DIR / "scripts" / "__pycache__")
    assert caught.value.key == "err_run_from_skill_dir"
    # the repository root, the skills/ folder and unrelated folders are fine
    for cwd in (ROOT, SKILL_DIR.parent, ROOT / "tests", Path("/")):
        _common.check_run_location(script, cwd)
    # a sibling folder whose name only starts the same way is not inside
    _common.check_run_location(script, SKILL_DIR.parent / (SKILL_DIR.name + "-notes"))


@pytest.mark.parametrize("script", sorted(RUNS))
def test_project_folder_runs_normally(script, project):
    result = run_script(script, *RUNS[script], cwd=project)
    assert result.returncode in (0, 1), result.stderr
    assert result.stdout and result.stderr == ""


def test_repository_root_is_allowed():
    result = run_script("fontcover.py", "--text", "매출", "--font-dir", "tests/fixtures/brand", "--no-cache", cwd=ROOT)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("locale", [None, "ko_KR.UTF-8"])
@pytest.mark.parametrize("script", sorted(RUNS))
def test_out_names_the_absolute_path_it_wrote(script, project, locale):
    result = run_script(script, *RUNS[script], "--out", "result.out", cwd=project, env={"LANG": locale} if locale else None)
    assert result.returncode in (0, 1), result.stderr
    assert result.stdout == ""
    written = project / "result.out"
    assert written.is_file() and written.stat().st_size > 0
    # same words in every language, absolute path, last line of stderr
    assert result.stderr.splitlines()[-1] == f"wrote: {written.resolve()}"


def test_out_in_a_subfolder_is_reported_resolved(project):
    (project / "out").mkdir()
    result = run_script("verify.py", "pdf", "pdf/boxes.pdf", "--out", "out/../out/v.json", cwd=project)
    assert result.returncode == 1
    assert result.stderr.strip() == f"wrote: {(project / 'out' / 'v.json').resolve()}"
    assert json.loads((project / "out" / "v.json").read_text(encoding="utf-8"))["notdef_glyphs"]


def test_failed_run_has_no_wrote_line(project):
    result = run_script("fontcover.py", "--font", "fonts/missing.ttf", "--text", "a", "--out", "report.json", cwd=project)
    assert result.returncode == 2
    assert "wrote:" not in result.stderr
    # the error report replaces any stale result (round 4 behaviour, unchanged)
    assert json.loads((project / "report.json").read_text(encoding="utf-8"))["schema"] == "tofucheck.error/1"


def test_without_out_nothing_extra_goes_to_stderr(project):
    result = run_script("fontcover.py", "--text", "매출", "--font-dir", "fonts", "--no-cache", cwd=project)
    assert result.returncode == 0 and result.stderr == "" and json.loads(result.stdout)["chain"]
