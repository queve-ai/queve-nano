// PDF.js, loaded only when the viewer or a thumbnail needs it (its worker weighs about 1.3 MB).
// One document per address: the viewer and the thumbnails of the same PDF share it, and PDF.js
// asks the server only for the parts it needs (Range: docs/design/documents.md, 3.5).
import { pdfjs } from "react-pdf";
import { embedHeaders, withChannel } from "@queve/ui-kit/api";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

export { pdfjs };
export type PdfDocument = Awaited<ReturnType<typeof pdfjs.getDocument>["promise"]>;

/** Options of PDF.js: by parts, nothing more than what is seen, and with the session. */
export const OPTIONS = {
  disableAutoFetch: true,
  rangeChunkSize: 65536,
  withCredentials: true,
  isEvalSupported: false,
} as const;

const documents = new Map<string, Promise<PdfDocument>>();

export function load(url: string): Promise<PdfDocument> {
  let found = documents.get(url);
  if (!found) {
    found = pdfjs.getDocument({ url: withChannel(url), ...OPTIONS, httpHeaders: embedHeaders() }).promise;
    found.catch(() => documents.delete(url));
    documents.set(url, found);
  }
  return found;
}

const thumbnails = new Map<string, Promise<string>>();

/** A small picture of a page, as a data URL. */
export function thumbnail(url: string, page: number, width = 96): Promise<string> {
  const key = `${url}#${page}@${width}`;
  let found = thumbnails.get(key);
  if (!found) {
    found = load(url).then(async (pdf) => {
      const p = await pdf.getPage(Math.min(Math.max(page, 1), pdf.numPages));
      const base = p.getViewport({ scale: 1 });
      const viewport = p.getViewport({ scale: width / base.width });
      const canvas = document.createElement("canvas");
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      await p.render({ canvas, viewport }).promise;
      return canvas.toDataURL("image/png");
    });
    found.catch(() => thumbnails.delete(key));
    thumbnails.set(key, found);
  }
  return found;
}

export const normal = (text: string) =>
  text.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
