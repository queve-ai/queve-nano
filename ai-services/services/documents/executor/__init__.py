"""The executor of the documents (docs/design/documents-service.md, 9; docs/service-development-guide.md, 12): the steps of
the batches of «Documents» that no GPU service does, their summaries and their formats, over the base of
queve_common.executors, without anything of worker/ nor of the other executors.

The image exec-documents brings it as executors.documents (worker/Dockerfile, the build context "documents"), with the
executor of the service of low level gpu-services/conversion: the conversions, the PDF and the references. Importing it
registers its steps."""

from . import steps  # noqa: F401
