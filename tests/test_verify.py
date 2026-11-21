"""AC-5: post-render checks on PDFs and logs."""

from __future__ import annotations

import io
import json
import warnings

import pytest

import _minipdf
import verify
from conftest import FIXTURES, run_script

EXPECTED = "매출 2026 ① ＡＢ"  # 매출 2026 ① ＡＢ


def pdf_result(cli, path, *extra):
    code, out, err = cli(verify.main, "pdf", str(path), *extra)
    return code, (json.loads(out) if out else None), err


def test_fpdf2_dropped_characters_are_reported(cli, pdfs):
    code, data, _ = pdf_result(cli, pdfs / "fpdf_bad.pdf", "--expect-text", EXPECTED)
    assert code == 1
    assert [m["cp"] for m in data["missing_in_text"]] == ["U+2460", "U+B9E4", "U+CD9C", "U+FF21", "U+FF22"]
    assert data["last_resort_fonts"] == []
    assert data["fonts"] == [{"page": 1, "name": "FixtureLatin", "subtype": "Type0", "embedded": True}]


def test_extraction_looks_fine_but_last_resort_is_caught(cli, pdfs):
    code, data, _ = pdf_result(cli, pdfs / "lastresort.pdf", "--expect-text", EXPECTED)
    assert data["missing_in_text"] == []  # the trap: the text is all there
    assert data["last_resort_fonts"] == ["LastResort"]
    assert code == 1


def test_good_pdf_passes(cli, pdfs):
    code, data, _ = pdf_result(cli, pdfs / "good.pdf", "--expect-text", EXPECTED)
    assert code == 0
    assert data["missing_in_text"] == [] and data["last_resort_fonts"] == [] and data["not_embedded"] == []
    assert sorted(f["name"] for f in data["fonts"]) == ["FixtureHangul", "FixturePack"]
    assert data["schema"] == "tofucheck.verify/1" and data["pages"] == 1


def test_without_expectation_only_fonts_are_checked(cli, pdfs):
    code, data, _ = pdf_result(cli, pdfs / "fpdf_bad.pdf")
    assert code == 0 and data["missing_in_text"] == []


def test_expect_file(cli, pdfs, tmp_path):
    source = tmp_path / "expected.txt"
    source.write_text(EXPECTED, encoding="utf-8")
    code, data, _ = pdf_result(cli, pdfs / "fpdf_bad.pdf", "--expect-file", str(source))
    assert code == 1 and len(data["missing_in_text"]) == 5


def test_expect_text_and_file_together_is_an_error(cli, pdfs, tmp_path):
    code, out, err = cli(verify.main, "pdf", str(pdfs / "good.pdf"), "--expect-text", "a", "--expect-file", str(tmp_path / "x"))
    assert code == 2 and out == "" and "only one of --expect-text, --expect-file" in err


def test_real_matplotlib_pdf_with_last_resort_is_flagged(cli, tmp_path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    target = tmp_path / "mpl.pdf"
    with matplotlib.rc_context({"font.enable_last_resort": True}), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fig = plt.figure()
        fig.text(0.1, 0.5, "매출")
        fig.savefig(target, format="pdf")
        plt.close(fig)
    code, data, _ = pdf_result(cli, target, "--expect-text", "매출")
    assert code == 1
    assert data["last_resort_fonts"], data["fonts"]
    assert data["missing_in_text"] == []  # extraction is fine, the boxes are not


def test_real_reportlab_pdf_reports_unembedded_standard_font(cli, tmp_path):
    from reportlab.pdfgen import canvas

    target = tmp_path / "rl.pdf"
    pdf = canvas.Canvas(str(target))
    pdf.drawString(72, 700, "hello")
    pdf.save()
    code, data, _ = pdf_result(cli, target, "--expect-text", "hello")
    assert code == 0 and data["not_embedded"] == ["Helvetica"]


def test_pdf_text_format(cli, pdfs):
    code, out, _ = cli(verify.main, "pdf", str(pdfs / "lastresort.pdf"), "--expect-text", EXPECTED, "--format", "text", "--lang", "en")
    assert code == 1
    assert "page 1: LastResort (Type0, embedded)" in out
    assert "LastResort fonts used" in out and out.rstrip().endswith("Result: PROBLEM — see above.")
    code, out, _ = cli(verify.main, "pdf", str(pdfs / "fpdf_bad.pdf"), "--expect-text", EXPECTED, "--format", "text", "--lang", "en")
    assert "absent from the PDF text: U+2460 ①" in out
    code, out, _ = cli(verify.main, "pdf", str(pdfs / "good.pdf"), "--expect-text", EXPECTED, "--format", "text", "--lang", "en")
    assert code == 0 and out.rstrip().endswith("Result: OK")


def test_damaged_pdf(cli, tmp_path):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog\n")
    code, out, err = cli(verify.main, "pdf", str(broken))
    assert code == 2 and out == "" and "error: cannot read the PDF:" in err


def _empty_document():
    """A built-in reader document with no objects: plain dicts are used as already-resolved objects."""
    doc = _minipdf.Document.__new__(_minipdf.Document)
    doc.data, doc.objects, doc.streams = b"", {}, {}
    return doc


def test_font_dictionary_variants():
    doc = _empty_document()
    type1 = {"Subtype": "Type1", "BaseFont": "ABCDEF+Times-Roman", "FontDescriptor": {"FontFile": 1}}
    assert _minipdf.describe_font(doc, type1) == {"name": "Times-Roman", "subtype": "Type1", "embedded": True}
    type3 = {"Subtype": "Type3", "Name": "F1"}
    assert _minipdf.describe_font(doc, type3) == {"name": "F1", "subtype": "Type3", "embedded": True}
    bare = {"Subtype": "TrueType", "BaseFont": "Arial"}
    assert _minipdf.describe_font(doc, bare)["embedded"] is False
    nameless = {"Subtype": "Type0", "DescendantFonts": [{"FontDescriptor": {"FontName": "XYZABC+LastResortHE-Regular", "FontFile3": 1}}]}
    assert _minipdf.describe_font(doc, nameless) == {"name": "LastResortHE-Regular", "subtype": "Type0", "embedded": True}


def test_form_xobject_fonts_are_found():
    doc = _empty_document()
    inner = {"Font": {"F1": {"Subtype": "Type1", "BaseFont": "Courier"}}}
    form = {"Subtype": "Form", "Resources": inner}
    outer = {"XObject": {"X1": form, "Im": {"Subtype": "Image"}}}
    assert [f["name"] for f in _minipdf._walk_resources(doc, outer, set())] == ["Courier"]
    assert _minipdf._walk_resources(doc, None, set()) == []


def test_pdf_result_does_not_depend_on_installed_packages(cli, pdfs, monkeypatch):
    """verify.py has one PDF reader, so blocking pypdf changes nothing in the output."""
    import sys

    _c, first, _e = cli(verify.main, "pdf", str(pdfs / "fpdf_bad.pdf"), "--expect-text", EXPECTED)
    monkeypatch.setitem(sys.modules, "pypdf", None)
    _c, second, _e = cli(verify.main, "pdf", str(pdfs / "fpdf_bad.pdf"), "--expect-text", EXPECTED)
    assert json.loads(first) == json.loads(second)


# --- glyph 0 (.notdef): the text copies fine, the page shows a box (v2) -----------------

BRAND_PDF = FIXTURES / "brand" / "pdf"


def test_boxes_pdf_glyph_zero_is_found_although_the_text_is_complete(cli):
    code, data, _ = pdf_result(cli, BRAND_PDF / "boxes.pdf")
    assert code == 1
    assert data["notdef_glyphs"] == [{"page": 1, "font": "BrandGothic", "count": 1, "chars": [{"cp": "U+CD9C", "char": "출"}]}]
    assert data["last_resort_fonts"] == [] and data["notes"] == []
    # the trap: the extracted text has every character, so a text comparison says nothing
    code, data, _ = pdf_result(cli, BRAND_PDF / "boxes.pdf", "--expect-text", "매출 2026 ① №")
    assert code == 1 and data["missing_in_text"] == [] and data["notdef_glyphs"][0]["count"] == 1


def test_brand_dropped_pdf_lists_the_dropped_characters_only(cli):
    code, data, _ = pdf_result(cli, BRAND_PDF / "brand_dropped.pdf", "--expect-text", "매출 2026 ① ＡＢ ※ №")
    assert code == 1
    assert [m["cp"] for m in data["missing_in_text"]] == ["U+203B", "U+FF21", "U+FF22"]
    assert data["notdef_glyphs"] == [] and data["notes"] == []


@pytest.mark.parametrize("name", ["good.pdf", "fpdf_bad.pdf", "lastresort.pdf"])
def test_v1_pdfs_have_no_glyph_zero(cli, pdfs, name):
    """fpdf2 writes Identity-H with a CIDToGIDMap stream: checked, and nothing is drawn as glyph 0."""
    _code, data, _ = pdf_result(cli, pdfs / name)
    assert data["notdef_glyphs"] == [] and data["notes"] == []


def test_good_pdf_still_passes_with_the_new_keys(cli, pdfs):
    code, data, _ = pdf_result(cli, pdfs / "good.pdf", "--expect-text", EXPECTED)
    assert code == 0
    assert list(data) == [
        "schema", "file", "pages", "fonts", "last_resort_fonts", "not_embedded", "missing_in_text", "notdef_glyphs", "notes",
    ]


def test_glyph_zero_text_format(cli):
    code, out, _ = cli(verify.main, "pdf", str(BRAND_PDF / "boxes.pdf"), "--format", "text", "--lang", "en")
    assert code == 1
    assert "Drawn as glyph 0 (an empty box) although the text may copy fine — page 1, BrandGothic, 1 time(s): U+CD9C 출" in out
    assert out.rstrip().endswith("Result: PROBLEM — see above.")
    _code, out, _ = cli(verify.main, "pdf", str(BRAND_PDF / "boxes.pdf"), "--format", "text", "--lang", "ko")
    assert "글리프 0(빈 상자)으로 그려진 글자" in out and "U+CD9C 출" in out


def _mini_pdf(font: bytes, content: bytes, descendant: bytes = b"<< >>", to_unicode: dict[int, str] | None = None,
              gid_map: bytes | None = None) -> bytes:
    """One page, one font /F1 (object 4). Object 6 is the descendant font, 7 ToUnicode, 8 a CIDToGIDMap stream."""
    from make_fixtures import _pdf_file, _stream

    cmap = b"1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
    if to_unicode:
        cmap += b"%d beginbfchar\n" % len(to_unicode)
        cmap += b"".join(b"<%04X> <%s>\n" % (c, ch.encode("utf-16-be").hex().encode()) for c, ch in sorted(to_unicode.items()))
        cmap += b"endbfchar\n"
    return _pdf_file([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        font,
        _stream(content),
        descendant,
        _stream(cmap),
        _stream(gid_map or b""),
    ])


TYPE0 = b"<< /Type /Font /Subtype /Type0 /BaseFont /ABCDEF+Mini /Encoding /Identity-H /DescendantFonts [6 0 R] /ToUnicode 7 0 R >>"


def _inspect(data: bytes):
    return _minipdf.inspect(data)


def test_cidtogidmap_stream_maps_a_shown_code_to_glyph_zero():
    # CID 1 -> GID 5, CID 2 -> GID 0 (no glyph), CID 3 lies beyond the map
    gid_map = bytes.fromhex("0000" "0005" "0000")
    pdf = _mini_pdf(TYPE0, b"BT /F1 12 Tf <000100020003> Tj ET", b"<< /Subtype /CIDFontType2 /CIDToGIDMap 8 0 R >>",
                    {1: "A", 2: "B", 3: "C"}, gid_map)
    report = _inspect(pdf)
    assert report.texts == ["ABC "]
    assert report.glyph_zero == [[{"font": "Mini", "count": 2, "chars": [{"cp": "U+0042", "char": "B"}, {"cp": "U+0043", "char": "C"}]}]]


def test_identity_map_and_tj_arrays_count_every_glyph_zero():
    pdf = _mini_pdf(TYPE0, b"BT /F1 12 Tf [<0000> -20 <00070000>] TJ ET", b"<< /Subtype /CIDFontType2 /CIDToGIDMap /Identity >>",
                    {0: "출", 7: "A"})
    assert _inspect(pdf).glyph_zero == [[{"font": "Mini", "count": 2, "chars": [{"cp": "U+CD9C", "char": "출"}]}]]


def test_cff_cid_font_code_zero_is_notdef():
    pdf = _mini_pdf(TYPE0, b"BT /F1 12 Tf <00000003> Tj ET", b"<< /Subtype /CIDFontType0 >>", {3: "A"})
    (row,) = _inspect(pdf).glyph_zero[0]
    assert row["count"] == 1 and row["chars"] == []  # the text layer does not say what code 0 was


def test_glyph_zero_without_a_character_in_the_text_layer(cli, tmp_path):
    target = tmp_path / "nochar.pdf"
    target.write_bytes(_mini_pdf(TYPE0, b"BT /F1 12 Tf <00000003> Tj ET", b"<< /Subtype /CIDFontType2 >>", {3: "A"}))
    code, out, _ = cli(verify.main, "pdf", str(target), "--format", "text", "--lang", "en")
    assert code == 1 and "1 time(s): (the PDF does not say which characters)" in out


@pytest.mark.parametrize(
    "font",
    [
        b"<< /Type /Font /Subtype /TrueType /BaseFont /Mini /ToUnicode 7 0 R >>",  # one-byte simple font
        TYPE0.replace(b"/Identity-H", b"/UniKS-UCS2-H"),  # a named CMap: codes are not CIDs
    ],
)
def test_fonts_that_cannot_be_checked_are_listed_in_notes(cli, tmp_path, font):
    target = tmp_path / "simple.pdf"
    target.write_bytes(_mini_pdf(font, b"BT /F1 12 Tf <0000> Tj ET", b"<< /Subtype /CIDFontType2 >>", {0: "A"}))
    code, data, _ = pdf_result(cli, target)
    assert code == 0 and data["notdef_glyphs"] == []
    assert data["notes"] == [{"code": "notdef_not_checked", "fonts": ["Mini"]}]
    _code, out, _ = cli(verify.main, "pdf", str(target), "--format", "text", "--lang", "en")
    assert "Glyph 0 (empty box) use not checked for one-byte or custom-encoded fonts: Mini" in out


def test_real_reportlab_simple_font_is_noted_as_not_checked(cli, fonts, tmp_path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("FixHangulNotes", str(fonts / "FixtureHangul-Regular.ttf")))
    target = tmp_path / "rl.pdf"
    pdf = canvas.Canvas(str(target))
    pdf.setFont("FixHangulNotes", 18)
    pdf.drawString(72, 700, "매출 2026")
    pdf.save()
    code, data, _ = pdf_result(cli, target, "--expect-text", "매출 2026")
    assert code == 0
    assert data["notes"] == [{"code": "notdef_not_checked", "fonts": ["FixtureHangul-Regular"]}]


def test_real_matplotlib_truetype_pdf_draws_missing_characters_as_glyph_zero(cli, fonts, tmp_path):
    """matplotlib (pdf.fonttype 42, LastResort off) draws glyph 0 and keeps the text: only notdef_glyphs sees it."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    font_path = fonts / "FixtureHangul-Regular.ttf"
    font_manager.fontManager.addfont(str(font_path))
    family = font_manager.FontProperties(fname=str(font_path)).get_name()
    target = tmp_path / "mpl42.pdf"
    settings = {"pdf.fonttype": 42, "font.family": [family], "font.enable_last_resort": False}
    with matplotlib.rc_context(settings), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fig = plt.figure()
        fig.text(0.1, 0.5, EXPECTED)  # ＡＢ are not in Fixture Hangul
        fig.savefig(target, format="pdf")
        plt.close(fig)
    code, data, _ = pdf_result(cli, target, "--expect-text", EXPECTED)
    assert code == 1
    assert data["missing_in_text"] == []  # the text layer still has Ａ and Ｂ
    (row,) = data["notdef_glyphs"]
    assert [c["cp"] for c in row["chars"]] == ["U+FF21", "U+FF22"] and row["count"] == 2


# --- logs ------------------------------------------------------------------------

def log_result(cli, path):
    code, out, err = cli(verify.main, "log", str(path))
    return code, json.loads(out), err


def test_matplotlib_311_log(cli, logs):
    code, data, _ = log_result(cli, logs / "mpl311.txt")
    assert code == 1
    by_cp = {m["cp"]: m for m in data["missing"]}
    assert by_cp["U+B9E4"]["fonts"] == ["DejaVu Sans"] and by_cp["U+B9E4"]["source"] == "matplotlib"
    assert by_cp["U+2460"]["fonts"] == ["DejaVu Sans", "Fixture Latin"]
    assert [m["cp"] for m in data["missing"]] == ["U+2460", "U+B9E4", "U+CD9C"]


def test_matplotlib_legacy_log_deduplicates(cli, logs):
    code, data, _ = log_result(cli, logs / "mpl_legacy.txt")
    assert code == 1
    assert data["missing"] == [{"cp": "U+5A5A", "char": "婚", "fonts": [], "source": "matplotlib-legacy"}]


def test_fpdf2_log(cli, logs):
    code, data, _ = log_result(cli, logs / "fpdf2.txt")
    assert code == 1
    assert [m["cp"] for m in data["missing"]] == ["U+2460", "U+B9E4", "U+CD9C", "U+FF21", "U+FF22"]
    assert {m["source"] for m in data["missing"]} == {"fpdf2"}
    assert {tuple(m["fonts"]) for m in data["missing"]} == {("FixtureLatin",)}


def test_clean_log(cli, logs):
    code, data, _ = log_result(cli, logs / "clean.txt")
    assert code == 0 and data["missing"] == []


def test_log_from_stdin(cli, monkeypatch):
    line = "UserWarning: Glyph 47588 (\\N{HANGUL SYLLABLE MAE}) missing from font(s) DejaVu Sans.\n"
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(line.encode()), encoding="utf-8"))
    code, out, _ = cli(verify.main, "log", "-")
    assert code == 1 and json.loads(out)["missing"][0]["cp"] == "U+B9E4"


def test_real_matplotlib_warnings_are_parsed(cli, tmp_path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with matplotlib.rc_context({"font.enable_last_resort": False}), warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fig = plt.figure()
        fig.text(0.1, 0.5, "매")
        fig.canvas.draw()
        plt.close(fig)
    log = tmp_path / "real.txt"
    log.write_text("\n".join(f"{w.category.__name__}: {w.message}" for w in caught), encoding="utf-8")
    code, data, _ = log_result(cli, log)
    assert code == 1 and data["missing"][0]["cp"] == "U+B9E4" and "DejaVu Sans" in data["missing"][0]["fonts"]


def test_real_fpdf2_log_is_parsed_with_many_glyphs(cli, tmp_path):
    line = "WARNING:fpdf.output:Font MPDFAA+Foo is missing the following glyphs: 'a' (a), '매' (\\ub9e4), ... (and 4 others)\n"
    log = tmp_path / "f.txt"
    log.write_text(line, encoding="utf-8")
    code, data, _ = log_result(cli, log)
    assert code == 1 and [m["cp"] for m in data["missing"]] == ["U+0061", "U+B9E4"]
    assert data["missing"][0]["fonts"] == ["Foo"]


def test_log_text_format(cli, logs):
    code, out, _ = cli(verify.main, "log", str(logs / "mpl_legacy.txt"), "--format", "text", "--lang", "en")
    assert code == 1 and "1 missing glyph(s)" in out and "(unknown font) (matplotlib-legacy)" in out
    code, out, _ = cli(verify.main, "log", str(logs / "clean.txt"), "--format", "text", "--lang", "en")
    assert code == 0 and "no missing-glyph warnings" in out


def test_real_process(pdfs, logs):
    result = run_script("verify.py", "pdf", str(pdfs / "lastresort.pdf"), "--expect-text", EXPECTED)
    assert result.returncode == 1 and json.loads(result.stdout)["last_resort_fonts"] == ["LastResort"]
    assert run_script("verify.py", "log", str(logs / "clean.txt")).returncode == 0


@pytest.mark.parametrize("args", [(), ("pdf",), ("log",)])
def test_usage_errors(cli, args):
    code, out, err = cli(verify.main, *args)
    assert code == 2 and out == "" and err.startswith("error:")
