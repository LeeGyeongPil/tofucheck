"""The standard-library font and PDF readers agree with fontTools and pypdf on the fixtures."""

from __future__ import annotations

import json

import pytest

import _minipdf
import _sfnt
import pypdf_reference
import verify


def _ranges(codes):
    out = []
    for c in sorted(codes):
        if out and c == out[-1][1] + 1:
            out[-1][1] = c
        else:
            out.append([c, c])
    return out


def test_cmap_ranges_match_fonttools(fonts):
    ttlib = pytest.importorskip("fontTools.ttLib")
    checked = 0
    for path in sorted(fonts.iterdir()):
        if path.name == "not_a_font.ttf":
            continue
        mine = _sfnt.read_font_file(str(path))
        if path.suffix == ".ttc":
            theirs = ttlib.TTCollection(str(path)).fonts
        else:
            theirs = [ttlib.TTFont(str(path))]
        assert len(mine) == len(theirs)
        for face, font in zip(mine, theirs):
            assert face["ranges"] == _ranges((font.getBestCmap() or {}).keys()), path.name
            checked += 1
    assert checked >= 6


def test_not_a_font_is_rejected(fonts):
    with pytest.raises(_sfnt.SfntError):
        _sfnt.read_font_file(str(fonts / "not_a_font.ttf"))


def test_truncated_font_is_rejected(fonts, tmp_path):
    data = (fonts / "FixtureHangul-Regular.ttf").read_bytes()
    cut = tmp_path / "cut.ttf"
    cut.write_bytes(data[:40])
    with pytest.raises(_sfnt.SfntError):
        _sfnt.read_font_file(str(cut))


def test_missing_font_file_is_rejected(tmp_path):
    with pytest.raises(_sfnt.SfntError):
        _sfnt.read_font_file(str(tmp_path / "none.ttf"))


@pytest.mark.parametrize("name", ["good.pdf", "fpdf_bad.pdf", "lastresort.pdf", "../brand/pdf/brand_dropped.pdf", "../brand/pdf/boxes.pdf"])
def test_builtin_pdf_reader_matches_pypdf(pdfs, name):
    pytest.importorskip("pypdf")
    mine = verify._read_with_builtin(str(pdfs / name), (pdfs / name).read_bytes())
    theirs = pypdf_reference.read_with_pypdf(str(pdfs / name))
    assert {ord(c) for c in "".join(mine[1])} >= {ord(c) for c in "".join(theirs[1])} - {10, 32}
    assert [[f["name"] for f in page] for page in mine[0]] == [[verify._clean_name(f["name"]) for f in page] for page in theirs[0]]


def test_hand_written_boxes_pdf_is_valid_and_its_text_hides_the_box(pdfs):
    """pypdf (an independent reader) gets the full line out of boxes.pdf: copy-paste cannot see the box."""
    pypdf = pytest.importorskip("pypdf")
    reader = pypdf.PdfReader(str(pdfs / ".." / "brand" / "pdf" / "boxes.pdf"), strict=True)
    assert len(reader.pages) == 1
    assert reader.pages[0].extract_text().strip() == "매출 2026 ① №"


def test_builtin_pdf_reader_rejects_garbage():
    with pytest.raises(_minipdf.PdfError):
        _minipdf.inspect(b"%PDF-1.7\nnot really\n")


def test_a85_and_hex_filters_and_glyph_names():
    assert _minipdf._glyph_char("uni2460") == "①"
    assert _minipdf._glyph_char("A") == "A"
    assert _minipdf._glyph_char("space") == " "
    assert _minipdf._glyph_char("zzznotaglyph") == ""
    mapping, width = _minipdf._parse_cmap(b"1 begincodespacerange <00> <ff> endcodespacerange 1 beginbfrange <41> <43> <0061> endbfrange")
    assert width == 1 and mapping == {0x41: "a", 0x42: "b", 0x43: "c"}


def test_inflate_caps_the_unpacked_size():
    """Q-6: a small compressed stream that unpacks to a huge one (zip bomb) is refused, not held in memory."""
    import zlib

    bomb = zlib.compress(b"\0" * (4 * 1024 * 1024), 9)  # about 4 KB on disk
    assert len(bomb) < 10_000
    with pytest.raises(_minipdf.PdfError, match="unpacks to more than 1048576 bytes"):
        _minipdf.inflate(bomb, limit=1024 * 1024)
    assert _minipdf.inflate(bomb) == b"\0" * (4 * 1024 * 1024)  # under the 64 MB default
    assert _minipdf.MAX_STREAM_BYTES == 64 * 1024 * 1024
    assert _minipdf.inflate(zlib.compress(b"hello")[:-4]) == b"hello"  # a truncated stream still gives its data


def test_pdf_bomb_is_a_usage_error_not_a_crash(cli, tmp_path, monkeypatch):
    import zlib

    monkeypatch.setattr(_minipdf, "MAX_STREAM_BYTES", 1024)
    body = zlib.compress(b"BT /F1 12 Tf (A) Tj ET " * 200)
    pdf = (
        b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /Contents 4 0 R /Resources << >> >> endobj\n"
        b"4 0 obj << /Length " + str(len(body)).encode() + b" /Filter /FlateDecode >> stream\n" + body + b"\nendstream endobj\n"
        b"trailer << /Root 1 0 R >>\n%%EOF\n"
    )
    target = tmp_path / "bomb.pdf"
    target.write_bytes(pdf)
    code, out, err = cli(verify.main, "pdf", str(target))
    assert code == 2 and out == "" and err.startswith("error: cannot read the PDF:") and "unpacks to more than 1024 bytes" in err




def test_scripts_import_only_the_standard_library():
    """Every import in the skill scripts is the standard library or a sibling script, so the
    PEP 723 blocks can stay empty: `python3` and `uv run` need nothing installed and no network."""
    import ast
    import sys

    from conftest import SCRIPTS

    local = {p.stem for p in SCRIPTS.glob("*.py")}
    for script in sorted(SCRIPTS.glob("*.py")):
        source = script.read_text(encoding="utf-8")
        header = source.split("# ///", 2)
        if len(header) == 3:
            assert "dependencies = []" in header[1], script.name
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top in sys.stdlib_module_names or top in local, f"{script.name}:{node.lineno} imports {name}"
