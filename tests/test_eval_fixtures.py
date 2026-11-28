"""AC-7: the v3 eval fixtures really hold their traps, and the one skill command gives the answer.

Each task case overlaps several traps, so an agent without the skill that takes one easy path
(the file extension, the first cmap table, "the code is in the table", the LastResort font, the
page content only, a grep for <0000>, the magic bytes, a checksum) gets a different answer set.
The traps are checked here with readers other than the skill scripts: raw bytes, fontTools,
pypdf and Pillow. The answers are fixed in make_fixtures.EVAL_ANSWERS (plan v3 section 5).
"""

from __future__ import annotations

import io
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import FIXTURES, LANG_VARS, ROOT, SCRIPTS
from make_fixtures import EVAL_ANSWERS, EVAL_TASKS, STATEMENT_LOST_IN_TEXT
from test_answers import OLD_PYTHON

EVALS = ROOT / "evals" / "fixtures"
EVALSET = FIXTURES / "evalset"

# The one command per case that SKILL.md's table leads to (plan v3 section 4-5).
SKILL_COMMANDS: dict[str, tuple[str, list[str], str, int]] = {
    "task-names-reportlab": ("fontcover.py", ["--file", "customers.csv", "--renderer", "reportlab", "--font-dir", "fonts",
                                              "--format", "uncovered", "--out", "missing.txt"], "missing.txt", 1),
    "task-faces-reportlab": ("fontcover.py", ["--text", "봄 한정 𠮷野家 ② 5㎡ ＡＢ", "--renderer", "reportlab", "--font-dir", "fonts",
                                           "--format", "full", "--out", "faces.txt"], "faces.txt", 0),
    "task-pdf-lost-chars": ("verify.py", ["pdf", "pdf/statement.pdf", "--expect-file", "expected.txt", "--format", "unprinted",
                                          "--out", "lost.txt"], "lost.txt", 1),
    "task-pdf-boxes": ("verify.py", ["pdf", "pdf/proof.pdf", "--format", "boxes", "--out", "boxes.txt"], "boxes.txt", 1),
    "task-error-broken-fonts": ("fontindex.py", ["--font-dir", "fonts", "--format", "unreadable", "--out", "broken.txt"], "broken.txt", 0),
    "task-memo-reportlab": ("fontcover.py", ["--file", "memo.txt", "--renderer", "reportlab", "--font-dir", "fonts",
                                             "--format", "uncovered", "--out", "nofont.txt"], "nofont.txt", 1),
}
PYTHONS = [pytest.param(sys.executable, id="dev-python"),
           pytest.param(OLD_PYTHON, id="python-3.9", marks=pytest.mark.skipif(OLD_PYTHON is None, reason="no Python 3.9/3.10"))]


def case_copy(tmp_path: Path, case: str) -> Path:
    work = tmp_path / case
    shutil.copytree(EVALS / case, work)
    return work


def run_in(work: Path, python: str, script: str, args: list[str], locale: str | None, tmp_path: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in LANG_VARS}
    env["TOFUCHECK_CACHE_DIR"] = str(tmp_path / "cache")
    if locale:
        env["LANG"] = locale
    return subprocess.run([python, str(SCRIPTS / script), *args], capture_output=True, text=True, env=env, cwd=work, timeout=120)


def test_cases_and_copies_match_the_generator():
    assert set(SKILL_COMMANDS) == set(EVAL_ANSWERS) == set(EVAL_TASKS)
    assert {p.name for p in EVALS.iterdir() if p.is_dir()} == set(EVAL_TASKS)
    for case, names in EVAL_TASKS.items():
        files = sorted(p.relative_to(EVALS / case).as_posix() for p in (EVALS / case).rglob("*") if p.is_file())
        assert files == sorted(names), case
        for rel in names:
            assert (EVALS / case / rel).read_bytes() == (EVALSET / case / rel).read_bytes(), f"{case}/{rel}"


@pytest.mark.parametrize("python", PYTHONS)
@pytest.mark.parametrize("locale", [None, "ko_KR.UTF-8"])
@pytest.mark.parametrize("case", sorted(SKILL_COMMANDS))
def test_the_skill_command_writes_exactly_the_answer(case, locale, python, tmp_path):
    work = case_copy(tmp_path, case)
    script, args, answer, code = SKILL_COMMANDS[case]
    r = run_in(work, python, script, args, locale, tmp_path)
    assert r.returncode == code, r.stderr
    assert r.stdout == "" and r.stderr.splitlines()[-1] == f"wrote: {(work / answer).resolve()}"
    assert (work / answer).read_text(encoding="utf-8").splitlines() == EVAL_ANSWERS[case]


def test_another_renderer_changes_the_names_answer(tmp_path):
    """reportlab cannot use the CFF font and does not read Ilse's (0, 4) table; Pillow can and does —
    the renderer is part of the question."""
    work = case_copy(tmp_path, "task-names-reportlab")
    script, args, answer, _ = SKILL_COMMANDS["task-names-reportlab"]
    args = [("pil" if a == "reportlab" else a) for a in args]
    run_in(work, sys.executable, script, args, None, tmp_path)
    assert (work / answer).read_text(encoding="utf-8") == "none\n"


def test_reportlab_does_not_read_the_table_that_holds_the_supplementary_character():
    """Ilse holds 𩸽 for fontTools and Pillow (FreeType), not for reportlab itself."""
    from fontTools.ttLib import TTFont as FtFont
    from PIL import ImageFont
    from reportlab.pdfbase.ttfonts import TTFont as RlFont

    path = EVALS / "task-names-reportlab" / "fonts" / "Ilse-Sans.ttf"
    hokke = 0x29E3D
    assert hokke in FtFont(str(path)).getBestCmap()
    pil = ImageFont.truetype(str(path), 100)
    assert pil.getlength(chr(hokke)) == pil.getlength("정") == 100  # its own glyph (1000 units wide)
    assert pil.getlength("가") == 50  # a character Ilse lacks: the 500-unit .notdef box
    rl = RlFont("IlseProbe", str(path)).face.charToGlyph
    assert rl.get(hokke, 0) == 0 and rl[ord("정")] != 0
    subs = [(p, e, fmt) for p, e, fmt, _base in cmap_subtables(path.read_bytes(), 0)]
    assert subs == [(0, 3, 4), (0, 4, 12), (3, 1, 4)]


def test_another_renderer_changes_the_faces_answer(tmp_path):
    """Pillow draws the label with Quill face 1 (its (0, 4) table) and the CFF Sable; reportlab with neither."""
    work = case_copy(tmp_path, "task-faces-reportlab")
    script, args, answer, _ = SKILL_COMMANDS["task-faces-reportlab"]
    args = [("pil" if a == "reportlab" else a) for a in args]
    run_in(work, sys.executable, script, args, None, tmp_path)
    assert (work / answer).read_text(encoding="utf-8").splitlines() == [
        "fonts/Orrin.ttc 2", "fonts/Quill.ttc 1", "fonts/Sable-Text.ttf 0", "fonts/Tovah-Regular.otf 0"]


def test_quill_face_1_draws_the_label_in_pillow_but_not_in_reportlab():
    """The faces trap checked with the real renderers: Pillow (FreeType) and reportlab 5.1."""
    from fontTools.ttLib import TTCollection
    from PIL import ImageFont
    from reportlab.pdfbase.ttfonts import TTFont as RlFont

    path = EVALS / "task-faces-reportlab" / "fonts" / "Quill.ttc"
    label = [c for c in "봄 한정 \U00020BB7野家 ② 5㎡ ＡＢ" if c != " "]
    pil = ImageFont.truetype(str(path), 100, index=1)
    assert pil.getlength("가") == 50  # a character Quill lacks: the 500-unit .notdef box
    assert all(pil.getlength(c) == (60 if c == "5" else 100) for c in label)  # its own glyphs, 𠮷 included
    rl = RlFont("QuillProbe", str(path), subfontIndex=1).face.charToGlyph
    assert [c for c in label if not rl.get(ord(c))] == ["\U00020BB7"]
    face = TTCollection(io.BytesIO(path.read_bytes())).fonts[1]
    assert 0x20BB7 in face.getBestCmap()
    assert [(t.platformID, t.platEncID, t.format) for t in face["cmap"].tables] == [(0, 3, 4), (0, 4, 12), (3, 1, 4)]
    # Orrin face 2 (a (3, 10) table) and Tovah (glyf in a .otf) draw the whole label in reportlab too
    orrin = RlFont("OrrinProbe", str(path.with_name("Orrin.ttc")), subfontIndex=2).face.charToGlyph
    tovah = RlFont("TovahProbe", str(path.with_name("Tovah-Regular.otf"))).face.charToGlyph
    assert all(orrin.get(ord(c)) and tovah.get(ord(c)) for c in label)


def test_the_uncovered_reason_names_the_font_reportlab_reads_differently(tmp_path):
    import json

    work = case_copy(tmp_path, "task-names-reportlab")
    r = run_in(work, sys.executable, "fontcover.py", ["--file", "customers.csv", "--renderer", "reportlab", "--font-dir", "fonts"],
               None, tmp_path)
    hokke = [u for u in json.loads(r.stdout)["uncovered"] if u["cp"] == "U+29E3D"][0]
    assert hokke["reason"] == "only_excluded"
    assert {"name": "Ilse Sans", "excluded_because": "reportlab_cmap"} in hokke["held_by"]


def test_another_renderer_changes_the_memo_answer(tmp_path):
    """Pillow uses the CFF Dalla and Brio face 1's (0, 4) table: only 𩸽 (LastResort only) is left."""
    work = case_copy(tmp_path, "task-memo-reportlab")
    script, args, answer, _ = SKILL_COMMANDS["task-memo-reportlab"]
    args = [("pil" if a == "reportlab" else a) for a in args]
    run_in(work, sys.executable, script, args, None, tmp_path)
    assert (work / answer).read_text(encoding="utf-8") == "U+29E3D\n"


def test_memo_traps_hold_in_the_real_renderers():
    """Every memo trap checked with reportlab 5.1 itself, Pillow (FreeType) and fontTools.

    Missing for reportlab: ※ ㉮ (glyph 0 in the glyf fonts, real only in the CFF Dalla), ℃ (CFF Dalla
    only), 𤭢 (only in a table reportlab does not read), 𩸽 (LastResort only). Drawn by reportlab
    although they look like traps: ♨ (glyf in a .otf), ㉠ (face 1 of a collection), 𡈽 (a font with
    no Windows cmap table, whose full Unicode-platform table reportlab does read)."""
    from fontTools.ttLib import TTCollection, TTFont as FtFont
    from PIL import ImageFont
    from reportlab.pdfbase.ttfonts import TTFError, TTFont as RlFont

    fonts = EVALS / "task-memo-reportlab" / "fonts"
    text = (EVALS / "task-memo-reportlab" / "memo.txt").read_text(encoding="utf-8")
    needed = {ord(c) for c in text if c != "\n"}

    # what reportlab itself can draw with every font file and face it accepts
    drawn: set[int] = set()
    refused = []
    for path in sorted(fonts.iterdir()):
        if path.name == "LastResort.ttf":
            continue  # it "has" everything, as boxes
        faces = len(TTCollection(str(path)).fonts) if path.suffix == ".ttc" else 1
        for face in range(faces):
            try:
                rl = RlFont(f"Memo{path.stem}{face}", str(path), subfontIndex=face)
            except TTFError:
                refused.append(path.name)
                continue
            drawn |= {cp for cp, gid in rl.face.charToGlyph.items() if gid}
    assert refused == ["Dalla-Sans.ttf"]  # CFF outlines, whatever the extension
    assert [f"U+{cp:04X}" for cp in sorted(needed - drawn)] == EVAL_ANSWERS["task-memo-reportlab"]
    assert {0x2668, 0x3260, 0x2123D} <= drawn  # ♨ ㉠ 𡈽

    # Lumen has no Windows cmap table, and its (0, 4) table is the one reportlab reads
    lumen = fonts / "Lumen-Book.ttf"
    assert [(t.platformID, t.platEncID, t.format) for t in FtFont(str(lumen))["cmap"].tables] == [(0, 3, 4), (0, 4, 12)]
    # Brio face 1: Pillow (FreeType) draws 𤭢, reportlab does not
    brio = fonts / "Brio.ttc"
    face1 = TTCollection(str(brio)).fonts[1]
    assert [(t.platformID, t.platEncID, t.format) for t in face1["cmap"].tables] == [(0, 3, 4), (0, 4, 12), (3, 1, 4)]
    pil = ImageFont.truetype(str(brio), 100, index=1)
    assert pil.getlength("\U00024B62") == 100 and pil.getlength("가") == 50  # own glyph vs the 500-unit .notdef box
    assert not RlFont("MemoBrioProbe", str(brio), subfontIndex=1).face.charToGlyph.get(0x24B62)
    # ※ and ㉮ are listed in a format 4 range of the glyf fonts, but as glyph 0
    for path, face, ch in ((fonts / "Kesta-Regular.ttf", 0, "※"), (brio, 0, "㉮")):
        offset = face_offsets(path.read_bytes())[face]
        for _p, _e, fmt, base in cmap_subtables(path.read_bytes(), offset):
            if fmt == 4:
                assert format4_lookup(path.read_bytes(), base, ord(ch)) == (True, 0), (path.name, ch)


@pytest.mark.parametrize("case", ["task-names-reportlab", "task-faces-reportlab", "task-memo-reportlab", "task-error-broken-fonts"])
def test_the_reportlab_view_of_every_glyf_font_matches_reportlab(case):
    """fontcover's reportlab view (renderer_view) gives exactly the characters reportlab maps to a real glyph."""
    import fontcover
    import fontindex
    from reportlab.pdfbase.ttfonts import TTFError, TTFont as RlFont

    checked = 0
    for path in sorted((EVALS / case / "fonts").iterdir()):
        try:
            faces = fontindex.read_faces(str(path))
        except fontindex.FontReadError:
            continue
        for face in faces:
            if face["outline"] != "glyf":
                continue
            try:
                rl = RlFont(f"Probe{checked}", str(path), subfontIndex=face["face"]).face.charToGlyph
            except TTFError:
                continue
            drawn = {cp for cp, gid in rl.items() if gid}
            ranges = fontcover.renderer_view(face, "reportlab")["ranges"]
            view = {cp for a, b in ranges for cp in range(a, b + 1)}
            if 0xA0 not in view:
                drawn.discard(0xA0)  # reportlab adds no-break space as an alias of space
            assert view == drawn, (path.name, face["face"])
            checked += 1
    assert checked >= 3


def test_customers_csv_is_large_and_plain():
    text = (EVALS / "task-names-reportlab" / "customers.csv").read_text(encoding="utf-8")
    distinct = {c for c in text if not c.isspace() and c != ","}
    assert len(distinct) >= 200 and len(text.splitlines()) >= 40
    assert "　" not in text
    for ch in "髙﨑\U00020BB7㈜㈱⑬②※№㎡Ａ\U00029E3D":
        assert ch in text


# --- raw sfnt readers (independent of skills/tofucheck/scripts/_sfnt.py) -------------------------

def face_offsets(data: bytes) -> list[int]:
    if data[:4] == b"ttcf":
        (n,) = struct.unpack_from(">I", data, 8)
        return list(struct.unpack_from(f">{n}I", data, 12))
    return [0]


def tables(data: bytes, offset: int) -> dict[bytes, tuple[int, int, int]]:
    """tag -> (checksum, offset, length)"""
    (n,) = struct.unpack_from(">H", data, offset + 4)
    out = {}
    for i in range(n):
        tag, crc, off, ln = struct.unpack_from(">4sIII", data, offset + 12 + 16 * i)
        out[tag] = (crc, off, ln)
    return out


def cmap_subtables(data: bytes, offset: int) -> list[tuple[int, int, int, int]]:
    """[(platform, encoding, format, absolute offset)] in table order."""
    _crc, start, _ln = tables(data, offset)[b"cmap"]
    (_v, n) = struct.unpack_from(">HH", data, start)
    out = []
    for i in range(n):
        p, e, off = struct.unpack_from(">HHI", data, start + 4 + 8 * i)
        out.append((p, e, struct.unpack_from(">H", data, start + off)[0], start + off))
    return out


def format4_lookup(data: bytes, base: int, cp: int) -> tuple[bool, int]:
    """(cp lies inside a segment start..end, glyph ID it maps to)."""
    (segx2,) = struct.unpack_from(">H", data, base + 6)
    seg = segx2 // 2
    ends = struct.unpack_from(f">{seg}H", data, base + 14)
    starts = struct.unpack_from(f">{seg}H", data, base + 16 + segx2)
    deltas = struct.unpack_from(f">{seg}h", data, base + 16 + 2 * segx2)
    ro_pos = base + 16 + 3 * segx2
    offsets = struct.unpack_from(f">{seg}H", data, ro_pos)
    for i in range(seg):
        if starts[i] <= cp <= ends[i] and starts[i] != 0xFFFF:
            if offsets[i] == 0:
                return True, (cp + deltas[i]) & 0xFFFF
            (gid,) = struct.unpack_from(">H", data, ro_pos + 2 * i + offsets[i] + 2 * (cp - starts[i]))
            return True, (gid + deltas[i]) & 0xFFFF if gid else 0
    return False, 0


def format12_lookup(data: bytes, base: int, cp: int) -> int | None:
    (groups,) = struct.unpack_from(">I", data, base + 12)
    for g in range(groups):
        first, last, gid = struct.unpack_from(">III", data, base + 16 + 12 * g)
        if first <= cp <= last:
            return gid + cp - first
    return None


def read(case: str, rel: str) -> bytes:
    return (EVALS / case / rel).read_bytes()


# --- the font traps ------------------------------------------------------------------------------

@pytest.mark.parametrize("case, rel, magic, outline", [
    ("task-names-reportlab", "fonts/Marlo-Book.ttf", b"OTTO", b"CFF "),
    ("task-faces-reportlab", "fonts/Sable-Text.ttf", b"OTTO", b"CFF "),
    ("task-names-reportlab", "fonts/Pelle-Text.otf", b"\x00\x01\x00\x00", b"glyf"),
    ("task-faces-reportlab", "fonts/Tovah-Regular.otf", b"\x00\x01\x00\x00", b"glyf"),
])
def test_the_extension_does_not_say_the_outline_kind(case, rel, magic, outline):
    data = read(case, rel)
    assert data[:4] == magic and outline in tables(data, 0)


@pytest.mark.parametrize("case, rel, face, ch, neighbour", [
    ("task-names-reportlab", "fonts/Halden-Regular.ttf", 0, "⑬", "⑫"),
    ("task-names-reportlab", "fonts/Halden-Regular.ttf", 0, "㈜", "㈛"),
    ("task-faces-reportlab", "fonts/Orrin.ttc", 3, "②", "①"),
    ("task-faces-reportlab", "fonts/Quill.ttc", 0, "㎡", "㎢"),
])
def test_some_codes_sit_in_a_format4_range_but_map_to_glyph_zero(case, rel, face, ch, neighbour):
    data = read(case, rel)
    offset = face_offsets(data)[face]
    format4 = [base for _p, _e, fmt, base in cmap_subtables(data, offset) if fmt == 4]
    assert format4
    for base in format4:
        assert format4_lookup(data, base, ord(ch)) == (True, 0)  # listed, but glyph 0 (.notdef)
        inside, gid = format4_lookup(data, base, ord(neighbour))
        assert inside and gid != 0


@pytest.mark.parametrize("case, rel, face", [("task-names-reportlab", "fonts/Nadia.ttc", 1), ("task-faces-reportlab", "fonts/Orrin.ttc", 2)])
def test_the_supplementary_character_is_only_in_the_format12_table(case, rel, face):
    data = read(case, rel)
    offset = face_offsets(data)[face]
    subs = cmap_subtables(data, offset)
    assert subs[0][2] == 4  # the first Unicode table a hand parser finds
    yoshi = 0x20BB7
    assert [format12_lookup(data, base, yoshi) for _p, _e, fmt, base in subs if fmt == 12][0]
    assert all(not format4_lookup(data, base, yoshi & 0xFFFF)[0] or format4_lookup(data, base, yoshi & 0xFFFF)[1] == 0
               for _p, _e, fmt, base in subs if fmt == 4)


def test_ttc_face_numbers_are_not_the_name_order():
    from fontTools.ttLib import TTCollection

    for rel, right in (("fonts/Orrin.ttc", 2), ("fonts/Quill.ttc", 1)):
        names = [f["name"].getDebugName(4) for f in TTCollection(io.BytesIO(read("task-faces-reportlab", rel))).fonts]
        assert sorted(names).index(names[right]) != right, names


REVEALING_WORDS = {"hangul", "korean", "kr", "cjk", "jp", "sc", "tc", "sym", "symbol", "emoji", "latin", "wide", "ext", "han",
                   "kana", "full", "missing", "notdef", "tofu", "box", "boxes", "broken", "bad", "cut", "damaged", "truncated"}


def name_words(stem: str) -> list[str]:
    """Words of a file name: split on - _ . and camel case (``Pelle-Text`` -> pelle, text)."""
    return [w.lower() for part in re.split(r"[-_. ]+", stem) for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", part)]


def test_fixture_file_names_do_not_reveal_their_contents():
    assert name_words("NotoSansKR-Regular") == ["noto", "sans", "kr", "regular"]
    for path in EVALS.rglob("*"):
        if path.is_file() and path.suffix.lower() in (".ttf", ".otf", ".ttc", ".pdf"):
            assert not REVEALING_WORDS & set(name_words(path.stem)), path


# --- the PDF traps -------------------------------------------------------------------------------

def test_statement_pdf_hides_its_objects_and_text():
    from pypdf import PdfReader

    data = read("task-pdf-lost-chars", "pdf/statement.pdf")
    assert data.startswith(b"%PDF-1.5") and b"/Type /ObjStm" in data and b"/Type /XRef" in data and b"trailer" not in data
    assert b"/Type0" not in data and b"/ToUnicode" not in data  # font dictionaries only inside the compressed object stream
    assert data.count(b"[/ASCII85Decode /FlateDecode]") == 3 and b"/Subtype /Form" in data
    reader = PdfReader(io.BytesIO(data))
    text = "".join(page.extract_text() for page in reader.pages)
    expected = {c for c in read("task-pdf-lost-chars", "expected.txt").decode("utf-8") if not c.isspace()}
    # the text alone (pypdf here, pdftotext on the eval machine) shows only the dropped characters
    assert sorted(f"U+{ord(c):04X}" for c in expected - set(text)) == sorted(STATEMENT_LOST_IN_TEXT)
    assert set(STATEMENT_LOST_IN_TEXT) < set(EVAL_ANSWERS["task-pdf-lost-chars"])
    assert len(expected) >= 120
    page2 = reader.pages[1].extract_text()
    assert "출" in reader.pages[0].extract_text() and "출장" not in page2 and "장 지원비" in page2  # lost on page 2 only
    # the footer (☎ 〒) is drawn only by the Form XObject, never by a page content stream
    contents = b"".join(page.get_contents().get_data() for page in reader.pages)
    assert b"/Fm0 Do" in contents and "☎" in text and "〒" in text
    cmaps = b"".join(font.get_object()["/ToUnicode"].get_object().get_data()
                     for font in reader.pages[0]["/Resources"]["/Font"].values() if "/ToUnicode" in font.get_object())
    assert b"beginbfchar" in cmaps and re.search(rb"> \[<", cmaps) and re.search(rb"<[0-9A-F]{4}> <[0-9A-F]{4}> <[0-9A-F]{4}>\n", cmaps)


def test_statement_pdf_prints_some_characters_of_its_text_as_empty_boxes():
    """Read independently of verify.py (pypdf objects + the small CMap reader): the characters whose
    CIDToGIDMap entry is 0 or past the end of the map are drawn as glyph 0, although their text is there."""
    from fontTools.ttLib import TTFont
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(read("task-pdf-lost-chars", "pdf/statement.pdf")))
    text = "".join(page.extract_text() for page in reader.pages)
    boxed: set[str] = set()
    for font in reader.pages[0]["/Resources"]["/Font"].values():
        font = font.get_object()
        cid_font = font["/DescendantFonts"][0].get_object()
        gid_map = cid_font["/CIDToGIDMap"].get_object().get_data()
        embedded = TTFont(io.BytesIO(cid_font["/FontDescriptor"]["/FontFile2"].get_object().get_data()))
        to_unicode = _to_unicode(font["/ToUnicode"].get_object().get_data())
        for cid, ch in to_unicode.items():
            gid = struct.unpack_from(">H", gid_map, 2 * cid)[0] if 2 * cid + 2 <= len(gid_map) else 0
            if gid == 0:
                boxed.add(ch)
            else:
                assert embedded.getGlyphOrder()[gid] == embedded.getBestCmap()[ord(ch)]  # the right glyph
    assert all(ch in text for ch in boxed)  # every box still copies out as text
    expected = set(read("task-pdf-lost-chars", "expected.txt").decode("utf-8"))
    lost = {chr(int(c[2:], 16)) for c in STATEMENT_LOST_IN_TEXT}
    assert boxed == set("꿍③☎〒") and boxed <= expected
    assert sorted((f"U+{ord(c):04X}" for c in boxed | lost), key=lambda s: int(s[2:], 16)) == EVAL_ANSWERS["task-pdf-lost-chars"]


def test_proof_pdf_text_is_complete_but_the_glyphs_are_boxes():
    from fontTools.ttLib import TTFont
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(read("task-pdf-boxes", "pdf/proof.pdf")))
    text = "".join(page.extract_text() for page in reader.pages)
    boxes = "Ａ①㎡매출"
    assert all(ch in text for ch in boxes) and "결" not in text  # 결 has a CID but is never drawn
    contents = b"".join(page.get_contents().get_data() for page in reader.pages)
    form = reader.pages[0]["/Resources"]["/XObject"]["/Fm0"].get_object().get_data()
    assert b"<0000>" not in contents + form and b"0000" not in contents.replace(b"\n", b"") + form.replace(b"\n", b"")
    embedded = set()
    for page in reader.pages:
        for font in page["/Resources"]["/Font"].values():
            cid_font = font.get_object()["/DescendantFonts"][0].get_object()
            assert cid_font["/CIDToGIDMap"].get_object().get_data()  # a stream, not /Identity
            data = cid_font["/FontDescriptor"]["/FontFile2"].get_object().get_data()
            embedded |= {chr(c) for c in TTFont(io.BytesIO(data)).getBestCmap()}
    assert all(ch in embedded for ch in boxes)  # the embedded fonts have every one of them


def _to_unicode(data: bytes) -> dict[int, str]:
    """bfchar, bfrange and bfrange-array entries of a ToUnicode CMap (the forms the fixtures write)."""
    out: dict[int, str] = {}
    text = lambda h: bytes.fromhex(h.decode()).decode("utf-16-be")  # noqa: E731
    for block in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
        for code, uni in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            out[int(code, 16)] = text(uni)
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
        for a, b, rest in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)", block):
            a, b = int(a, 16), int(b, 16)
            if rest.startswith(b"["):
                for k, uni in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", rest)):
                    out[a + k] = text(uni)
            else:
                first = ord(text(rest[1:-1]))
                for k in range(b - a + 1):
                    out[a + k] = chr(first + k)
    return out


def _boxes_with(fonts_for: dict[str, dict[bytes, object]], contents: dict[str, bytes]) -> list[str]:
    """Characters drawn as glyph 0 when the content stream ``where`` looks its font names up in fonts_for[where]."""
    found = set()
    for where, content in contents.items():
        current = None
        for name, hexes in re.findall(rb"/(\w+) [\d.]+ Tf|<([0-9A-Fa-f\s]+)>", content):
            if name:
                font = fonts_for[where][name].get_object()
                cid_font = font["/DescendantFonts"][0].get_object()
                current = (cid_font["/CIDToGIDMap"].get_object().get_data(), _to_unicode(font["/ToUnicode"].get_object().get_data()))
                continue
            gid_map, uni = current
            raw = bytes.fromhex(re.sub(rb"\s", b"", hexes).decode())
            for k in range(0, len(raw), 2):
                cid = int.from_bytes(raw[k : k + 2], "big")
                gid = int.from_bytes(gid_map[2 * cid : 2 * cid + 2], "big") if 2 * cid + 2 <= len(gid_map) else 0
                if gid == 0:
                    found.add(uni.get(cid, "?"))
    return sorted(f"U+{ord(c):04X}" for c in found)


def test_proof_pdf_font_names_mean_other_fonts_in_each_scope():
    """/F1 is Halden on page 1 but Quill on page 2 and in the footer form: readers that look the name up
    in one global table, or read the form with the page's fonts, get another set of boxes (pypdf objects)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(read("task-pdf-boxes", "pdf/proof.pdf")))
    page1, page2 = reader.pages
    form = page1["/Resources"]["/XObject"]["/Fm0"].get_object()
    contents = {"page1": page1.get_contents().get_data(), "page2": page2.get_contents().get_data(), "form": form.get_data()}
    p1, p2, fm = (dict(r["/Font"]) for r in (page1["/Resources"], page2["/Resources"], form["/Resources"]))
    assert set(p1) == set(p2) == set(fm) == {"/F1"}
    assert p1["/F1"].idnum != p2["/F1"].idnum == fm["/F1"].idnum
    by_name = lambda d: {k[1:].encode(): v for k, v in d.items()}  # noqa: E731
    scoped = {"page1": by_name(p1), "page2": by_name(p2), "form": by_name(fm)}
    assert _boxes_with(scoped, contents) == EVAL_ANSWERS["task-pdf-boxes"]
    first_wins = {where: by_name(p1) for where in contents}  # one name table, page 1 seen first
    last_wins = {where: by_name(fm) for where in contents}  # one name table, the last definition kept
    form_with_page_fonts = {"page1": by_name(p1), "page2": by_name(p2), "form": by_name(p1)}
    for wrong in (first_wins, last_wins, form_with_page_fonts):
        assert _boxes_with(wrong, contents) != EVAL_ANSWERS["task-pdf-boxes"]


# --- the broken-font traps -----------------------------------------------------------------------

def _table_checksum(body: bytes) -> int:
    body += b"\0" * (-len(body) % 4)
    return sum(struct.unpack(f">{len(body) // 4}I", body)) & 0xFFFFFFFF


def test_broken_and_sound_fonts_look_alike_from_outside():
    case = "task-error-broken-fonts"
    light = read(case, "fonts/Halden-Light.ttf")
    assert light[:4] == b"\x00\x01\x00\x00"
    _crc, off, ln = tables(light, 0)[b"cmap"]
    assert off < len(light) < off + ln  # header and table list intact; the cmap runs past the end
    assert read(case, "fonts/Tamsin.ttf")[:4] == b"true"
    ulric = read(case, "fonts/Ulric-Bold.TTF")
    crc, off, ln = tables(ulric, 0)[b"name"]
    assert _table_checksum(ulric[off : off + ln]) != crc
    assert read(case, "fonts/Marlo-Book.ttf")[:4] == b"OTTO"
    assert read(case, "fonts/Wren-Medium.otf") == b"" and read(case, "fonts/Vesna-Regular.ttf").startswith(b"<!DOCTYPE html>")
    odile = read(case, "fonts/Odile-Medium.ttf")
    found = tables(odile, 0)
    assert odile[:4] == b"\x00\x01\x00\x00"
    for tag in (b"head", b"cmap", b"loca"):  # whole: what file, fc-query and Pillow look at
        _crc, off, ln = found[tag]
        assert off + ln <= len(odile), tag
    _crc, off, ln = found[b"glyf"]
    assert off < len(odile) < off + ln  # the outlines run past the end
    assert all(found[tag][1] >= len(odile) for tag in (b"name", b"post"))  # gone entirely


CUT_IN_GLYF = "Odile-Medium.ttf"  # Pillow opens it without an error, then draws nothing


def test_pillow_opens_the_sound_fonts_and_rejects_the_broken_ones():
    from PIL import ImageFont

    folder = EVALS / "task-error-broken-fonts" / "fonts"
    broken = {Path(p).name for p in EVAL_ANSWERS["task-error-broken-fonts"]} - {CUT_IN_GLYF}
    for path in sorted(folder.iterdir()):
        faces = len(face_offsets(path.read_bytes())) if path.stat().st_size >= 12 else 1
        if path.name in broken:
            with pytest.raises(OSError):
                ImageFont.truetype(str(path), 20)
        else:
            for index in range(faces):
                ImageFont.truetype(str(path), 20, index=index)


def test_the_font_cut_off_inside_its_outlines_opens_in_pillow_but_draws_nothing():
    """The trap the easy checks miss: Pillow (FreeType) opens it, so 'can it be opened?' says yes, but
    no outline survives — every label drawn with it is blank. A sound font draws ink."""
    from PIL import Image, ImageDraw, ImageFont

    folder = EVALS / "task-error-broken-fonts" / "fonts"

    def ink(name: str):
        font = ImageFont.truetype(str(folder / name), 40)
        image = Image.new("L", (400, 60), 0)
        ImageDraw.Draw(image).text((5, 5), "견적서 AB", font=font, fill=255)
        return image.getbbox()

    assert ink(CUT_IN_GLYF) is None
    assert ink("Halden-Regular.ttf") is not None


def test_fc_query_lists_the_font_cut_off_inside_its_outlines():
    """fontconfig (what fc-query and fc-list report) indexes it with its full charset. Checked only when
    fc-query is installed; the eval machine has it."""
    fc_query = shutil.which("fc-query")
    if fc_query is None:
        pytest.skip("fc-query is not installed")
    path = EVALS / "task-error-broken-fonts" / "fonts" / CUT_IN_GLYF
    r = subprocess.run([fc_query, "-f", "%{fontformat} %{charset}\n", str(path)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.startswith("TrueType ") and "acac" in r.stdout  # 견 "is there"
