// The viewer, in the right panel (a sheet over the whole screen on a phone): the document of a
// citation or of the list, with two tabs, «PDF» (by default) and «Text» (the converted text,
// with its index), when it was uploaded laid out (PDF, Word, PowerPoint…); a document uploaded as
// text (Markdown, HTML, plain text) is seen as text only, like the chat, and its PDF is only a
// download. «citation n of m» between the
// citations of an answer, even of different documents; the official source, the downloads, and
// «Enlarge», which takes the whole app (docs/design/documents.md, 3.8).
import { ArrowLeft, ChevronLeft, ChevronRight, Download, FileDown, Maximize2, Minimize2, X } from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { withChannel, withParam } from "@queve/ui-kit/api";
import { useNarrow } from "../app/context";
import { citedOf, documentAt } from "../sources/api";
import { useLoad } from "../app/useFetch";
import type { Source } from "../chat/types";
import type { DocumentDetail } from "../sources/types";
import type { ViewerTarget } from "./types";
import type { Box } from "./PdfView";
import { TextView } from "./TextView";
import { language, t } from "../texts";

const PdfView = lazy(() => import("./PdfView"));

/** The formats uploaded as text: their PDF is only the text printed, which adds nothing to see it
 *  (it can still be downloaded). */
const TEXT_KINDS = new Set(["md", "markdown", "txt", "text", "zip", "html", "htm"]);

/** Whether a document is seen in PDF: it has one and was uploaded laid out. */
export function showsPdf(doc: { kind: string; pdf: string | null }): boolean {
  return Boolean(doc.pdf) && !TEXT_KINDS.has(doc.kind);
}

interface Props {
  target: ViewerTarget;
  onClose: () => void;
  onCitation: (source: Source, all: Source[]) => void;
  /** Over the whole app, and the change. */
  wide?: boolean;
  onWide?: (wide: boolean) => void;
}

interface ChunkInfo {
  anchor: string;
  page: number | null;
  text: string;
  boxes: Box[];
}

function date(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString(language()) : "";
}

export function ViewerPanel({ target, onClose, onCitation, wide = false, onWide }: Props) {
  const narrow = useNarrow();
  const { data: doc, error } = useLoad<DocumentDetail>(() => documentAt(target.base, target.doc), `${target.base}docs/${target.doc}`);
  const [tab, setTab] = useState<"pdf" | "text">("pdf");
  const [chunk, setChunk] = useState<ChunkInfo | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const citations = target.citations ?? [];
  const index = target.index ?? -1;
  const laidOut = doc ? showsPdf(doc) : false;
  const showPdf = laidOut && tab === "pdf";

  const shown = doc?.id;
  useEffect(() => {
    if (shown !== undefined) heading.current?.focus();
  }, [shown]);

  useEffect(() => {
    setChunk(null);
    const cited = doc ? citedOf<ChunkInfo>(doc, { chunk: target.chunk, element: target.element }) : null;
    if (!cited) return;
    let live = true;
    cited.then((found) => live && setChunk(found)).catch(() => undefined);
    return () => {
      live = false;
    };
  }, [doc, target.chunk, target.element]);

  const focusKey = `${target.doc}|${target.chunk}|${target.element ?? ""}|${target.page}|${target.anchor}|${index}`;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex items-start gap-1 border-b border-border-light px-3 py-2">
        {narrow ? (
          <button type="button" onClick={onClose} className="flex items-center gap-1 rounded-lg p-2 text-sm hover:bg-surface-hover">
            <ArrowLeft size={18} aria-hidden /> {t("Back to the answer")}
          </button>
        ) : null}
        <div className="min-w-0 flex-1 py-1">
          <h2 ref={heading} tabIndex={-1} className="truncate font-semibold outline-none">
            {doc?.title ?? (error ? t("Not found") : t("Loading…"))}
          </h2>
          {doc ? (
            <p className="truncate text-xs text-text-secondary">
              {doc.norm ? [doc.norm.rank, doc.norm.body, doc.norm.approvedOn ? t("approved on {0}", date(doc.norm.approvedOn)) : "", doc.inForce ? t("in force") : t("repealed")].filter(Boolean).join(" · ") + " · " : ""}
              {t("Version {0}", doc.version)}{doc.publishedAt ? t(", published on {0}", date(doc.publishedAt)) : ""}
            </p>
          ) : null}
        </div>
        {doc?.downloadable ? (
          <a href={withChannel(doc.original)} className="rounded-lg p-2 hover:bg-surface-hover" aria-label={t("Download the original ({0})", doc.originalName)} title={t("Download the original")}>
            <Download size={18} aria-hidden />
          </a>
        ) : null}
        {doc?.downloadable && doc.pdf && doc.kind !== "pdf" ? (
          <a href={withChannel(withParam(doc.pdf, "download=1"))} className="rounded-lg p-2 hover:bg-surface-hover" aria-label={t("Download as PDF")} title={t("Download as PDF")}>
            <FileDown size={18} aria-hidden />
          </a>
        ) : null}
        {!narrow && onWide ? (
          <button type="button" onClick={() => onWide(!wide)} aria-pressed={wide}
                  aria-label={wide ? t("Reduce the viewer") : t("Enlarge the viewer")} title={wide ? t("Reduce") : t("Enlarge")}
                  className="rounded-lg p-2 hover:bg-surface-hover">
            {wide ? <Minimize2 size={18} aria-hidden /> : <Maximize2 size={18} aria-hidden />}
          </button>
        ) : null}
        {!narrow ? (
          <button type="button" onClick={onClose} aria-label={t("Close the viewer")} className="rounded-lg p-2 hover:bg-surface-hover">
            <X size={18} aria-hidden />
          </button>
        ) : null}
      </header>
      {laidOut || (citations.length > 1 && index >= 0) ? (
      <div className="flex items-center gap-2 border-b border-border-light px-3 py-1 text-sm">
        {laidOut ? (
          <div role="tablist" aria-label={t("How to see the document")} className="flex rounded-lg bg-surface-tertiary p-0.5">
            {(["pdf", "text"] as const).map((value) => (
              <button key={value} type="button" role="tab" aria-selected={tab === value} onClick={() => setTab(value)}
                      className={`rounded-md px-3 py-1 ${tab === value ? "bg-surface-primary font-medium shadow-sm" : "text-text-secondary"}`}>
                {value === "pdf" ? "PDF" : t("Text")}
              </button>
            ))}
          </div>
        ) : null}
        {citations.length > 1 && index >= 0 ? (
          <nav aria-label={t("Citations of the answer")} className="ml-auto flex items-center gap-1">
            <button type="button" disabled={index <= 0} onClick={() => onCitation(citations[index - 1], citations)}
                    aria-label={t("Previous citation")} className="rounded-lg p-1 hover:bg-surface-hover disabled:opacity-30">
              <ChevronLeft size={18} aria-hidden />
            </button>
            <span>{t("Citation {0} of {1}", index + 1, citations.length)}</span>
            <button type="button" disabled={index >= citations.length - 1} onClick={() => onCitation(citations[index + 1], citations)}
                    aria-label={t("Next citation")} className="rounded-lg p-1 hover:bg-surface-hover disabled:opacity-30">
              <ChevronRight size={18} aria-hidden />
            </button>
          </nav>
        ) : null}
      </div>
      ) : null}
      {doc?.official ? (
        <p className="border-b border-border-light bg-surface-secondary px-4 py-2 text-xs text-text-secondary">
          {doc.source ? (
            <>
              {t("Official source:")}{" "}
              <a href={doc.source.url} target="_blank" rel="noopener noreferrer" className="underline">
                {doc.source.url.length > 70 ? `${doc.source.url.slice(0, 70)}…` : doc.source.url}
              </a>
              {doc.source.fetchedAt ? t(", downloaded on {0}", date(doc.source.fetchedAt)) : ""}.{" "}
            </>
          ) : null}
          {t("This is a copy to read: the official version prevails.")}
        </p>
      ) : null}
      {error ? <p className="p-4 text-text-secondary">{error.message}</p> : null}
      {doc && showPdf ? (
        <Suspense fallback={<p className="p-4 text-text-secondary">{t("Loading the PDF viewer…")}</p>}>
          <PdfView
            url={doc.pdf!}
            page={target.page ?? chunk?.page ?? null}
            boxes={target.chunk || target.element ? (chunk?.boxes ?? []) : []}
            fragment={chunk?.text ?? ""}
            focusKey={`${focusKey}|${chunk ? "chunk" : ""}`}
          />
        </Suspense>
      ) : null}
      {doc && !showPdf ? <TextView doc={doc} chunk={target.chunk} element={target.element} anchor={target.anchor} /> : null}
    </div>
  );
}
