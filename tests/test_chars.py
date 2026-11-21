"""AC-1: character-set extraction."""

from __future__ import annotations

import pytest

import _common as common

# 👩 ZWJ 💻 space Ａ space e + combining acute space 𠀀 + variation selector-16
TEXT = "\U0001F469\u200D\U0001F4BB \uFF21 e\u0301 \U00020000\uFE0F"


def cps(entries):
    return [e["cp"] for e in entries]


def test_chars_exact_and_sorted():
    chars, ignored = common.extract_chars(TEXT)
    assert cps(chars) == ["U+0065", "U+0301", "U+FF21", "U+1F469", "U+1F4BB", "U+20000"]
    assert cps(ignored) == ["U+0020", "U+200D", "U+FE0F"]


def test_chars_entries_have_char_and_name():
    chars, _ = common.extract_chars("\u2460")
    assert chars == [{"cp": "U+2460", "char": "\u2460", "name": "CIRCLED DIGIT ONE"}]


def test_normalize_nfc_composes():
    chars, _ = common.extract_chars(TEXT, "nfc")
    assert "U+00E9" in cps(chars)
    assert "U+0065" not in cps(chars) and "U+0301" not in cps(chars)


@pytest.mark.parametrize("ch", [" ", "\t", "\n", "\u00a0", "\u2028", "\u200c", "\u200d", "\ufe00", "\U000E0100"])
def test_ignorable_characters(ch):
    chars, ignored = common.extract_chars("A" + ch)
    assert cps(chars) == ["U+0041"]
    assert len(ignored) == 1


def test_empty_text():
    assert common.extract_chars("") == ([], [])


def test_duplicates_collapse():
    chars, _ = common.extract_chars("aaa\uFF21\uFF21")
    assert cps(chars) == ["U+0061", "U+FF21"]


def test_shaping_notes_zwj_and_jamo():
    chars, ignored = common.extract_chars("\U0001F469\u200D\U0001F4BB")
    assert common.shaping_notes(chars, ignored) == ["note_shaping"]
    chars, ignored = common.extract_chars("\u1100\u1161")
    assert common.shaping_notes(chars, ignored) == ["note_jamo"]
    chars, ignored = common.extract_chars("plain")
    assert common.shaping_notes(chars, ignored) == []


def test_cp_round_trip():
    assert common.parse_cp(common.fmt_cp(0x20000)) == 0x20000
    assert common.fmt_cp(0x41) == "U+0041"


def test_parse_font_spec(tmp_path):
    real = tmp_path / "a.ttc"
    real.write_bytes(b"x")
    assert common.parse_font_spec(str(real)) == (str(real), None)
    assert common.parse_font_spec(f"{real}:1") == (str(real), 1)
    assert common.parse_font_spec("C:\\fonts\\a.ttf") == ("C:\\fonts\\a.ttf", None)
    assert common.parse_font_spec("missing:name") == ("missing:name", None)


def test_dump_json_compacts_pairs_and_codepoint_lists():
    text = common.dump_json({"ranges": [[1, 2], [5, 5]], "covers": ["U+0041", "U+0042"], "n": [1, 2, 3]})
    assert '"ranges": [\n    [1, 2],\n    [5, 5]\n  ]' in text
    assert '"covers": ["U+0041", "U+0042"]' in text
