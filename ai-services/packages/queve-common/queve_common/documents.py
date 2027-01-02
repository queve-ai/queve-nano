"""What the conversion of a document shares between the pieces (docs/design/ocr.md, 3).

PAGE_BREAK goes between two pages in the Markdown of a conversion: docling writes it when the worker asks it to
(gpu-services/conversion/executor/convert.py), the OCR service writes it itself (gpu-services/ocr/image/engine/result.py),
and the documents split the pages by it (services/documents/textproc.py).
"""

PAGE_BREAK = "<!-- page-break -->"

# docling writes the formulas of a full reading on the CPU, some 10 seconds each: the pages of a part that does it, so that
# it ends in its time (30 minutes) and the turn passes to others.
FORMULAS_PAGES = 5


def stretch_of(pages: int, resource: str, reading: str) -> int:
    """The pages of each part of a long PDF: `pages`, or fewer if docling writes its formulas."""
    return min(pages, FORMULAS_PAGES) if resource == "docling" and reading == "full" else pages
