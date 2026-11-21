"""AC-7: English and Korean output, language precedence, identical message keys."""

from __future__ import annotations

import json
import re
import string

import pytest

import _common
import _messages
import fontcover
import fontindex
import snippet
import verify
from conftest import run_script

HANGUL = re.compile("[ᄀ-ᇿ㄰-㆏가-힣]")


def placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_both_languages_have_the_same_keys():
    assert set(_messages.EN) == set(_messages.KO)
    assert set(_messages.MESSAGES) == {"en", "ko"}


def test_placeholders_match_between_languages():
    for key in _messages.EN:
        assert placeholders(_messages.EN[key]) == placeholders(_messages.KO[key]), key


def test_korean_messages_contain_hangul_and_english_do_not():
    for key, value in _messages.EN.items():
        assert not HANGUL.search(value), key
    for key in _messages.KO:
        if key.startswith(("err_", "t_", "opt_", "reason_", "note_")) and key not in ("t_idx_item", "t_cov_chain_item", "t_cov_uncovered_item", "t_log_item", "t_pdf_font"):
            assert HANGUL.search(_messages.KO[key]), key


def test_every_message_key_is_used():
    scripts = _common.Path(_common.__file__).parent
    source = "".join(p.read_text(encoding="utf-8") for p in scripts.glob("*.py") if p.name != "_messages.py")
    # reason_<code> and note_<code> keys are looked up by building the key name at run time
    unused = [k for k in _messages.EN if k not in source and not k.startswith(("reason_", "note_"))]
    assert unused == []


def test_precedence():
    env = {"TOFUCHECK_LANG": "ko", "LC_ALL": "en_US.UTF-8", "LANG": "ko_KR.UTF-8"}
    assert _common.resolve_lang("en", env) == "en"          # --lang wins
    assert _common.resolve_lang(None, env) == "ko"          # then TOFUCHECK_LANG
    assert _common.resolve_lang(None, {"LC_ALL": "en_US.UTF-8", "LANG": "ko_KR.UTF-8"}) == "en"   # then LC_ALL
    assert _common.resolve_lang(None, {"LC_MESSAGES": "ko_KR", "LANG": "en_US"}) == "ko"          # then LC_MESSAGES
    assert _common.resolve_lang(None, {"LANG": "ko_KR.UTF-8"}) == "ko"                            # then LANG
    assert _common.resolve_lang(None, {"LANG": "ko"}) == "ko"
    assert _common.resolve_lang(None, {"LANG": "ja_JP.UTF-8"}) == "en"                            # not ko -> en
    assert _common.resolve_lang(None, {"LANG": "C"}) == "en"
    assert _common.resolve_lang(None, {}) == "en"
    assert _common.resolve_lang("xx", {"LANG": "ko"}) == "ko"                                     # unknown --lang ignored here


def test_pre_lang():
    assert _common.pre_lang(["--text", "a", "--lang", "ko"]) == "ko"
    assert _common.pre_lang(["--lang=en"]) == "en"
    assert _common.pre_lang(["--lang"]) is None
    assert _common.pre_lang([]) is None


@pytest.mark.parametrize("module", [fontindex, fontcover, snippet, verify])
def test_help_is_translated(cli, module):
    extra = ("pdf",) if module is verify else ()
    _, en, _ = cli(module.main, *extra, "--help", "--lang", "en")
    _, ko, _ = cli(module.main, *extra, "--help", "--lang", "ko")
    assert not HANGUL.search(en) and HANGUL.search(ko)
    assert en != ko


def test_help_follows_environment(cli, monkeypatch):
    monkeypatch.setenv("LANG", "ko_KR.UTF-8")
    assert HANGUL.search(cli(fontcover.main, "--help")[1])
    monkeypatch.setenv("TOFUCHECK_LANG", "en")
    assert not HANGUL.search(cli(fontcover.main, "--help")[1])
    assert HANGUL.search(cli(fontcover.main, "--help", "--lang", "ko")[1])


def test_text_report_language(cli, fonts):
    args = ("--font-dir", str(fonts), "--no-cache", "--text", "ＡＢ \U00020000", "--format", "text")
    _, en, _ = cli(fontcover.main, *args, "--lang", "en")
    _, ko, _ = cli(fontcover.main, *args, "--lang", "ko")
    assert "Result: MISSING" in en and not HANGUL.search(en.replace("ＡＢ", ""))
    assert "결과: 누락" in ko and HANGUL.search(ko)


def test_index_and_verify_text_language(cli, fonts, pdfs, logs):
    en = cli(fontindex.main, "--font-dir", str(fonts), "--no-cache", "--format", "text", "--lang", "en")[1]
    ko = cli(fontindex.main, "--font-dir", str(fonts), "--no-cache", "--format", "text", "--lang", "ko")[1]
    assert "font index" in en and "글꼴 색인" in ko
    en = cli(verify.main, "pdf", str(pdfs / "good.pdf"), "--format", "text", "--lang", "en")[1]
    ko = cli(verify.main, "pdf", str(pdfs / "good.pdf"), "--format", "text", "--lang", "ko")[1]
    assert "Result: OK" in en and "결과: 통과" in ko
    en = cli(verify.main, "log", str(logs / "clean.txt"), "--format", "text", "--lang", "en")[1]
    ko = cli(verify.main, "log", str(logs / "clean.txt"), "--format", "text", "--lang", "ko")[1]
    assert "no missing-glyph warnings" in en and "경고가 없습니다" in ko


def test_error_messages_follow_the_language(cli, tmp_path):
    missing = str(tmp_path / "x.txt")
    _, _, en = cli(fontcover.main, "--file", missing, "--lang", "en")
    _, _, ko = cli(fontcover.main, "--file", missing, "--lang", "ko")
    assert en == f"error: file not found: {missing}\n"
    # Korean line first, then the same line in English so logs and agents can always match it
    assert ko == f"오류: 파일이 없습니다: {missing}\nerror: file not found: {missing}\n"
    _, _, ko = cli(fontcover.main, "--text", "A", "--file", missing, "--lang", "ko")
    assert ko.startswith("오류:")


def test_reason_text_is_translated_in_errors(cli, fonts):
    args = ("--font-dir", str(fonts), "--no-cache", "--text", "A", "--primary", "Fixture Wide", "--renderer", "reportlab")
    assert "CFF outlines are not supported" in cli(fontcover.main, *args, "--lang", "en")[2]
    assert "CFF 외곽선을 지원하지 않음" in cli(fontcover.main, *args, "--lang", "ko")[2]


def test_usage_errors_are_translated(cli):
    _, _, ko = cli(fontcover.main, "--lang", "ko", "--bogus")
    assert ko.startswith("오류:")


def test_json_is_language_independent(cli, fonts):
    args = ("--font-dir", str(fonts), "--no-cache", "--text", "ＡＢ \U00020000")
    en = cli(fontcover.main, *args, "--lang", "en")[1]
    ko = cli(fontcover.main, *args, "--lang", "ko")[1]
    assert en == ko
    assert list(json.loads(en)) == ["schema", "renderer", "chars", "ignored", "notes", "primary", "full_cover", "chain", "uncovered", "excluded_counts", "errors"]


def test_environment_language_on_real_process(fonts):
    env = {"TOFUCHECK_LANG": "ko"}
    result = run_script("fontcover.py", "--file", "/no/file", env=env)
    assert result.stderr.startswith("오류:")
    result = run_script("fontcover.py", "--file", "/no/file", "--lang", "en", env=env)
    assert result.stderr.startswith("error:")
    result = run_script("fontcover.py", "--file", "/no/file", env={"LANG": "ko_KR.UTF-8"})
    assert result.stderr.startswith("오류:")


@pytest.mark.parametrize("renderer", ["matplotlib", "pil", "reportlab", "fpdf2"])
def test_generated_code_is_the_same_in_every_language(cli, fonts, renderer):
    """Q-12: generated code is code, not UI — its comments are English for any --lang or locale."""
    args = ("--renderer", renderer, "--font", str(fonts / "FixtureHangul-Regular.ttf"), "--text", "매출")
    english = cli(snippet.main, *args, "--lang", "en")[1]
    korean = cli(snippet.main, *args, "--lang", "ko")[1]
    assert english == korean and english.startswith("# Generated by tofucheck")
    comments = [line for line in english.splitlines() if line.lstrip().startswith("#")]
    assert comments and not any(re.search("[가-힣]", line) for line in comments)
