"""A small standard-library PDF reader: per-page fonts, extracted text and glyph-0 draws.

This is the only PDF reader verify.py uses, so ``python3 verify.py pdf`` works on a bare
interpreter and gives the same result wherever it runs. It understands classic and
compressed object streams, FlateDecode, Type0/simple fonts and ToUnicode CMaps, which covers
PDFs written by fpdf2, reportlab and matplotlib. Anything else raises ``PdfError``.

Glyph 0 (``.notdef``) is the empty box a renderer draws when a font has no glyph. The text
layer can still say the right character (ToUnicode), so copy-paste looks fine. For Type0
fonts with an Identity-H/V encoding the reader knows the glyph ID behind each code and
counts the codes that draw glyph 0.
"""

from __future__ import annotations

import base64
import re
import unicodedata
import zlib
from typing import Any, NamedTuple

_WS = b" \t\r\n\x0c\x00"
_DELIM = b"()<>[]{}/%"
_OBJ_RE = re.compile(rb"(?<![0-9])(\d+)\s+(\d+)\s+obj\b")
_MAX_DEPTH = 8
# 압축 해제 상한: 작은 파일이 수 GB 로 부풀어 메모리를 다 쓰는 것(압축 폭탄)을 막는다
MAX_STREAM_BYTES = 64 * 1024 * 1024


class PdfError(Exception):
    """The file cannot be read by the built-in parser."""


def inflate(raw: bytes, limit: int | None = None) -> bytes:
    """FlateDecode with an output cap. A truncated stream gives what could be decoded."""
    limit = MAX_STREAM_BYTES if limit is None else limit
    d = zlib.decompressobj()
    out = d.decompress(raw, limit)
    if d.unconsumed_tail:
        raise PdfError(f"a compressed stream unpacks to more than {limit} bytes")
    return out


class Ref:
    __slots__ = ("num",)

    def __init__(self, num: int) -> None:
        self.num = num


class Name(str):
    """A PDF name without the leading slash."""


# --- object syntax ---------------------------------------------------------------

def _skip(data: bytes, i: int) -> int:
    while i < len(data):
        if data[i] in _WS:
            i += 1
        elif data[i : i + 1] == b"%":
            while i < len(data) and data[i] not in b"\r\n":
                i += 1
        else:
            break
    return i


def _read_string(data: bytes, i: int) -> tuple[bytes, int]:
    depth, out, i = 1, bytearray(), i + 1
    esc = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
    while i < len(data) and depth:
        c = data[i]
        if c == 0x5C:  # backslash
            i += 1
            n = data[i] if i < len(data) else 0
            if n in esc:
                out.append(esc[n])
            elif 0x30 <= n <= 0x37:
                j = i
                while j < len(data) and j < i + 3 and 0x30 <= data[j] <= 0x37:
                    j += 1
                out.append(int(data[i:j], 8) & 0xFF)
                i = j - 1
            elif n not in b"\r\n":
                out.append(n)
        elif c == 0x28:
            depth += 1
            out.append(c)
        elif c == 0x29:
            depth -= 1
            if depth:
                out.append(c)
        else:
            out.append(c)
        i += 1
    return bytes(out), i


def _read_hex(data: bytes, i: int) -> tuple[bytes, int]:
    end = data.index(b">", i)
    digits = re.sub(rb"[^0-9A-Fa-f]", b"", data[i + 1 : end])
    if len(digits) % 2:
        digits += b"0"
    return bytes.fromhex(digits.decode("ascii")), end + 1


def parse_object(data: bytes, i: int = 0, depth: int = 0) -> tuple[Any, int]:
    """Parse one object; returns (value, next index)."""
    if depth > 40:
        raise PdfError("objects nested too deeply")
    i = _skip(data, i)
    if i >= len(data):
        raise PdfError("unexpected end of data")
    c = data[i : i + 1]
    if data[i : i + 2] == b"<<":
        out: dict[str, Any] = {}
        i += 2
        while True:
            i = _skip(data, i)
            if data[i : i + 2] == b">>":
                return out, i + 2
            key, i = parse_object(data, i, depth + 1)
            if not isinstance(key, Name):
                raise PdfError("dictionary key is not a name")
            out[str(key)], i = parse_object(data, i, depth + 1)
    if c == b"[":
        arr: list[Any] = []
        i += 1
        while True:
            i = _skip(data, i)
            if data[i : i + 1] == b"]":
                return arr, i + 1
            item, i = parse_object(data, i, depth + 1)
            arr.append(item)
    if c == b"/":
        j = i + 1
        while j < len(data) and data[j] not in _WS and data[j] not in _DELIM:
            j += 1
        raw = data[i + 1 : j]
        raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
        return Name(raw.decode("latin-1")), j
    if c == b"(":
        return _read_string(data, i)
    if c == b"<":
        return _read_hex(data, i)
    m = re.compile(rb"(\d+)\s+(\d+)\s+R(?![A-Za-z])").match(data, i)
    if m:
        return Ref(int(m.group(1))), m.end()
    m = re.compile(rb"[+-]?(\d+\.?\d*|\.\d+)").match(data, i)
    if m:
        txt = m.group(0)
        return (float(txt) if b"." in txt else int(txt)), m.end()
    m = re.compile(rb"[A-Za-z]+").match(data, i)
    if m:
        word = m.group(0)
        return {b"true": True, b"false": False, b"null": None}.get(word, word.decode("ascii")), m.end()
    raise PdfError(f"cannot parse object at byte {i}")


# --- document --------------------------------------------------------------------

class Document:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.objects: dict[int, Any] = {}
        self.streams: dict[int, bytes] = {}
        self._load()

    def _load(self) -> None:
        data = self.data
        if re.search(rb"/Encrypt\b", data):
            raise PdfError("encrypted")
        found = list(_OBJ_RE.finditer(data))
        if not found:
            raise PdfError("no objects found")
        for m in found:
            num = int(m.group(1))
            try:
                value, end = parse_object(data, m.end())
            except (PdfError, ValueError, IndexError):
                continue
            self.objects[num] = value
            if isinstance(value, dict):
                s = re.compile(rb"\s*stream\r?\n").match(data, end)
                if s:
                    self.streams[num] = self._stream_bytes(value, s.end())
        for num in list(self.objects):
            value = self.objects[num]
            if isinstance(value, dict) and value.get("Type") == "ObjStm" and num in self.streams:
                self._unpack_objstm(value, self.decoded(num))

    def _stream_bytes(self, header: dict[str, Any], start: int) -> bytes:
        length = self.resolve(header.get("Length"))
        tail = self.data[start + length : start + length + 20] if isinstance(length, int) else b""
        if isinstance(length, int) and tail.lstrip(_WS).startswith(b"endstream"):
            return self.data[start : start + length]
        end = self.data.find(b"endstream", start)
        if end < 0:
            raise PdfError("stream is not terminated")
        return self.data[start:end].rstrip(b"\r\n")

    def _unpack_objstm(self, header: dict[str, Any], payload: bytes) -> None:
        count, first = header.get("N"), header.get("First")
        if not isinstance(count, int) or not isinstance(first, int):
            return
        nums = [int(x) for x in re.findall(rb"\d+", payload[:first])]
        for k in range(count):
            try:
                num, off = nums[2 * k], nums[2 * k + 1]
                self.objects.setdefault(num, parse_object(payload, first + off)[0])
            except (IndexError, PdfError, ValueError):
                continue

    def resolve(self, obj: Any) -> Any:
        for _ in range(20):
            if not isinstance(obj, Ref):
                return obj
            obj = self.objects.get(obj.num)
        return None

    def decoded(self, num: int) -> bytes:
        raw = self.streams.get(num, b"")
        header = self.objects.get(num) or {}
        filters = self.resolve(header.get("Filter")) or []
        if not isinstance(filters, list):
            filters = [filters]
        for f in filters:
            f = self.resolve(f)
            if f in ("FlateDecode", "Fl"):
                raw = inflate(raw)
            elif f in ("ASCII85Decode", "A85"):
                body = raw.strip()
                body = body[:-2] if body.endswith(b"~>") else body
                raw = base64.a85decode(body.removeprefix(b"<~"))
            elif f in ("ASCIIHexDecode", "AHx"):
                raw = bytes.fromhex(re.sub(rb"[^0-9A-Fa-f]", b"", raw.rstrip(b">")).decode("ascii"))
            elif f is not None:
                raise PdfError(f"unsupported stream filter /{f}")
        return raw

    def stream_of(self, obj: Any) -> bytes:
        if isinstance(obj, Ref) and obj.num in self.streams:
            return self.decoded(obj.num)
        return b""

    # --- pages ---

    def pages(self) -> list[dict[str, Any]]:
        root = None
        for m in re.finditer(rb"/Root\s+(\d+)\s+\d+\s+R", self.data):
            root = Ref(int(m.group(1)))
        if root is None:
            for value in self.objects.values():
                if isinstance(value, dict) and value.get("Type") == "Catalog":
                    root = value
        catalog = self.resolve(root)
        out: list[dict[str, Any]] = []
        if isinstance(catalog, dict) and "Pages" in catalog:
            self._walk_pages(catalog["Pages"], {}, out, 0)
        if not out:  # damaged page tree: fall back to object order
            out = [v for _n, v in sorted(self.objects.items()) if isinstance(v, dict) and v.get("Type") == "Page"]
        return out

    def _walk_pages(self, node: Any, inherited: dict[str, Any], out: list[dict[str, Any]], depth: int) -> None:
        node = self.resolve(node)
        if not isinstance(node, dict) or depth > 30:
            return
        merged = {**inherited, **({"Resources": node["Resources"]} if "Resources" in node else {})}
        if node.get("Type") == "Pages" or "Kids" in node:
            for kid in self.resolve(node.get("Kids")) or []:
                self._walk_pages(kid, merged, out, depth + 1)
        else:
            page = dict(node)
            if "Resources" not in page and "Resources" in merged:
                page["Resources"] = merged["Resources"]
            out.append(page)


# --- fonts and text --------------------------------------------------------------

def _name_of(raw: Any) -> str:
    return str(raw or "")


def describe_font(doc: Document, font: Any) -> dict[str, Any]:
    font = doc.resolve(font) or {}
    subtype = _name_of(font.get("Subtype"))
    descriptor = None
    if subtype == "Type0":
        descendants = doc.resolve(font.get("DescendantFonts")) or []
        if descendants:
            descriptor = doc.resolve((doc.resolve(descendants[0]) or {}).get("FontDescriptor"))
    else:
        descriptor = doc.resolve(font.get("FontDescriptor"))
    descriptor = descriptor or {}
    name = re.sub(r"^[A-Z]{6}\+", "", _name_of(font.get("BaseFont") or descriptor.get("FontName") or font.get("Name")))
    embedded = True if subtype == "Type3" else any(k in descriptor for k in ("FontFile", "FontFile2", "FontFile3"))
    return {"name": name, "subtype": subtype, "embedded": embedded}


def _walk_resources(doc: Document, resources: Any, seen: set[int], depth: int = 0) -> list[dict[str, Any]]:
    resources = doc.resolve(resources)
    if not isinstance(resources, dict) or id(resources) in seen or depth > _MAX_DEPTH:
        return []
    seen.add(id(resources))
    found = [describe_font(doc, f) for f in (doc.resolve(resources.get("Font")) or {}).values()]
    for xobj in (doc.resolve(resources.get("XObject")) or {}).values():
        resolved = doc.resolve(xobj)
        if isinstance(resolved, dict) and resolved.get("Subtype") == "Form":
            found += _walk_resources(doc, resolved.get("Resources"), seen, depth + 1)
    return found


def _parse_cmap(text: bytes) -> tuple[dict[int, str], int | None]:
    """ToUnicode CMap to ({code: text}, code width in bytes)."""
    mapping: dict[int, str] = {}
    width = None
    m = re.search(rb"begincodespacerange\s*<([0-9A-Fa-f]+)>", text)
    if m:
        width = max(1, len(m.group(1)) // 2)

    def utf16(hexstr: bytes) -> str:
        return bytes.fromhex(hexstr.decode("ascii")).decode("utf-16-be", "replace")

    for block in re.findall(rb"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            mapping[int(src, 16)] = utf16(dst) if len(dst) % 2 == 0 else ""
    for block in re.findall(rb"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(<[0-9A-Fa-f]*>|\[[^\]]*\])", block):
            a, b = int(lo, 16), int(hi, 16)
            if b - a > 0xFFFF:
                continue
            if dst.startswith(b"<"):
                base = utf16(dst[1:-1])
                if not base:
                    continue
                for k in range(b - a + 1):
                    mapping[a + k] = base[:-1] + chr(ord(base[-1]) + k)
            else:
                for k, item in enumerate(re.findall(rb"<([0-9A-Fa-f]*)>", dst)):
                    if a + k <= b:
                        mapping[a + k] = utf16(item)
    return mapping, width


def _glyph_char(name: str) -> str:
    """Character for a glyph name: uniXXXX, uXXXX..., a single character, or a Unicode name."""
    if len(name) == 1:
        return name
    m = re.fullmatch(r"uni([0-9A-Fa-f]{4})", name) or re.fullmatch(r"u([0-9A-Fa-f]{4,6})", name)
    if m:
        return chr(int(m.group(1), 16))
    if name == "space":
        return " "
    try:
        return unicodedata.lookup(name.replace("_", " "))
    except KeyError:
        return ""


_IDENTITY_ENCODINGS = ("Identity-H", "Identity-V")


class _FontDecoder:
    def __init__(self, doc: Document, font: Any) -> None:
        font = doc.resolve(font) or {}
        self.name = describe_font(doc, font)["name"]
        self.type0 = font.get("Subtype") == "Type0"
        # 글리프 0(.notdef, 빈 상자) 검사: 코드 → 글리프 번호를 확실히 알 수 있는 글꼴만 본다
        self.gid_checkable, self.cid_to_gid = self._glyph_map(doc, font)
        self.mapping: dict[int, str] = {}
        self.width = 2 if self.type0 else 1
        stream = doc.stream_of(font.get("ToUnicode")) if isinstance(font.get("ToUnicode"), Ref) else b""
        self.has_map = bool(stream)
        if stream:
            self.mapping, width = _parse_cmap(stream)
            self.width = (width or self.width) if self.type0 else 1  # simple fonts always use one-byte codes
        encoding = doc.resolve(font.get("Encoding"))
        diffs = doc.resolve(encoding.get("Differences")) if isinstance(encoding, dict) else None
        if diffs and not stream:  # simple font whose glyph names say what each code draws
            code = 0
            for item in diffs:
                item = doc.resolve(item)
                if isinstance(item, int):
                    code = item
                elif isinstance(item, Name):
                    self.mapping[code] = _glyph_char(str(item))
                    code += 1
            self.has_map = True

    @staticmethod
    def _glyph_map(doc: Document, font: dict[str, Any]) -> tuple[bool, bytes | None]:
        """(can glyph IDs be known, CIDToGIDMap bytes or None for identity).

        Only Type0 fonts with an Identity-H/V encoding qualify: there every 2-byte code is a
        CID. For CIDFontType2 the CIDToGIDMap (Identity, or a stream of 2-byte glyph IDs)
        turns it into a glyph ID; for CIDFontType0 CID 0 is always the .notdef glyph.
        One-byte simple fonts and embedded CMaps are not checked.
        """
        if font.get("Subtype") != "Type0" or doc.resolve(font.get("Encoding")) not in _IDENTITY_ENCODINGS:
            return False, None
        descendants = doc.resolve(font.get("DescendantFonts")) or []
        cid_font = doc.resolve(descendants[0]) if isinstance(descendants, list) and descendants else None
        if not isinstance(cid_font, dict):
            return False, None
        raw_map = cid_font.get("CIDToGIDMap")
        if cid_font.get("Subtype") != "CIDFontType2" or raw_map is None or doc.resolve(raw_map) == "Identity":
            return True, None
        if isinstance(raw_map, Ref) and raw_map.num in doc.streams:
            return True, doc.decoded(raw_map.num)
        return False, None

    def glyph_zero_codes(self, raw: bytes) -> list[int]:
        """Codes in a shown string that draw glyph 0 (the empty .notdef box)."""
        found = []
        for k in range(0, len(raw) - 1, 2):
            code = int.from_bytes(raw[k : k + 2], "big")
            if self.cid_to_gid is None:
                gid = code
            else:
                pos = 2 * code
                # 표 밖의 CID 는 가리킬 글리프가 없다 → 글리프 0 으로 본다
                gid = int.from_bytes(self.cid_to_gid[pos : pos + 2], "big") if pos + 2 <= len(self.cid_to_gid) else 0
            if gid == 0:
                found.append(code)
        return found

    def decode(self, raw: bytes) -> str:
        if not self.has_map and self.type0:
            return ""  # glyph IDs without a ToUnicode map cannot be turned into text
        if not self.has_map:
            return raw.decode("latin-1")
        out = []
        for k in range(0, len(raw) - self.width + 1, self.width):
            code = int.from_bytes(raw[k : k + self.width], "big")
            out.append(self.mapping.get(code, ""))
        return "".join(out)


_OPERATORS = {b"Tj", b"TJ", b"'", b'"', b"Tf", b"Do", b"BT", b"ET", b"Td", b"TD", b"T*", b"Tm"}


class GlyphZero:
    """Per page: how often each font drew glyph 0, and which fonts could not be checked."""

    def __init__(self) -> None:
        self.by_font: dict[str, dict[str, Any]] = {}
        self.unchecked: set[str] = set()

    def record(self, decoder: _FontDecoder, shown: list[bytes]) -> None:
        if not decoder.gid_checkable:
            self.unchecked.add(decoder.name)
            return
        for raw in shown:
            for code in decoder.glyph_zero_codes(raw):
                entry = self.by_font.setdefault(decoder.name, {"count": 0, "cps": set()})
                entry["count"] += 1
                # ToUnicode 가 이 코드에 적어 둔 글자 = 원래 그리려던 글자(텍스트 복사로는 멀쩡해 보임)
                entry["cps"].update(ord(ch) for ch in decoder.mapping.get(code, ""))

    def rows(self) -> list[dict[str, Any]]:
        return [
            {"font": name, "count": e["count"], "chars": [{"cp": f"U+{cp:04X}", "char": chr(cp)} for cp in sorted(e["cps"])]}
            for name, e in sorted(self.by_font.items())
        ]


def _content_text(
    doc: Document, content: bytes, resources: Any, depth: int, seen: set[int], zero: GlyphZero | None = None
) -> str:
    resources = doc.resolve(resources) or {}
    fonts = doc.resolve(resources.get("Font")) or {}
    xobjects = doc.resolve(resources.get("XObject")) or {}
    decoders: dict[str, _FontDecoder] = {}
    current: _FontDecoder | None = None
    out: list[str] = []
    operands: list[Any] = []
    i = 0
    while i < len(content):
        i = _skip(content, i)
        if i >= len(content):
            break
        c = content[i : i + 1]
        try:
            if c in (b"(", b"<", b"[", b"/") or c.isdigit() or c in b"+-.":
                if content[i : i + 2] == b"<<":  # inline dict (BDC properties, inline images)
                    _value, i = parse_object(content, i)
                    operands.clear()
                    continue
                value, i = parse_object(content, i)
                operands.append(value)
                continue
        except (PdfError, ValueError, IndexError):
            i += 1
            continue
        j = i
        while j < len(content) and content[j] not in _WS and content[j] not in _DELIM:
            j += 1
        op = content[i:j] if j > i else content[i : i + 1]
        i = max(j, i + 1)
        if op == b"Tf" and operands and isinstance(operands[0], Name):
            key = str(operands[0])
            if key not in decoders and key in fonts:
                decoders[key] = _FontDecoder(doc, fonts[key])
            current = decoders.get(key)
        elif op in (b"Tj", b"'", b'"') and operands and isinstance(operands[-1], bytes) and current:
            out.append(current.decode(operands[-1]))
            if zero is not None:
                zero.record(current, [operands[-1]])
        elif op == b"TJ" and operands and isinstance(operands[-1], list) and current:
            shown = [p for p in operands[-1] if isinstance(p, bytes)]
            out.append("".join(current.decode(p) for p in shown))
            if zero is not None:
                zero.record(current, shown)
        elif op == b"Do" and operands and isinstance(operands[0], Name) and depth < _MAX_DEPTH:
            xo = xobjects.get(str(operands[0]))
            target = doc.resolve(xo)
            if isinstance(xo, Ref) and isinstance(target, dict) and target.get("Subtype") == "Form" and xo.num not in seen:
                out.append(_content_text(doc, doc.stream_of(xo), target.get("Resources") or resources, depth + 1, seen | {xo.num}, zero))
        elif op == b"ET" or op == b"T*" or op == b"Td" or op == b"TD":
            out.append(" ")
        operands = []
    return "".join(out)


class PdfReport(NamedTuple):
    fonts: list[list[dict[str, Any]]]  # fonts per page
    texts: list[str]  # extracted text per page
    glyph_zero: list[list[dict[str, Any]]]  # per page: {font, count, chars} for glyph 0 draws
    unchecked: list[str]  # fonts that showed text but whose glyph IDs cannot be known


def inspect(data: bytes) -> PdfReport:
    """Fonts, text, glyph-0 draws per page, and fonts the glyph-0 check could not cover."""
    if b"%PDF" not in data[:1024]:
        raise PdfError("not a PDF")
    try:
        doc = Document(data)
        fonts: list[list[dict[str, Any]]] = []
        texts: list[str] = []
        zeros: list[list[dict[str, Any]]] = []
        unchecked: set[str] = set()
        for page in doc.pages():
            fonts.append(_walk_resources(doc, page.get("Resources"), set()))
            contents = doc.resolve(page.get("Contents"))
            parts = contents if isinstance(contents, list) else [page.get("Contents")]
            stream = b"\n".join(doc.stream_of(p) for p in parts)
            zero = GlyphZero()
            texts.append(_content_text(doc, stream, page.get("Resources"), 0, set(), zero))
            zeros.append(zero.rows())
            unchecked |= zero.unchecked
        if not fonts:
            raise PdfError("no pages found")
        return PdfReport(fonts, texts, zeros, sorted(unchecked))
    except PdfError:
        raise
    except (ValueError, IndexError, KeyError, TypeError, RecursionError, zlib.error) as exc:
        raise PdfError(f"{type(exc).__name__}: {exc}") from exc
