"""The executor of «conversion»: its steps (docling, the OCR service, Gotenberg and GROBID, and the DOI of the
references in Crossref and OpenAlex), over the base of queve_common.executors (docs/design/conversion.md). In queve,
the image of the executor of the documents (exec-documents, worker/Dockerfile) brings it as executors.conversion and
runs it with the steps of the service documents (documents.ai, documents.formats); its tests, alone."""

from . import convert, references  # noqa: F401  (the steps register themselves on import)
