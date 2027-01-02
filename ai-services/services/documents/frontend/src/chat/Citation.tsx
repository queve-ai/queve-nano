// A citation [n] of an answer: a pill that, on hover or focus, shows the document, the section
// and the fragment (and, with the viewer of PDF, the page), and that opens the viewer at that
// point when pressed (docs/design/documents.md, 3.3).
import * as HoverCard from "@radix-ui/react-hover-card";
import { createContext, useContext, type ReactNode } from "react";
import type { Source } from "./types";
import { t } from "../texts";

export interface CitationActions {
  open: (source: Source, all: Source[]) => void;
  /** A small picture of the page of a fragment, when the viewer of PDF can paint it. */
  thumbnail?: (source: Source) => ReactNode;
}

export const CitationContext = createContext<CitationActions>({ open: () => {} });

export function where(source: Source): string {
  return [source.section, source.page ? t("page {0}", source.page) : ""].filter(Boolean).join(" · ");
}

export function Citation({ source, all }: { source: Source; all: Source[] }) {
  const { open, thumbnail } = useContext(CitationContext);
  const place = where(source);
  return (
    <HoverCard.Root openDelay={250} closeDelay={100}>
      <HoverCard.Trigger asChild>
        <button
          type="button"
          onClick={() => open(source, all)}
          aria-label={t("Citation {0}: {1}{2}", source.n, source.document, place ? `, ${place}` : "")}
          className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-surface-tertiary px-1.5 align-[0.15em] text-[0.7rem] font-semibold text-text-secondary hover:bg-surface-hover hover:text-text-primary"
        >
          {source.n}
        </button>
      </HoverCard.Trigger>
      <HoverCard.Portal>
        <HoverCard.Content
          side="top"
          sideOffset={6}
          className="z-50 w-80 rounded-xl border border-border-light bg-surface-dialog p-3 text-sm text-text-primary shadow-lg"
        >
          <p className="font-semibold">{source.document}</p>
          {place ? <p className="text-xs text-text-secondary">{place}</p> : null}
          {thumbnail?.(source) ? <div className="mt-2">{thumbnail(source)}</div> : null}
          {source.text ? (
            <p className="mt-2 line-clamp-5 text-text-secondary">{source.text.slice(0, 400)}</p>
          ) : null}
          <p className="mt-2 text-xs text-text-tertiary">{t("Press to open it in the viewer.")}</p>
        </HoverCard.Content>
      </HoverCard.Portal>
    </HoverCard.Root>
  );
}
