// «Sources» under an answer, as the search results of LibreChat: one card per fragment, with
// its document, its place and (with the viewer of PDF) the picture of its page.
import { ChevronDown, FileText } from "lucide-react";
import { useContext, useState } from "react";
import { CitationContext, where } from "./Citation";
import type { Source } from "./types";
import { t } from "../texts";

export function Sources({ sources, title = t("Sources"), open: initiallyOpen = false }: { sources: Source[]; title?: string; open?: boolean }) {
  const { open, thumbnail } = useContext(CitationContext);
  const [expanded, setExpanded] = useState(initiallyOpen);
  if (!sources.length) return null;
  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        className="flex items-center gap-1 rounded-lg px-2 py-1 text-sm text-text-secondary hover:bg-surface-hover"
      >
        <ChevronDown size={16} aria-hidden className={expanded ? "" : "-rotate-90"} />
        {title} ({sources.length})
      </button>
      {expanded ? (
        <ol className="mt-1 grid gap-2 sm:grid-cols-2">
          {sources.map((source) => (
            <li key={`${source.n}-${source.chunk}`}>
              <button
                type="button"
                onClick={() => open(source, sources)}
                className="flex h-full w-full gap-2 rounded-xl border border-border-light bg-surface-primary-alt p-2 text-left text-sm hover:bg-surface-hover"
              >
                <span className="shrink-0">
                  {thumbnail?.(source) ?? <FileText size={18} aria-hidden className="mt-0.5 text-text-secondary" />}
                </span>
                <span className="min-w-0">
                  <span className="block font-medium">
                    [{source.n}] {source.document}
                    {source.related ? <span className="font-normal text-text-secondary"> {t("(referred to)")}</span> : null}
                  </span>
                  {where(source) ? <span className="block text-xs text-text-secondary">{where(source)}</span> : null}
                  {source.text ? (
                    <span className="mt-1 line-clamp-2 block text-xs text-text-tertiary">{source.text.slice(0, 200)}</span>
                  ) : null}
                </span>
              </button>
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}
