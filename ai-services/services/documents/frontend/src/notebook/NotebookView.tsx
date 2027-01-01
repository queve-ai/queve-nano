// The root of a notebook (docs/design/notebooks.md, 5), in a chunk of its own, with the disposition of Gemini Notebook
// over the common pieces: «Sources» and the conversations on the left; the chat in the centre, with the overview of
// the notebook and its questions while it is empty; «Studio» on the right, with the materials and the notes, which
// gives way to the viewer when a citation or a source is opened. Its conversations are kept in the server
// (history/server.ts); its sources come through the routes of any collection (collections/{c}). In a notebook of the
// project (docs/design/notebooks.md, 11), a member neither adds sources nor generates materials, keeps private notes
// and, if it is shared with «Only the chat», sees only the chat; «Share» shares it, for an owner.
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import { Check, Loader2, Menu, MoreVertical, Pin, Plus, Settings2, Share2, Sparkles, SquarePen, Users } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "@queve/ui-kit/api";
import { collectionOf } from "../app/boot";
import { useApp, useNarrow, useTitle } from "../app/context";
import { currentLocation, leave, navigate, type Route } from "../app/router";
import { Shell } from "../app/Shell";
import { Sidebar, type SidebarSection } from "../app/Sidebar";
import { useLoad } from "../app/useFetch";
import { Chat } from "../chat/Chat";
import { CitationContext } from "../chat/Citation";
import { Composer, type ComposerHandle } from "../chat/Composer";
import { Markdown } from "../chat/Markdown";
import { Notices } from "../chat/Notices";
import type { Message, Source } from "../chat/types";
import { useChat } from "../chat/useChat";
import { Button, Confirm, Notice } from "../forms/ui";
import { HistoryPanel } from "../history/HistoryPanel";
import { serverStore } from "../history/server";
import { newId, titleOf, type Conversation } from "../history/store";
import { forgetDocuments, registerCollection } from "../sources/api";
import { Review } from "../sources/Review";
import { searched, withMode, type Scope } from "../sources/scope";
import { Thumb } from "../viewer/Thumb";
import { showsPdf, ViewerPanel } from "../viewer/ViewerPanel";
import type { ViewerTarget } from "../viewer/types";
import {
  collectionApi, createNote, deleteMaterial, deleteNote, deleteNotebook, material, materialToSource, materials, notebook,
  noteToSource, notes, removeSource, renameSource, requestMaterial, saveNote, saveNotebook, shareNotebook, sources,
  type Material, type MaterialKind, type NotebookData, type Note, type SourceRow,
} from "./api";
import { ChatSettings } from "./ChatSettings";
import { NoteView } from "./NoteView";
import { ShareDialog } from "./ShareDialog";
import { AddSources, SourcesPanel } from "./SourcesPanel";
import { StudioPanel, type Options } from "./StudioPanel";
import { t } from "../texts";

interface Citations {
  url: string;
  all: Source[];
  index: number;
}

type Open = { kind: "material"; material: Material } | { kind: "note"; note: Note | null } | null;

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** Repeat `work` every `ms` while `on`. */
function usePolling(on: boolean, ms: number, work: () => void): void {
  const latest = useRef(work);
  latest.current = work;
  useEffect(() => {
    if (!on) return;
    const timer = setInterval(() => latest.current(), ms);
    return () => clearInterval(timer);
  }, [on, ms]);
}

function Overview({ info, rows, canAdd, yours, onAdd, onAsk }: {
  info: NotebookData | null; rows: SourceRow[] | null; canAdd: boolean; yours: boolean; onAdd: () => void; onAsk: (q: string) => void;
}) {
  const { boot } = useApp();
  const ready = rows?.filter((r) => r.ready).length ?? 0;
  const overview = info?.overview;
  const converting = rows?.some((r) => !r.ready && r.status !== "failed");
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 px-6 py-8" data-testid="overview">
      <div className="flex items-center gap-3">
        <img src={boot.brand.icon} alt="" className="h-10 w-10" />
        <div>
          <p className="text-2xl font-semibold">{info?.name ?? collectionOf(boot)!.name}</p>
          <p className="text-sm text-text-secondary">{plural(rows?.length ?? 0, t("source"), t("sources"))}</p>
        </div>
      </div>
      {!rows?.length ? (
        <div className="flex flex-col items-start gap-2 rounded-2xl border border-dashed border-border-medium p-5">
          <p className="font-medium">{t("Add your sources to start")}</p>
          <p className="text-sm text-text-secondary">
            {t("Class notes, articles, slides, websites or copied text. Then ask them: the notebook answers only with them, and cites where each answer comes from; and in «Studio» it makes guides, flashcards, quizzes and more.")}
          </p>
          {canAdd ? <Button kind="primary" onClick={onAdd}><Plus size={16} aria-hidden /> {t("Add sources")}</Button> : null}
        </div>
      ) : overview?.status === "ready" && overview.result ? (
        <>
          <div className="rounded-2xl bg-surface-secondary p-4">
            <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-text-secondary"><Sparkles size={14} aria-hidden /> {yours ? t("Overview of your sources") : t("Overview of the sources")}</p>
            <Markdown text={overview.result.summary ?? ""} sources={overview.sources} />
          </div>
          {(overview.result.questions as string[] | undefined)?.length ? (
            <div className="flex flex-wrap gap-2" aria-label={t("Suggested questions")}>
              {(overview.result.questions as string[]).map((q) => (
                <button key={q} type="button" onClick={() => onAsk(q)} disabled={!ready}
                        className="rounded-full border border-border-medium px-3 py-1.5 text-left text-sm hover:bg-surface-hover disabled:opacity-50">
                  {q}
                </button>
              ))}
            </div>
          ) : null}
        </>
      ) : overview?.status === "pending" || converting ? (
        <p className="flex items-center gap-2 text-text-secondary">
          <Loader2 size={16} className="animate-spin" aria-hidden /> {converting ? t("Reading the sources…") : t("Preparing the overview of the sources…")}
        </p>
      ) : ready ? (
        <p className="text-text-secondary">{overview?.status === "failed" ? t("The overview could not be prepared. It will be made again when you add or remove a source. ") : ""}{yours ? t("Ask your sources whatever you want.") : t("Ask the sources of the notebook whatever you want.")}</p>
      ) : null}
    </div>
  );
}

export default function NotebookView({ route }: { route: Route }) {
  const { boot, setSidebarOpen } = useApp();
  const narrow = useNarrow();
  const collection = collectionOf(boot)!;
  const nb = collection.notebook!;
  const api = collectionApi(collection.id);
  registerCollection(boot.base, api);
  const composer = useRef<ComposerHandle>(null);

  const info = useLoad(() => notebook(nb.api), `notebook-${collection.id}`);
  // A member of a notebook shared with «Only the chat» sees neither its sources nor «Studio».
  const full = info.data?.studio ?? nb.studio;
  const docs = useLoad(() => sources(api, boot.base), `sources-${collection.id}`);
  const studio = useLoad(full ? () => materials(nb.api) : null, `materials-${collection.id}`);
  const memo = useLoad(full ? () => notes(nb.api) : null, `notes-${collection.id}`);
  const rows = docs.data;
  const name = info.data?.name ?? collection.name;
  const manage = info.data?.manage ?? boot.viewer.manage;
  const canAdd = manage && nb.canAdd;
  const shared = info.data ? info.data.scope === "project" : nb.shared;
  // Generates its materials and writes the notes of the notebook: in one of the project, who manages it.
  const edits = info.data?.edits ?? (!shared || manage);
  // Generates materials: a member too, their own, if the owner lets them.
  const canMake = info.data?.canMake ?? edits;
  const yours = !shared || manage;
  const ready = useMemo(() => (rows ?? []).filter((r) => r.ready), [rows]);
  const readyIds = useMemo(() => ready.map((r) => r.id), [ready]);

  // Which sources the chat and the materials use: all, at first; a source that becomes ready is used too.
  const [scope, setScope] = useState<Scope>(null);
  const known = useRef<Set<number>>(new Set());
  useEffect(() => {
    const fresh = readyIds.filter((id) => !known.current.has(id));
    readyIds.forEach((id) => known.current.add(id));
    if (fresh.length && scope !== null) setScope(withMode(scope, readyIds, fresh, "search"));
  }, [readyIds, scope]);
  const marked = useMemo(() => {
    const found = searched(scope);
    return found === null ? null : found.filter((id) => readyIds.includes(id));
  }, [scope, readyIds]);

  const chat = useChat({ api, norms: false, documents: marked });

  // The conversations, in the server.
  const store = useMemo(() => serverStore(nb.api, collection.id), [nb.api, collection.id]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversation, setConversation] = useState(() => newId());
  const refresh = useCallback(() => store.list().then(setConversations).catch(() => undefined), [store]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  useEffect(() => {
    const messages = chat.messages;
    if (!messages.length || messages.some((m) => m.status === "pending" || m.status === "streaming")) return;
    const found = conversations.find((c) => c.id === conversation);
    const now = Date.now();
    void store.save({ id: conversation, assistant: collection.id, title: found?.title ?? titleOf(messages),
                      createdAt: found?.createdAt ?? now, updatedAt: now, messages }).then(refresh).catch(() => undefined);
    // Saved when an answer ends.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chat.messages]);

  // What is still being made: the sources, while they are converted; the materials and the overview.
  const converting = Boolean(rows?.some((r) => !r.ready && r.status !== "failed"));
  const making = Boolean(studio.data?.materials.some((m) => m.status === "pending")) || info.data?.overview?.status === "pending";
  usePolling(converting, 3000, docs.reload);
  usePolling(making, 4000, () => {
    studio.reload();
    info.reload();
  });
  const wasConverting = useRef(false);
  useEffect(() => {
    if (wasConverting.current && !converting) {
      forgetDocuments();
      info.reload();
      studio.reload();
      setTimeout(() => info.reload(), 2000);      // its overview starts when the last one is published
    }
    wasConverting.current = converting;
  }, [converting, info, studio]);

  // The panel «Studio»: a material or a note open in it, and on a phone whether it is shown.
  const [open, setOpen] = useState<Open>(null);
  const [studioOpen, setStudioOpen] = useState(false);
  const [problem, setProblem] = useState("");
  const [adding, setAdding] = useState(() => new URLSearchParams(currentLocation().search).has("fuentes"));
  const [settings, setSettings] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [title, setTitle] = useState(name);
  const [saved, setSaved] = useState<string>("");
  const [citations, setCitations] = useState<Citations | null>(null);
  const [wide, setWide] = useState(false);
  useEffect(() => {
    if (new URLSearchParams(currentLocation().search).has("fuentes")) navigate(boot.base, true);
  }, [boot.base]);

  const openMaterial = useCallback(async (m: Material) => {
    setOpen({ kind: "material", material: m });
    setStudioOpen(true);
    if (m.status === "ready") {
      try {
        setOpen({ kind: "material", material: await material(nb.api, m.id) });
      } catch {
        /* the list stays */
      }
    }
  }, [nb.api]);
  // An open material that was being made: its result, when it is ready.
  const listed = studio.data?.materials;
  useEffect(() => {
    if (open?.kind !== "material" || open.material.status !== "pending") return;
    const now = listed?.find((m) => m.id === open.material.id);
    if (now && now.status !== "pending") void openMaterial(now);
  }, [listed, open, openMaterial]);

  const make = useCallback(async (kind: MaterialKind, options: Options) => {
    setProblem("");
    try {
      await requestMaterial(nb.api, kind, options as Record<string, string>, marked);
      studio.reload();
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : t("The material could not be asked for."));
    }
  }, [nb.api, marked, studio]);

  const ask = useCallback((question: string) => {
    setSidebarOpen(false);
    if (narrow) setStudioOpen(false);
    if (route.name !== "chat") navigate(boot.base);
    void chat.ask(question);
  }, [chat, narrow, route.name, boot.base, setSidebarOpen]);

  // The viewer: the address says what it shows (docs/<fuente>?hl=<fragmento>#<ancla>).
  const where = currentLocation();
  const here = route.name === "doc" ? where.pathname + where.search + where.hash : "";
  const target: ViewerTarget | null = route.name === "doc"
    ? { base: route.base, doc: route.doc, chunk: route.highlight, element: route.element ?? null, page: route.page, anchor: route.anchor,
        ...(citations && citations.url === here ? { citations: citations.all, index: citations.index } : {}) }
    : null;
  const viewed = target ? rows?.find((r) => r.slug === target.doc)?.title : undefined;
  useTitle(viewed ? `${viewed} · ${name}` : name);
  const openCitation = useCallback((source: Source, all: Source[]) => {
    if (!source.url) return;
    const linked = all.filter((s) => s.url);
    setCitations({ url: source.url, all: linked, index: linked.indexOf(source) });
    setSidebarOpen(false);
    navigate(source.url);
  }, [setSidebarOpen]);
  const closeViewer = useCallback(() => {
    setWide(false);
    navigate(boot.base);
    setTimeout(() => composer.current?.focus(), 0);
  }, [boot.base]);
  const pdfs = useMemo(() => new Map((rows ?? []).map((r) => [r.url, showsPdf(r) ? r.pdf : null])), [rows]);
  const thumbnail = useCallback((source: Source) => {
    const pdf = pdfs.get(source.url.split(/[?#]/)[0]);
    const page = source.boxes?.[0]?.[0] ?? source.page;
    return pdf && page ? <Thumb pdf={pdf} page={page} /> : null;
  }, [pdfs]);

  const newConversation = useCallback(() => {
    chat.reset();
    setConversation(newId());
    setSidebarOpen(false);
    if (route.name !== "chat") navigate(boot.base);
    setTimeout(() => composer.current?.focus(), 0);
  }, [chat, setSidebarOpen, route.name, boot.base]);
  const openConversation = useCallback(async (found: Conversation) => {
    const full = await store.get(found.id).catch(() => undefined);
    chat.reset(full?.messages ?? found.messages);
    setConversation(found.id);
    setSidebarOpen(false);
    if (route.name !== "chat") navigate(boot.base);
  }, [chat, store, setSidebarOpen, route.name, boot.base]);

  // «Keep it in a note», under each answer.
  const keep = useCallback(async (message: Message) => {
    const at = chat.messages.indexOf(message);
    const question = at > 0 ? chat.messages[at - 1].text : "";
    try {
      await createNote(nb.api, { title: titleOf([{ ...message, role: "user", text: question || t("Answer") }]), text: message.text,
                                 sources: message.sources, origin: "answer" });
      setSaved(message.id);
      memo.reload();
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : t("The note could not be saved."));
    }
  }, [chat.messages, nb.api, memo]);
  const extras = useMemo(() => ({
    searching: yours ? t("Reading your sources…") : t("Reading the sources…"),
    actions: (message: Message) => (full && message.kind === "ask" && message.found !== false ? (
      <button type="button" onClick={() => void keep(message)} disabled={saved === message.id}
              className="flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-text-secondary hover:bg-surface-hover">
        {saved === message.id ? <Check size={14} aria-hidden /> : <Pin size={14} aria-hidden />}
        {saved === message.id ? t("In your notes") : t("Keep it in a note")}
      </button>
    ) : null),
  }), [keep, saved, full, yours]);

  const reviewing = route.name === "manage" && route.path[0] === "docs" && route.path[2] === "v" && route.path[4] === "review"
    ? { slug: route.path[1], number: Number(route.path[3]) } : null;
  const reviewed = reviewing ? rows?.find((r) => r.slug === reviewing.slug) : undefined;

  const noteEditor = open?.kind === "note" ? (
    <NoteView key={open.note?.id ?? "new"} note={open.note} canSource={canAdd} shared={shared} edits={edits}
              onSave={async (values) => {
                const found = open.note ? await saveNote(nb.api, open.note.id, values)
                  : await createNote(nb.api, { ...values, title: values.title || t("Note") });
                memo.reload();
                setOpen({ kind: "note", note: found });
                return found;
              }}
              onDelete={async (n) => { await deleteNote(nb.api, n.id); memo.reload(); setOpen(null); }}
              onSource={async (n) => { await noteToSource(nb.api, n.id); docs.reload(); memo.reload(); }} />
  ) : null;

  const studioPanel = (
    <StudioPanel kinds={studio.data?.kinds ?? []} materials={studio.data?.materials ?? []} notes={memo.data ?? []}
                 empty={!ready.length} problem={problem} open={open} onMake={(k, o) => void make(k, o)}
                 edits={edits} canMake={canMake} canSource={canAdd} shared={shared} audioMissing={info.data?.audioMissing}
                 audioWaits={info.data?.audioWaits}
                 onOpenMaterial={(m) => void openMaterial(m)} onBack={() => setOpen(null)} onAsk={ask}
                 onDeleteMaterial={async (m) => { await deleteMaterial(nb.api, m.id).catch(() => undefined); studio.reload(); if (open?.kind === "material" && open.material.id === m.id) setOpen(null); }}
                 onMaterialSource={async (m) => {
                   try { await materialToSource(nb.api, m.id); docs.reload(); } catch (error) {
                     setProblem(error instanceof ApiError ? error.message : t("It could not be converted."));
                   }
                 }}
                 onOpenNote={(n) => { setOpen({ kind: "note", note: n }); setStudioOpen(true); }}
                 onClose={narrow ? () => setStudioOpen(false) : undefined} noteEditor={noteEditor} />
  );

  const sections: SidebarSection[] = [
    ...(full ? [{ id: "sources", title: t("Sources"), content: (
      <SourcesPanel rows={rows} scope={scope} onScope={setScope} canAdd={canAdd} max={nb.sourcesMax} wordsOnly={info.data?.wordsOnly}
                    onAdd={() => { setSidebarOpen(false); setAdding(true); }}
                    onOpen={(r) => { setSidebarOpen(false); navigate(r.url); }}
                    onReview={(r) => { setSidebarOpen(false); navigate(`${boot.base}manage/docs/${r.slug}/v/${r.version}/review`); }}
                    onRename={async (r, t) => { if (t.trim() && t !== r.title) { await renameSource(api, r.id, t.trim()).catch(() => undefined); docs.reload(); } }}
                    onRemove={async (r) => { await removeSource(api, r.id).catch(() => undefined); forgetDocuments(); docs.reload(); info.reload(); }} />
    ) }] : []),
    { id: "conversations", title: t("Conversations"), content: (
      <HistoryPanel note={t("Only you see them, in any of your devices. They are deleted after {0} days without using them.", collection.conversationDays)}
                    conversations={conversations} current={conversation} onOpen={(c) => void openConversation(c)}
                    onRename={(c, t) => void store.get(c.id).then((full) => full && store.save({ ...full, title: t })).then(refresh)}
                    onDelete={(c) => void store.remove(c.id).then(() => { if (c.id === conversation) newConversation(); return refresh(); })} />
    ) },
  ];

  const scopeLabel = marked !== null && marked.length !== readyIds.length
    ? (marked.length === 1 ? `«${ready.find((r) => r.id === marked[0])?.title ?? t("one source")}»` : t("{0} of {1} sources", marked.length, readyIds.length))
    : null;
  const noneMarked = marked !== null && marked.length === 0;
  const placeholder = !ready.length ? (rows?.length ? t("Wait for your sources to be ready") : t("Add a source to start"))
    : noneMarked ? t("Select a source to ask") : t("Start writing…");

  const aside = target
    ? <ViewerPanel target={target} onClose={closeViewer} onCitation={openCitation} wide={wide} onWide={setWide} />
    : full && (!narrow || studioOpen) ? studioPanel : null;

  const centre = reviewing ? (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-5xl px-4 py-4">
        {reviewed ? <Review api={api} base={boot.base} slug={reviewing.slug} doc={reviewed.id} number={reviewing.number}
                            onChanged={() => docs.reload()} /> : <p className="text-text-secondary">{t("Loading…")}</p>}
      </div>
    </div>
  ) : (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {chat.messages.length ? <Chat messages={chat.messages} extras={extras} />
          : <Overview info={info.data} rows={rows} canAdd={canAdd} yours={yours} onAdd={() => setAdding(true)} onAsk={ask} />}
      </div>
      <div className="mx-auto w-full max-w-3xl px-3">
        {problem && !aside ? <div className="mb-2"><Notice tone="error">{problem}</Notice></div> : null}
        <Composer ref={composer} placeholder={placeholder} disabled={!ready.length || noneMarked} busy={chat.busy}
                  canSearch={ready.length > 0} onAsk={(q) => void chat.ask(q)} onSearch={chat.search} onStop={chat.stop} />
        <Notices scopeLabel={scopeLabel} onClearScope={() => setScope(null)} />
      </div>
    </>
  );

  return (
    <CitationContext.Provider value={{ open: openCitation, thumbnail }}>
      <Shell
        sidebarLabel={t("Notebook")}
        sidebar={<Sidebar sections={sections} onNewConversation={newConversation} />}
        rail={
          <>
            <button type="button" onClick={newConversation} aria-label={t("New conversation")} title={t("New conversation")}
                    className="grid h-9 w-9 place-items-center rounded-lg hover:bg-surface-hover">
              <SquarePen size={18} aria-hidden />
            </button>
            {canAdd ? (
              <button type="button" onClick={() => setAdding(true)} aria-label={t("Add sources")} title={t("Add sources")}
                      className="grid h-9 w-9 place-items-center rounded-lg hover:bg-surface-hover">
                <Plus size={18} aria-hidden />
              </button>
            ) : null}
          </>
        }
        aside={aside}
        asideLabel={target ? t("Viewer of the document") : t("Studio")}
        // The viewer, and a mind map, which is a wide tree, take half of the window.
        asideSize={target || (open?.kind === "material" && open.material.kind === "mind_map") ? "50%" : "34%"}
        onCloseAside={target ? closeViewer : () => setStudioOpen(false)}
        asideOnly={wide && Boolean(target)}
      >
        <header className="flex h-14 shrink-0 items-center gap-1 px-3">
          {narrow ? (
            <button type="button" onClick={() => setSidebarOpen(true)} aria-label={t("Open the menu")} className="rounded-lg p-2 hover:bg-surface-hover">
              <Menu size={20} aria-hidden />
            </button>
          ) : null}
          {renaming ? (
            <form className="min-w-0 flex-1" onSubmit={async (e) => {
              e.preventDefault();
              setRenaming(false);
              if (title.trim() && title !== name) {
                await saveNotebook(nb.api, { name: title.trim() }).catch(() => undefined);
                info.reload();
              }
            }}>
              <input autoFocus value={title} onChange={(e) => setTitle(e.target.value)} onBlur={(e) => e.currentTarget.form?.requestSubmit()}
                     maxLength={200} aria-label={t("Name of the notebook")}
                     className="w-full rounded-lg border border-border-medium bg-surface-primary px-2 py-1 text-lg font-semibold" />
            </form>
          ) : (
            <h1 className="min-w-0 truncate px-2 text-lg font-semibold">
              {manage ? (
                <button type="button" onClick={() => { setTitle(name); setRenaming(true); }} title={t("Change the name")}
                        className="max-w-full truncate rounded-lg px-1 hover:bg-surface-hover">{name}</button>
              ) : name}
            </h1>
          )}
          {shared && !renaming ? (
            <span className="flex shrink-0 items-center gap-1 rounded-full border border-border-medium px-2 py-0.5 text-xs text-text-secondary"
                  title={t("All the members of the project use it, each with their own conversations and notes")}>
              <Users size={12} aria-hidden /> {t("Of the project")}
            </span>
          ) : null}
          <span className="ml-auto flex items-center gap-1">
            {manage && info.data?.settings ? (
              <Button kind="ghost" className="whitespace-nowrap" onClick={() => setSettings(true)} aria-label={t("Set up the chat")} title={t("Set up the chat")}>
                <Settings2 size={16} aria-hidden /> {narrow ? null : t("Set up the chat")}
              </Button>
            ) : null}
            {info.data?.canShare ? (
              <Button kind="ghost" className="whitespace-nowrap" onClick={() => setSharing(true)} aria-label={t("Share")} title={t("Share with the members of the project")}>
                <Share2 size={16} aria-hidden /> {narrow ? null : t("Share")}
              </Button>
            ) : null}
            {narrow && full ? <Button onClick={() => setStudioOpen(true)}>{t("Studio")}</Button> : null}
            {manage ? (
              <Dropdown.Root>
                <Dropdown.Trigger asChild>
                  <button type="button" aria-label={t("More actions of the notebook")} className="rounded-lg p-2 hover:bg-surface-hover">
                    <MoreVertical size={18} aria-hidden />
                  </button>
                </Dropdown.Trigger>
                <Dropdown.Portal>
                  <Dropdown.Content align="end" sideOffset={4} className="z-50 min-w-[200px] rounded-xl border border-border-light bg-surface-dialog p-1 text-sm text-text-primary shadow-lg">
                    <Dropdown.Item onSelect={() => setDeleting(true)} className="cursor-pointer rounded-lg px-3 py-2 text-text-destructive outline-none data-[highlighted]:bg-surface-hover">
                      {t("Delete the notebook")}
                    </Dropdown.Item>
                  </Dropdown.Content>
                </Dropdown.Portal>
              </Dropdown.Root>
            ) : null}
          </span>
        </header>
        {centre}
      </Shell>
      {adding && canAdd ? (
        <AddSources api={api} count={rows?.length ?? 0} max={nb.sourcesMax} maxFileMb={info.data?.maxFileMb ?? 50}
                    onClose={() => setAdding(false)} onAdded={() => docs.reload()} />
      ) : null}
      {sharing && info.data ? (
        <ShareDialog notebook={info.data} project={boot.project.name} onClose={() => setSharing(false)}
                     onSave={async (values, confirm) => {
                       await shareNotebook(nb.api, collection.id, values, confirm);
                       // Personal again, of whoever created it: another owner no longer sees it.
                       if (values.scope === "personal" && !(await notebook(nb.api).then(() => true, () => false))) {
                         leave(`${boot.project.url}notebooks/`);
                         return;
                       }
                       info.reload();
                     }} />
      ) : null}
      {settings && info.data ? (
        <ChatSettings notebook={info.data} onClose={() => setSettings(false)}
                      onSave={async (values) => { await saveNotebook(nb.api, values); info.reload(); }} />
      ) : null}
      <Confirm open={deleting} title={t("Delete the notebook?")} action={t("Delete")} kind="danger" onCancel={() => setDeleting(false)}
               onConfirm={async () => {
                 setDeleting(false);
                 await deleteNotebook(nb.api, collection.id).catch(() => undefined);
                 leave(`${boot.project.url}notebooks/`);
               }}>
        {shared ? t("Its sources, its conversations, its notes and its materials are deleted, also those of the members of the project. This cannot be undone.")
          : t("Its sources, its conversations, its notes and its materials are deleted. This cannot be undone.")}
      </Confirm>
    </CitationContext.Provider>
  );
}
