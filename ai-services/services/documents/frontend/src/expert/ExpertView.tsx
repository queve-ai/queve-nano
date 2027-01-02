// The root of an expert: the side bar with its documents, the conversation and, when a citation or a
// document is opened, the viewer (docs/design/documents.md, 3). The address says what the viewer
// shows (docs/<document>?hl=<passage>#<anchor>), so that the citations are links and «back»
// closes it; the conversation and the documents marked as the scope do not depend on it.
import { ExternalLink, Maximize2, Menu, Minimize2, SquarePen, X } from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Shell } from "../app/Shell";
import { Sidebar, type SidebarSection } from "../app/Sidebar";
import { collectionOf } from "../app/boot";
import { useApp, useNarrow, useTitle } from "../app/context";
import { currentLocation, navigate, type Route } from "../app/router";
import { toParent } from "../app/embed";
import { useLoad } from "../app/useFetch";
import { documentsOf } from "../sources/api";
import { Thumb } from "../viewer/Thumb";
import { showsPdf, ViewerPanel } from "../viewer/ViewerPanel";
import { Chat } from "../chat/Chat";
import { CitationContext } from "../chat/Citation";
import { Composer, type ComposerHandle } from "../chat/Composer";
import { DocumentsPanel } from "../sources/DocumentsPanel";
import { only, searched, type Scope } from "../sources/scope";
import { Notices } from "../chat/Notices";
import { browserStore } from "../history/browser";
import { HistoryPanel } from "../history/HistoryPanel";
import { serverStore } from "../history/server";
import { newId, titleOf, type Conversation } from "../history/store";
import type { Source } from "../chat/types";
import type { CollectionDocuments, DocumentSummary } from "../sources/types";
import type { ViewerTarget } from "../viewer/types";
import { useChat } from "../chat/useChat";

import { expertApi, projectTree } from "./api";
import { t } from "../texts";

const ManageView = lazy(() => import("./ManageView"));

interface Citations {
  url: string;
  all: Source[];
  index: number;
}

export function ExpertView({ route }: { route: Route }) {
  const { boot, setSidebarOpen, frameMode } = useApp();
  const assistant = collectionOf(boot)!;
  const narrow = useNarrow();
  const composer = useRef<ComposerHandle>(null);
  const api = expertApi(assistant.id);
  const { data } = useLoad(assistant.hasDocuments ? () => documentsOf(api, boot.base) : null, assistant.id);
  const own = useMemo(() => (assistant.hasDocuments ? (data ?? null) : []), [assistant.hasDocuments, data]);
  // All the experts of the project at once: their documents in a tree, and the questions to all of
  // them, led by this one (experts: "all" in the API).
  const canEveryone = boot.mode !== "embed" && assistant.hasDocuments && assistant.otherExperts > 0;
  const [everyone, setEveryone] = useState(false);
  const project = useLoad(canEveryone && everyone ? () => projectTree(assistant.id) : null, assistant.id);
  const experts = useMemo<CollectionDocuments[] | null>(() => (everyone
    ? (project.data ?? null)
    : own && [{ id: assistant.id, name: assistant.name, url: boot.base, chatOpen: assistant.chatOpen, norms: assistant.norms, documents: own }]
  ), [everyone, project.data, own, assistant, boot.base]);
  const documents = useMemo(() => experts?.flatMap((e) => e.documents) ?? null, [experts]);
  const [scope, setScope] = useState<Scope>(null);
  const marked = useMemo(() => searched(scope), [scope]);
  const switchEveryone = useCallback((on: boolean) => {
    // Back to this expert alone, what was marked of it stays marked.
    if (!on && scope !== null && own) {
      const kept = scope.filter((e) => own.some((d) => d.id === e.document));
      setScope(kept.every((e) => e.mode === "search") && kept.length === own.length ? null : kept);
    } else if (on && scope !== null) {
      setScope(null);
    }
    setEveryone(on);
  }, [scope, own]);
  const [citations, setCitations] = useState<Citations | null>(null);
  const extra = useMemo(() => (everyone ? { experts: "all" } : {}), [everyone]);
  const chat = useChat({ api, extra, norms: assistant.norms, documents: marked });

  // The history of an expert: in the server for who is in its project, as in a notebook; for the others, and inside another web, in the browser.
  const kept = boot.mode === "page" && boot.viewer.member;
  const store = useMemo(() => (kept ? serverStore(api, assistant.id) : browserStore(assistant.id)), [kept, api, assistant.id]);
  const [stored, setStored] = useState<boolean | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversation, setConversation] = useState(() => newId());
  // The viewer over the whole app (sidebar and conversation hidden), not the browser in full screen.
  const [wide, setWide] = useState(false);
  const refresh = useCallback(() => store.list().then(setConversations).catch(() => undefined), [store]);
  useEffect(() => {
    // Nothing after the view is gone: the browser store answers later (and in the tests, maybe after their end).
    let live = true;
    void store.available().then(async (ok) => {
      if (!live) return;
      setStored(ok);
      if (!ok) return;
      const list = await store.list().catch(() => []);
      if (live) setConversations(list);
    });
    return () => {
      live = false;
    };
  }, [store]);
  useEffect(() => {
    const messages = chat.messages;
    if (!stored || !messages.length || messages.some((m) => m.status === "pending" || m.status === "streaming")) return;
    const known = conversations.find((c) => c.id === conversation);
    const now = Date.now();
    void store.save({ id: conversation, assistant: assistant.id, title: known?.title ?? titleOf(messages),
                        createdAt: known?.createdAt ?? now, updatedAt: now, messages }).then(refresh).catch(() => undefined);
    // Saved when an answer ends; the list itself does not save.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chat.messages, stored]);

  // Inside another web, ?q= is the first question.
  const asked = useRef(false);
  useEffect(() => {
    const question = boot.mode === "embed" ? new URLSearchParams(window.location.search).get("q")?.trim() : "";
    if (!question || asked.current || !assistant.chatOpen) return;
    asked.current = true;
    void chat.ask(question.slice(0, 1000));
  }, [boot.mode, assistant.chatOpen, chat]);

  // Opened at the address of a document: the questions go to that document, as in its page.
  const firstDoc = useRef(route.name === "doc" ? route.doc : "");
  useEffect(() => {
    if (!firstDoc.current || !documents) return;
    const found = documents.find((d) => d.slug === firstDoc.current);
    if (found) setScope(only(documents.map((d) => d.id), [found.id]));
    firstDoc.current = "";
  }, [documents]);

  const where = currentLocation();
  const here = route.name === "doc" ? where.pathname + where.search + where.hash : "";
  const target: ViewerTarget | null =
    route.name === "doc"
      ? {
          base: route.base,
          doc: route.doc,
          chunk: route.highlight,
          element: route.element ?? null,
          page: route.page,
          anchor: route.anchor,
          ...(citations && citations.url === here ? { citations: citations.all, index: citations.index } : {}),
        }
      : null;
  const viewedTitle = target ? documents?.find((d) => d.url === `${target.base}docs/${target.doc}`)?.title : undefined;
  useTitle(route.name === "manage" ? "" : viewedTitle ? `${viewedTitle} · ${assistant.name}` : assistant.name);

  const openCitation = useCallback((source: Source, all: Source[]) => {
    if (!source.url) return;
    setCitations({ url: source.url, all: all.filter((s) => s.url), index: all.filter((s) => s.url).indexOf(source) });
    setSidebarOpen(false);
    navigate(source.url);
  }, [setSidebarOpen]);
  const openDocument = useCallback((doc: DocumentSummary) => {
    setSidebarOpen(false);
    navigate(doc.url);
  }, [setSidebarOpen]);
  const closeViewer = useCallback(() => {
    setWide(false);
    navigate(boot.base);
    setTimeout(() => composer.current?.focus(), 0);
  }, [boot.base]);
  const newConversation = useCallback(() => {
    chat.reset();
    setConversation(newId());
    setSidebarOpen(false);
    setTimeout(() => composer.current?.focus(), 0);
  }, [chat, setSidebarOpen]);
  const openConversation = useCallback(async (listed: Conversation) => {
    const found = await store.get(listed.id).catch(() => undefined);        // the list of the server comes without the messages
    if (!found) return refresh();
    chat.reset(found.messages);
    setConversation(found.id);
    setSidebarOpen(false);
    if (route.name !== "chat") navigate(boot.base);
  }, [chat, setSidebarOpen, route.name, boot.base, store, refresh]);
  // The thumbnail of the page of a source, when its document is seen in PDF and the page is known.
  const pdfs = useMemo(() => new Map((documents ?? []).map((d) => [d.url, showsPdf(d) ? d.pdf : null])), [documents]);
  const thumbnail = useCallback(
    (source: Source) => {
      const pdf = pdfs.get(source.url.split(/[?#]/)[0]);
      const page = source.boxes?.[0]?.[0] ?? source.page;
      return pdf && page ? <Thumb pdf={pdf} page={page} /> : null;
    },
    [pdfs],
  );

  const scopeLabel = useMemo(() => {
    if (everyone && scope === null) return t("all the experts of the project");
    if (!marked?.length) return null;
    if (marked.length === 1) {
      const title = documents?.find((d) => d.id === marked[0])?.title;
      return title ? `«${title}»` : t("one document");
    }
    return t("{0} of {1} documents{2}", marked.length, documents?.length ?? marked.length, everyone ? t(" of the project") : "");
  }, [scope, marked, documents, everyone]);
  const noneMarked = marked !== null && marked.length === 0;

  const sections: SidebarSection[] = [
    ...(assistant.hasDocuments
      ? [{ id: "documents", title: t("Documents"), content: (
          <DocumentsPanel experts={experts} tree={everyone} scope={scope} onScope={setScope} onOpen={openDocument}
                          everyone={canEveryone ? { on: everyone, others: assistant.otherExperts, onChange: switchEveryone } : null} />
        ) }]
      : []),
    ...(stored
      ? [{ id: "conversations", title: t("Conversations"), content: (
          <HistoryPanel conversations={conversations} current={conversation} onOpen={(found) => void openConversation(found)}
                        note={kept ? t("Only you see them, in any of your devices. They are deleted after {0} days without using them.", assistant.conversationDays) : t("They are only in this browser.")}
                        onRename={(found, title) => void store.get(found.id).then((full) => full && store.save({ ...full, title })).then(refresh)}
                        onDelete={(found) => void store.remove(found.id).then(() => { if (found.id === conversation) newConversation(); return refresh(); })} />
        ) }]
      : []),
  ];
  const placeholder = !assistant.answers
    ? t("Publish a document to be able to ask")
    : !assistant.hasDocuments
      ? t("Write your question")
    : noneMarked
      ? t("Select a document to be able to ask")
      : marked?.length === 1
        ? t("Ask this document, or ask for a summary")
        : everyone
          ? t("Ask the experts of the project")
          : t("Ask the documents");

  return (
    <CitationContext.Provider value={{ open: openCitation, thumbnail }}>
      <Shell
        sidebar={<Sidebar sections={sections} onNewConversation={newConversation} />}
        rail={
          <button type="button" onClick={newConversation} aria-label={t("New conversation")} title={t("New conversation")}
                  className="grid h-9 w-9 place-items-center rounded-lg hover:bg-surface-hover">
            <SquarePen size={18} aria-hidden />
          </button>
        }
        aside={target ? <ViewerPanel target={target} onClose={closeViewer} onCitation={openCitation}
                                     wide={wide} onWide={setWide} /> : null}
        asideLabel={t("Viewer of the document")}
        onCloseAside={closeViewer}
        asideOnly={wide && Boolean(target)}
      >
        <header className="flex h-14 shrink-0 items-center gap-1 px-3">
          {narrow ? (
            <button type="button" onClick={() => setSidebarOpen(true)} aria-label={t("Open the menu")} className="rounded-lg p-2 hover:bg-surface-hover">
              <Menu size={20} aria-hidden />
            </button>
          ) : null}
          <h1 className="min-w-0 truncate px-2 text-lg font-semibold">{assistant.name}</h1>
          {boot.mode === "embed" ? (
            <span className="ml-auto flex items-center gap-1">
              <a href={boot.base} target="_blank" rel="noopener" className="flex items-center gap-1 rounded-lg px-2 py-1 text-sm hover:bg-surface-hover">
                <ExternalLink size={15} aria-hidden /> {t("Open in")} {boot.brand.name}
              </a>
              {frameMode ? (
                <>
                  <button type="button" onClick={() => toParent(boot, frameMode === "full" ? "queve:shrink" : "queve:expand")}
                          aria-label={frameMode === "full" ? t("Reduce") : t("Enlarge")} className="rounded-lg p-2 hover:bg-surface-hover">
                    {frameMode === "full" ? <Minimize2 size={16} aria-hidden /> : <Maximize2 size={16} aria-hidden />}
                  </button>
                  <button type="button" onClick={() => toParent(boot, "queve:close")} aria-label={t("Close the expert")} className="rounded-lg p-2 hover:bg-surface-hover">
                    <X size={16} aria-hidden />
                  </button>
                </>
              ) : null}
            </span>
          ) : null}
        </header>
        {route.name === "manage" && boot.viewer.manage ? (
          <Suspense fallback={<p className="p-6 text-text-secondary">{t("Loading the management…")}</p>}>
            <ManageView path={route.path} />
          </Suspense>
        ) : (
        <>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {chat.messages.length ? (
            <Chat messages={chat.messages} />
          ) : (
            <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center gap-3 px-6 text-center">
              <img src={boot.brand.icon} alt="" className="h-12 w-12" />
              <p className="text-2xl font-semibold">{assistant.name}</p>
              {assistant.description ? <p className="whitespace-pre-line text-text-secondary">{assistant.description}</p> : null}
            </div>
          )}
        </div>
        <div className="mx-auto w-full max-w-3xl px-3">
          {!assistant.answers ? (
            <p role="status" className="mb-2 rounded-lg border-l-4 border-text-warning bg-surface-secondary px-3 py-2 text-sm">
              {t("This expert has no published documents yet: nobody can ask it, and the members of the project do not see it.")}
              {boot.viewer.manage ? <> <a href={`${boot.base}manage/`} className="underline">{t("Add and publish its documents")}</a>.</> : null}
            </p>
          ) : !assistant.chatOpen ? (
            <p role="status" className="mb-2 rounded-lg border-l-4 border-text-warning bg-surface-secondary px-3 py-2 text-sm">
              {t("The chat of this expert is closed now. You can go on reading and searching.")}
            </p>
          ) : null}
          <Composer
            ref={composer}
            placeholder={placeholder}
            disabled={!assistant.answers || noneMarked}
            busy={chat.busy}
            canSearch={assistant.hasDocuments}
            onAsk={(question) => (assistant.chatOpen ? chat.ask(question) : chat.search(question))}
            onSearch={chat.search}
            onStop={chat.stop}
          />
          <Notices scopeLabel={scopeLabel} onClearScope={() => setScope(null)} />
        </div>
        </>
        )}
      </Shell>
    </CitationContext.Provider>
  );
}
