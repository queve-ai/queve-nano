"""Where the things of a DoclingDocument are, in points from the top left corner of their page."""

from __future__ import annotations


def page_sizes(document: dict) -> dict:
    return {str(page.get("page_no", key)): [float((page.get("size") or {}).get("width") or 0),
                                             float((page.get("size") or {}).get("height") or 0)]
            for key, page in (document.get("pages") or {}).items()}


def top_left(pages: dict, prov: dict, bbox: dict | None = None) -> tuple[int, list[float]]:
    """The page and the box [left, top, right, bottom] of a provenance of docling, in points from the top
    left corner of the page."""
    page = int(prov.get("page_no") or 0)
    bbox = bbox or prov.get("bbox") or {}
    height = pages.get(str(page), [0, 0])[1]
    left, right = float(bbox.get("l", 0)), float(bbox.get("r", 0))
    top, bottom = float(bbox.get("t", 0)), float(bbox.get("b", 0))
    if str(bbox.get("coord_origin", "BOTTOMLEFT")).upper().startswith("BOTTOM") and height:
        top, bottom = height - top, height - bottom
    return page, [round(left, 2), round(min(top, bottom), 2), round(right, 2), round(max(top, bottom), 2)]
