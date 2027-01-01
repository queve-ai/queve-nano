// The root of «My documents» (docs/design/documents-service.md, 3.1), in a chunk of its own: what the person has
// converted in the project, from the chat or in batches. On the left, «Upload documents», the batches and the
// documents; in the centre, instead of a chat, the document with what the AI did (or a batch, or the form of a new
// one, or the review of a conversion); on the right, the viewer of the experts. No chat: to ask some documents there
// are the chat and the notebooks. Its data come through the routes of any collection (collections/{c}).
import { FileText, Folder, Menu, Upload as UploadIcon } from "lucide-react";
import { useCallback, useMemo } from "react";
import { collectionOf } from "../app/boot";
import { useApp, useNarrow, useTitle } from "../app/context";
import { currentLocation, navigate, type Route } from "../app/router";
import { Shell } from "../app/Shell";
import { Sidebar, type SidebarSection } from "../app/Sidebar";
import { useLoad } from "../app/useFetch";
import { Button } from "../forms/ui";
import { registerCollection } from "../sources/api";
import { Review } from "../sources/Review";
import { ViewerPanel } from "../viewer/ViewerPanel";
import type { ViewerTarget } from "../viewer/types";
import { batches, collectionApi, myDocuments, type MyDocument } from "./api";
import { BatchView, plural } from "./BatchView";
import { DocumentCard } from "./DocumentCard";
import { Upload } from "./Upload";
import { language, t } from "../texts";

function byFolder(documents: MyDocument[]): [string, MyDocument[]][] {
  const groups = new Map<string, MyDocument[]>();
  documents.forEach((d) => groups.set(d.folder || t("On their own"), [...(groups.get(d.folder || t("On their own")) ?? []), d]));
  return [...groups].sort(([a], [b]) => b.localeCompare(a, language()));
}

export default function MyDocumentsView({ route }: { route: Route }) {
  const { boot, setSidebarOpen } = useApp();
  const narrow = useNarrow();
  const collection = collectionOf(boot)!;
  const api = collectionApi(collection.id);
  registerCollection(boot.base, api);
  const docs = useLoad(() => myDocuments(api, boot.base), collection.id);
  const lots = useLoad(collection.batches ? () => batches() : null, `batches-${collection.id}`);
  const query = new URLSearchParams(currentLocation().search);
  const batchId = route.name === "chat" ? query.get("lote") : null;
  const uploading = route.name === "chat" && query.has("subir") && Boolean(collection.batches);
  const documents = docs.data ?? [];
  const current = route.name === "doc" ? documents.find((d) => d.slug === route.doc) : undefined;
  const reviewing = route.name === "manage" && route.path[0] === "docs" && route.path[2] === "v" && route.path[4] === "review"
    ? { slug: route.path[1], number: Number(route.path[3]) } : null;
  const reviewed = reviewing ? documents.find((d) => d.slug === reviewing.slug) : undefined;
  useTitle(current ? t("{0} · My documents", current.title) : uploading ? t("Upload documents") : t("My documents"));

  const target: ViewerTarget | null = route.name === "doc"
    ? { base: route.base, doc: route.doc, chunk: route.highlight, element: route.element ?? null, page: route.page, anchor: route.anchor }
    : null;
  const go = useCallback((url: string) => {
    setSidebarOpen(false);
    navigate(url);
  }, [setSidebarOpen]);
  const reload = useCallback(() => {
    docs.reload();
    lots.reload();
  }, [docs, lots]);

  const running = useMemo(() => (lots.data ?? []).filter((b) => b.active).length, [lots.data]);

  const sections: SidebarSection[] = [
    ...(collection.batches ? [{ id: "batches", title: t("Batches"), content: (
      lots.data?.length ? (
        <ul className="flex flex-col">
          {lots.data.map((b) => (
            <li key={b.id}>
              <button type="button" onClick={() => go(`${boot.base}?lote=${b.id}`)} aria-current={batchId === b.id ? "true" : undefined}
                      className={`flex w-full flex-col rounded-lg px-3 py-1.5 text-left hover:bg-surface-hover ${batchId === b.id ? "bg-surface-active" : ""}`}>
                <span className="truncate">{b.folder || b.title}</span>
                <span className="text-xs text-text-tertiary">
                  {b.active ? t("{0} · {1} of {2}", b.status_label, b.documents.done, b.documents.total) : plural(b.documents.total, t("document"), t("documents"))}
                  {b.documents.doubtful ? t(" · {0} with doubts", b.documents.doubtful) : ""}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : <p className="px-3 text-xs text-text-tertiary">{lots.loading ? t("Loading…") : t("Nothing here yet.")}</p>
    ) }] : []),
    { id: "documents", title: t("Documents"), content: (
      documents.length ? (
        <ul className="flex flex-col">
          {byFolder(documents).map(([folder, items]) => (
            <li key={folder}>
              <p className="flex items-center gap-1.5 px-3 pt-1 text-[0.7rem] text-text-tertiary"><Folder size={12} aria-hidden /> {folder}</p>
              <ul>
                {items.map((d) => (
                  <li key={d.id}>
                    <a href={d.url} onClick={(e) => { e.preventDefault(); go(d.url); }} aria-current={current?.id === d.id ? "page" : undefined}
                       className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 hover:bg-surface-hover ${current?.id === d.id ? "bg-surface-active" : ""}`}>
                      <FileText size={14} aria-hidden className="shrink-0 text-text-secondary" />
                      <span className="min-w-0 truncate">{d.title}</span>
                    </a>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      ) : <p className="px-3 text-xs text-text-tertiary">{docs.loading ? t("Loading…") : t("Nothing here yet.")}</p>
    ) },
  ];

  // Inside the window of the chat (docs/design/chat-processor.md): the review alone, and «Accept and attach» tells the
  // window (its parent, the chat of the same origin) that it can attach the text, with the corrections.
  if (query.get("embed") === "chat" && reviewing) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3 overflow-y-auto p-3">
        <div className="flex flex-wrap items-center gap-2">
          <p className="min-w-0 flex-1 truncate font-semibold">{reviewed ? t("Review «{0}»", reviewed.title) : t("Loading…")}</p>
          <Button kind="primary" disabled={!reviewed}
                  onClick={() => window.parent.postMessage({ type: "queve-review-accepted", doc: reviewed?.id }, window.location.origin)}>
            {t("Accept and attach")}
          </Button>
        </div>
        {reviewed ? <Review api={api} base={boot.base} slug={reviewing.slug} doc={reviewed.id} number={reviewing.number} onChanged={reload} /> : null}
      </div>
    );
  }

  let centre;
  if (reviewing) {
    centre = reviewed
      ? <Review api={api} base={boot.base} slug={reviewing.slug} doc={reviewed.id} number={reviewing.number} onChanged={reload} />
      : <p className="text-text-secondary">{t("Loading…")}</p>;
  } else if (route.name === "doc") {
    centre = current
      ? <DocumentCard api={api} base={boot.base} id={current.id} project={boot.project.address} collection={collection.id}
                      onRemoved={() => { reload(); navigate(boot.base); }} />
      : <p className="text-text-secondary">{docs.loading ? t("Loading…") : t("That document does not exist.")}</p>;
  } else if (uploading) {
    centre = <Upload onOrdered={(b) => { lots.reload(); navigate(`${boot.base}?lote=${b.id}`); }} />;
  } else if (batchId) {
    centre = <BatchView base={boot.base} id={batchId} documents={documents} onProgress={reload} project={boot.project.address}
                        collection={collection.id} />;
  } else {
    centre = (
      <div className="flex flex-col gap-3">
        <h1 className="text-lg font-semibold">{t("My documents")}</h1>
        <p className="text-sm text-text-secondary">
          {t("What you have converted in this project, only for you: each document with its text, its doubts and what the AI made with it. They are kept for 30 days from the last time you use them.")}
        </p>
        {collection.batches ? (
          <div><Button kind="primary" onClick={() => go(`${boot.base}?subir`)}><UploadIcon size={15} aria-hidden /> {t("Upload documents")}</Button></div>
        ) : <p className="text-sm text-text-secondary">{t("This project does not offer the service «Documents»: no batches can be uploaded.")}</p>}
        {running ? <p className="text-sm">{t("{0} batch(es) in progress.", running)}</p> : null}
      </div>
    );
  }

  return (
    <Shell
      sidebar={<Sidebar sections={sections} />}
      rail={collection.batches ? (
        <button type="button" onClick={() => go(`${boot.base}?subir`)} aria-label={t("Upload documents")} title={t("Upload documents")}
                className="grid h-9 w-9 place-items-center rounded-lg hover:bg-surface-hover">
          <UploadIcon size={18} aria-hidden />
        </button>
      ) : undefined}
      aside={target ? <ViewerPanel target={target} onClose={() => navigate(boot.base)} onCitation={() => undefined} /> : null}
      asideLabel={t("Viewer of the document")}
      onCloseAside={() => navigate(boot.base)}
    >
      <header className="flex h-14 shrink-0 items-center gap-1 px-3">
        {narrow ? (
          <button type="button" onClick={() => setSidebarOpen(true)} aria-label={t("Open the menu")} className="rounded-lg p-2 hover:bg-surface-hover">
            <Menu size={20} aria-hidden />
          </button>
        ) : null}
        <p className="min-w-0 truncate px-2 text-lg font-semibold">{t("My documents")}</p>
        {collection.batches && !uploading ? (
          <span className="ml-auto"><Button onClick={() => go(`${boot.base}?subir`)}>{t("Upload documents")}</Button></span>
        ) : null}
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-4xl px-4 py-4">{centre}</div>
      </div>
    </Shell>
  );
}
