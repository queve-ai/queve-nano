// «Documents» in the side bar: the documents that whoever asks can read, all marked at first;
// unmarking one leaves it out of the questions (its mode in the scope, scope.ts: "search" or "off"). The
// name marks it too; the eye opens it in the viewer. The documents of a folder go together, and
// its box marks or unmarks the whole folder. With the switch «All the experts of the project»,
// the tree is expert › folder › document, and the questions go to all that is marked
// (docs/design/documents.md, 2.3 and 3.2).
import { ChevronRight, Eye, Folder } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { collectionOf } from "../app/boot";
import { useApp } from "../app/context";
import { modeOf, withMode, type Scope } from "./scope";
import type { DocumentSummary, CollectionDocuments } from "./types";
import { language, t } from "../texts";

interface Props {
  /** The experts and their documents: this one alone, or all those of the project. Null: loading. */
  experts: CollectionDocuments[] | null;
  /** The level of the experts is shown (asking all of them). */
  tree: boolean;
  scope: Scope;
  onScope: (scope: Scope) => void;
  onOpen: (document: DocumentSummary) => void;
  /** The switch that asks all the experts of the project, when there are others. */
  everyone?: { on: boolean; others: number; onChange: (on: boolean) => void } | null;
}

type Mark = "all" | "some" | "none";

/** A box that marks a group: half marked when only some of its documents are. */
function GroupBox({ mark, label, onChange }: { mark: Mark; label: string; onChange: (on: boolean) => void }) {
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (box.current) box.current.indeterminate = mark === "some";
  }, [mark]);
  return (
    <input ref={box} type="checkbox" className="h-4 w-4 shrink-0 accent-[var(--accent)]" checked={mark === "all"}
           aria-checked={mark === "some" ? "mixed" : mark === "all"} onChange={(event) => onChange(event.target.checked)}
           aria-label={label} />
  );
}

/** The folders of some documents, by name, and those outside any folder, in their order. */
export function byFolder(documents: DocumentSummary[]): { folders: [string, DocumentSummary[]][]; loose: DocumentSummary[] } {
  const folders = new Map<string, DocumentSummary[]>();
  const loose: DocumentSummary[] = [];
  for (const doc of documents) {
    if (doc.folder) folders.set(doc.folder, [...(folders.get(doc.folder) ?? []), doc]);
    else loose.push(doc);
  }
  return { folders: [...folders].sort(([a], [b]) => a.localeCompare(b, language())), loose };
}

const INDENT = 18;

export function DocumentsPanel({ experts, tree, scope, onScope, onOpen, everyone }: Props) {
  const { boot } = useApp();
  const { viewer } = boot;
  const collection = collectionOf(boot);
  // Folded or unfolded by the person; by default every folder is open and, in the tree, only this expert.
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const all = useMemo(() => (experts ?? []).flatMap((e) => e.documents.map((d) => d.id)), [experts]);

  const marked = (id: number) => modeOf(scope, id) !== "off";
  const markOf = (ids: number[]): Mark => {
    const n = ids.filter(marked).length;
    return n === 0 ? "none" : n === ids.length ? "all" : "some";
  };
  const setMany = (ids: number[], on: boolean) => onScope(withMode(scope, all, ids, on ? "search" : "off"));
  const nested = tree || (experts ?? []).some((e) => e.documents.some((d) => d.folder));

  const docRow = (doc: DocumentSummary, level: number, norms: boolean) => (
    <li key={doc.id} className="flex items-start gap-1 rounded-lg pr-1 hover:bg-surface-hover"
        style={nested ? { paddingLeft: 4 + level * INDENT } : undefined}>
      {nested ? <span className="w-5 shrink-0" aria-hidden /> : null}
      <label className={`flex min-w-0 flex-1 cursor-pointer items-start gap-2 py-1.5 ${nested ? "" : "pl-3"}`}>
        <input
          type="checkbox"
          className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--accent)]"
          checked={marked(doc.id)}
          onChange={(event) => setMany([doc.id], event.target.checked)}
          aria-label={t("Ask {0}", doc.title)}
        />
        <span className="min-w-0 break-words">
          {doc.title}
          {norms && !doc.inForce ? (
            <span className="ml-1 inline-block rounded-full border border-border-medium px-1.5 text-[0.65rem] text-text-secondary">{t("Repealed")}</span>
          ) : null}
          {viewer.manage && (doc.public || boot.features.documents_public) ? (
            <span className="ml-1 inline-block rounded-full border border-border-medium px-1.5 text-[0.65rem] text-text-secondary">
              {doc.public ? t("Public") : t("Restricted")}
            </span>
          ) : null}
        </span>
      </label>
      <button type="button" onClick={() => onOpen(doc)} aria-label={t("See {0}", doc.title)} title={t("See the document")}
              className="mt-0.5 shrink-0 rounded-lg p-1.5 text-text-secondary hover:bg-surface-active-alt hover:text-text-primary">
        <Eye size={16} aria-hidden />
      </button>
    </li>
  );

  const group = (key: string, kind: string, label: ReactNode, name: string, ids: number[],
                 level: number, byDefault: boolean, children: ReactNode) => {
    const unfolded = open[key] ?? byDefault;
    return (
      <li key={key}>
        <div className="flex items-center gap-1 rounded-lg pr-1 hover:bg-surface-hover" style={{ paddingLeft: 4 + level * INDENT }}>
          <button type="button" onClick={() => setOpen((current) => ({ ...current, [key]: !unfolded }))}
                  aria-expanded={unfolded} aria-label={`${unfolded ? t("Fold") : t("Unfold")} ${kind} ${name}`}
                  className="grid h-5 w-5 shrink-0 place-items-center rounded text-text-secondary hover:bg-surface-active-alt">
            <ChevronRight size={14} aria-hidden className={`transition-transform ${unfolded ? "rotate-90" : ""}`} />
          </button>
          <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 py-1.5">
            <GroupBox mark={markOf(ids)} label={t("Ask {0} {1}", kind, name)} onChange={(on) => setMany(ids, on)} />
            {label}
          </label>
        </div>
        {unfolded ? <ul className="flex flex-col">{children}</ul> : null}
      </li>
    );
  };

  const contents = (expert: CollectionDocuments, level: number) => {
    const { folders, loose } = byFolder(expert.documents);
    return [
      ...folders.map(([folder, docs]) =>
        group(`${expert.id}/${folder}`, t("the folder"), (
          <span className="flex min-w-0 items-center gap-1.5">
            <Folder size={15} aria-hidden className="shrink-0 text-text-secondary" />
            <span className="min-w-0 break-words">{folder}</span>
            <span className="text-xs text-text-tertiary">{docs.length}</span>
          </span>
        ), folder, docs.map((d) => d.id), level, true, docs.map((d) => docRow(d, level + 1, expert.norms)))),
      ...loose.map((d) => docRow(d, level, expert.norms)),
    ];
  };

  return (
    <div className="flex flex-col">
      {everyone ? (
        <label className="mb-1 flex cursor-pointer items-center justify-between gap-2 rounded-lg px-3 py-1.5 hover:bg-surface-hover">
          <span>{t("All the experts of the project")} <span className="text-xs text-text-tertiary">({everyone.others + 1})</span></span>
          <input type="checkbox" role="switch" checked={everyone.on} onChange={(event) => everyone.onChange(event.target.checked)}
                 className="relative h-5 w-9 shrink-0 cursor-pointer appearance-none rounded-full bg-border-heavy transition-colors
                            before:absolute before:top-0.5 before:left-0.5 before:h-4 before:w-4 before:rounded-full before:bg-white
                            before:shadow before:transition-transform checked:bg-[var(--accent)] checked:before:translate-x-4
                            focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]" />
        </label>
      ) : null}
      {experts === null ? (
        <p className="px-3 text-text-tertiary">{t("Loading…")}</p>
      ) : all.length ? (
        <ul className="flex flex-col">
          {tree
            ? experts.map((expert) =>
                group(expert.id, t("the expert"), (
                  <span className="flex min-w-0 items-center gap-1.5">
                    <span className="min-w-0 break-words font-medium">{expert.name}</span>
                    {!expert.chatOpen ? (
                      <span className="inline-block shrink-0 rounded-full border border-border-medium px-1.5 text-[0.65rem] text-text-secondary"
                            title={t("Its documents are searched, but it does not answer questions now")}>{t("Chat closed")}</span>
                    ) : null}
                  </span>
                ), expert.name, expert.documents.map((d) => d.id), 0, expert.id === collection?.id, contents(expert, 1)))
            : experts.flatMap((expert) => contents(expert, 0))}
        </ul>
      ) : (
        <p className="px-3 text-text-tertiary">
          {t("None that you can read.")}
        </p>
      )}
      {all.length > 1 ? (
        <p className="px-3 pt-1 text-xs text-text-tertiary">{t("Clear the ones that you do not want in the questions.")}</p>
      ) : null}
      {viewer.anonymous && viewer.restrictedHidden && boot.mode !== "embed" ? (
        <p className="px-3 pt-2 text-xs text-text-secondary">
          {t("There are more documents for the members of the project:")}{" "}
          <a href={viewer.loginUrl} className="underline">
            {t("sign in with your account")}
          </a>
          .
        </p>
      ) : null}
    </div>
  );
}
