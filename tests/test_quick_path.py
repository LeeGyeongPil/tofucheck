"""AC-6/AC-7 (plan v4): every trigger question has a short path — load the skill, run one command, answer.

The v3 skill-eval ran out of turns (8) on trigger-04, whose named files do not exist in the eval
folder. v4 puts a "Quick path" first in SKILL.md and makes the scripts report every missing input
on one line. These tests pin that path: each trigger case maps to one row of the SKILL.md table
(or to "ask" when the prompt gives no input), the prompts stay byte-identical, and the trigger-04
and trigger-08 commands finish with a complete answer in one run, with or without the files.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import time
from pathlib import Path

import pytest

from conftest import FIXTURES, ROOT, SCRIPTS, run_script

EVALS = ROOT / "evals"
SKILL_MD = SCRIPTS.parent / "SKILL.md"


def body() -> str:
    return SKILL_MD.read_text(encoding="utf-8").split("---\n", 2)[2]


def section(title: str) -> str:
    """The text of one ``## title`` section of the SKILL.md body."""
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", body(), re.M | re.S)
    assert match, title
    return match.group(1)


def table_rows() -> dict[str, str]:
    """``question -> command cell`` of the SKILL.md table; ``same, …`` rows get the script of the row they refer to."""
    rows: dict[str, str] = {}
    last = ""
    for line in body().splitlines():
        if not line.startswith("| ") or line.startswith("| Question") or "---" in line:
            continue
        question, command = [cell.strip() for cell in line.strip("|").split(" | ")][:2]
        if "scripts/" in command:
            last = command
        elif command.startswith("same as missing"):
            command = "`scripts/verify.py pdf <file.pdf>` " + command
        elif command.startswith("same"):
            command = last.split(" --format")[0] + "` " + command
        rows[question] = command
    return rows


# --- SKILL.md: the quick path comes first ---------------------------------------------------------

QUICK_PATH_WORDS = ("one command", "Do not rerun", "do not search the disk", "`error: file not found:`", "ask",
                    "`--format text`", "at most one `ls`", "Never invent")


def test_skill_md_quick_path_is_within_the_first_12_lines():
    lines = [line for line in body().splitlines() if line.strip()]
    assert "## Quick path" in lines[:12], lines[:12]


def test_skill_md_quick_path_has_the_rules():
    text = section("Quick path")
    for word in QUICK_PATH_WORDS:
        assert word in text, word
    # the four numbered steps, and nothing that sends the agent off to read more files first
    assert re.findall(r"^\d\. ", text, re.M) == ["1. ", "2. ", "3. ", "4. "]


def test_skill_md_body_is_short():
    lines = body().strip().splitlines()
    assert len(lines) <= 45, f"SKILL.md body has {len(lines)} lines (plan v4 target: 45)"
    assert len(section("How to run").strip().splitlines()) == 3


def test_skill_md_verdict_row_takes_a_file():
    rows = table_rows()
    (question,) = [q for q in rows if "--format verdict" in rows[q]]
    assert question == "does this font draw every character of this text or file?"
    assert "`scripts/fontcover.py --font <font file> --file <text file> --format verdict`" in rows[question]


def test_skill_md_moved_traps_are_kept_in_pitfalls():
    pitfalls = (SCRIPTS.parent / "references" / "pitfalls.md").read_text(encoding="utf-8")
    for needle in ("last Windows one", "face 0 is often wrong", "a `.ttf` can hold CFF", "Never pick a font by its name"):
        assert needle in pitfalls, needle


# --- every trigger case has one row (or "ask") -------------------------------------------------------

# trigger case -> (SKILL.md table question, script, --format or None for the row's default, ask?)
# ask = the prompt names no file and gives no text: one `ls` at most, then one question (Quick path 4).
QUICK_PATH = {
    "trigger-01": ("setup code with exact paths and faces", "snippet.py", None, False),
    "trigger-02": ("setup code with exact paths and faces", "snippet.py", None, False),
    "trigger-03": ("which installed fonts draw a text, in chat", "fontcover.py", "text", False),
    "trigger-04": ("does this font draw every character of this text or file?", "fontcover.py", "verdict", False),
    "trigger-05": ("is anything wrong with this PDF, in chat", "verify.py", "text", True),
    "trigger-06": ("setup code with exact paths and faces", "snippet.py", None, False),
    "trigger-07": ("setup code with exact paths and faces", "snippet.py", None, True),
    "trigger-08": ("is anything wrong with this PDF, in chat", "verify.py", "text", False),
    "trigger-09": ("setup code with exact paths and faces", "snippet.py", None, False),
    "trigger-10": ("characters no font can draw", "fontcover.py", "uncovered", True),
    "trigger-11": ("which installed fonts draw a text, in chat", "fontcover.py", "text", False),
    "trigger-12": ("is anything wrong with this PDF, in chat", "verify.py", "text", True),
    "trigger-13": ("which installed fonts draw a text, in chat", "fontcover.py", "text", True),
    "trigger-14": ("setup code with exact paths and faces", "snippet.py", None, False),
}


def test_every_trigger_case_has_a_quick_path():
    assert sorted(QUICK_PATH) == sorted(p.name for p in EVALS.iterdir() if p.name.startswith("trigger-"))


@pytest.mark.parametrize("case", sorted(QUICK_PATH))
def test_quick_path_row_exists_in_the_table(case):
    question, script, fmt, ask = QUICK_PATH[case]
    rows = table_rows()
    assert question in rows, f"{case}: no table row {question!r}"
    command = rows[question]
    assert f"scripts/{script}" in command, (case, command)
    if fmt is None:
        assert "--format" not in command, (case, command)
    else:
        assert f"--format {fmt}" in command, (case, command)
    if ask:
        assert "ask in one sentence" in section("Quick path")


# --- the eval prompts are unchanged (wording, turn caps) ------------------------------------------

PROMPT_SHA256 = {
    "trigger-01": "080b57a67b83508351d7423f984b1e1e1d152c3188b398d2515742e1ddccd220",
    "trigger-02": "2f11176230fe3a97c178fe871e5375eede0ab7f16fbf538804d48ec560bd540e",
    "trigger-03": "2789dfa978af87b62ac787d6239eb83c19d76cb9507cead991b6ac92731b61f8",
    "trigger-04": "50e200cab0955029a2a5050c1489164c253a60f62eb3f0f30d7bc241f9d6f757",
    "trigger-05": "8c82042021807ff4b9dbf93b68a374b83c7ff8c356a7dc52741e3c24ded4f40c",
    "trigger-06": "70acde250e287472794e24710b3fc7ebac3c24375a20ed2ec65584115a36ad83",
    "trigger-07": "e9e6c8a575eba1bab0c5df2e981a5739312023135868fed9050313e0656a022f",
    "trigger-08": "35dda96902b93037e01620b6da808c5cbcf5df1539f8dfe30260472f24c3b07b",
    "trigger-09": "01fa901479b0b4f8c45f7951c674e134b11f4f5b5e3bdcabb9d56799562ca42c",
    "trigger-10": "12a2244083d7bd383c3fca37e57a5f874c2dfb51982f40df471c59c3dfc3193d",
    "trigger-11": "78e11c96ff40fe59a51ef2b31ec04d2084ed9d2b79a630024ddc036f748c50f4",
    "trigger-12": "58e5f63aedffb88a1b9e6a9123ffe8a24d220ace1a96fdfb57911d576cf2133c",
    "trigger-13": "15b1d14dd118f125d0f7cb3372de13805d41260685d58adc6cb59f058608f46c",
    "trigger-14": "172e7bff10bdd48b02bcc68eaf05aa3c69f5faa5b110fbf3fa34693cafa98a4d",
    "notrigger-01": "a048013840159e129296b5e3d59559d03237d3a6f913c12b21c73e207afed7b9",
    "notrigger-02": "2daaf9a7423cd4e19a4328c1301c299af8888fb654bb59fb6728b37069537863",
    "notrigger-03": "fab9af87f302192c9e1e2a4187810f7aa9267d7211f192152d5e87e5b4f24ea9",
    "notrigger-04": "1f20e3f1dfdb6512bb9329fe512af01d2b8f07bdf2adbaf53a7f882ad2738749",
    "notrigger-near-01": "8e613d11872abcba879e768f5c9bf6d5b226b5b4b06e0974ac5f8e7348d0b828",
    "notrigger-near-02": "e2b1e50c2802abb21c02ac7aa70df5416cca90eef9fb933f2c386d85f3ef52ea",
    "notrigger-near-03": "94b2d58490047172a2df8c419e49dbae1760f73b0b60af48346db5f8c506a297",
    "notrigger-near-04": "31506dcf1a3cba0226a1bde3150b58ac2f2829fd8ec952070555892d27218225",
    "notrigger-near-05": "b16f8d90243637b8ad1b1f22df819876ba2a80bfb13dfebc1e3f23c4cd27c02e",
    "notrigger-near-06": "66bb8c582df98f3bd61ecc57f0dbb5865fa70fccb98342ef3fca6ea40fe4598c",
    "notrigger-near-07": "e56d22803e9288f888825725ebf9fe2ee217416f57f63ceac1ee74d6246b6f5b",
    "notrigger-near-08": "96cc9f0fcad462e78a2eba9d474bd6d08af3abaf40a691651e76603ad27f74ce",
    "notrigger-near-09": "e203dc71b8b4d3da45568d48e67573a82041b2b9d03c1e8d8878f4ad3ccc3b3c",
    "notrigger-near-10": "704c97ab61851a649f0cf993e8375f5b84a0e37b47ff8bbc85ee2741bb1442c3",
}


def test_trigger_and_notrigger_prompts_are_unchanged():
    found = sorted(p.name for p in EVALS.iterdir() if p.name.startswith(("trigger-", "notrigger-")))
    assert found == sorted(PROMPT_SHA256)
    for case, digest in PROMPT_SHA256.items():
        data = (EVALS / case / "prompt.md").read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, f"{case}/prompt.md changed"
        # turn caps as measured: trigger 8, no-trigger 6 (a larger cap would only hide a slow skill)
        cap = "max_turns: 8\n" if case.startswith("trigger-") else "max_turns: 6\n"
        assert cap.encode() in data, case


# --- trigger-04 and trigger-08: one command gives the whole answer --------------------------------

def trigger_04_argv() -> list[str]:
    """The SKILL.md verdict row with trigger-04's two file names filled in (the command an agent copies)."""
    command = table_rows()["does this font draw every character of this text or file?"]
    template = re.search(r"`scripts/fontcover\.py ([^`]*)`", command).group(1)
    filled = template.replace("<font file>", "NotoSans-Regular.ttf").replace("<text file>", "customers.csv")
    return filled.split()


def test_trigger_04_command_matches_the_plan():
    assert trigger_04_argv() == ["--font", "NotoSans-Regular.ttf", "--file", "customers.csv", "--format", "verdict"]


@pytest.mark.parametrize("locale", [None, "ko_KR.UTF-8"])
def test_trigger_04_in_an_empty_folder_names_both_missing_files_once(tmp_path, locale):
    env = {"LANG": locale} if locale else {}
    started = time.monotonic()
    result = run_script("fontcover.py", *trigger_04_argv(), cwd=tmp_path, env=env)
    elapsed = time.monotonic() - started
    assert result.returncode == 2 and result.stdout == ""
    lines = result.stderr.splitlines()
    assert lines[-1] == "error: file not found: customers.csv, NotoSans-Regular.ttf"
    if locale:
        assert lines == ["오류: 파일이 없습니다: customers.csv, NotoSans-Regular.ttf", lines[-1]]
    else:
        assert len(lines) == 1
    # no font index, no OS font folder scan: it stops before any work (2 s includes Python start-up)
    assert elapsed < 2.0, elapsed
    assert list(tmp_path.iterdir()) == []


def _project_with_files(tmp_path: Path, names: str) -> Path:
    shutil.copy(FIXTURES / "brand" / "BrandGothic-Regular.ttf", tmp_path / "NotoSans-Regular.ttf")
    (tmp_path / "customers.csv").write_text(names, encoding="utf-8")
    return tmp_path


def test_trigger_04_with_the_files_answers_no_in_one_run(tmp_path):
    # made-up names; the copied fixture font has only ASCII, so Ü and ë are the answer
    work = _project_with_files(tmp_path, "name,city\nAlice Brown,Leeds\nZoë Ünal,Bern\n")
    result = run_script("fontcover.py", *trigger_04_argv(), cwd=work)
    assert result.returncode == 1 and result.stderr == ""
    assert result.stdout == "no\nno usable font draws: U+00DC U+00EB\n"


def test_trigger_04_with_the_files_answers_yes_in_one_run(tmp_path):
    work = _project_with_files(tmp_path, "name,city\nAlice Brown,Leeds\nBob Smith,York\n")
    result = run_script("fontcover.py", *trigger_04_argv(), cwd=work)
    assert result.returncode == 0 and result.stderr == ""
    assert result.stdout == "yes\nevery character is drawn by: Brand Gothic (NotoSans-Regular.ttf face 0)\n"


def test_trigger_04_with_only_one_file_names_the_other(tmp_path):
    work = _project_with_files(tmp_path, "name\nAlice\n")
    (work / "NotoSans-Regular.ttf").unlink()
    result = run_script("fontcover.py", *trigger_04_argv(), cwd=work)
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr == "error: file not found: NotoSans-Regular.ttf\n"


@pytest.mark.parametrize("locale", [None, "ko_KR.UTF-8"])
def test_trigger_08_in_an_empty_folder_is_one_error_line(tmp_path, locale):
    env = {"LANG": locale} if locale else {}
    result = run_script("verify.py", "pdf", "report.pdf", "--format", "text", cwd=tmp_path, env=env)
    assert result.returncode == 2 and result.stdout == ""
    assert result.stderr.splitlines()[-1] == "error: file not found: report.pdf"
    assert len(result.stderr.splitlines()) == (2 if locale else 1)
