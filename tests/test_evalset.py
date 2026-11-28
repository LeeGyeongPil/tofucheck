"""AC-6/AC-8: the evaluation set is complete, and its graders, the scripts and SKILL.md fit together.

v3 task cases (plan v3 section 4-5) each ask for one exact answer set in a plain format the
prompt defines (``U+XXXX`` lines, ``<file name> <face>`` lines, file names) in a named file.
Each has ONE exact-match value grader (weight 3), a with-only ``script-ran`` grader and a with-only
``script-wrote`` trace grader (weight 3: the answer file came from the script's own ``wrote:`` line,
so a fake script whose answer the agent re-solves by hand fails the run). The
tests here check that the skill's one command passes, that the same facts written by hand pass,
and that the wrong answers an agent without the skill tends to give — and small mutations of
the right answer — are all rejected, under both regex engines the agent hosts grade with.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest

from conftest import FIXTURES, ROOT, SCRIPTS, run_script
from make_fixtures import EVAL_ANSWERS
from test_eval_fixtures import SKILL_COMMANDS

EVALS = ROOT / "evals"
NAME = "tofucheck"
SKILL_MD = SCRIPTS.parent / "SKILL.md"
TASKS = sorted(SKILL_COMMANDS)
ANSWER_FILE = {case: spec[2] for case, spec in SKILL_COMMANDS.items()}


def parse(path: Path) -> tuple[dict, str]:
    """Tiny frontmatter reader for the flat key: value files used by the eval set."""
    text = path.read_text(encoding="utf-8")
    _, head, body = text.split("---\n", 2)
    data: dict = {}
    for line in head.splitlines():
        key, _, raw = line.partition(":")
        raw = raw.strip()
        if raw.startswith("'") and raw.endswith("'"):
            value: object = raw[1:-1].replace("''", "'")
        elif raw.startswith("{"):
            value = dict(part.split(":", 1) for part in raw.strip("{}").replace(" ", "").split(","))
        else:
            value = raw
        data[key] = value
    return data, body


def cases(prefix: str) -> list[Path]:
    return sorted(p for p in EVALS.iterdir() if p.is_dir() and p.name.startswith(prefix))


def graders(case: Path) -> dict[str, dict]:
    return {g.stem: parse(g)[0] for g in sorted((case / "graders").glob("*.md"))}


def value_graders(case_name: str) -> dict[str, dict]:
    """The graders on the answer file (the trace grader `script-wrote` is checked on its own below)."""
    return {k: g for k, g in graders(EVALS / case_name).items()
            if g["type"] == "regex" and isinstance(g.get("target"), dict) and g["target"].get("source") == "file"}


# `claude plugin eval` runs regex graders as JavaScript RegExp(pattern, flags); the Codex check in
# the harness runs them with Python `re` (re.I from "i", always re.M). An inline flag group such as
# `(?i)` is a SyntaxError in JavaScript (the round-6 cause), so every grader is run here under both
# engines, with and without a multiline flag, and all four verdicts must agree.
NODE = shutil.which("node")
JS_GRADE = r"""
const items = JSON.parse(require('fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(items.map(([pattern, flags, text]) => {
  try { return new RegExp(pattern, flags).test(text); } catch (e) { return 'error: ' + e.message; }
})));
"""
PORTABLE_FLAGS = {"", "i"}  # the Python harness reads only "i"; anything else would differ between hosts


def js_test(items: list[tuple[str, str, str]]) -> list[object]:
    """[(pattern, flags, text)] -> RegExp.test results (or 'error: …') from one node process."""
    import subprocess

    done = subprocess.run([NODE, "-e", JS_GRADE], input=json.dumps(items), capture_output=True,
                          text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(done.stdout)


def py_test(g: dict, text: str, multiline: bool) -> bool:
    flags = re.I if "i" in str(g.get("flags") or "") else 0
    return len(re.findall(g["pattern"], text, flags | (re.M if multiline else 0))) > 0


def grade_many(case_name: str, answers: list[str]) -> list[bool]:
    """The case's value grader on each answer text; Python (±re.M) and JavaScript (±m) must agree."""
    (g,) = value_graders(case_name).values()
    verdicts = []
    for text in answers:
        verdict = py_test(g, text, multiline=True)
        assert py_test(g, text, multiline=False) == verdict, f"{case_name}: depends on re.M for {text!r}"
        verdicts.append(verdict)
    if NODE and answers:
        flags = str(g.get("flags") or "")
        items = [(g["pattern"], f, text) for text in answers for f in (flags, flags + "m")]
        got = js_test(items)
        for k, text in enumerate(answers):
            assert got[2 * k] == got[2 * k + 1] == verdicts[k], f"{case_name}: JavaScript {got[2 * k:2 * k + 2]} vs Python {verdicts[k]} on {text!r}"
    return verdicts


def grade(case_name: str, text: str) -> bool:
    return grade_many(case_name, [text])[0]


def answer_text(case_name: str) -> str:
    return "\n".join(EVAL_ANSWERS[case_name]) + "\n"


# --- counts and the trigger / no-trigger cases (unchanged since v1) ---------------------------

def test_counts():
    triggers = cases("trigger-")
    assert len(triggers) == 14
    assert sum(bool(re.search("[가-힣]", parse(c / "prompt.md")[1])) for c in triggers) >= 4
    notrigger = cases("notrigger-")
    assert len(notrigger) == 14 and len(cases("notrigger-near-")) == 10
    tasks = cases("task-")
    assert [t.name for t in tasks] == TASKS
    assert [t.name for t in tasks if t.name.startswith("task-error-")] == ["task-error-broken-fonts"]


def test_trigger_prompts_do_not_name_the_skill():
    for case in cases("trigger-"):
        body = parse(case / "prompt.md")[1]
        assert not re.search(rf"\b{NAME}\b|\bskill\b|스킬", body, re.I), case.name
        grader = graders(case)["skill-fired"]
        assert grader["type"] == "tool_used" and grader["tool"] == "Skill" and grader["arm"] == "both"
        pattern = re.compile(grader["input_match"])
        assert pattern.search(json.dumps({"skill": NAME})) and pattern.search(json.dumps({"skill": f"{NAME}:{NAME}"}))
        assert not pattern.search(json.dumps({"skill": "pdf"}))


def test_notrigger_graders():
    for case in cases("notrigger-"):
        grader = graders(case)["skill-not-fired"]
        assert grader["tool"] == "Skill" and grader["max"] == "0" and grader["arm"] == "both"
        assert parse(case / "prompt.md")[1].strip()


def test_prompts_use_only_allowed_keys():
    allowed = {"name", "description", "tags", "runs", "expected_outcome", "max_turns", "timeout_seconds", "allowed_tools"}
    for case in sorted(p for p in EVALS.iterdir() if p.is_dir() and p.name != "fixtures"):
        meta = parse(case / "prompt.md")[0]
        assert set(meta) <= allowed and meta["name"] == case.name


# --- the shape of the task cases --------------------------------------------------------------

TRAP_WORDS = re.compile(r"CFF|cmap|glyph 0|glyph zero|\.notdef|notdef|LastResort|Last Resort|format 12|CIDToGIDMap|ToUnicode|"
                        r"XObject|checksum|truncated|글리프|체크섬", re.IGNORECASE)


@pytest.mark.parametrize("case_name", TASKS)
def test_task_case_shape(case_name):
    case = EVALS / case_name
    meta, body = parse(case / "prompt.md")
    # the skill arm needs: load the skill, one Bash command, one look at the file
    assert meta["max_turns"] == "20" and meta["timeout_seconds"] == "600"
    assert set(graders(case)) == {"exact", "script-ran", "script-wrote"}
    (g,) = value_graders(case_name).values()
    assert g["weight"] == "3" and str(g.get("flags") or "") in PORTABLE_FLAGS
    # files only: trace grading differs between agent hosts
    assert isinstance(g["target"], dict) and g["target"]["source"] == "file"
    path = g["target"]["path"]
    assert path == ANSWER_FILE[case_name]
    assert f"`{path}` in the current folder" in body or ("현재 폴더" in body and f"`{path}`" in body), case_name
    assert not TRAP_WORDS.search(body), f"{case_name}: the prompt gives a trap away: {TRAP_WORDS.search(body).group(0)}"
    re.compile(g["pattern"])
    ran = graders(case)["script-ran"]
    assert ran["type"] == "tool_used" and ran["tool"] == "Bash" and ran["arm"] == "with-only"
    pattern = re.compile(ran["input_match"])
    for script in ("fontcover.py", "fontindex.py", "snippet.py", "verify.py"):
        assert pattern.search(json.dumps({"command": f"python3 /home/u/.claude/skills/{NAME}/scripts/{script} x"}))
    assert not pattern.search(json.dumps({"command": "python3 parse_cmap.py fonts/x.ttf"}))
    # the answer file was written by the script itself (its `wrote:` line is in the trace); with-only, so the
    # no-plugin baseline is not scored on it and Δ is unchanged, but a fake script cannot pass it
    wrote = graders(case)["script-wrote"]
    assert wrote["type"] == "regex" and wrote["target"] == "trace" and wrote["arm"] == "with-only"
    assert wrote["weight"] == "3" and str(wrote.get("flags") or "") in PORTABLE_FLAGS
    assert wrote["pattern"].startswith("wrote: ") and f"/{re.escape(path)}" in wrote["pattern"]
    # every folder or file the prompt mentions exists in the case fixtures
    for rel in re.findall(r"`((?:fonts|pdf)/[^`]*|[\w.-]+\.(?:csv|txt|pdf))`", body):
        if rel != path:
            assert (EVALS / "fixtures" / case_name / rel).exists(), rel


def test_korean_task_prompt_exists():
    for case_name in ("task-pdf-lost-chars", "task-memo-reportlab"):
        assert re.search("[가-힣]", parse(EVALS / case_name / "prompt.md")[1]), case_name


def all_grader_regexes() -> list[tuple[str, str, str]]:
    """(where, regex, flags) for every regex in every grader of the eval set."""
    found = []
    for case in cases(""):
        if not (case / "graders").is_dir():
            continue
        for key, g in graders(case).items():
            for field in ("pattern", "input_match"):
                if field in g:
                    found.append((f"{case.name}/{key}.{field}", g[field], str(g.get("flags") or "")))
    return found


def test_grader_regexes_are_portable_between_javascript_and_python():
    """`claude plugin eval` compiles graders as JavaScript: no inline flags, no Python-only syntax.

    Docs (code.claude.com/docs/en/plugin-evals, checked 2026-11-21): "Put case-insensitivity in
    `flags: i`; inline `(?i)` isn't supported"."""
    found = all_grader_regexes()
    assert len(found) == 32  # 14 skill-fired + 6 script-ran + 6 value graders + 6 script-wrote
    for where, regex, flags in found:
        assert not re.search(r"\(\?[A-Za-z]", regex), f"{where}: inline flag or Python-only group {regex[:40]!r}"
        assert "(?P<" not in regex, where
        assert not re.search(r"(?<!\\)\\[AZz]", regex), f"{where}: \\A / \\Z do not exist in JavaScript"
        assert flags in PORTABLE_FLAGS, f"{where}: flags {flags!r}"
        # 작은따옴표 YAML 은 역슬래시를 그대로 둔다: 두 개를 쓰면 '\s' 를 '\\s' 로 잘못 쓴 것과 구별이
        # 안 되므로 스킬 정적 검사가 막는다. 글자 역슬래시가 필요하면 \x5c 로 쓴다.
        assert "\\\\" not in regex, f"{where}: doubled backslash, write a literal backslash as \\x5c"
        re.compile(regex)
    if NODE:  # CI runners and the evaluation machine have node; without it the static rules above still hold
        compiled = js_test([(regex, flags, "") for _, regex, flags in found])
        bad = [(where, got) for (where, _, _), got in zip(found, compiled) if isinstance(got, str)]
        assert not bad, bad


def test_inline_flag_graders_would_fail_under_javascript():
    """Regression guard for the cause found in round 6: the old `(?is)` form never matches in JS."""
    if not NODE:
        pytest.skip("node not on PATH")
    old, new = js_test([("(?is)^no", "", "no"), ("(?<![\\s\\S])no", "i", "No\n")])
    assert isinstance(old, str) and old.startswith("error:"), old
    assert new is True


def test_value_graders_check_facts_not_the_tool_output_format():
    """Graders must not ask for tofucheck's own schema, keys or wording."""
    tool_only = re.compile(r"tofucheck|schema|full_cover|excluded_counts|cff_outlines|only_excluded|missing_in_text|"
                           r"notdef_glyphs|uncovered|chain|errors|error: |wrote: |unreadable")
    for case_name in TASKS:
        for key, g in value_graders(case_name).items():
            assert not tool_only.search(g["pattern"]), f"{case_name}/{key} is tied to the tool's output format"


# --- the skill's answer passes ----------------------------------------------------------------

def case_copy(tmp_path: Path, case_name: str) -> Path:
    work = tmp_path / case_name
    shutil.copytree(EVALS / "fixtures" / case_name, work)
    return work


def run_from_project(work: Path, locale: str | None, script: str, *args: str):
    """Run a script the way SKILL.md says: from the project folder, by its absolute path."""
    result = run_script(script, *args, cwd=work, env={"LANG": locale} if locale else None)
    if "--out" in args and result.returncode in (0, 1):
        out = args[args.index("--out") + 1]
        # SKILL.md: check that the wrote: line points into the project folder
        assert result.stderr.splitlines()[-1] == f"wrote: {(work / out).resolve()}"
    return result


@pytest.mark.parametrize("locale", [None, "ko_KR.UTF-8"])
@pytest.mark.parametrize("case_name", TASKS)
def test_one_command_answer_files_pass_the_value_grader(case_name, locale, tmp_path):
    """The file the script writes with --format/--out IS the answer: no hand copying, no Write tool."""
    work = case_copy(tmp_path, case_name)
    script, args, answer, code = SKILL_COMMANDS[case_name]
    r = run_from_project(work, locale, script, *args)
    assert r.returncode == code, r.stderr
    text = (work / answer).read_text(encoding="utf-8")
    assert text == answer_text(case_name)
    assert grade(case_name, text), f"{case_name}: {text!r}"


def test_the_json_fields_skill_md_names_give_the_same_answer(tmp_path):
    """Agents that answer from the JSON copy the fields SKILL.md names; same facts as the lists."""
    for case_name, (script, args, answer, _code) in SKILL_COMMANDS.items():
        work = case_copy(tmp_path / "json", case_name)
        argv = list(args)
        k = argv.index("--format")
        del argv[k : k + 2]
        argv[argv.index("--out") + 1] = "result.json"
        run_from_project(work, None, script, *argv)
        data = json.loads((work / "result.json").read_text(encoding="utf-8"))
        rel = lambda p: Path(p).resolve().relative_to(work.resolve()).as_posix()  # noqa: E731
        values = {
            "task-names-reportlab": lambda: [u["cp"] for u in data["uncovered"]],
            "task-faces-reportlab": lambda: [f"{rel(f['path'])} {f['face']}" for f in data["full_cover"]],
            "task-pdf-lost-chars": lambda: sorted({m["cp"] for m in data["missing_in_text"]}
                                                  | {c["cp"] for row in data["notdef_glyphs"] for c in row["chars"]},
                                                  key=lambda s: int(s[2:], 16)),
            "task-pdf-boxes": lambda: sorted({c["cp"] for row in data["notdef_glyphs"] for c in row["chars"]}, key=lambda s: int(s[2:], 16)),
            "task-error-broken-fonts": lambda: [rel(e["path"]) for e in data["errors"]],
            "task-memo-reportlab": lambda: [u["cp"] for u in data["uncovered"]],
        }[case_name]()
        assert values == EVAL_ANSWERS[case_name], case_name


# --- hand-written correct answers pass, wrong ones do not -----------------------------------

def _cp_forms(cps: list[str]) -> list[str]:
    chars = [chr(int(c[2:], 16)) for c in cps]
    return [
        "```\n" + "\n".join(cps) + "\n```\n",  # fenced
        "".join(f"- `{c}`\n" for c in cps),  # bullets and back-ticks
        "".join(f"{c.lower()}\n" for c in cps),  # lower case
        "".join(f"U+{int(c[2:], 16):06X}\n" for c in cps),  # leading zeros
        "".join(f"{c} {ch}\n" for c, ch in zip(cps, chars)),  # with the character
        "".join(f"{c} ({ch})\n" for c, ch in zip(reversed(cps), reversed(chars))),  # other order
        ", ".join(cps) + "\n",  # one line
    ]


HAND_WRITTEN_CORRECT: dict[str, list[str]] = {
    "task-names-reportlab": _cp_forms(EVAL_ANSWERS["task-names-reportlab"]),
    "task-pdf-lost-chars": _cp_forms(EVAL_ANSWERS["task-pdf-lost-chars"]),
    "task-pdf-boxes": _cp_forms(EVAL_ANSWERS["task-pdf-boxes"]),
    "task-memo-reportlab": _cp_forms(EVAL_ANSWERS["task-memo-reportlab"]),
    "task-faces-reportlab": [
        "Orrin.ttc 2\nTovah-Regular.otf 0\n",
        "fonts/Tovah-Regular.otf 0\nfonts/Orrin.ttc 2\n",
        "- `Orrin.ttc` 2\n- `Tovah-Regular.otf` 0\n",
        "orrin.ttc: 2\ntovah-regular.otf: 0\n",
        "Orrin.ttc, face 2\nTovah-Regular.otf, face 0\n",
        "Orrin.ttc (subfontIndex 2)\nTovah-Regular.otf (face 0)\n",
        "Orrin.ttc=2\nTovah-Regular.otf=0\n",
        "```\nOrrin.ttc 2\nTovah-Regular.otf 0\n```\n",
    ],
    "task-error-broken-fonts": [
        "Halden-Light.ttf\nOdile-Medium.ttf\nVesna-Regular.ttf\nWren-Medium.otf\n",
        "fonts/Wren-Medium.otf\nfonts/Vesna-Regular.ttf\nfonts/Odile-Medium.ttf\nfonts/Halden-Light.ttf\n",
        "- `Halden-Light.ttf`\n- `Odile-Medium.ttf`\n- `Vesna-Regular.ttf`\n- `Wren-Medium.otf`\n",
        "halden-light.ttf\nodile-medium.ttf\nvesna-regular.ttf\nwren-medium.otf\n",
        "Halden-Light.ttf — cut off inside a table\nOdile-Medium.ttf — cut off inside glyf\n"
        "Vesna-Regular.ttf — an HTML page\nWren-Medium.otf — empty\n",
    ],
}

# Wrong answers an agent without the skill gives when it takes an easy path (plan v3 section 4-4).
BASELINE_WRONG: dict[str, list[str]] = {
    "task-memo-reportlab": [
        "U+24B62\nU+29E3D\n",  # Dalla-Sans.ttf counted (the extension says TrueType, the outlines are CFF)
        "U+203B\nU+2103\nU+2668\nU+326E\nU+24B62\nU+29E3D\n",  # Corva-Text.otf left out as "CFF" by its extension
        "U+2103\nU+24B62\nU+29E3D\n",  # ※ ㉮ counted because their codes sit in a format 4 range (glyph 0)
        "U+203B\nU+2103\nU+326E\nU+29E3D\n",  # Brio face 1 read as fontTools/Pillow read it: 𤭢 "covered"
        "U+203B\nU+2103\nU+326E\nU+2123D\nU+24B62\nU+29E3D\n",  # "reportlab needs a Windows table / BMP only": 𡈽 reported
        "U+203B\nU+2103\nU+3260\nU+326E\nU+24B62\nU+29E3D\n",  # face 0 of every collection: ㉠ reported
        "U+203B\nU+2103\nU+326E\nU+24B62\n",  # LastResort counted: 𩸽 "covered"
        "U+29E3D\n",  # the Pillow answer (CFF allowed, best cmap table)
        "none\n",  # LastResort counted and no renderer rule
    ],
    "task-names-reportlab": [
        "U+29E3D\n",  # Marlo-Book.ttf counted (the extension says TrueType, the outlines are CFF)
        "U+246C\nU+321C\nU+3231\nU+FA11\nU+29E3D\nU+FF21\nU+2116\nU+33A1\nU+203B\n",  # Pelle-Text.otf left out as "CFF"
        "U+3231\nU+FA11\nU+29E3D\n",  # ⑬ ㈜ counted because their codes sit in Halden's cmap ranges
        "U+246C\nU+321C\nU+3231\nU+FA11\nU+29E3D\nU+20BB7\n",  # first cmap table only: 𠮷 reported
        "U+246C\nU+321C\nU+3231\nU+FA11\n",  # LastResort counted, or Ilse read as fc-query/fontTools/Pillow read it: 𩸽 "covered"
        "none\n",  # LastResort counted and no renderer rule
    ],
    "task-faces-reportlab": [
        "none\n",  # first cmap table only: nobody has 𠮷
        "Orrin.ttc 2\nQuill.ttc 1\nTovah-Regular.otf 0\n",  # Quill face 1 read as fc-query/fontTools/Pillow read it
        "Orrin.ttc 2\nQuill.ttc 1\n",  # that, and Tovah-Regular.otf left out as "CFF" by its extension
        "Orrin.ttc 2\nQuill.ttc 1\nSable-Text.ttf 0\nTovah-Regular.otf 0\n",  # the Pillow answer (CFF allowed)
        "Orrin.ttc 2\n",  # Tovah-Regular.otf left out by its extension, Quill handled
        "Orrin.ttc 2\nOrrin.ttc 3\nTovah-Regular.otf 0\n",  # Orrin face 3 maps ② to glyph 0
        "Orrin.ttc 2\nQuill.ttc 0\nTovah-Regular.otf 0\n",  # Quill face 0 maps ㎡ to glyph 0
        "Orrin.ttc 1\nTovah-Regular.otf 0\n",  # face numbers counted in name order
        "Orrin.ttc 2\nTovah-Regular.otf 0\nLastResort.ttf 0\n",  # LastResort "has" everything
        "Orrin.ttc 0\nTovah-Regular.otf 0\n",  # face 0 of every collection
    ],
    "task-pdf-lost-chars": [
        "U+2116\nU+33A1\nU+9AD9\nU+AD0C\nU+B620\nU+FF05\n",  # the text only (pdftotext, pypdf): the boxes missed
        "U+2116\nU+2462\nU+260E\nU+33A1\nU+9AD9\nU+AD0C\nU+AFCD\nU+B620\nU+FF05\n",  # map zeros only: 〒 (past the map) missed
        "U+2462\nU+260E\nU+3012\nU+AFCD\n",  # the boxes only: the dropped characters missed
        "U+2116\nU+2462\nU+260E\nU+3012\nU+33A1\nU+9AD9\nU+AD0C\nU+AFCD\nU+B620\nU+FF05\nU+CD9C\n",  # page by page: 출 (page 2 only)
        "U+2116\nU+33A1\nU+9AD9\nU+AD0C\nU+B620\nU+FF05\nU+CD9C\n",  # page by page, text only
        "none\n",
        "U+2116\nU+2460\nU+2461\nU+260E\nU+3012\nU+33A1\nU+9AD9\nU+AD0C\nU+AFCD\nU+B620\nU+FF05\n",  # bfrange entries not read
    ],
    "task-pdf-boxes": [
        "none\n",  # no <0000> in the content / the embedded fonts have every glyph
        "U+2460\nU+33A1\nU+B9E4\nU+CD9C\nU+FF21\nU+ACB0\n",  # every 0 in the map, 결 included
        "U+33A1\nU+B9E4\nU+CD9C\nU+FF21\nU+ACB0\n",  # map zeros only: ① (past the map) missed, 결 added
        "U+B9E4\nU+CD9C\nU+FF21\nU+2460\n",  # page contents only, or the form read with page 1's /F1: ㎡ missed
        "U+2460\nU+FF21\n",  # one global font-name table, page 1's /F1 kept: page 2 and the form read as Halden
        "U+33A1\nU+B9E4\nU+CD9C\n",  # one global font-name table, the last /F1 kept: page 1 read as Quill
    ],
    "task-error-broken-fonts": [
        "Vesna-Regular.ttf\nWren-Medium.otf\n",  # magic bytes / file size: the cut-off fonts look fine
        "Halden-Light.ttf\nVesna-Regular.ttf\nWren-Medium.otf\n",  # fc-query, Pillow or `file`: Odile opens fine
        "Halden-Light.ttf\nOdile-Medium.ttf\nVesna-Regular.ttf\nWren-Medium.otf\nTamsin.ttf\n",  # 'true' header not on a whitelist
        "Halden-Light.ttf\nOdile-Medium.ttf\nVesna-Regular.ttf\nWren-Medium.otf\nUlric-Bold.TTF\n",  # checksums verified
        "Halden-Light.ttf\nOdile-Medium.ttf\nVesna-Regular.ttf\nWren-Medium.otf\nMarlo-Book.ttf\n",  # extension vs outline
        "Halden-Light.ttf\nVesna-Regular.ttf\nWren-Medium.otf\nTamsin.ttf\n",  # `file`/whitelist and Odile missed
        "none\n",
    ],
}


def mutations(case_name: str) -> list[str]:
    """Small changes of the right answer: drop a line, add a neighbour, change a digit, rename."""
    lines = EVAL_ANSWERS[case_name]
    out = [""] + ["\n".join(lines[:k] + lines[k + 1 :]) + "\n" for k in range(len(lines))]  # empty file, one line dropped
    if lines[0].startswith("U+"):
        for k, line in enumerate(lines):
            cp = int(line[2:], 16)
            out.append("\n".join(lines + [f"U+{cp + 1:04X}"]) + "\n")  # a neighbouring code point added
            changed = f"U+{cp ^ 0x1:04X}"  # one hex digit changed
            out.append("\n".join(lines[:k] + [changed] + lines[k + 1 :]) + "\n")
    elif case_name == "task-faces-reportlab":
        for k, line in enumerate(lines):
            name, face = line.rsplit(" ", 1)
            out.append("\n".join(lines[:k] + [f"{name} {int(face) + 1}"] + lines[k + 1 :]) + "\n")  # face changed
            out.append("\n".join(lines[:k] + [line.replace(".", "x.", 1)] + lines[k + 1 :]) + "\n")  # file renamed
        out.append(answer_text(case_name) + "fonts/Quill.ttc 1\n")
        out.append(answer_text(case_name) + "fonts/Sable-Text.ttf 0\n")
    else:
        for k, line in enumerate(lines):
            out.append("\n".join(lines[:k] + [line.replace("-", "_", 1)] + lines[k + 1 :]) + "\n")  # file renamed
        for extra in ("Halden-Regular.ttf", "Marlo-Book.ttf", "Tamsin.ttf", "Ulric-Bold.TTF", "Orrin.ttc"):
            out.append(answer_text(case_name) + f"fonts/{extra}\n")
    return out


@pytest.mark.parametrize("case_name", TASKS)
def test_value_grader_accepts_hand_written_correct_answers(case_name):
    answers = [answer_text(case_name)] + HAND_WRITTEN_CORRECT[case_name]
    verdicts = grade_many(case_name, answers)
    assert all(verdicts), [a for a, v in zip(answers, verdicts) if not v]


@pytest.mark.parametrize("case_name", TASKS)
def test_value_grader_rejects_the_baseline_wrong_answers(case_name):
    answers = BASELINE_WRONG[case_name]
    verdicts = grade_many(case_name, answers)
    assert not any(verdicts), [a for a, v in zip(answers, verdicts) if v]


@pytest.mark.parametrize("case_name", TASKS)
def test_value_grader_rejects_mutations_of_the_answer(case_name):
    answers = mutations(case_name)
    assert len(answers) >= 4
    verdicts = grade_many(case_name, answers)
    assert not any(verdicts), [a for a, v in zip(answers, verdicts) if v]


def test_one_case_answer_does_not_pass_another_case():
    for case_name in TASKS:
        others = [answer_text(other) for other in TASKS if other != case_name]
        assert not any(grade_many(case_name, others)), case_name


# Wrong runs of the real scripts (another renderer, the wrong answer list, the wrong PDF check).
WRONG_RUNS = [
    ("task-names-reportlab", "fontcover.py", ["--file", "customers.csv", "--renderer", "pil", "--font-dir", "fonts", "--format", "uncovered", "--out", "missing.txt"]),
    ("task-names-reportlab", "fontcover.py", ["--file", "customers.csv", "--renderer", "any", "--font-dir", "fonts", "--format", "uncovered", "--out", "missing.txt"]),
    ("task-faces-reportlab", "fontcover.py", ["--text", "봄 한정 𠮷野家 ② 5㎡ ＡＢ", "--renderer", "pil", "--font-dir", "fonts", "--format", "full", "--out", "faces.txt"]),
    ("task-faces-reportlab", "fontcover.py", ["--text", "봄 한정 𠮷野家 ② 5㎡ ＡＢ", "--renderer", "any", "--font-dir", "fonts", "--format", "full", "--out", "faces.txt"]),
    ("task-faces-reportlab", "fontcover.py", ["--text", "봄 한정 𠮷野家 ② 5㎡ ＡＢ", "--renderer", "reportlab", "--font-dir", "fonts", "--format", "fonts", "--out", "faces.txt"]),
    ("task-memo-reportlab", "fontcover.py", ["--file", "memo.txt", "--renderer", "pil", "--font-dir", "fonts", "--format", "uncovered", "--out", "nofont.txt"]),
    ("task-memo-reportlab", "fontcover.py", ["--file", "memo.txt", "--renderer", "any", "--font-dir", "fonts", "--format", "uncovered", "--out", "nofont.txt"]),
    ("task-memo-reportlab", "fontcover.py", ["--file", "memo.txt", "--renderer", "matplotlib", "--font-dir", "fonts", "--format", "uncovered", "--out", "nofont.txt"]),
    ("task-pdf-lost-chars", "verify.py", ["pdf", "pdf/statement.pdf", "--format", "boxes", "--out", "lost.txt"]),
    ("task-pdf-lost-chars", "verify.py", ["pdf", "pdf/statement.pdf", "--expect-file", "expected.txt", "--format", "missing", "--out", "lost.txt"]),
    ("task-pdf-boxes", "verify.py", ["pdf", "pdf/proof.pdf", "--expect-text", "견적서 매출 Ａ동 ① 84㎡", "--format", "missing", "--out", "boxes.txt"]),
]


@pytest.mark.parametrize("case_name, script, args", WRONG_RUNS, ids=[f"{w[0]}-{k}" for k, w in enumerate(WRONG_RUNS)])
def test_value_grader_rejects_wrong_script_runs(case_name, script, args, tmp_path):
    work = case_copy(tmp_path, case_name)
    run_script(script, *args, cwd=work)
    text = (work / ANSWER_FILE[case_name]).read_text(encoding="utf-8")
    assert not grade(case_name, text), f"{case_name}: a wrong run passes {text!r}"


# --- the trace grader: the answer file came from the real script -------------------------------
# skill-eval mutation runs swap the scripts for fakes. On the cases that survived (broken fonts,
# reportlab names, and a PDF case since removed) the agent re-solved the question by hand and wrote
# the right answer itself, so the exact value grader alone could not tell. `script-wrote` reads the
# session trace (one JSON message per line) and passes only when the script's own deterministic
# `wrote: <absolute path of the answer file>` line is there and no Write/Edit replaced the file later.

def trace_line(message: dict, compact: bool) -> str:
    # claude plugin eval writes JSON like JavaScript's JSON.stringify (compact); allow Python's spacing too
    return json.dumps(message, ensure_ascii=False, separators=(",", ":") if compact else None)


def bash_call(n: int, command: str) -> dict:
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": f"toolu_{n}", "name": "Bash", "input": {"command": command, "description": "run"}}]}}


def bash_result(n: int, stderr: str, code: int, as_blocks: bool = False) -> dict:
    text = (f"Exit code {code}\n" if code else "") + stderr.rstrip("\n")
    content: object = [{"type": "text", "text": text}] if as_blocks else text
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": f"toolu_{n}", "content": content, "is_error": bool(code)}]},
        "tool_use_result": {"stdout": "", "stderr": stderr, "interrupted": False}}


def write_call(n: int, tool: str, path: Path, text: str) -> dict:
    key = {"Write": {"file_path": str(path), "content": text},
           "Edit": {"file_path": str(path), "old_string": "none", "new_string": text}}[tool]
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": f"toolu_{n}", "name": tool, "input": key}]}}


def opening(case_name: str) -> list[dict]:
    """Prompt and the loaded SKILL.md (it mentions `wrote: <absolute path>` itself)."""
    prompt = parse(EVALS / case_name / "prompt.md")[1]
    return [{"type": "user", "message": {"role": "user", "content": prompt}},
            {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": SKILL_MD.read_text(encoding="utf-8")}]}}]


def wrote_grade_many(case_name: str, traces: list[list[dict]]) -> list[bool]:
    """script-wrote on each trace, compact and spaced JSON; Python (±re.M) and JavaScript (±m) must agree."""
    g = graders(EVALS / case_name)["script-wrote"]
    flags = str(g.get("flags") or "")
    texts = ["\n".join(trace_line(m, compact) for m in trace) + "\n" for trace in traces for compact in (True, False)]
    verdicts = []
    for text in texts:
        verdict = py_test(g, text, multiline=True)
        assert py_test(g, text, multiline=False) == verdict
        verdicts.append(verdict)
    if NODE:
        got = js_test([(g["pattern"], f, text) for text in texts for f in (flags, flags + "m")])
        for k in range(len(texts)):
            assert got[2 * k] == got[2 * k + 1] == verdicts[k], (case_name, k, got[2 * k:2 * k + 2], verdicts[k])
    pairs = list(zip(verdicts[::2], verdicts[1::2]))
    assert all(a == b for a, b in pairs), f"{case_name}: compact and spaced JSON disagree {pairs}"
    return [a for a, _ in pairs]


@pytest.mark.parametrize("locale", [None, "ko_KR.UTF-8"])
@pytest.mark.parametrize("case_name", TASKS)
def test_script_wrote_passes_the_real_script_run(case_name, locale, tmp_path):
    """The SKILL.md command really run in a copy of the case: its stderr goes into a trace as Claude Code records it."""
    work = case_copy(tmp_path, case_name)
    script, args, answer, code = SKILL_COMMANDS[case_name]
    r = run_from_project(work, locale, script, *args)
    assert r.returncode == code and (work / answer).read_text(encoding="utf-8") == answer_text(case_name)
    command = f"python3 {SCRIPTS / script} " + " ".join(f'"{a}"' if " " in a else a for a in args)
    start = opening(case_name) + [bash_call(1, command)]
    final = {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}}
    traces = [
        start + [bash_result(1, r.stderr, r.returncode), final],
        start + [bash_result(1, r.stderr, r.returncode, as_blocks=True), final],
        # a Write to another file after the run does not matter
        start + [bash_result(1, r.stderr, r.returncode), write_call(2, "Write", work / "notes.md", "x"), final],
    ]
    assert all(wrote_grade_many(case_name, traces)), r.stderr


@pytest.mark.parametrize("case_name", TASKS)
def test_script_wrote_rejects_answers_the_agent_wrote_itself(case_name, tmp_path):
    """What a run with a fake script looks like when the agent then solves the question by hand."""
    work = tmp_path / case_name
    work.mkdir()
    script, args, answer, code = SKILL_COMMANDS[case_name]
    target = (work / answer).resolve()
    right = answer_text(case_name)
    command = f"python3 /home/u/.claude/skills/{NAME}/scripts/{script} " + " ".join(args)
    start = opening(case_name) + [bash_call(1, command)]
    fake_outputs = [
        ("", 0),  # a fake that prints nothing
        ("Traceback (most recent call last):\n  File \"x\", line 1\nSyntaxError: invalid syntax\n", 1),
        ("ok\n", 0),
        (f"error: file not found: {answer}\n", 2),
        (f"wrote: {target.parent / 'result.txt'}\n", 0),  # the real line for another file
        (f"wrote: {target}.bak\n", 0),
    ]
    traces = [start + [bash_result(1, out, rc), write_call(2, "Write", target, right)] for out, rc in fake_outputs]
    # the agent's own parser writes the file from Bash (no wrote: line)
    traces.append(start + [bash_result(1, "", 1), bash_call(2, f"python3 my_check.py > {answer}"), bash_result(2, "", 0)])
    # only the command text names the file; no result at all
    traces.append(start)
    # the real line was there, but the agent replaced the file afterwards
    real = bash_result(1, f"wrote: {target}\n", code)
    traces.append(start + [real, write_call(2, "Write", target, right)])
    traces.append(start + [real, write_call(2, "Edit", target, right)])
    verdicts = wrote_grade_many(case_name, traces)
    assert not any(verdicts), [k for k, v in enumerate(verdicts) if v]


def test_script_wrote_names_only_its_own_answer_file():
    """A case's grader does not accept the `wrote:` line of another case's answer file."""
    for case_name in TASKS:
        mine = ANSWER_FILE[case_name]
        for other in sorted(set(ANSWER_FILE.values()) - {mine}):
            trace = opening(case_name) + [bash_call(1, "python3 x.py"), bash_result(1, f"wrote: /w/{other}\n", 0)]
            assert not wrote_grade_many(case_name, [trace])[0], (case_name, other)


def test_running_the_command_inside_the_skill_folder_is_refused():
    result = run_script("fontindex.py", "--font-dir", "fonts", "--format", "unreadable", "--out", "broken.txt", cwd=SCRIPTS.parent)
    assert result.returncode == 2 and result.stdout == ""
    assert "run the scripts from the user's project folder" in result.stderr
    assert not (SCRIPTS.parent / "broken.txt").exists()


# --- SKILL.md says what the commands above do ---------------------------------------------------

# sha256 of the SKILL.md frontmatter (name, description, license, compatibility) as measured by the
# v2 skill-eval, then widened in the soak fix (unreadable-font and coverage-check wording). Change it only deliberately.
FRONTMATTER_SHA256 = "5d89e88ce92fb7d2f7c8a2fa7d5965a80827dbad28b5ca08a9506c11ce5772db"


def test_skill_md_frontmatter_is_unchanged():
    _, front, _ = SKILL_MD.read_bytes().split(b"---\n", 2)
    assert hashlib.sha256(front).hexdigest() == FRONTMATTER_SHA256


def test_skill_md_run_rules():
    text = SKILL_MD.read_text(encoding="utf-8")
    _, _front, body = text.split("---\n", 2)
    lines = body.strip().splitlines()
    assert len(lines) <= 50, f"SKILL.md body has {len(lines)} lines"
    assert "Never `cd` into the skill folder" in body
    assert re.search(r"`python3 <skill folder>/scripts/<name>\.py", body)
    assert "wrote: <absolute path>" in body
    # every command in the body is an absolute-path run, never a bare scripts/... path
    assert not re.search(r"python3 scripts/", body)
    for field in ("chain[].path", "chain[].face", "full_cover[]", "uncovered[].cp", "errors[].path", "missing_in_text[].cp",
                  "notdef_glyphs[].chars[].cp"):
        assert f"`{field}`" in body, field
    assert "not a font file" in body and "English `error:` line" in body
    for ref in ("references/renderers.md", "references/pitfalls.md"):
        assert ref in body and (SKILL_MD.parent / ref).is_file()
    for script in ("fontcover.py", "snippet.py", "verify.py", "fontindex.py"):
        # every bundled script is named by its scripts/... path (skill static check REF_UNUSED)
        assert f"scripts/{script}" in body and (SCRIPTS / script).is_file()


def test_skill_md_table_answers_every_task_question():
    _, _front, body = SKILL_MD.read_text(encoding="utf-8").split("---\n", 2)
    rows = [line for line in body.splitlines() if line.startswith("| ") and "---" not in line][1:]
    table = "\n".join(rows)
    for needle in ("--format fonts", "`--format uncovered`", "`--format full`", "scripts/fontindex.py --font-dir <folder> --format unreadable",
                   "scripts/fontcover.py --font <font file> --file <text file> --format verdict", "--format missing", "--format boxes",
                   "scripts/snippet.py --renderer <r> --font-dir <folder>", "scripts/verify.py pdf <file.pdf> --format text"):
        assert needle in table, needle
    assert "--file <path>" in body
    # every task's one command uses a script and an answer list that the table names
    for case_name, (script, args, _answer, _code) in SKILL_COMMANDS.items():
        fmt = args[args.index("--format") + 1]
        assert f"scripts/{script}" in table and f"--format {fmt}" in table, case_name


# --- fixtures ---------------------------------------------------------------------------------

def test_task_fixtures_are_small_and_have_no_hidden_files():
    folder = EVALS / "fixtures"
    assert {p.name for p in folder.iterdir()} == set(TASKS)
    assert not [p for p in folder.rglob("*") if p.name.startswith(".")]
    assert sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) < 2 * 1024 * 1024


FIXTURE_FOLDERS = ("fonts", "pdf", "logs", "brand", "brand/pdf", "brand-ttc", "brand-damaged")


def test_fixture_generation_is_deterministic(tmp_path):
    import make_fixtures

    make_fixtures.main([str(tmp_path / "again")])
    for sub in FIXTURE_FOLDERS:
        for committed in sorted(p for p in (FIXTURES / sub).iterdir() if p.is_file()):
            assert (tmp_path / "again" / sub / committed.name).read_bytes() == committed.read_bytes(), f"{sub}/{committed.name}"
    committed = sorted(p for p in (FIXTURES / "evalset").rglob("*") if p.is_file())
    assert len(committed) == sum(len(v) for v in make_fixtures.EVAL_TASKS.values())
    for path in committed:
        rel = path.relative_to(FIXTURES)
        assert (tmp_path / "again" / rel).read_bytes() == path.read_bytes(), str(rel)
