"""Standard-library reader for the parts of TrueType/OpenType files that tofucheck needs.

It reads the table directory, the best Unicode ``cmap`` subtable, the ``name`` records and
which outline/colour tables exist. No third-party package is needed, so the font scripts run with a
bare ``python3``. Any malformed input raises ``SfntError``.
"""

from __future__ import annotations

import struct
from typing import Any, Sequence

_MAGICS = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1")
# (platform, encoding) pairs in the order fontTools' getBestCmap() prefers them.
_CMAP_PREFERENCE = ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0))
_MAX_FACES = 1024


class SfntError(Exception):
    """The bytes are not a readable font."""


def _tables(data: bytes, offset: int) -> dict[str, tuple[int, int]]:
    if data[offset : offset + 4] not in _MAGICS:
        raise SfntError("not an sfnt font (bad header)")
    (count,) = struct.unpack_from(">H", data, offset + 4)
    out: dict[str, tuple[int, int]] = {}
    for i in range(count):
        tag, _crc, start, length = struct.unpack_from(">4sIII", data, offset + 12 + 16 * i)
        if start + length > len(data) + 3:
            raise SfntError(f"table '{tag.decode('latin-1').strip()}' lies outside the file (truncated?)")
        out[tag.decode("latin-1")] = (start, length)
    return out


def _merge(ranges: list[list[int]]) -> list[list[int]]:
    out: list[list[int]] = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _format4(data: bytes, base: int) -> list[list[int]]:
    (seg_x2,) = struct.unpack_from(">H", data, base + 6)
    seg = seg_x2 // 2
    ends = struct.unpack_from(f">{seg}H", data, base + 14)
    starts = struct.unpack_from(f">{seg}H", data, base + 16 + seg_x2)
    deltas = struct.unpack_from(f">{seg}h", data, base + 16 + 2 * seg_x2)
    ro_pos = base + 16 + 3 * seg_x2
    offsets = struct.unpack_from(f">{seg}H", data, ro_pos)
    out: list[list[int]] = []
    for i in range(seg):
        first, last = starts[i], ends[i]
        if first > last or (first == 0xFFFF):
            continue
        for code in range(first, last + 1):
            if offsets[i] == 0:
                gid = (code + deltas[i]) & 0xFFFF
            else:
                pos = ro_pos + 2 * i + offsets[i] + 2 * (code - first)
                if pos + 2 > len(data):
                    continue
                (gid,) = struct.unpack_from(">H", data, pos)
                if gid:
                    gid = (gid + deltas[i]) & 0xFFFF
            if gid:
                out.append([code, code])
    return _merge(out)


def _format12_13(data: bytes, base: int) -> list[list[int]]:
    (groups,) = struct.unpack_from(">I", data, base + 12)
    out: list[list[int]] = []
    for i in range(groups):
        first, last, gid = struct.unpack_from(">III", data, base + 16 + 12 * i)
        if last < first or last > 0x10FFFF:
            raise SfntError("cmap group out of range")
        if gid == 0:  # a group starting at glyph 0 maps its first code to .notdef
            first += 1
        if first <= last:
            out.append([first, last])
    return _merge(out)


def _format6(data: bytes, base: int) -> list[list[int]]:
    first, count = struct.unpack_from(">HH", data, base + 6)
    gids = struct.unpack_from(f">{count}H", data, base + 10)
    return _merge([[first + i, first + i] for i, g in enumerate(gids) if g])


def _format10(data: bytes, base: int) -> list[list[int]]:
    first, count = struct.unpack_from(">II", data, base + 12)
    gids = struct.unpack_from(f">{count}H", data, base + 20)
    return _merge([[first + i, first + i] for i, g in enumerate(gids) if g])


def _format0(data: bytes, base: int) -> list[list[int]]:
    gids = data[base + 6 : base + 262]
    return _merge([[i, i] for i, g in enumerate(gids) if g])


def best_cmap_ranges(data: bytes, tables: dict[str, tuple[int, int]]) -> list[list[int]]:
    """Sorted [start, end] code point ranges of the best Unicode cmap subtable (empty if none)."""
    if "cmap" not in tables:
        return []
    start, _length = tables["cmap"]
    _version, count = struct.unpack_from(">HH", data, start)
    subtables = {}
    for i in range(count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, start + 4 + 8 * i)
        subtables.setdefault((platform, encoding), start + offset)
    for key in _CMAP_PREFERENCE:
        if key not in subtables:
            continue
        ranges = _subtable_ranges(data, subtables[key])
        if ranges is not None:
            return ranges
    return []


def _subtable_ranges(data: bytes, base: int) -> list[list[int]] | None:
    """Ranges of one cmap subtable, or None for a format this reader does not know."""
    (fmt,) = struct.unpack_from(">H", data, base)
    readers = {0: _format0, 4: _format4, 6: _format6, 10: _format10, 12: _format12_13, 13: _format12_13}
    return readers[fmt](data, base) if fmt in readers else None


def reportlab_cmap_ranges(data: bytes, tables: dict[str, tuple[int, int]]) -> list[list[int]]:
    """Ranges of the one cmap subtable reportlab reads (reportlab 5.1 pdfbase/ttfonts.py).

    reportlab does not pick the best Unicode subtable as FreeType (Pillow, matplotlib) and fontTools
    do. It walks the subtable records in file order and keeps the last one that is platform 3 (any
    encoding), platform 0 (not encoding 5) or (1, 1); (1, 0) only if none of those came before.
    Records are sorted by platform, so a font with a full (0, 4) table and a BMP-only (3, 1) table
    but no (3, 10) table gives reportlab the BMP-only table: characters above U+FFFF are then missing
    for reportlab although every other renderer draws them.
    """
    if "cmap" not in tables:
        return []
    start, _length = tables["cmap"]
    _version, count = struct.unpack_from(">HH", data, start)
    chosen, kind = None, 0
    for i in range(count):
        platform, encoding, offset = struct.unpack_from(">HHI", data, start + 4 + 8 * i)
        if platform == 3:
            kind, chosen = 1, offset
        elif platform == 1 and encoding == 0 and kind != 1:
            kind, chosen = 2, offset
        elif platform == 1 and encoding == 1:
            kind, chosen = 1, offset
        elif platform == 0 and encoding != 5:
            kind, chosen = 1, offset
    if chosen is None:
        return []
    return _subtable_ranges(data, start + chosen) or []


def _decode(platform: int, raw: bytes) -> str:
    if platform in (0, 3):
        return raw.decode("utf-16-be", "replace")
    return raw.decode("mac_roman", "replace")


def name_records(data: bytes, tables: dict[str, tuple[int, int]]) -> dict[int, str]:
    """name ID to best string (Mac English first, as fontTools does, then Windows English and others)."""
    if "name" not in tables:
        return {}
    start, _length = tables["name"]
    _fmt, count, string_offset = struct.unpack_from(">HHH", data, start)
    best: dict[int, tuple[int, str]] = {}
    for i in range(count):
        platform, _enc, language, name_id, length, offset = struct.unpack_from(">HHHHHH", data, start + 6 + 12 * i)
        raw = data[start + string_offset + offset : start + string_offset + offset + length]
        text = _decode(platform, raw).strip("\x00")
        if not text:
            continue
        rank = 0 if (platform == 1 and language == 0) else 1 if (platform == 3 and language == 0x409) else 2 if platform == 3 else 3 if platform == 0 else 4
        if name_id not in best or rank < best[name_id][0]:
            best[name_id] = (rank, text)
    return {k: v[1] for k, v in best.items()}


def _first(names: dict[int, str], ids: Sequence[int]) -> str:
    return next((names[i] for i in ids if i in names), "")


def read_face(data: bytes, offset: int) -> dict[str, Any]:
    """Facts about one face: names, outline kind, colour tables and cmap ranges."""
    try:
        tables = _tables(data, offset)
        names = name_records(data, tables)
        ranges = best_cmap_ranges(data, tables)
        reportlab_ranges = reportlab_cmap_ranges(data, tables)
    except (struct.error, IndexError, ValueError, OverflowError) as exc:
        raise SfntError(f"damaged font data ({exc})") from exc
    outline = "glyf" if "glyf" in tables else "cff" if "CFF " in tables else "cff2" if "CFF2" in tables else "none"
    color = next((label for table, label in (("sbix", "sbix"), ("CBDT", "cbdt"), ("COLR", "colr")) if table in tables), None)
    return {
        "full": _first(names, (4,)) or _first(names, (16, 1)),
        "family": _first(names, (21, 16, 1, 2)),
        "postscript": names.get(6, ""),
        "outline": outline,
        "color": color,
        "bitmap_tables": "EBDT" in tables or "EBLC" in tables,
        "ranges": ranges,
        # reportlab 이 실제로 읽는 표가 다를 때만 기록한다(같으면 None — 색인 크기를 늘리지 않는다)
        "reportlab_ranges": None if reportlab_ranges == ranges else reportlab_ranges,
    }


def read_font_file(path: str) -> list[dict[str, Any]]:
    """Every face in a .ttf/.otf/.ttc/.otc file."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise SfntError(str(exc)) from exc
    if data[:4] == b"ttcf":
        try:
            (num,) = struct.unpack_from(">I", data, 8)
            if num > _MAX_FACES:
                raise SfntError("implausible face count")
            offsets = struct.unpack_from(f">{num}I", data, 12)
        except struct.error as exc:
            raise SfntError(f"damaged collection header ({exc})") from exc
        return [read_face(data, o) for o in offsets]
    return [read_face(data, 0)]
