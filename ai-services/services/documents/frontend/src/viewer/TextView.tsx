// «Text»: the HTML converted from the Markdown of the document, with its index, and the fragment
// (or the element of the conversion) of a citation highlighted.
import { List } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { citedOf } from "../sources/api";
import type { DocumentDetail } from "../sources/types";
import { findBlocks } from "./highlight";
import { t } from "../texts";

interface Props {
  doc: DocumentDetail;
  chunk: number | null;
  element?: string | null;
  anchor: string;
}

export function TextView({ doc, chunk, element, anchor }: Props) {
  const content = useRef<HTMLDivElement>(null);
  const [showIndex, setShowIndex] = useState(false);

  useEffect(() => {
    const container = content.current;
    if (!container) return;
    container.querySelectorAll(".hl").forEach((el) => el.classList.remove("hl"));
    let live = true;
    const scrollTo = (el: Element | null) => el?.scrollIntoView({ block: "center" });
    const cited = citedOf<{ anchor: string; page: number | null; text: string }>(doc, { chunk, element });
    if (cited) {
      cited
        .then((found) => {
          if (!live) return;
          const blocks = findBlocks(container, found.anchor, found.text);
          blocks.forEach((el) => el.classList.add("hl"));
          scrollTo(blocks[0] ?? (found.anchor ? container.querySelector(`[id="${CSS.escape(found.anchor)}"]`) : null));
        })
        .catch(() => undefined);
    } else if (anchor) {
      scrollTo(container.querySelector(`[id="${CSS.escape(anchor)}"]`));
    } else {
      container.parentElement?.scrollTo({ top: 0 });
    }
    return () => {
      live = false;
    };
  }, [doc, chunk, element, anchor]);

  return (
    <div className="relative flex min-h-0 flex-1">
      {doc.outline.length ? (
        <button type="button" onClick={() => setShowIndex(!showIndex)} aria-expanded={showIndex}
                className="absolute top-2 right-3 z-10 flex items-center gap-1 rounded-lg border border-border-light bg-surface-primary px-2 py-1 text-xs hover:bg-surface-hover">
          <List size={14} aria-hidden /> {t("Index")}
        </button>
      ) : null}
      {showIndex ? (
        <nav aria-label={t("Index of the document")} className="w-56 shrink-0 overflow-y-auto border-r border-border-light p-3 text-sm">
          <ul className="flex flex-col gap-1">
            {doc.outline.map((entry) => (
              <li key={entry.anchor} style={{ paddingLeft: `${(entry.level - 1) * 0.7}rem` }}>
                <a href={`#${entry.anchor}`} className="hover:underline"
                   onClick={(event) => {
                     event.preventDefault();
                     content.current?.querySelector(`[id="${CSS.escape(entry.anchor)}"]`)?.scrollIntoView({ block: "start" });
                   }}>
                  {entry.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}
      <div className="min-w-0 flex-1 overflow-y-auto px-5 py-4">
        <div ref={content} className="prose-chat" data-testid="document-text" dangerouslySetInnerHTML={{ __html: doc.html }} />
      </div>
    </div>
  );
}
