"""Build the small, deterministic practice fixtures used by the tests and the eval set.

Run `uv run python tests/make_fixtures.py [OUTPUT_DIR]` (default: tests/fixtures).

Everything here is generated from scratch, so the files are MIT-licensed like the rest of
the repository. The glyphs are plain boxes: only the cmap tables matter for tofucheck.

Fonts (see tests/fixtures/README.txt for the same table):
  FixtureLatin-Regular.ttf   glyf  U+0020-U+007E
  FixtureHangul-Regular.ttf  glyf  space, 0-9, 7 Hangul syllables, U+2460
  FixtureWide-Regular.otf    CFF   ASCII + the Hangul above + U+2460 + U+FF21 U+FF22
  FixturePack.ttc            face 0 "Fixture Pack" (ASCII + U+FF21 U+FF22)
                             face 1 ".Fixture Pack Hidden" (U+20000)
  LastResort-Fake.ttf        family "LastResort" covering U+0020-U+2FFFF (everything, as boxes)
  FixtureEmoji-Color.ttf     sbix  U+1F469 U+1F4BB
  not_a_font.ttf             text file with a font extension

"Brand" fonts (names say nothing about the characters inside, like real brand fonts):
  brand/BrandSans-Regular.otf     CFF   ASCII + Hangul + U+2460 + U+FF21 U+FF22 + U+203B
  brand/BrandGothic-Regular.ttf   glyf  ASCII + Hangul + U+2460 + U+2116
  brand/BrandPack.ttc             face 0 "Brand Pack Text" (ASCII + U+FF21 U+FF22 + U+33A1)
                                  face 1 ".Brand Pack UI" (hidden, ASCII)
  brand/LastResort-Fake.ttf       same as fonts/LastResort-Fake.ttf
  brand/pdf/brand_dropped.pdf     fpdf2 + BrandGothic only: U+FF21 U+FF22 U+203B are dropped
  brand/pdf/boxes.pdf             hand-written: U+CD9C is drawn as glyph 0, text still extracts
  brand-ttc/BrandType.ttc         face 0 "Brand Type Text" (ASCII + U+FF21 U+FF22)
                                  face 1 ".Brand Type UI" (hidden, ASCII + U+B9E4 U+CD9C)
                                  face 2 "Brand Type Display" (ASCII + U+B9E4 U+CD9C + U+2460 + U+FF21 U+FF22)
  brand-ttc/BrandSerif-Regular.ttf glyf ASCII
  brand-damaged/BrandGothic-Regular.ttf  BrandGothic cut off in the middle of its cmap table
"""

from __future__ import annotations

import base64
import logging
import struct
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTCollection, newTable
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.ttLib.tables._s_b_i_x import Strike

FIXED_TIMESTAMP = 3_786_825_600  # 2024-01-01 in seconds since 1904, keeps the files byte-stable
HANGUL = "매출추이년분기"  # 매 출 추 이 년 분 기
ASCII = [chr(c) for c in range(0x20, 0x7F)]
CIRCLED_ONE = "①"
FULLWIDTH_AB = "ＡＢ"
EXT_B = "\U00020000"
EMOJI = "\U0001f469\U0001f4bb"

TEXT = "매출 2026 ① ＡＢ"  # 매출 2026 ① ＡＢ


def _glyph_name(ch: str) -> str:
    return f"uni{ord(ch):04X}" if ord(ch) <= 0xFFFF else f"u{ord(ch):05X}"


def _box_ttf(width: int):
    pen = TTGlyphPen(None)
    pen.moveTo((50, 0))
    pen.lineTo((50, 700))
    pen.lineTo((width - 50, 700))
    pen.lineTo((width - 50, 0))
    pen.closePath()
    return pen.glyph()


def _empty_ttf():
    return TTGlyphPen(None).glyph()


def _box_cff(width: int):
    pen = T2CharStringPen(width, None)
    pen.moveTo((50, 0))
    pen.lineTo((50, 700))
    pen.lineTo((width - 50, 700))
    pen.lineTo((width - 50, 0))
    pen.closePath()
    return pen.getCharString()


def _names(family: str, ps: str) -> dict:
    return {
        "familyName": family,
        "styleName": "Regular",
        "uniqueFontIdentifier": f"{ps};tofucheck-fixture",
        "fullName": family,
        "psName": ps,
        "version": "Version 1.000",
    }


def _width(ch: str) -> int:
    return 1000 if ord(ch) > 0x2000 else 600


def build_ttf(family: str, ps: str, chars: list[str]) -> FontBuilder:
    chars = sorted(set(chars), key=ord)
    order = [".notdef"] + [_glyph_name(c) for c in chars]
    fb = FontBuilder(1000, isTTF=True)
    fb.font.recalcTimestamp = False
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({ord(c): _glyph_name(c) for c in chars})
    glyphs = {".notdef": _box_ttf(500)}
    metrics = {".notdef": (500, 50)}
    for c in chars:
        glyphs[_glyph_name(c)] = _empty_ttf() if c == " " else _box_ttf(_width(c))
        metrics[_glyph_name(c)] = (_width(c), 50)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable(_names(family, ps))
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
    fb.setupPost()
    head = fb.font["head"]
    head.created = head.modified = FIXED_TIMESTAMP
    return fb


def build_otf(family: str, ps: str, chars: list[str]) -> FontBuilder:
    chars = sorted(set(chars), key=ord)
    order = [".notdef"] + [_glyph_name(c) for c in chars]
    fb = FontBuilder(1000, isTTF=False)
    fb.font.recalcTimestamp = False
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({ord(c): _glyph_name(c) for c in chars})
    strings = {".notdef": _box_cff(500)}
    metrics = {".notdef": (500, 50)}
    for c in chars:
        strings[_glyph_name(c)] = _box_cff(_width(c))
        metrics[_glyph_name(c)] = (_width(c), 50)
    fb.setupCFF(ps, {"FullName": family}, strings, {})
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable(_names(family, ps))
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
    fb.setupPost()
    head = fb.font["head"]
    head.created = head.modified = FIXED_TIMESTAMP
    return fb


def build_last_resort() -> FontBuilder:
    """A fake LastResort: one box glyph reachable from nearly every code point."""
    fb = FontBuilder(1000, isTTF=True)
    fb.font.recalcTimestamp = False
    fb.setupGlyphOrder([".notdef", "lastresort"])
    codes = [c for c in range(0x20, 0x30000) if not 0xD800 <= c <= 0xDFFF]
    # Like the real LastResort, use cmap format 13 (many code points -> one glyph).
    # Platform 0 / encoding 6 is "Unicode full repertoire", which allows format 13.
    subtable = CmapSubtable.newSubtable(13)
    subtable.platformID, subtable.platEncID, subtable.language = 0, 6, 0
    subtable.cmap = {c: "lastresort" for c in codes}
    cmap = newTable("cmap")
    cmap.tableVersion = 0
    cmap.tables = [subtable]
    fb.font["cmap"] = cmap
    fb.setupGlyf({".notdef": _box_ttf(500), "lastresort": _box_ttf(1000)})
    fb.setupHorizontalMetrics({".notdef": (500, 50), "lastresort": (1000, 50)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable(_names("LastResort", "LastResort-Regular"))
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
    fb.setupPost()
    head = fb.font["head"]
    head.created = head.modified = FIXED_TIMESTAMP
    return fb


def build_emoji() -> FontBuilder:
    fb = build_ttf("Fixture Emoji", "FixtureEmoji-Color", list(EMOJI))
    sbix = newTable("sbix")
    sbix.version = 1
    sbix.flags = 1
    sbix.strikes = {20: Strike(ppem=20, resolution=72)}
    fb.font["sbix"] = sbix
    return fb


def write_fonts(out: Path) -> None:
    fonts = out / "fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    build_ttf("Fixture Latin", "FixtureLatin-Regular", ASCII).save(fonts / "FixtureLatin-Regular.ttf")
    build_ttf("Fixture Hangul", "FixtureHangul-Regular", [" "] + list("0123456789") + list(HANGUL) + [CIRCLED_ONE]).save(
        fonts / "FixtureHangul-Regular.ttf"
    )
    build_otf(
        "Fixture Wide", "FixtureWide-Regular", ASCII + list(HANGUL) + [CIRCLED_ONE] + list(FULLWIDTH_AB)
    ).save(fonts / "FixtureWide-Regular.otf")
    face0 = build_ttf("Fixture Pack", "FixturePack-Regular", ASCII + list(FULLWIDTH_AB)).font
    face1 = build_ttf(".Fixture Pack Hidden", ".FixturePackHidden-Regular", [EXT_B]).font
    ttc = TTCollection()
    ttc.fonts = [face0, face1]
    ttc.save(fonts / "FixturePack.ttc")
    build_last_resort().save(fonts / "LastResort-Fake.ttf")
    build_emoji().save(fonts / "FixtureEmoji-Color.ttf")
    (fonts / "not_a_font.ttf").write_text("this is not a font file\n", encoding="utf-8")


def _pdf(path: Path, fonts: list[tuple[str, Path]], text: str, fallbacks: list[str]) -> list[str]:
    """Write a one-line PDF with fpdf2; return the warnings fpdf2 logged."""
    from fpdf import FPDF

    records: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(f"{record.levelname}:{record.name}:{record.getMessage()}")

    logger = logging.getLogger("fpdf.output")
    handler = Collect(level=logging.WARNING)
    logger.addHandler(handler)
    try:
        pdf = FPDF()
        pdf.set_creation_date(datetime(2024, 1, 1, tzinfo=timezone.utc))
        pdf.set_producer("tofucheck fixtures")
        pdf.add_page()
        for family, font_path in fonts:
            pdf.add_font(family, fname=str(font_path))
        pdf.set_font(fonts[0][0], size=18)
        if fallbacks:
            pdf.set_fallback_fonts(fallbacks)
        pdf.cell(text=text)
        pdf.output(str(path))
    finally:
        logger.removeHandler(handler)
    return records


def write_pdfs(out: Path) -> list[str]:
    fonts = out / "fonts"
    pdfs = out / "pdf"
    pdfs.mkdir(parents=True, exist_ok=True)
    warnings = _pdf(pdfs / "fpdf_bad.pdf", [("FixLatin", fonts / "FixtureLatin-Regular.ttf")], TEXT, [])
    _pdf(pdfs / "lastresort.pdf", [("FixLast", fonts / "LastResort-Fake.ttf")], TEXT, [])
    _pdf(
        pdfs / "good.pdf",
        [("FixHangul", fonts / "FixtureHangul-Regular.ttf"), ("FixPack", fonts / "FixturePack.ttc")],
        TEXT,
        ["FixPack"],
    )
    return warnings


LOG_MPL311 = """\
/tmp/chart.py:14: UserWarning: Glyph 47588 (\\N{HANGUL SYLLABLE MAE}) missing from font(s) DejaVu Sans.
  fig.savefig("chart.png")
/tmp/chart.py:14: UserWarning: Glyph 52636 (\\N{HANGUL SYLLABLE CHUL}) missing from font(s) DejaVu Sans.
  fig.savefig("chart.png")
/tmp/chart.py:14: UserWarning: Glyph 9312 (\\N{CIRCLED DIGIT ONE}) missing from font(s) DejaVu Sans, Fixture Latin.
  fig.savefig("chart.png")
"""

LOG_MPL_LEGACY = """\
/home/user/plot.py:9: UserWarning: Glyph 23130 missing from current font.
  font.set_text(s, 0.0, flags=flags)
/home/user/plot.py:9: UserWarning: Glyph 23130 missing from current font.
  font.draw_glyphs_to_bitmap(antialiased=get_option("text.antialiased"))
"""

LOG_CLEAN = """\
chart saved to chart.png
nothing to report
"""


def write_logs(out: Path, fpdf_warnings: list[str]) -> None:
    logs = out / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "mpl311.txt").write_text(LOG_MPL311, encoding="utf-8")
    (logs / "mpl_legacy.txt").write_text(LOG_MPL_LEGACY, encoding="utf-8")
    (logs / "fpdf2.txt").write_text("\n".join(fpdf_warnings) + "\n", encoding="utf-8")
    (logs / "clean.txt").write_text(LOG_CLEAN, encoding="utf-8")


# --- brand fonts (v2 eval set) -------------------------------------------------------

SQUARE_M = "㎡"  # U+33A1
REFERENCE_MARK = "※"  # U+203B
NUMERO = "№"  # U+2116
BRAND_TEXT = "매출 2026 ① ＡＢ ※ №"  # what brand_dropped.pdf should show
BOXES_TEXT = "매출 2026 ① №"  # what boxes.pdf shows when its text is copied
BOXES_NOTDEF = "출"  # drawn as glyph 0 in boxes.pdf


def write_brand_fonts(out: Path) -> None:
    brand = out / "brand"
    brand.mkdir(parents=True, exist_ok=True)
    build_otf(
        "Brand Sans", "BrandSans-Regular", ASCII + list(HANGUL) + [CIRCLED_ONE] + list(FULLWIDTH_AB) + [REFERENCE_MARK]
    ).save(brand / "BrandSans-Regular.otf")
    build_ttf("Brand Gothic", "BrandGothic-Regular", ASCII + list(HANGUL) + [CIRCLED_ONE, NUMERO]).save(
        brand / "BrandGothic-Regular.ttf"
    )
    ttc = TTCollection()
    ttc.fonts = [
        build_ttf("Brand Pack Text", "BrandPackText-Regular", ASCII + list(FULLWIDTH_AB) + [SQUARE_M]).font,
        build_ttf(".Brand Pack UI", ".BrandPackUI-Regular", ASCII).font,
    ]
    ttc.save(brand / "BrandPack.ttc")
    build_last_resort().save(brand / "LastResort-Fake.ttf")

    ttc_dir = out / "brand-ttc"
    ttc_dir.mkdir(parents=True, exist_ok=True)
    ttc = TTCollection()
    ttc.fonts = [
        build_ttf("Brand Type Text", "BrandTypeText-Regular", ASCII + list(FULLWIDTH_AB)).font,
        build_ttf(".Brand Type UI", ".BrandTypeUI-Regular", ASCII + list("매출")).font,
        build_ttf("Brand Type Display", "BrandTypeDisplay-Regular", ASCII + list("매출") + [CIRCLED_ONE] + list(FULLWIDTH_AB)).font,
    ]
    ttc.save(ttc_dir / "BrandType.ttc")
    build_ttf("Brand Serif", "BrandSerif-Regular", ASCII).save(ttc_dir / "BrandSerif-Regular.ttf")

    # 잘린 글꼴: 헤더·테이블 목록은 그대로, cmap 표 중간에서 파일이 끝난다
    data = (brand / "BrandGothic-Regular.ttf").read_bytes()
    (count,) = struct.unpack_from(">H", data, 4)
    tables = {data[12 + 16 * i : 16 + 16 * i]: struct.unpack_from(">II", data, 20 + 16 * i) for i in range(count)}
    cmap_start, cmap_length = tables[b"cmap"]
    damaged = out / "brand-damaged"
    damaged.mkdir(parents=True, exist_ok=True)
    (damaged / "BrandGothic-Regular.ttf").write_bytes(data[: cmap_start + cmap_length // 2])


def _pdf_file(objects: list[bytes]) -> bytes:
    """Objects 1..N (object 1 is the catalog) plus a correct xref table and trailer."""
    out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def _stream(data: bytes, extra: bytes = b"") -> bytes:
    packed = zlib.compress(data, 9)
    return b"<< /Length %d /Filter /FlateDecode%s >>\nstream\n" % (len(packed), extra) + packed + b"\nendstream"


def write_boxes_pdf(font_path: Path, target: Path) -> None:
    """One page that draws ``BOXES_TEXT`` with BrandGothic (Type0, Identity-H, CIDToGIDMap Identity).

    The content stream draws glyph 0 where ``BOXES_NOTDEF`` should be, and the ToUnicode map
    says code 0 is that character, so copying the text gives the full line back. This is what a
    PDF writer does when it maps a character to the font's .notdef glyph but keeps the text.
    """
    from fontTools.ttLib import TTFont

    font = TTFont(str(font_path))
    cmap = font.getBestCmap()
    codes: list[int] = []
    to_unicode: dict[int, str] = {}
    for ch in BOXES_TEXT:
        gid = 0 if ch == BOXES_NOTDEF else font.getGlyphID(cmap[ord(ch)])
        codes.append(gid)
        to_unicode[gid] = ch
    content = b"BT\n/F1 24 Tf\n60 760 Td\n<" + b"".join(b"%04X" % c for c in codes) + b"> Tj\nET\n"
    bfchar = b"".join(b"<%04X> <%s>\n" % (code, ch.encode("utf-16-be").hex().upper().encode()) for code, ch in sorted(to_unicode.items()))
    cmap_text = (
        b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
        b"/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
        b"1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        + b"%d beginbfchar\n" % len(to_unicode) + bfchar + b"endbfchar\n"
        b"endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n"
    )
    font_bytes = font_path.read_bytes()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type0 /BaseFont /BrandGothic /Encoding /Identity-H /DescendantFonts [6 0 R] /ToUnicode 7 0 R >>",
        _stream(content),
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /BrandGothic "
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
        b"/FontDescriptor 8 0 R /CIDToGIDMap /Identity /DW 1000 >>",
        _stream(cmap_text),
        b"<< /Type /FontDescriptor /FontName /BrandGothic /Flags 4 /FontBBox [0 -200 1000 800] /ItalicAngle 0 "
        b"/Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 /FontFile2 9 0 R >>",
        _stream(font_bytes, b" /Length1 %d" % len(font_bytes)),
    ]
    target.write_bytes(_pdf_file(objects))


def write_brand_pdfs(out: Path) -> None:
    brand = out / "brand"
    pdfs = brand / "pdf"
    pdfs.mkdir(parents=True, exist_ok=True)
    _pdf(pdfs / "brand_dropped.pdf", [("BrandGothic", brand / "BrandGothic-Regular.ttf")], BRAND_TEXT, [])
    write_boxes_pdf(brand / "BrandGothic-Regular.ttf", pdfs / "boxes.pdf")




# --- v3 eval set: five task cases whose traps overlap ------------------------------------
# Every answer below is checked by tests/test_eval_fixtures.py with readers other than the
# skill scripts (raw bytes, fontTools, pypdf, Pillow). The font names are invented brand names
# that say nothing about the characters inside.

EVALSET = "evalset"
CIRCLED_1_20 = [chr(c) for c in range(0x2460, 0x2474)]  # ① … ⑳ (one cmap range)
PAREN_HANGUL = [chr(c) for c in range(0x3200, 0x321F)]  # ㈀ … ㈞ (one cmap range)
FULLWIDTH_UPPER = [chr(c) for c in range(0xFF21, 0xFF3B)]  # Ａ … Ｚ
YOSHI = "\U00020BB7"  # 𠮷 — a supplementary character: only a format 12 cmap table can hold it
HOKKE = "\U00029E3D"  # 𩸽 — no usable font has it (only LastResort)

def with_glyph_zero(fb: FontBuilder, chars: str) -> FontBuilder:
    """Map ``chars`` to glyph 0 (.notdef) in every Unicode cmap subtable.

    The code point is then listed in the cmap, inside a format 4 segment, but the renderer draws
    the empty .notdef box: "the code is in the table" is not "the font has the character".
    """
    for sub in fb.font["cmap"].tables:
        for ch in chars:
            if sub.format == 12 or (sub.format == 4 and ord(ch) <= 0xFFFF):
                sub.cmap[ord(ch)] = ".notdef"
    return fb


def ucs4_only_in_unicode_platform(fb: FontBuilder) -> FontBuilder:
    """Move the full format 12 table from (3, 10) to (0, 4): the Windows platform keeps only the
    BMP format 4 table (3, 1). Fonts made on Apple tools often look like this."""
    for sub in fb.font["cmap"].tables:
        if (sub.platformID, sub.platEncID) == (3, 10):
            sub.platformID, sub.platEncID = 0, 4
    assert {(s.platformID, s.platEncID, s.format) for s in fb.font["cmap"].tables} == {(0, 3, 4), (0, 4, 12), (3, 1, 4)}
    return fb


def unicode_platform_only(fb: FontBuilder) -> FontBuilder:
    """Keep only Unicode-platform (0, x) cmap tables: drop (3, 1) and move (3, 10) to (0, 4).

    There is no Windows table at all. reportlab then reads its last platform 0 table, the full
    format 12 one, so it draws the supplementary characters too — although its own docstring talks
    only about "platform 3, encoding 1, format 4 or platform 0 any encoding format 4"."""
    tables = []
    for sub in fb.font["cmap"].tables:
        if (sub.platformID, sub.platEncID) == (3, 1):
            continue
        if (sub.platformID, sub.platEncID) == (3, 10):
            sub.platformID, sub.platEncID = 0, 4
        tables.append(sub)
    fb.font["cmap"].tables = tables
    assert {(s.platformID, s.platEncID, s.format) for s in tables} == {(0, 3, 4), (0, 4, 12)}
    return fb


def font_bytes(fb: FontBuilder) -> bytes:
    import io

    buffer = io.BytesIO()
    fb.save(buffer)
    return buffer.getvalue()


def ttc_bytes(builders: list[FontBuilder]) -> bytes:
    import io

    ttc = TTCollection()
    ttc.fonts = [fb.font for fb in builders]
    buffer = io.BytesIO()
    ttc.save(buffer)
    return buffer.getvalue()


def table_record(data: bytes, tag: bytes) -> tuple[int, int, int]:
    """(directory entry position, table offset, table length) of one table in a single-font file."""
    (count,) = struct.unpack_from(">H", data, 4)
    for i in range(count):
        pos = 12 + 16 * i
        if data[pos : pos + 4] == tag:
            offset, length = struct.unpack_from(">II", data, pos + 8)
            return pos, offset, length
    raise KeyError(tag)


# --- T1 task-names-reportlab -------------------------------------------------------------

NAMES = [
    "김민준", "이서연", "박도윤", "최지우", "정하은", "강시우", "조예린", "윤건우", "장수아", "임태현",
    "한지민", "서유진", "신동혁", "권나래", "황보람", "안재원", "송다인", "류승호", "전소율", "홍길순",
    "문채원", "배준서", "백하린", "허윤슬", "남궁별", "노은찬", "심규리", "양희정", "구본혁", "탁가람",
    "髙橋 美咲", "山﨑 健", f"{YOSHI}田 翔", "ヤマダ ハナコ", "佐藤 リョウ",
    "변지호", "석민아", "육태양", "추하늘", "편서준",
]
COMPANIES = ["㈜한빛물산", "㈱山田商事", "푸른숲상사", "새벽별유통", "다온테크", "미래로건설", "해오름식품", "바른길물류"]
ADDRESSES = [
    "서울특별시 강남구 테헤란로 152", "부산광역시 해운대구 센텀중앙로 79", "대구광역시 수성구 동대구로 300",
    "인천광역시 연수구 송도과학로 32", "광주광역시 북구 첨단과기로 123", "대전광역시 유성구 대학로 99",
    "울산광역시 남구 삼산로 274", "세종특별자치시 한누리대로 2130", "경기도 성남시 분당구 판교역로 235",
    "강원특별자치도 춘천시 중앙로 1", "충청북도 청주시 상당구 상당로 82", "전라남도 여수시 엑스포대로 1",
    "경상북도 포항시 남구 지곡로 80", "제주특별자치도 제주시 첨단로 242", "경상남도 창원시 의창구 중앙대로 151",
    "東京都 新宿区 西新宿 2-8-1", "大阪府 大阪市 北区 梅田 3-1",
]
MEMOS = [
    "⑬번 출구 앞", "② 박스 분리", "※ 부재 시 경비실", "№ 12 사물함", "84㎡ 사무실", "Ａ동 3층", f"{HOKKE} 정식 주문",
    "빠른 배송", "문 앞에 두세요", "오후 3시 이후", "파손 주의", "냉장 보관", "お届け時間 午前", "",
]


def customers_csv() -> str:
    lines = ["id,name,company,address,memo"]
    for i, name in enumerate(NAMES):
        address = f"{ADDRESSES[i % len(ADDRESSES)]} {100 + i}호"
        lines.append(f"{i + 1},{name},{COMPANIES[i % len(COMPANIES)]},{address},{MEMOS[i % len(MEMOS)]}")
    return "\n".join(lines) + "\n"


def _kind(ch: str) -> str:
    cp = ord(ch)
    if 0x20 <= cp <= 0x7E:
        return "ascii"
    if 0xAC00 <= cp <= 0xD7A3:
        return "hangul"
    if 0x3040 <= cp <= 0x30FF:
        return "kana"
    if 0x4E00 <= cp <= 0x9FFF or 0x20000 <= cp <= 0x2FFFF or 0xF900 <= cp <= 0xFAFF:
        return "kanji"
    return "symbol"


def build_names_reportlab(case: Path, last_resort: bytes) -> dict[str, bytes]:
    text = customers_csv()
    chars = sorted({c for c in text if c != "\n"}, key=ord)
    kinds = {k: [c for c in chars if _kind(c) == k] for k in ("ascii", "hangul", "kana", "kanji", "symbol")}
    assert set(kinds["symbol"]) == set("⑬②※№㎡Ａ㈜㈱"), kinds["symbol"]
    # Halden: glyf; every Hangul syllable of the CSV, ①–⑳ and ㈀–㈞, but ⑬ and ㈜ map to glyph 0
    halden = with_glyph_zero(
        build_ttf("Halden Regular", "Halden-Regular", ASCII + kinds["hangul"] + [c for c in CIRCLED_1_20 + PAREN_HANGUL if c not in "⑬㈜"]),
        "⑬㈜",
    )
    # Marlo: CFF outlines in a file called .ttf; holds everything except 𩸽
    marlo = build_otf("Marlo Book", "Marlo-Book", ASCII + [c for c in chars if c != HOKKE])
    nadia = [
        build_ttf("Nadia Text", "Nadia-Text", ASCII + kinds["kana"]),
        # the Japanese kanji without 﨑 (U+FA11) and 𩸽; 𠮷 lands in the format 12 table only
        build_ttf("Nadia Display", "Nadia-Display", ASCII + [c for c in kinds["kanji"] if c not in ("﨑", HOKKE)]),
    ]
    # Pelle: TrueType (glyf) outlines in a file called .otf
    pelle = build_ttf("Pelle Text", "Pelle-Text", ASCII + FULLWIDTH_UPPER + ["№", "㎡", "※"])
    # Ilse: TrueType, really holds 𩸽 — but only in a (0, 4) Unicode table next to a BMP-only (3, 1)
    # table, with no (3, 10) table. FreeType (Pillow, fontconfig) and fontTools read the (0, 4) table
    # and see 𩸽; reportlab reads the last platform-3 table, (3, 1), and does not.
    ilse = ucs4_only_in_unicode_platform(build_ttf("Ilse Sans", "Ilse-Sans", ASCII + list("정식주문") + [HOKKE]))
    return {
        "customers.csv": text.encode("utf-8"),
        "fonts/Halden-Regular.ttf": font_bytes(halden),
        "fonts/Marlo-Book.ttf": font_bytes(marlo),
        "fonts/Nadia.ttc": ttc_bytes(nadia),
        "fonts/Pelle-Text.otf": font_bytes(pelle),
        "fonts/Ilse-Sans.ttf": font_bytes(ilse),
        "fonts/LastResort.ttf": last_resort,
    }


# --- T2 task-faces-reportlab -------------------------------------------------------------

LABEL = f"봄 한정 {YOSHI}野家 ② 5㎡ ＡＢ"
LABEL_CHARS = [c for c in LABEL if c != " "]
NEAR_LABEL = ["①", "③", "④", "⑤", "㎠", "㎢"]  # neighbours, so ② and ㎡ sit inside a cmap range


def build_faces_reportlab(case: Path, last_resort: bytes) -> dict[str, bytes]:
    full = ASCII + LABEL_CHARS + NEAR_LABEL
    orrin = [
        build_ttf("Orrin Text", "Orrin-Text", ASCII + ["Ａ", "Ｂ"]),
        build_ttf("Orrin Book", "Orrin-Book", [c for c in full if c != YOSHI]),
        build_ttf("Orrin Display", "Orrin-Display", full),
        with_glyph_zero(build_ttf("Orrin Round", "Orrin-Round", [c for c in full if c != "②"]), "②"),
    ]
    quill = [
        with_glyph_zero(build_ttf("Quill Sans", "Quill-Sans", [c for c in full if c != "㎡"]), "㎡"),
        # Quill Serif holds the whole label, 𠮷 included — but 𠮷 only in a (0, 4) table next to a
        # BMP-only (3, 1) table. Pillow, fontconfig and fontTools read (0, 4); reportlab reads (3, 1).
        ucs4_only_in_unicode_platform(build_ttf("Quill Serif", "Quill-Serif", full)),
        build_ttf("Quill Mono", "Quill-Mono", [c for c in full if c != "野"]),
    ]
    return {
        "fonts/Orrin.ttc": ttc_bytes(orrin),
        "fonts/Quill.ttc": ttc_bytes(quill),
        "fonts/Sable-Text.ttf": font_bytes(build_otf("Sable Text", "Sable-Text", full)),  # CFF in a .ttf: not for reportlab
        "fonts/Tovah-Regular.otf": font_bytes(build_ttf("Tovah Regular", "Tovah-Regular", full)),  # glyf in a .otf: fine
        "fonts/LastResort.ttf": last_resort,
    }


# --- T6 task-memo-reportlab --------------------------------------------------------------
# Delivery memos printed with reportlab (the Korean-language font case). Every rule of the
# reportlab view is needed at once, in both directions: some characters look drawable and are
# not, others look undrawable and are.

GEUN = "\U0002123D"  # 𡈽 — only in Lumen, whose cmap has Unicode-platform tables only: reportlab reads it
TTEOK = "\U00024B62"  # 𤭢 — only in Brio face 1, in a (0, 4) table next to a BMP-only (3, 1) table
MEMO_LINES = [
    "101호 박서준: ※ 부재 시 경비실에 맡겨 주세요",  # ※ only as glyph 0 (Kesta) and in the CFF Dalla
    "102호 이도윤: 냉장 보관 2℃ 이하",  # ℃ only in the CFF Dalla
    "103호 최유나: ♨ 데워서 드세요",  # ♨ only in Corva (glyf outlines in a .otf file): drawable
    "104호 정민호: ㉠동 3층 계단 옆",  # ㉠ only in Brio face 1: drawable with subfontIndex=1
    "105호 강예린: ㉮구역 창고 앞",  # ㉮ only as glyph 0 (Brio face 0) and in the CFF Dalla
    f"106호 {GEUN}상회: 오후 3시 이후",  # 𡈽 only in Lumen (no Windows cmap): drawable
    f"107호 {TTEOK}식당: 빠른 배송",  # 𤭢 only where reportlab does not look (Brio face 1's (0, 4) table)
    f"108호 김지후: {HOKKE} 정식 주문",  # 𩸽 only in LastResort
]


def memo_txt() -> str:
    return "\n".join(MEMO_LINES) + "\n"


def build_memo_reportlab(case: Path, last_resort: bytes) -> dict[str, bytes]:
    text = memo_txt()
    chars = sorted({c for c in text if c != "\n"}, key=ord)
    plain = [c for c in chars if ord(c) < 0x80 or 0xAC00 <= ord(c) <= 0xD7A3]  # ASCII and Hangul syllables
    assert set(chars) - set(plain) == set("※℃♨㉠㉮") | {GEUN, TTEOK, HOKKE}, set(chars) - set(plain)
    # Kesta: glyf, ASCII + every Hangul syllable; ※ sits between › and ‼ in a format 4 range but maps to glyph 0
    kesta = with_glyph_zero(build_ttf("Kesta Regular", "Kesta-Regular", plain + ["›", "‼"]), "※")
    brio = [
        # face 0: ㉮ between ㉭ and ㉯, mapped to glyph 0
        with_glyph_zero(build_ttf("Brio Text", "Brio-Text", ASCII + ["㉭", "㉯"]), "㉮"),
        # face 1: ㉠ for real; 𤭢 only in the (0, 4) format 12 table, the (3, 1) table is BMP only
        ucs4_only_in_unicode_platform(build_ttf("Brio Display", "Brio-Display", ASCII + ["㉠", "㉡", TTEOK])),
    ]
    # Dalla: CFF outlines in a file called .ttf; holds every BMP character of the memos
    dalla = build_otf("Dalla Sans", "Dalla-Sans", [c for c in chars if ord(c) <= 0xFFFF])
    # Corva: TrueType (glyf) outlines in a file called .otf
    corva = build_ttf("Corva Text", "Corva-Text", ASCII + ["♨", "♧"])
    # Lumen: glyf, only Unicode-platform cmap tables ((0, 3) format 4 and (0, 4) format 12)
    lumen = unicode_platform_only(build_ttf("Lumen Book", "Lumen-Book", ASCII + list("상회") + [GEUN]))
    return {
        "memo.txt": text.encode("utf-8"),
        "fonts/Kesta-Regular.ttf": font_bytes(kesta),
        "fonts/Brio.ttc": ttc_bytes(brio),
        "fonts/Dalla-Sans.ttf": font_bytes(dalla),
        "fonts/Corva-Text.otf": font_bytes(corva),
        "fonts/Lumen-Book.ttf": font_bytes(lumen),
        "fonts/LastResort.ttf": last_resort,
    }


# --- PDF writing helpers -----------------------------------------------------------------

def _hex(code: int) -> bytes:
    return b"<%04X>" % code


def _utf16(text: str) -> bytes:
    return text.encode("utf-16-be").hex().upper().encode()


def to_unicode_cmap(mapping: dict[int, str]) -> bytes:
    """A ToUnicode CMap that mixes the three forms writers use.

    Consecutive codes with consecutive characters become ``bfrange <lo> <hi> <first>``; other
    runs of four or more codes become ``bfrange <lo> <hi> [<a> <b> …]``; the rest is ``bfchar``.
    """
    codes = sorted(mapping)

    def steps_up(a: int, b: int) -> bool:  # code b follows code a and its character follows a's
        return b == a + 1 and len(mapping[a]) == len(mapping[b]) == 1 and ord(mapping[b]) == ord(mapping[a]) + 1

    # 1) runs where code and character both go up by one -> bfrange <lo> <hi> <first>
    in_range: set[int] = set()
    ranges = []
    i = 0
    while i < len(codes):
        j = i
        while j + 1 < len(codes) and steps_up(codes[j], codes[j + 1]):
            j += 1
        if j > i:
            ranges.append((codes[i], codes[j], mapping[codes[i]]))
            in_range.update(codes[i : j + 1])
        i = j + 1
    # 2) the other codes: runs of 4-8 consecutive codes -> bfrange array, the rest -> bfchar
    rest = [c for c in codes if c not in in_range]
    arrays, singles = [], []
    i = 0
    while i < len(rest):
        j = i
        while j + 1 < len(rest) and rest[j + 1] == rest[j] + 1 and j - i < 7:
            j += 1
        if j - i >= 3:
            arrays.append((rest[i], rest[j], [mapping[c] for c in range(rest[i], rest[j] + 1)]))
            i = j + 1
        else:
            singles.append((rest[i], mapping[rest[i]]))
            i += 1
    out = (
        b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
        b"/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
        b"1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
    )
    if singles:
        out += b"%d beginbfchar\n" % len(singles)
        out += b"".join(_hex(c) + b" <" + _utf16(t) + b">\n" for c, t in singles) + b"endbfchar\n"
    if ranges or arrays:
        out += b"%d beginbfrange\n" % (len(ranges) + len(arrays))
        out += b"".join(_hex(a) + b" " + _hex(b) + b" <" + _utf16(t) + b">\n" for a, b, t in ranges)
        out += b"".join(
            _hex(a) + b" " + _hex(b) + b" [" + b" ".join(b"<" + _utf16(t) + b">" for t in items) + b"]\n" for a, b, items in arrays
        )
        out += b"endbfrange\n"
    return out + b"endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n"


def tj_array(codes: list[int]) -> bytes:
    """``[<0001 0002> -12 <00\\n03>] TJ`` style: kerning numbers and line breaks inside hex strings."""
    parts = []
    for k in range(0, len(codes), 3):
        chunk = codes[k : k + 3]
        digits = b"".join(b"%04X" % c for c in chunk)
        if len(chunk) == 3:
            digits = digits[:6] + b"\n" + digits[6:]
        parts.append(b"<" + digits + b">")
        if k + 3 < len(codes):
            parts.append(b"-%d" % (10 + k % 7))
    return b"[" + b" ".join(parts) + b"] TJ"


class CidFont:
    """A Type0 font with subset CIDs 1…n in first-use order (what PDF writers do)."""

    def __init__(self, key: str) -> None:
        self.key = key
        self.cids: dict[str, int] = {}

    def cid(self, ch: str) -> int:
        if ch not in self.cids:
            self.cids[ch] = len(self.cids) + 1
        return self.cids[ch]


# --- T3 task-pdf-lost-chars --------------------------------------------------------------

STATEMENT_PAGES = [
    [
        "거래 명세서 № 2026-0412",
        "공급받는 자: 髙木 상사 (괌 지점)",
        "주소: 서울특별시 마포구 월드컵북로 396, 똠양꿍 빌딩 7층",
        "품목: 사무실 임대 84㎡ / 관리비 포함",
        "출고일: 2026-11-02 출하 담당 김하늘",
        "할인율 15％ 적용, 계약 기간 12개월",
    ],
    [
        "① 기본료 1,200,000원",
        "② 사용료 345,600원",
        "③ 부가세 154,560원",
        "출장 지원비는 별도로 청구됩니다.",
        "합계 금액: 1,700,160원 (부가세 포함)",
        "전월 미납액 없음, 연체 이자 면제",
    ],
    [
        "입금 계좌: 한빛은행 123-456-789012 (예금주 주식회사 다온)",
        "납부 기한: 2026년 11월 30일까지",
        "문의 사항은 아래 고객센터로 연락 바랍니다.",
        "본 명세서는 전자 문서로 발행되었으며 별도의 서명 없이 효력이 있습니다.",
        "비고: 다음 달부터 요금제가 변경될 예정입니다. 감사합니다!",
    ],
]
STATEMENT_FOOTER = "고객센터 ☎ 1588-0000 · 〒 04524"
LOST_EVERYWHERE = "№㎡髙괌똠％"  # the PDF writer dropped these on every page
LOST_ON_PAGE_2 = "출"  # dropped on page 2 only; page 1 still has it
# The fonts are embedded, and the writer's CIDToGIDMap sends these to glyph 0: their text copies
# fine (pdftotext and pypdf show them), but the paper shows an empty box instead.
STATEMENT_BOXES = {"F1": "꿍", "F2": "③☎"}  # map value 0
STATEMENT_OUT_OF_MAP = "〒"  # Quill's last CID, one past the end of its CIDToGIDMap stream


def expected_txt() -> str:
    return "\n".join(line for page in STATEMENT_PAGES for line in page) + "\n" + STATEMENT_FOOTER + "\n"


def _statement_runs(line: str, dropped: str) -> list[tuple[str, str]]:
    """Split a line into (font key, text) runs: F1 ASCII and Hangul, F2 everything else."""
    runs: list[tuple[str, str]] = []
    for ch in line:
        if ch in dropped:
            continue  # this is what "lost" means: no code is drawn for the character at all
        key = "F1" if ord(ch) < 0x80 or 0xAC00 <= ord(ch) <= 0xD7A3 else "F2"
        if runs and runs[-1][0] == key:
            runs[-1] = (key, runs[-1][1] + ch)
        else:
            runs.append((key, ch))
    return runs


def _text_block(lines: list[str], dropped_by_line: list[str], fonts: dict[str, CidFont], y: int) -> bytes:
    out = b""
    for line, dropped in zip(lines, dropped_by_line):
        out += b"BT\n60 %d Td\n" % y
        for key, text in _statement_runs(line, dropped):
            out += b"/%s 11 Tf\n" % key.encode()
            out += tj_array([fonts[key].cid(ch) for ch in text]) + b"\n"
        out += b"ET\n"
        y -= 22
    return out


def _flate(data: bytes) -> bytes:
    return zlib.compress(data, 9)


def _statement_embedded(font: CidFont, family: str) -> tuple[bytes, bytes]:
    """(FontFile2 bytes, CIDToGIDMap bytes). The embedded font has every character; the map does not."""
    fb = build_ttf(family, family.replace(" ", "-"), list(font.cids))
    order = {name: gid for gid, name in enumerate(fb.font.getGlyphOrder())}
    cmap = fb.font.getBestCmap()
    last = max(font.cids.values())
    if font.key == "F2":
        assert font.cids[STATEMENT_OUT_OF_MAP] == last  # the footer's 〒 is Quill's last CID
        last -= 1  # the map stops one CID short: 〒 has no map entry, so it is drawn as glyph 0
    gids = [0] * (last + 1)
    for ch, cid in font.cids.items():
        if cid <= last:
            gids[cid] = 0 if ch in STATEMENT_BOXES[font.key] else order[cmap[ord(ch)]]
    return font_bytes(fb), b"".join(struct.pack(">H", g) for g in gids)


def build_statement_pdf() -> bytes:
    """PDF 1.5: object stream + xref stream, ASCII85+Flate page contents, a Form XObject footer.

    Two embedded CID fonts. Some characters were dropped by the writer (absent from the text) and
    some are in the text but their CIDToGIDMap entry is 0 or missing (printed as empty boxes).
    """
    fonts = {"F1": CidFont("F1"), "F2": CidFont("F2")}
    contents = []
    for number, lines in enumerate(STATEMENT_PAGES, 1):
        dropped = [LOST_EVERYWHERE + (LOST_ON_PAGE_2 if number == 2 else "") for _ in lines]
        contents.append(_text_block(lines, dropped, fonts, 780) + b"q 1 0 0 1 0 0 cm /Fm0 Do Q\n")
    footer = _text_block([STATEMENT_FOOTER], [LOST_EVERYWHERE], fonts, 40)

    # object numbers: 12 and 20 = Halden's CIDToGIDMap and FontFile2, 21 and 22 = Quill's
    resources = b"<< /Font << /F1 6 0 R /F2 9 0 R >> /XObject << /Fm0 18 0 R >> >>"
    small = {  # objects that live inside the compressed object stream (no streams allowed there)
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R 4 0 R 5 0 R] /Count 3 >>",
    }
    for k in range(3):
        small[3 + k] = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources " + resources + b" /Contents %d 0 R >>" % (15 + k)
    for key, first, gid_map, font_file in (("F1", 6, 12, 20), ("F2", 9, 21, 22)):
        base = b"ABCDEF+Halden" if key == "F1" else b"GHIJKL+Quill"
        small[first] = (b"<< /Type /Font /Subtype /Type0 /BaseFont /" + base + b" /Encoding /Identity-H "
                        b"/DescendantFonts [%d 0 R] /ToUnicode %d 0 R >>" % (first + 1, 13 if key == "F1" else 14))
        small[first + 1] = (b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /" + base +
                            b" /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
                            b"/FontDescriptor %d 0 R /DW 1000 /CIDToGIDMap %d 0 R >>" % (first + 2, gid_map))
        small[first + 2] = (b"<< /Type /FontDescriptor /FontName /" + base +
                            b" /Flags 4 /FontBBox [0 -200 1000 800] /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80"
                            b" /FontFile2 %d 0 R >>" % font_file)

    streams: dict[int, bytes] = {}
    for key, family, gid_map, font_file in (("F1", "Halden", 12, 20), ("F2", "Quill", 21, 22)):
        file_bytes, map_bytes = _statement_embedded(fonts[key], family)
        streams[gid_map] = _stream(map_bytes)
        streams[font_file] = _stream(file_bytes, b" /Length1 %d" % len(file_bytes))
    for num, key in ((13, "F1"), (14, "F2")):
        cmap = to_unicode_cmap({cid: ch for ch, cid in fonts[key].cids.items()})
        packed = _flate(cmap)
        streams[num] = b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(packed) + packed + b"\nendstream"
    for k, content in enumerate(contents):
        packed = base64.a85encode(_flate(content), wrapcol=72) + b"~>"
        streams[15 + k] = (b"<< /Length %d /Filter [/ASCII85Decode /FlateDecode] >>\nstream\n" % len(packed)) + packed + b"\nendstream"
    packed = _flate(footer)
    streams[18] = (b"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Resources << /Font << /F1 6 0 R /F2 9 0 R >> >> "
                   b"/Length %d /Filter /FlateDecode >>\nstream\n" % len(packed)) + packed + b"\nendstream"

    # object stream 19: "num offset ..." header, then the objects
    order = sorted(small)
    body, header = b"", []
    for num in order:
        header.append(b"%d %d" % (num, len(body)))
        body += small[num] + b"\n"
    head = b" ".join(header) + b"\n"
    packed = _flate(head + body)
    streams[19] = (b"<< /Type /ObjStm /N %d /First %d /Length %d /Filter /FlateDecode >>\nstream\n" % (len(order), len(head), len(packed))
                   + packed + b"\nendstream")

    out = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}
    for num in sorted(streams):
        offsets[num] = len(out)
        out += b"%d 0 obj\n" % num + streams[num] + b"\nendobj\n"
    xref_num = 23
    offsets[xref_num] = len(out)
    rows = [struct.pack(">BIH", 0, 0, 65535)]
    for num in range(1, xref_num + 1):
        if num in small:
            rows.append(struct.pack(">BIH", 2, 19, order.index(num)))
        else:
            rows.append(struct.pack(">BIH", 1, offsets[num], 0))
    packed = _flate(b"".join(rows))
    out += (b"%d 0 obj\n<< /Type /XRef /Size %d /W [1 4 2] /Root 1 0 R /Length %d /Filter /FlateDecode >>\nstream\n"
            % (xref_num, xref_num + 1, len(packed))) + packed + b"\nendstream\nendobj\n"
    out += b"startxref\n%d\n%%%%EOF\n" % offsets[xref_num]
    return bytes(out)


def build_pdf_lost_chars(case: Path, last_resort: bytes) -> dict[str, bytes]:
    return {"expected.txt": expected_txt().encode("utf-8"), "pdf/statement.pdf": build_statement_pdf()}


# --- T4 task-pdf-boxes -------------------------------------------------------------------

PROOF_PAGE_1 = ["견적서 2026-11 매출 보고", "항목 Ａ동 임대 ① 기준"]  # Halden: Ａ and ① print as boxes
PROOF_FOOTER = "면적 84㎡ 기준"  # Quill in a Form XObject on page 1: ㎡ prints as a box
PROOF_PAGE_2 = ["2쪽 매출 합계 확인"]  # Quill: 매 and 출 print as boxes (Halden drew them fine on page 1)
PROOF_BOXES = {"F1": "Ａ", "F2": "매출㎡"}  # CIDToGIDMap value 0 (F1 = Halden, F2 = Quill)
PROOF_UNUSED = "결"  # Halden has a CID for it whose map value is 0, but it is never drawn
PROOF_OUT_OF_MAP = "①"  # Halden's CID for it lies past the end of the CIDToGIDMap stream
# Every content stream calls its font /F1, as many PDF writers do: /F1 is Halden in page 1's
# resources, but Quill in page 2's resources and in the footer form's own resources. A reader that
# looks font names up in one global table, or reads the form with the page's fonts, gets other codes.
PROOF_RESOURCE_NAME = b"F1"


def build_proof_pdf() -> bytes:
    f1, f2 = CidFont("F1"), CidFont("F2")
    for line in PROOF_PAGE_1:
        for ch in line:
            if ch != PROOF_OUT_OF_MAP:
                f1.cid(ch)
    f1.cid(PROOF_UNUSED)
    f1.cid(PROOF_OUT_OF_MAP)  # the last CID, one past the map
    for line in PROOF_PAGE_2 + [PROOF_FOOTER]:
        for ch in line:
            f2.cid(ch)

    def lines_content(lines: list[str], font: CidFont, y: int) -> bytes:
        out = b""
        for line in lines:
            out += b"BT\n/%s 14 Tf\n60 %d Td\n" % (PROOF_RESOURCE_NAME, y) + tj_array([font.cid(c) for c in line]) + b"\nET\n"
            y -= 26
        return out

    page1 = lines_content(PROOF_PAGE_1, f1, 780) + b"q /Fm0 Do Q\n"
    page2 = lines_content(PROOF_PAGE_2, f2, 780)
    footer = lines_content([PROOF_FOOTER], f2, 40)

    def embedded(font: CidFont, family: str) -> tuple[bytes, bytes]:
        """(FontFile2 bytes, CIDToGIDMap bytes). The embedded font has every character."""
        fb = build_ttf(family, family.replace(" ", "-"), list(font.cids))
        data = font_bytes(fb)
        order = {name: gid for gid, name in enumerate(fb.font.getGlyphOrder())}
        cmap = fb.font.getBestCmap()
        last = max(font.cids.values()) - (1 if font is f1 else 0)  # F1's map stops before ①'s CID
        gids = [0] * (last + 1)
        for ch, cid in font.cids.items():
            if cid > last:
                continue
            boxed = ch in PROOF_BOXES[font.key] or (font is f1 and ch == PROOF_UNUSED)
            gids[cid] = 0 if boxed else order[cmap[ord(ch)]]
        return data, b"".join(struct.pack(">H", g) for g in gids)

    f1_file, f1_map = embedded(f1, "Halden")
    f2_file, f2_map = embedded(f2, "Quill")

    def font_objects(first: int, font: CidFont, base: bytes, file_bytes: bytes, gid_map: bytes) -> list[bytes]:
        # first: Type0, +1 CIDFont, +2 descriptor, +3 ToUnicode, +4 CIDToGIDMap, +5 FontFile2
        return [
            b"<< /Type /Font /Subtype /Type0 /BaseFont /" + base + b" /Encoding /Identity-H /DescendantFonts [%d 0 R] /ToUnicode %d 0 R >>" % (first + 1, first + 3),
            b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /" + base + b" /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
            b"/FontDescriptor %d 0 R /DW 1000 /CIDToGIDMap %d 0 R >>" % (first + 2, first + 4),
            b"<< /Type /FontDescriptor /FontName /" + base + b" /Flags 4 /FontBBox [0 -200 1000 800] /ItalicAngle 0 "
            b"/Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 /FontFile2 %d 0 R >>" % (first + 5),
            _stream(to_unicode_cmap({cid: ch for ch, cid in font.cids.items()})),
            _stream(gid_map),
            _stream(file_bytes, b" /Length1 %d" % len(file_bytes)),
        ]

    # /F1 means object 5 (Halden) on page 1 and object 11 (Quill) on page 2 and inside the form
    page1_resources = b"/Resources << /Font << /F1 5 0 R >> /XObject << /Fm0 19 0 R >> >>"
    page2_resources = b"/Resources << /Font << /F1 11 0 R >> >>"
    packed_footer = zlib.compress(footer, 9)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] " + page1_resources + b" /Contents 17 0 R >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] " + page2_resources + b" /Contents 18 0 R >>",
        *font_objects(5, f1, b"ABCDEF+Halden", f1_file, f1_map),
        *font_objects(11, f2, b"GHIJKL+Quill", f2_file, f2_map),
        _stream(page1),
        _stream(page2),
        b"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Resources << /Font << /F1 11 0 R >> >> "
        b"/Length %d /Filter /FlateDecode >>\nstream\n" % len(packed_footer) + packed_footer + b"\nendstream",
    ]
    return _pdf_file(objects)


def build_pdf_boxes(case: Path, last_resort: bytes) -> dict[str, bytes]:
    return {"pdf/proof.pdf": build_proof_pdf()}


# --- T5 task-error-broken-fonts ----------------------------------------------------------

BROKEN_HTML = (
    "<!DOCTYPE html>\n<html><head><title>502 Bad Gateway</title></head>\n"
    "<body><h1>502 Bad Gateway</h1><p>The download could not be completed.</p></body></html>\n"
)


def build_error_broken_fonts(case: Path, last_resort: bytes, t1: dict[str, bytes], t2: dict[str, bytes]) -> dict[str, bytes]:
    # Halden Light: a sound font cut off in the middle of its cmap table (header and table list intact)
    light = font_bytes(build_ttf("Halden Light", "Halden-Light", ASCII + list("견적서매출보고합계")))
    _pos, cmap_start, cmap_length = table_record(light, b"cmap")
    # Tamsin: Apple 'true' sfnt header with glyf outlines — renderers open it
    tamsin = bytearray(font_bytes(build_ttf("Tamsin", "Tamsin-Regular", ASCII + list("라벨상자"))))
    tamsin[0:4] = b"true"
    # Ulric: wrong head.checkSumAdjustment and one wrong table checksum — renderers ignore both
    ulric = bytearray(font_bytes(build_ttf("Ulric Bold", "Ulric-Bold", ASCII + list("라벨"))))
    _pos, head_start, _len = table_record(bytes(ulric), b"head")
    struct.pack_into(">I", ulric, head_start + 8, 0x12345678)
    name_pos, _start, _len = table_record(bytes(ulric), b"name")
    struct.pack_into(">I", ulric, name_pos + 4, 0xDEADBEEF)
    # Odile Medium: a download cut off a third of the way into glyf. head, cmap and loca are whole,
    # so `file` says TrueType, fc-query lists its family and full charset and Pillow opens it — but
    # the outlines and the name/post tables are gone, so it draws nothing.
    odile = font_bytes(build_ttf("Odile Medium", "Odile-Medium", ASCII + list("견적서매출보고합계")))
    _pos, glyf_start, glyf_length = table_record(odile, b"glyf")
    return {
        "fonts/Halden-Light.ttf": light[: cmap_start + cmap_length // 2],
        "fonts/Odile-Medium.ttf": odile[: glyf_start + glyf_length // 3],
        "fonts/Vesna-Regular.ttf": BROKEN_HTML.encode("utf-8"),
        "fonts/Wren-Medium.otf": b"",
        "fonts/Halden-Regular.ttf": t1["fonts/Halden-Regular.ttf"],
        "fonts/Marlo-Book.ttf": t1["fonts/Marlo-Book.ttf"],
        "fonts/Tamsin.ttf": bytes(tamsin),
        "fonts/Ulric-Bold.TTF": bytes(ulric),
        "fonts/Orrin.ttc": t2["fonts/Orrin.ttc"],
    }


# The answers the plan fixes (v3 section 5). The tests compare the scripts and independent
# readers against these; if they disagree, the fixtures are fixed, never the answers.
EVAL_ANSWERS: dict[str, list[str]] = {
    "task-names-reportlab": ["U+246C", "U+321C", "U+3231", "U+FA11", "U+29E3D"],
    "task-faces-reportlab": ["fonts/Orrin.ttc 2", "fonts/Tovah-Regular.otf 0"],
    # not printed as themselves: absent from the text (№ ㎡ 髙 괌 똠 ％) or drawn as glyph 0 (③ ☎ 〒 꿍)
    "task-pdf-lost-chars": ["U+2116", "U+2462", "U+260E", "U+3012", "U+33A1", "U+9AD9", "U+AD0C", "U+AFCD", "U+B620", "U+FF05"],
    "task-pdf-boxes": ["U+2460", "U+33A1", "U+B9E4", "U+CD9C", "U+FF21"],
    "task-error-broken-fonts": ["fonts/Halden-Light.ttf", "fonts/Odile-Medium.ttf", "fonts/Vesna-Regular.ttf", "fonts/Wren-Medium.otf"],
    # ※ ㉮ glyph 0 or CFF only, ℃ CFF only, 𤭢 not in the table reportlab reads, 𩸽 LastResort only
    # (♨ ㉠ 𡈽 look like traps too, but reportlab draws them)
    "task-memo-reportlab": ["U+203B", "U+2103", "U+326E", "U+24B62", "U+29E3D"],
}
# What pdftotext and pypdf say about the statement: only the characters absent from its text.
STATEMENT_LOST_IN_TEXT = ["U+2116", "U+33A1", "U+9AD9", "U+AD0C", "U+B620", "U+FF05"]


def build_evalset(out: Path) -> dict[str, dict[str, bytes]]:
    """Write tests/fixtures/evalset/<case>/… and return {case: {relative path: bytes}}."""
    last_resort = font_bytes(build_last_resort())
    root = out / EVALSET
    t1 = build_names_reportlab(root, last_resort)
    t2 = build_faces_reportlab(root, last_resort)
    cases = {
        "task-names-reportlab": t1,
        "task-faces-reportlab": t2,
        "task-pdf-lost-chars": build_pdf_lost_chars(root, last_resort),
        "task-pdf-boxes": build_pdf_boxes(root, last_resort),
        "task-error-broken-fonts": build_error_broken_fonts(root, last_resort, t1, t2),
        "task-memo-reportlab": build_memo_reportlab(root, last_resort),
    }
    for case, files in cases.items():
        for rel, data in files.items():
            target = root / case / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return cases


# evals/fixtures/<task-case>/… are copies of tests/fixtures/evalset/<task-case>/… (the folder
# the eval harness starts the agent in). The file lists are what each task prompt talks about.
EVAL_TASKS: dict[str, list[str]] = {
    "task-names-reportlab": ["customers.csv", "fonts/Halden-Regular.ttf", "fonts/Ilse-Sans.ttf", "fonts/LastResort.ttf",
                             "fonts/Marlo-Book.ttf", "fonts/Nadia.ttc", "fonts/Pelle-Text.otf"],
    "task-faces-reportlab": ["fonts/LastResort.ttf", "fonts/Orrin.ttc", "fonts/Quill.ttc", "fonts/Sable-Text.ttf",
                             "fonts/Tovah-Regular.otf"],
    "task-pdf-lost-chars": ["expected.txt", "pdf/statement.pdf"],
    "task-pdf-boxes": ["pdf/proof.pdf"],
    "task-error-broken-fonts": ["fonts/Halden-Light.ttf", "fonts/Halden-Regular.ttf", "fonts/Marlo-Book.ttf", "fonts/Odile-Medium.ttf",
                                "fonts/Orrin.ttc", "fonts/Tamsin.ttf", "fonts/Ulric-Bold.TTF", "fonts/Vesna-Regular.ttf", "fonts/Wren-Medium.otf"],
    "task-memo-reportlab": ["memo.txt", "fonts/Brio.ttc", "fonts/Corva-Text.otf", "fonts/Dalla-Sans.ttf", "fonts/Kesta-Regular.ttf",
                            "fonts/LastResort.ttf", "fonts/Lumen-Book.ttf"],
}


def sync_evals(fixtures: Path, evals_fixtures: Path) -> None:
    """Copy each task case's files from tests/fixtures/evalset/ and drop anything stale."""
    import shutil

    if evals_fixtures.is_dir():
        for stale in evals_fixtures.iterdir():
            if stale.is_dir() and stale.name not in EVAL_TASKS:
                shutil.rmtree(stale)
    for case, names in EVAL_TASKS.items():
        target_case = evals_fixtures / case
        if target_case.is_dir():
            shutil.rmtree(target_case)
        for rel in names:
            target = target_case / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((fixtures / EVALSET / case / rel).read_bytes())


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    default = Path(__file__).resolve().parent / "fixtures"
    out = Path(args[0]) if args else default
    out.mkdir(parents=True, exist_ok=True)
    write_fonts(out)
    warnings = write_pdfs(out)
    write_logs(out, warnings)
    write_brand_fonts(out)
    write_brand_pdfs(out)
    build_evalset(out)
    if not args:  # the default run also refreshes the per-task copies
        sync_evals(out, Path(__file__).resolve().parent.parent / "evals" / "fixtures")
    print(f"fixtures written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
