// «PDF»: the PDF of the viewer of a document with PDF.js (react-pdf). The pages are painted only
// when they are seen, with their text layer (to select and search) and a layer of our own with
// the boxes of the cited fragment (Chunk.boxes). Without boxes, the fragment is looked for in the
// text layer of its page; if it is not there either, the page is marked
// (docs/design/documents.md, 3.8).
import "react-pdf/dist/Page/TextLayer.css";
import { ChevronDown, ChevronUp, Minus, Plus, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Document, Page } from "react-pdf";
import { embedHeaders, withChannel } from "@queve/ui-kit/api";
import { load, normal, OPTIONS, type PdfDocument } from "./pdf";
import { t } from "../texts";

export type Box = [number, number, number, number, number] | [number];

interface Props {
  url: string;
  /** The page to open, and the boxes and the text of the fragment, if it comes from a citation. */
  page: number | null;
  boxes: Box[];
  fragment: string;
  /** Changes each time the same target is asked for again. */
  focusKey: string;
}

const ZOOMS = [0.6, 0.75, 1, 1.25, 1.5, 2];

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

export default function PdfView({ url, page, boxes, fragment, focusKey }: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const pages = useRef<Map<number, HTMLDivElement>>(new Map());
  const loaded = useRef<PdfDocument | null>(null);
  const [count, setCount] = useState(0);
  const [ratio, setRatio] = useState(1.414);
  const [width, setWidth] = useState(600);
  const [zoom, setZoom] = useState(1);
  const [visible, setVisible] = useState<Set<number>>(new Set([1]));
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<number[]>([]);
  const [match, setMatch] = useState(0);
  const [searched, setSearched] = useState("");
  const [error, setError] = useState("");

  const boxed = boxes.filter((b): b is [number, number, number, number, number] => b.length === 5);
  const target = boxed[0]?.[0] ?? (boxes[0]?.[0] as number | undefined) ?? page ?? null;
  const [foundInText, setFoundInText] = useState<boolean | null>(null);

  // The width of the panel: the pages fill it (with the zoom).
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setWidth(Math.max(200, el.clientWidth - 32)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Which pages are near the screen: only those are painted.
  useEffect(() => {
    const root = scroller.current;
    if (!root || !count) return;
    const observer = new IntersectionObserver(
      (entries) =>
        setVisible((current) => {
          const next = new Set(current);
          for (const entry of entries) {
            const n = Number((entry.target as HTMLElement).dataset.page);
            if (entry.isIntersecting) next.add(n);
            else next.delete(n);
          }
          return next;
        }),
      { root, rootMargin: "600px 0px" },
    );
    pages.current.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [count]);

  const goTo = useCallback((n: number, top = 0) => {
    const el = pages.current.get(n);
    if (!el || !scroller.current) return;
    setVisible((current) => new Set(current).add(n));
    scroller.current.scrollTo({ top: el.offsetTop + top * el.clientHeight - 80 });
  }, []);

  // The target is where it is only when the pages have their size: the panel opens narrow and grows, and the shape of the page
  // comes after their number. So it goes there again each time the size changes, until the person moves by themselves.
  const moved = useRef(false);
  const byHand = () => { moved.current = true; };
  useEffect(() => {
    moved.current = false;
    setFoundInText(null);
  }, [focusKey]);
  useEffect(() => {
    if (count && target && !moved.current) goTo(target, boxed[0]?.[2] ?? 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [count, focusKey, width, ratio]);

  const onLoad = useCallback(async (pdf: PdfDocument) => {
    loaded.current = pdf;
    setCount(pdf.numPages);
    const first = await pdf.getPage(1);
    const viewport = first.getViewport({ scale: 1 });
    setRatio(viewport.height / viewport.width);
  }, []);

  const search = async (text: string) => {
    byHand();
    const wanted = normal(text);
    setSearched(text);
    if (!wanted) {
      setMatches([]);
      return;
    }
    const pdf = loaded.current ?? (await load(url));
    const found: number[] = [];
    for (let n = 1; n <= pdf.numPages; n++) {
      const content = await (await pdf.getPage(n)).getTextContent();
      const all = content.items.map((item) => ("str" in item ? item.str : "")).join("");
      if (normal(all).includes(wanted)) found.push(n);
    }
    setMatches(found);
    setMatch(0);
    if (found.length) goTo(found[0]);
  };

  // The text layer: what is searched, and the fragment of a citation without boxes.
  const wantedFragment = useMemo(() => normal(fragment), [fragment]);
  const pdfOptions = useMemo(() => ({ ...OPTIONS, httpHeaders: embedHeaders() }), []);
  const renderer = useCallback(
    ({ str, pageNumber }: { str: string; pageNumber: number }) => {
      let html = escapeHtml(str);
      if (searched) {
        const pattern = searched.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        html = html.replace(new RegExp(escapeHtml(pattern), "gi"), (m) => `<mark class="search-hit">${m}</mark>`);
      }
      if (!boxed.length && wantedFragment && pageNumber === target) {
        const own = normal(str);
        if (own.length > 3 && wantedFragment.includes(own)) {
          html = `<mark class="fragment-hit">${html}</mark>`;
        }
      }
      return html;
    },
    [searched, boxed.length, wantedFragment, target],
  );

  const pageWidth = width * zoom;

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-surface-secondary">
      <div className="flex flex-wrap items-center gap-1 border-b border-border-light bg-surface-primary px-2 py-1 text-sm">
        <form
          className="flex items-center gap-1"
          role="search"
          onSubmit={(event) => {
            event.preventDefault();
            void search(query);
          }}
        >
          <label htmlFor="pdf-search" className="sr-only">{t("Search in the PDF")}</label>
          <input id="pdf-search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("Search in the PDF")}
                 className="w-36 rounded-lg border border-border-light bg-surface-primary px-2 py-1 text-sm" />
          <button type="submit" aria-label={t("Search")} className="rounded-lg p-1.5 hover:bg-surface-hover"><Search size={15} aria-hidden /></button>
        </form>
        {searched ? (
          <span className="flex items-center gap-1 text-xs text-text-secondary" role="status">
            {matches.length ? t("Page {0} ({1} of {2})", matches[match], match + 1, matches.length) : t("No results")}
            <button type="button" aria-label={t("Previous result")} disabled={match <= 0}
                    onClick={() => { setMatch(match - 1); goTo(matches[match - 1]); }} className="rounded p-1 hover:bg-surface-hover disabled:opacity-30">
              <ChevronUp size={14} aria-hidden />
            </button>
            <button type="button" aria-label={t("Next result")} disabled={match >= matches.length - 1}
                    onClick={() => { setMatch(match + 1); goTo(matches[match + 1]); }} className="rounded p-1 hover:bg-surface-hover disabled:opacity-30">
              <ChevronDown size={14} aria-hidden />
            </button>
          </span>
        ) : null}
        <span className="ml-auto flex items-center gap-1">
          <button type="button" aria-label={t("Reduce")} disabled={zoom <= ZOOMS[0]}
                  onClick={() => setZoom(ZOOMS[Math.max(ZOOMS.indexOf(zoom) - 1, 0)])} className="rounded-lg p-1.5 hover:bg-surface-hover disabled:opacity-30">
            <Minus size={15} aria-hidden />
          </button>
          <span className="w-10 text-center text-xs tabular-nums">{Math.round(zoom * 100)} %</span>
          <button type="button" aria-label={t("Enlarge")} disabled={zoom >= ZOOMS[ZOOMS.length - 1]}
                  onClick={() => setZoom(ZOOMS[Math.min(ZOOMS.indexOf(zoom) + 1, ZOOMS.length - 1)])} className="rounded-lg p-1.5 hover:bg-surface-hover disabled:opacity-30">
            <Plus size={15} aria-hidden />
          </button>
        </span>
      </div>
      {!boxed.length && target && fragment && foundInText === false ? (
        <p className="bg-surface-tertiary px-3 py-1 text-xs text-text-secondary" role="status">
          {t("The passage is on page {0}; it could not be marked there.", target)}
        </p>
      ) : null}
      <div ref={scroller} className="relative min-h-0 flex-1 overflow-auto px-4 py-4" data-testid="pdf-pages"
           onWheel={byHand} onTouchMove={byHand} onPointerDown={byHand} onKeyDown={byHand}>
        {error ? <p className="text-text-secondary">{error}</p> : null}
        <Document
          file={withChannel(url)}
          options={pdfOptions}
          onLoadSuccess={(pdf) => void onLoad(pdf as unknown as PdfDocument)}
          onLoadError={() => setError(t("The PDF could not be opened. Try the tab «Text»."))}
          loading={<p className="text-text-secondary">{t("Loading the PDF…")}</p>}
          error={<span />}
        >
          {Array.from({ length: count }, (_, i) => i + 1).map((n) => (
            <div
              key={n}
              data-page={n}
              ref={(el) => {
                if (el) pages.current.set(n, el);
                else pages.current.delete(n);
              }}
              className={`relative mx-auto mb-4 bg-white shadow ${n === target && !boxed.length ? "outline-4 outline-[var(--highlight)]" : ""}`}
              style={{ width: pageWidth, minHeight: pageWidth * ratio }}
              aria-label={t("Page {0}", n)}
              role="region"
            >
              {visible.has(n) ? (
                <Page
                  pageNumber={n}
                  width={pageWidth}
                  renderAnnotationLayer={false}
                  customTextRenderer={renderer as never}
                  onRenderTextLayerSuccess={() => {
                    if (n === target && !boxed.length && fragment) {
                      const hit = pages.current.get(n)?.querySelector(".fragment-hit");
                      setFoundInText(Boolean(hit));
                      hit?.scrollIntoView({ block: "center" });
                    }
                  }}
                  loading={<span />}
                />
              ) : null}
              {boxed
                .filter((b) => b[0] === n)
                .map((b, i) => (
                  <span
                    key={i}
                    data-testid="fragment-box"
                    className="pointer-events-none absolute rounded-sm bg-[var(--highlight)] mix-blend-multiply"
                    style={{ left: `${b[1] * 100}%`, top: `${b[2] * 100}%`, width: `${(b[3] - b[1]) * 100}%`, height: `${(b[4] - b[2]) * 100}%` }}
                  />
                ))}
            </div>
          ))}
        </Document>
      </div>
    </div>
  );
}
