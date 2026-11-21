"""Test-only reference reader built on pypdf.

The skill's verify.py reads PDFs with the standard-library reader (_minipdf.py) only.
The tests use this pypdf-based reader as an independent second opinion: both must find
the same fonts and at least the same characters in the fixture PDFs.
"""

from __future__ import annotations

from typing import Any

from verify import _clean_name

_FONT_FILE_KEYS = ("/FontFile", "/FontFile2", "/FontFile3")


def _resolve(obj: Any) -> Any:
    return obj.get_object() if hasattr(obj, "get_object") else obj


def describe_font(font: Any) -> dict[str, Any]:
    """Name, subtype and embedding of one pypdf font dictionary."""
    font = _resolve(font)
    subtype = str(font.get("/Subtype", "")).lstrip("/")
    descriptor = None
    if subtype == "Type0":
        descendants = _resolve(font.get("/DescendantFonts")) or []
        if descendants:
            descriptor = _resolve(_resolve(descendants[0]).get("/FontDescriptor"))
    else:
        descriptor = _resolve(font.get("/FontDescriptor"))
    name = _clean_name(font.get("/BaseFont") or (descriptor or {}).get("/FontName") or font.get("/Name"))
    if subtype == "Type3":
        embedded = True  # glyph outlines are drawn by procedures inside the PDF itself
    else:
        embedded = bool(descriptor) and any(key in descriptor for key in _FONT_FILE_KEYS)
    return {"name": name, "subtype": subtype, "embedded": embedded}


def walk_resources(resources: Any, seen: set[int]) -> list[dict[str, Any]]:
    """Fonts in a resource dictionary, including those inside form XObjects."""
    resources = _resolve(resources)
    if not resources or id(resources) in seen:
        return []
    seen.add(id(resources))
    found = [describe_font(f) for f in (_resolve(resources.get("/Font")) or {}).values()]
    for xobj in (_resolve(resources.get("/XObject")) or {}).values():
        xobj = _resolve(xobj)
        if str(xobj.get("/Subtype", "")) == "/Form":
            found += walk_resources(xobj.get("/Resources"), seen)
    return found


def read_with_pypdf(path: str) -> tuple[list[list[dict[str, Any]]], list[str]]:
    """(fonts per page, text per page), the same shape as _minipdf.inspect."""
    from pypdf import PdfReader

    reader = PdfReader(path)
    fonts = [walk_resources(page.get("/Resources"), set()) for page in reader.pages]
    texts = [page.extract_text() or "" for page in reader.pages]
    return fonts, texts
