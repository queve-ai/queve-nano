// The window of the chat (docs/design/chat-processor.md): loaded by LibreChat (docker/chat/Dockerfile) before its
// own code, in the chat of each project: an entry of the build of the chat (vite.config.ts) with a name without a hash. When
// a document (PDF, Word, PowerPoint, Excel or HTML) is attached (the file chooser, dropped or pasted), it holds it
// before LibreChat sees it and asks how to read it: the quick reading of LibreChat (the document goes on as always:
// only its text), the full reading of queve (with the formulas in LaTeX and the figures described, as a job of the
// person in the project: the processed text, and the figures if the model sees images, are attached when it ends) or
// the version already read in «My documents». The other files (Markdown, text, images…) go on as always. If the
// window cannot work (the project does not offer it, the portal does not answer), the document goes on as always:
// attaching never stops working.
//
// It also looks after the options to attach (docker/chat/attach-menu.mjs; docs/design/chat-processor.md, 6.1): a
// document attached with «Long document» opens the window too, and what is read goes to the file search of LibreChat
// (the whole document, with its figures described, so that the search finds them too); and an image attached when
// the model of the conversation does not see images (with «Image», or dropped or pasted) is held with a notice,
// instead of the error of the model when the message is sent.
//
// And of the citations of the file search (docker/chat/citations.mjs; docs/design/chat-processor.md, 6.2): a citation
// of a text that queve read opens its viewer at the cited passage, in a panel beside the conversation.
//
// What it uses of the page of LibreChat is in src/librechat/selectors.ts. It asks the routes of the window
// (documents/views_chat.py) with the token of context of the person in the project, which it gets with the session of
// the portal and its CSRF token (from its cookie), as the pages of queve: the services never see the session.
import { sessionTokens } from "@queve/ui-kit/context-token";
import { credits, shareOfRemaining } from "@queve/ui-kit/credits";
import { cookie } from "@queve/ui-kit/own-page";
import { KEY as THEME } from "@queve/ui-kit/theme";
import * as lc from "../librechat/selectors";
import { t } from "../texts";

declare global {
  interface Window {
    __queveAttach?: boolean;
    queveCite?: (source: { fileName?: string; content?: string } | null) => boolean;
  }
}

/** What the portal says of the window (documents/views_chat.py, chat/config). */
interface Config {
  enabled?: boolean;
  documents?: string[];
  vision: string[];
  models?: string[];
  contexts: Record<string, number>;
  reserve: number;
  chars_per_token: number;
  now_minutes: number;
  /** false: the platform says no prices, so no cost is painted; or it tells nobody when a job ends. */
  priced?: boolean;
  notices?: boolean;
  /** false: nothing reads the references of an article there (GROBID), and they are not offered. */
  references?: boolean;
}

/** A document as chat/analyze describes it. */
interface Found {
  name: string;
  kind: string;
  pages: number;
  scanned: number;
  math: boolean;
  images: number;
  article: boolean;
  tokens: number[];
  seconds: number;
  recommended: "fast" | "full";
  problem?: string;
  known?: { id: string; date: string; reviewed?: boolean; page_range?: { first: number; last: number } } | null;
}

interface Analysis {
  documents: Found[];
  quota: { fits: boolean; message?: string; remaining?: number | null };
  per_page: Record<When, number>;
  per_figure: Record<When, number>;
}

type When = "now" | "queue";
type Choice = "known" | "fast" | "full";
type Kind = "change" | "paste" | "drop";

interface State {
  d: Found & { file: File };
  choice: Choice;
  first: number;
  last: number;
  images: boolean;
  references: boolean;
  doi: boolean;
  review: boolean;
  when: When;
  until: number;
  search: boolean;
  pdf: boolean;
}

interface Pill {
  set: (html: string) => HTMLElement;
  remove: () => void;
  node: HTMLElement;
}

/** Whose session it is, by its CSRF cookie: this page is that of LibreChat, which cannot say it, unlike the own pages (ownPage.ts).
 *  That of queve, whose tokens are of the project, or that of the container of the services (docs/design/platform-adapter.md, 6), over
 *  HTTPS or not, whose tokens are of one service each. */
const SESSIONS = [
  { cookie: "portal_csrftoken", service: "" },
  { cookie: "__Host-services_csrf", service: "documents" },
  { cookie: "services_csrf", service: "documents" },
];

const route = location.pathname.match(/^\/p\/([0-9][0-9a-hjkmnp-tv-z]{9})\/chat\/app\//);
if (route && !window.__queveAttach) {
  window.__queveAttach = true;
  attach(route[1]);
}

function attach(project: string): void {
  // The one theme of queve (docs/design/software-architecture.md, 2.10): LibreChat keeps its own key ("color-theme")
  // and its class «dark»; before it starts, it is given the choice of queve ("queve-theme", or that of the system),
  // and again when another tab chooses.
  const followTheme = () => {
    try {
      const chosen = localStorage.getItem(THEME);
      const theme = chosen === "light" || chosen === "dark" ? chosen : "system";
      localStorage.setItem(lc.THEME_KEY, theme);
      const dark = theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
      document.documentElement.classList.toggle(lc.DARK, dark);
    } catch {
      /* without storage, the theme of LibreChat */
    }
  };
  followTheme();
  addEventListener("storage", (e) => {
    if (e.key === THEME) followTheme();
  });
  const BASE = `/p/${project}/documents/`;
  const IMAGE_TOKENS = 1000; // what an image takes in the conversation, more or less
  const SKIP = "queve:attach:skip-text"; // «Do not ask again for documents with only text»
  // The documents that the window reads: those of «Documents» that are not text already (analysis.DOCLING).
  const DOCUMENT = /\.(pdf|docx|pptx|xlsx|html?)$/i;
  const DOCUMENT_TYPE = /^application\/pdf$|officedocument\.(wordprocessingml|presentationml|spreadsheetml)|^text\/html$/;
  const isDoc = (f: File) => Boolean(f) && (f.type === "application/pdf" || DOCUMENT.test(f.name || ""));
  const isImage = (f: File) => Boolean(f) && /^image\//.test(f.type || "");
  let config: Config | null = null; // the window, if the project offers it
  let vision: { models: string[]; sees: string[] } | null = null; // the models of the service and those that see images
  let specs: { label: string; preset: { model: string } }[] = []; // the conversations of LibreChat (the model specs)
  let passing = false;
  let searching = false; // the next file chosen goes to the file search («Long document»)
  const texts = new Set<string>(); // the texts of «My documents» as the window gives them (<document>.md)
  // The CSRF token of the session of the portal (its cookie, which the scripts may read).
  const session = SESSIONS.find((s) => cookie(s.cookie)) ?? SESSIONS[0];
  const token = sessionTokens(project, cookie(session.cookie), session.service);
  const authorized = async (): Promise<Record<string, string>> => ({ Authorization: `Bearer ${await token()}` });
  // Asked again if the request is lost or the portal fails: without it, no window until the page is loaded again, and the
  // documents would go on as if the project did not offer it.
  async function configure(): Promise<void> {
    for (const pause of [500, 2000, 0]) {
      try {
        const r = await fetch(`${BASE}chat/config`, { credentials: "omit", headers: await authorized() });
        if (r.status < 500) {
          const c = r.ok ? ((await r.json()) as Config & { enabled?: boolean }) : null;
          config = c && c.enabled ? c : null;
          if (c && c.vision) vision = { models: c.models || [], sees: c.vision };
          (config?.documents || []).forEach((name) => texts.add(name));
          return;
        }
      } catch {
        /* the network, or the token */
      }
      if (pause) await new Promise((resume) => setTimeout(resume, pause));
    }
  }
  const ready = configure();

  // The citations of the file search (docker/chat/citations.mjs; docs/design/chat-processor.md, 6.2): LibreChat asks
  // here before opening its window of a cited file. A text that queve read opens its viewer at the cited passage.
  window.queveCite = (source) => {
    if (!config || !source || !source.fileName || !texts.has(source.fileName)) return false;
    const name = source.fileName;
    cite(name, source.content || "").catch((e: unknown) => {
      const p = pill(`${name} · ${t("it could not be opened: {0}", message(e))}`);
      setTimeout(p.remove, 8000);
    });
    return true;
  };

  // The conversations, to name them in the notice: LibreChat gives them in its startup configuration (api/config)
  // only to a request with its token, so they are read from its own request as it passes, without changing it.
  const isConfig = (url: unknown) => lc.CONFIG.test(String(url || ""));
  function specsFrom(text: string): void {
    try {
      const list = JSON.parse(text).modelSpecs.list;
      if (Array.isArray(list) && list.length) specs = list.filter((s) => s && s.preset && s.label);
    } catch {
      /* without them */
    }
  }
  const openRequest = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (this: XMLHttpRequest, method: string, url: string | URL, ...rest: unknown[]) {
    if (isConfig(url)) {
      this.addEventListener("load", () => specsFrom(this.responseType === "json" ? JSON.stringify(this.response) : this.responseText));
    }
    return (openRequest as (...args: unknown[]) => void).call(this, method, url, ...rest);
  } as typeof XMLHttpRequest.prototype.open;
  const nativeFetch = window.fetch;
  window.fetch = function (this: unknown, input: RequestInfo | URL, init?: RequestInit) {
    const answer = nativeFetch.call(this, input, init);
    if (isConfig(typeof input === "string" ? input : input instanceof URL ? input.href : input?.url)) {
      answer.then((r) => r.clone().text()).then(specsFrom).catch(() => undefined);
    }
    return answer;
  } as typeof window.fetch;

  // -- What the model sees -----------------------------------------------------------------------------------------

  // The model of the conversation open: LibreChat keeps its setup (lastConversationSetup_0) whenever it changes;
  // before that, the last model chosen.
  function model(): string {
    try {
      const setup = JSON.parse(localStorage.getItem(lc.LAST_SETUP) || "null");
      if (setup && setup.model) return setup.model;
      const chosen = JSON.parse(localStorage.getItem(lc.LAST_MODEL) || "{}");
      return (Object.values(chosen)[0] as string) || "";
    } catch {
      return "";
    }
  }

  // Whether the conversation is with a model of the service that does not see images (not with one the script does
  // not know, such as an expert).
  function blind(): boolean {
    const m = model();
    return Boolean(vision && m && vision.models.includes(m) && !vision.sees.includes(m));
  }

  // The notice instead of the image: which conversations see them (`count`, the images held, if any).
  function notice(count: number): void {
    const label = (m: string) => specs.find((s) => s.preset.model === m)?.label;
    const here = label(model());
    const sees = vision?.sees ?? [];
    const seeing = [...new Set(specs.filter((s) => sees.includes(s.preset.model)).map((s) => s.label))];
    const veil = el(`<div class="veil"><div class="box" role="dialog" aria-modal="true" aria-label="${t("This model does not see images")}">
      <h2>${t("This model does not see images")}</h2>
      <p>${here ? t("The conversations of «{0}» cannot take images: the message would give an error.", esc(here))
        : t("The model of this conversation cannot take images: the message would give an error.")}
      ${count === 1 ? t("The image was not attached.") : count ? t("The images were not attached.") : ""}</p>
      <p>${t("To send images, choose {0} in the selector of models, above, and attach it again.",
        seeing.length ? seeing.map((s) => `«${esc(s)}»`).join(` ${t("or")} `) : t("a model that sees them"))}
      ${config ? t("If they are the figures of a document, attach the document with its full reading: it describes them with text.") : ""}</p>
      <div class="actions"><span></span><button type="button" class="primary ok">${t("Understood")}</button></div></div></div>`);
    shadow().appendChild(veil);
    const ok = find<HTMLButtonElement>(veil, ".ok");
    ok.addEventListener("click", () => veil.remove());
    ok.focus();
  }

  // -- Holding and giving back -------------------------------------------------------------------------------------

  function dispatchFiles(kind: Kind, target: EventTarget, files: File[]): void {
    const dt = new DataTransfer();
    files.forEach((f) => dt.items.add(f));
    passing = true;
    try {
      if (kind === "change") {
        (target as HTMLInputElement).files = dt.files;
        target.dispatchEvent(new Event("change", { bubbles: true }));
      } else if (kind === "paste") {
        target.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
      } else {
        for (const t of ["dragenter", "dragover", "drop"]) {
          target.dispatchEvent(new DragEvent(t, { bubbles: true, cancelable: true, dataTransfer: dt }));
        }
      }
    } finally {
      passing = false;
    }
  }

  // Later (when a reading ends), the box of the chat takes them as dropped: the way that needs no menu.
  function giveLater(files: File[]): void {
    const box = document.querySelector(lc.BOX);
    if (box) dispatchFiles("drop", box, files);
    else {
      const input = document.querySelector(lc.FILE_INPUT);
      if (input) dispatchFiles("change", input, files);
    }
  }

  // To the file search («Long document»): LibreChat only uploads there from its own option of the menu, so the
  // script chooses it (with the menu hidden) and gives the files to the file chooser that LibreChat opens then,
  // without opening it. One at a time.
  let delivering: File[] | null = null; // the files for the next file chooser of LibreChat
  let searchQueue: Promise<unknown> = Promise.resolve();
  async function until<T>(test: () => T, ms: number): Promise<T | null> {
    for (let waited = 0; waited < ms; waited += 50) {
      const found = test();
      if (found) return found;
      await new Promise((r) => setTimeout(r, 50));
    }
    return null;
  }
  function giveToSearch(files: File[]): Promise<void> {
    const run = searchQueue.then(async () => {
      const button = document.querySelector<HTMLElement>(lc.ATTACH_BUTTON);
      if (!button) throw new Error(t("the button «+» of the chat is not found"));
      const hide = document.createElement("style");
      hide.textContent = `${lc.ATTACH_MENU} { opacity: 0 !important; }`;
      document.head.appendChild(hide);
      try {
        delivering = files;
        if (!document.querySelector(lc.FILE_SEARCH_ROW)) button.click();
        const row = await until(() => document.querySelector<HTMLElement>(lc.FILE_SEARCH_ROW), 3000);
        if (!row) throw new Error(t("the chat does not offer the file search"));
        row.click();
        if (!(await until(() => delivering === null, 3000))) throw new Error(t("the chat did not open the upload"));
      } finally {
        delivering = null;
        hide.remove();
      }
    });
    searchQueue = run.catch(() => undefined);
    return run;
  }
  window.addEventListener("click", (e) => {
    const input = e.target;
    if (!delivering || !(input instanceof HTMLInputElement) || input.type !== "file") return;
    e.preventDefault(); // the file chooser is not opened
    const files = delivering;
    delivering = null;
    setTimeout(() => dispatchFiles("change", input, files), 0);
  }, true);

  // The images that the model would not see, out with a notice; the documents, to the window (for the conversation,
  // or for the file search: `search`); the rest, on as always.
  async function held(kind: Kind, target: EventTarget, files: File[], search: boolean): Promise<void> {
    const images = blind() ? files.filter(isImage) : [];
    const docs = files.filter(isDoc);
    const others = files.filter((f) => !images.includes(f) && !docs.includes(f));
    if (images.length) notice(images.length);
    if (others.length) dispatchFiles(kind, target, others);
    if (!docs.length) return;
    await ready;
    // To the file search, by its option: the one chosen went with the other files, or is gone when a reading ends.
    const give = (list: File[]) => {
      if (list.length) void (search ? giveToSearch(list) : dispatchFiles(kind, target, list));
    };
    if (!config) return give(docs);
    try {
      await open(config, docs, give, search);
    } catch (e) {
      console.warn("queve: the window of the documents failed, they go on as always", e);
      give(docs);
    }
  }

  // The option of the menu to attach (its row: data-row-key, such as local:unified, local:file_search or local:image),
  // with the mouse or with Enter. «Image» does not open the file chooser if the model does not see images.
  function choose(row: Element | null, e: Event): void {
    if (delivering) return; // the script itself, giving files to the file search
    const key = row?.getAttribute(lc.ROW_KEY) || "";
    if (!lc.ROW_KEYS.test(key)) return;
    searching = key.endsWith(":file_search");
    if (key.endsWith(":image") && blind()) {
      e.stopImmediatePropagation();
      e.preventDefault();
      // The menu closes, as when an option is chosen (its button toggles it), and then the notice, so that LibreChat,
      // which gives the focus back to the box of the chat when the menu closes, does not take it from the notice.
      document.querySelector<HTMLElement>(lc.ATTACH_BUTTON)?.click();
      setTimeout(() => notice(0), 100);
    }
  }
  window.addEventListener("click", (e) => {
    if (e.target instanceof Element) choose(e.target.closest(lc.ATTACH_ROW), e);
  }, true);
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    const cell = document.querySelector(lc.SELECTED_CELL);
    if (cell) choose(cell.closest(lc.ATTACH_ROW), e);
  }, true);

  document.addEventListener("change", (e) => {
    const input = e.target;
    if (passing || !(input instanceof HTMLInputElement) || input.type !== "file") return;
    const search = searching;
    searching = false;
    const files = [...(input.files || [])];
    // Without the window, a document for the file search goes on by itself, by the option chosen.
    const doc = files.some(isDoc) && (!search || config);
    if (!doc && !(blind() && files.some(isImage))) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    void held("change", input, files, search);
  }, true);
  for (const type of ["dragenter", "dragover", "drop"] as const) {
    window.addEventListener(type, (e) => {
      if (passing || !e.dataTransfer) return;
      const items = [...(e.dataTransfer.items || [])].filter((i) => i.kind === "file");
      const files = [...(e.dataTransfer.files || [])];
      const doc = files.some(isDoc) || items.some((i) => DOCUMENT_TYPE.test(i.type));
      const image = blind() && (files.some(isImage) || items.some((i) => /^image\//.test(i.type)));
      if (!doc && !image) return;
      e.stopImmediatePropagation();
      e.preventDefault();
      if (type === "drop" && e.target) void held("drop", e.target, files, false);
    }, true);
  }
  window.addEventListener("paste", (e) => {
    if (passing || !e.clipboardData) return;
    const files = [...(e.clipboardData.files || [])];
    if (!files.some(isDoc) && !(blind() && files.some(isImage))) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    if (e.target) void held("paste", e.target, files, false);
  }, true);

  // -- The portal --------------------------------------------------------------------------------------------------

  async function call<T>(path: string, { body, method }: { body?: FormData; method?: string } = {}): Promise<T> {
    const r = await fetch(BASE + path, {
      method: method || (body ? "POST" : "GET"), body, credentials: "omit", headers: await authorized(),
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data?.error?.message || t("Error {0}", r.status));
    return data as T;
  }

  // What is left of the context of the model for a document: its context, minus the conversation (its text, more or
  // less), the answer and the images that go.
  function budget(c: Config, images: number): number {
    const sizes = Object.values(c.contexts);
    const context = c.contexts[model()] || (sizes.length ? Math.min(...sizes) : 8192);
    let chars = 0;
    document.querySelectorAll<HTMLElement>(lc.TURNS).forEach((e) => {
      chars += (e.innerText || "").length;
    });
    return Math.floor(context - c.reserve - chars / c.chars_per_token - images * IMAGE_TOKENS);
  }

  function fits(tokens: number[], room: number): number {
    let total = 0;
    for (let i = 0; i < tokens.length; i++) {
      total += tokens[i];
      if (total > room) return i;
    }
    return tokens.length;
  }

  // The part of what is left to the person this week (without a limit, nothing), after the amount.
  const share = (n: number, left: number | null | undefined) => {
    const part = shareOfRemaining(n, left);
    return part ? `, ${part}` : "";
  };
  const minutes = (s: number) => (s < 90 ? t("Less than 2 minutes") : t("About {0} minutes", Math.round(s / 60)));

  // -- The window --------------------------------------------------------------------------------------------------

  let root: ShadowRoot | null = null;
  function shadow(): ShadowRoot {
    if (root) return root;
    const host = document.createElement("div");
    host.id = "queve-attach";
    document.body.appendChild(host);
    root = host.attachShadow({ mode: "open" });
    // The colours of LibreChat, light or dark (its class «dark»), followed while the page is open.
    const theme = () => host.classList.toggle("dark", document.documentElement.classList.contains(lc.DARK));
    theme();
    new MutationObserver(theme).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    root.innerHTML = `<style>${STYLE}</style><div class="pills" role="status" aria-live="polite"></div>`;
    return root;
  }

  function describe(d: Found): string {
    const one = d.pages === 1;
    const parts = [d.kind === "pptx" ? (one ? t("{0} slide", d.pages) : t("{0} slides", d.pages))
      : d.kind === "xlsx" ? (one ? t("{0} sheet", d.pages) : t("{0} sheets", d.pages))
      : one ? t("{0} page", d.pages) : t("{0} pages", d.pages)];
    if (d.kind === "pdf") parts.push(d.scanned >= d.pages ? t("scanned") : d.scanned ? t("{0} scanned", d.scanned) : t("selectable text"));
    if (d.math) parts.push(t("with formulas"));
    if (d.images) parts.push(d.images === 1 ? t("{0} figure", d.images) : t("{0} figures", d.images));
    return parts.join(" · ") + (d.article ? ` · ${t("it looks like a scientific article")}` : "");
  }

  // The window: for the conversation («Short document», dropped or pasted: what fits, the figures as images if the
  // model sees them) or for the file search («Long document», `search`: the whole document, its figures described).
  async function open(c: Config, files: File[], give: (files: File[]) => void, search: boolean): Promise<void> {
    const form = new FormData();
    files.forEach((f) => form.append("file", f));
    const found = await call<Analysis>("chat/analyze", { body: form });
    const docs = found.documents.map((d, i) => ({ ...d, file: files[i] }));
    const textOnly = (d: Found) => d.recommended === "fast" && !d.known && !d.problem && !d.math && !d.images;
    if (localStorage.getItem(SKIP) === "1" && docs.every(textOnly)) return give(files);
    const sees = !search && c.vision.includes(model());
    const priced = c.priced !== false;
    const free = priced ? ` · ${t("Free")}` : "";
    const amount = (n: number) => (priced ? ` (${credits(n)})` : "");
    return new Promise((resolve) => {
      const r = shadow();
      const veil = el(`<div class="veil"><div class="box" role="dialog" aria-modal="true" aria-label="${t("How to read the documents")}"></div></div>`);
      const box = find(veil, ".box");
      const title = docs.length === 1 ? t("How do you want the AI to read «{0}»?", esc(docs[0].name))
        : t("How do you want the AI to read these {0} documents?", docs.length);
      box.appendChild(el(`<h2>${title}</h2>`));
      if (search) {
        box.appendChild(el(`<div class="what">${t("For the file search («Long document»): in each question, the AI searches what was read for the passages that it needs.")}</div>`));
      }
      const states = docs.map((d, i) => {
        const room = budget(c, 0);
        const pdf = d.kind === "pdf"; // only of a PDF are some pages read; the rest, whole
        const until = search ? d.pages : Math.max(fits(d.tokens, room), 0);
        const state: State = {
          d, choice: d.known ? "known" : d.problem ? "fast" : d.recommended === "full" ? "full" : "fast",
          first: 1, last: pdf ? Math.min(d.pages, Math.max(until + 1, 1)) : d.pages,
          images: sees && d.images > 0, references: false, doi: false, review: false, when: "now", until, search, pdf,
        };
        const node = el(`<div class="doc"><strong>${esc(d.name)}</strong><div class="what">${esc(describe(d))}</div></div>`);
        if (d.problem) node.appendChild(el(`<div class="error">${esc(d.problem)}: ${t("it will go as always.")}</div>`));
        const group = `doc-${i}`;
        if (d.known) {
          const k = d.known;
          node.appendChild(el(`<label><input type="radio" name="${group}" value="known"><span>${t("Use the version that you already read on {0}", esc(k.date))}${k.reviewed ? ` ${t("(reviewed)")}` : ""}${k.page_range ? `, ${t("pages {0} to {1}", k.page_range.first, k.page_range.last)}` : ""}
            <small>${t("At once")}${free}</small></span></label>`));
        }
        const quick = pdf && d.scanned >= d.pages
          ? (search ? t("This document is an image: with the quick reading there will be nothing to search.")
            : t("This document is an image: with the quick reading the model will get nothing."))
          : search ? (pdf ? t("Only the text: the formulas will come out wrong or be lost, and what the figures show will not be found.")
            : t("Only the text: what the figures show will not be found."))
          : pdf ? t("Only the text: the formulas will come out wrong or be lost, and the figures will not reach the model.")
          : t("Only the text: the figures will not reach the model.");
        node.appendChild(el(`<label><input type="radio" name="${group}" value="fast"><span>${t("Quick reading")} <small>${t("At once")}${free}. ${quick}</small></span></label>`));
        if (!d.problem) {
          const full = el(`<div><label><input type="radio" name="${group}" value="full" ${found.quota.fits ? "" : "disabled"}><span>${t("Full reading")}${d.recommended === "full" ? ` ${t("(recommended for this document)")}` : ""}<small>${pdf
            ? t("Formulas in LaTeX, tables and figures with their description")
            : t("Tables and figures with their description")}${search ? t(", which is searched too") : ""}.</small></span></label><div class="sub"></div></div>`);
          const sub = find(full, ".sub");
          if (!found.quota.fits) sub.appendChild(el(`<div class="error">${esc(found.quota.message ?? "")}</div>`));
          sub.appendChild(el(`<div class="note fit"></div>`));
          if (pdf) {
            sub.appendChild(el(`<label>${t("Pages")} <input type="number" class="first" min="1" max="${d.pages}" value="${state.first}">
              ${t("to")} <input type="number" class="last" min="1" max="${d.pages}" value="${state.last}"></label>`));
          }
          sub.appendChild(el(`<div class="note cost"></div>`));
          sub.appendChild(el(`<div class="when"></div>`));
          if (d.images) {
            sub.appendChild(search
              ? el(`<div class="note">${t("Each figure is described with text: the search also finds what it shows.")}</div>`)
              : sees
              ? el(`<label><input type="checkbox" class="images" ${state.images ? "checked" : ""}><span>${t("Send the figures to the model as images")}<small>${t("Each one takes about {0} tokens of the conversation.", IMAGE_TOKENS)}</small></span></label>`)
              : el(`<div class="note">${t("The model of this conversation does not see images: it will get the description of each figure.")}</div>`));
          }
          if (d.article && c.references !== false) {
            sub.appendChild(el(`<label><input type="checkbox" class="references"><span>${t("Extract the references (BibTeX), of the whole document")}</span></label>`));
            sub.appendChild(el(`<label class="sub"><input type="checkbox" class="doi"><span>${t("Find their DOIs")}<small>${t("It asks Crossref and OpenAlex with the titles.")}</small></span></label>`));
          }
          sub.appendChild(el(`<label><input type="checkbox" class="review"><span>${t("Review before attaching it")}<small>${t("What is doubtful, with the original beside it.")}</small></span></label>`));
          node.appendChild(full);
        }
        box.appendChild(node);
        const refresh = () => {
          find<HTMLInputElement>(node, `input[value="${state.choice}"]`).checked = true;
          const sub = node.querySelector<HTMLElement>(".sub");
          if (!sub) return;
          sub.style.display = state.choice === "full" ? "" : "none";
          const pages = Math.max(state.last - state.first + 1, 0);
          const figures = Math.round(d.images * (pages / Math.max(d.pages, 1)));
          const seconds = d.seconds * (pages / Math.max(d.pages, 1));
          const slow = seconds > c.now_minutes * 60;
          if (!slow) state.when = "now";
          const cost = pages * found.per_page[state.when] + figures * found.per_figure[state.when];
          find(sub, ".fit").textContent = search ? t("The search has no size limit: it is read whole.")
            : state.until >= d.pages ? t("It fits whole in this conversation.")
            : state.until < 1 ? t("Nothing useful fits in this conversation: open it in a new conversation.")
            : !pdf ? t("It does not fit whole in this conversation: it is read whole and cut where it fits, and the model will be told of the cut.")
            : t("In this conversation it fits up to page {0}, more or less: it will be read up to there and the model will be told of the cut.", state.until);
          find(sub, ".cost").textContent = `${minutes(seconds)}${priced ? ` · ${credits(cost)}${share(cost, found.quota.remaining)}` : ""}`;
          const when = find(sub, ".when");
          when.innerHTML = slow ? `<label><input type="radio" name="${group}-when" value="now" ${state.when === "now" ? "checked" : ""}>
            <span>${t("Now")}${amount(pages * found.per_page.now + figures * found.per_figure.now)}</span></label>
            <label><input type="radio" name="${group}-when" value="queue" ${state.when === "queue" ? "checked" : ""}><span>${t("When there is room")}${amount(pages * found.per_page.queue + figures * found.per_figure.queue)}<small>${priced ? t("At half the price; it is attached when it ends if you are still here")
            : t("It is attached when it ends if you are still here")}${c.notices === false ? "" : t(", and we tell you")}.</small></span></label>` : "";
          when.querySelectorAll("input").forEach((x) => x.addEventListener("change", () => {
            state.when = x.value as When;
            refresh();
          }));
        };
        node.querySelectorAll<HTMLInputElement>(`input[name="${group}"]`).forEach((x) => x.addEventListener("change", () => {
          state.choice = x.value as Choice;
          refresh();
        }));
        const number = (cls: string, key: "first" | "last") => {
          const x = node.querySelector<HTMLInputElement>(cls);
          if (x) x.addEventListener("change", () => {
            state[key] = Math.min(Math.max(parseInt(x.value, 10) || 1, 1), d.pages);
            refresh();
          });
        };
        number(".first", "first");
        number(".last", "last");
        for (const key of ["images", "references", "doi", "review"] as const) {
          const x = node.querySelector<HTMLInputElement>(`.${key}`);
          if (x) x.addEventListener("change", () => {
            state[key] = x.checked;
          });
        }
        refresh();
        return state;
      });
      box.appendChild(el(`<div class="warn">${t("The automatic reading can be wrong in formulas and tables: check what matters, or mark «Review». What is read is kept for 30 days in «My documents» of this project.")}</div>`));
      const actions = el(`<div class="actions"><label><input type="checkbox" class="skip" ${localStorage.getItem(SKIP) === "1" ? "checked" : ""}>
        <span>${t("Do not ask again for documents with only text")}</span></label><span><button type="button" class="cancel">${t("Cancel")}</button>
        <button type="button" class="primary attach">${t("Attach")}</button></span></div>`);
      box.appendChild(actions);
      r.appendChild(veil);
      const close = () => veil.remove();
      find<HTMLInputElement>(actions, ".skip").addEventListener("change", (e) => {
        try {
          localStorage.setItem(SKIP, (e.target as HTMLInputElement).checked ? "1" : "0");
        } catch {
          /* private mode */
        }
      });
      find(actions, ".cancel").addEventListener("click", () => {
        close();
        resolve();
      });
      find(actions, ".attach").addEventListener("click", () => {
        close();
        const quick = states.filter((s) => s.choice === "fast").map((s) => s.d.file);
        if (quick.length) give(quick);
        states.filter((s) => s.choice !== "fast").forEach((s) => void start(c, s));
        resolve();
      });
      find(veil, 'input[type="radio"]:checked, button.attach').focus();
    });
  }

  // -- Reading, and attaching what was read ------------------------------------------------------------------------

  function pill(text: string): Pill {
    const p = el(`<div class="pill"></div>`);
    find(shadow(), ".pills").appendChild(p);
    const set = (html: string) => {
      p.innerHTML = html;
      return p;
    };
    set(esc(text));
    return { set, remove: () => p.remove(), node: p };
  }

  // The text read (and the figures, if they go as images), to the box of the chat; for the file search, the whole
  // text, without images, by its option of the menu.
  async function attachDocument(c: Config, doc: string, state: State, p: Pill): Promise<void> {
    const room = state.search ? 0 : Math.max(budget(c, state.images ? state.d.images : 0), 1);
    const text = await call<{
      markdown: string; name: string; figures: { url: string; name: string }[]; doubts?: number; quality?: string;
      cut?: { section?: string; until?: number; total?: number } | null;
    }>(`chat/docs/${doc}?budget=${room}&images=${state.images ? 1 : 0}`);
    const files = [new File([text.markdown], text.name, { type: "text/markdown" })];
    for (const figure of text.figures) {
      const r = await fetch(figure.url, { credentials: "omit" });      // a link signed for the person
      if (r.ok) files.push(new File([await r.blob()], figure.name, { type: r.headers.get("Content-Type") || "image/png" }));
    }
    if (state.search) await giveToSearch(files);
    else giveLater(files);
    texts.add(text.name); // its citations, to its viewer
    const notes = state.search ? [t("For the file search: it is indexed in a few seconds.")] : [];
    if (text.doubts) notes.push(text.doubts === 1 ? t("{0} doubt in the reading (quality {1})", text.doubts, esc(text.quality ?? ""))
      : t("{0} doubts in the reading (quality {1})", text.doubts, esc(text.quality ?? "")));
    if (text.cut) {
      const where = text.cut.section ? ` ${t("at the end of «{0}»", esc(text.cut.section))}` : "";
      notes.push(`${text.cut.until ? t("It was cut{0} (page {1}): pages {2} to {3} were not sent.", where, text.cut.until, text.cut.until + 1, text.cut.total ?? "")
        : t("It was cut{0}: the rest was not sent.", where)} ${t("To read more, open it in a new conversation or use a model with more context.")}`);
    }
    find(p.set(`<strong>${esc(state.d.name)}</strong> · ${t("attached")}${notes.length ? `<br>${notes.join("<br>")}` : ""}
      <br><button type="button" class="ok">${t("Understood")}</button>`), ".ok").addEventListener("click", p.remove);
  }

  function review(url: string): Promise<boolean> {
    return new Promise((resolve) => {
      const veil = el(`<div class="veil"><div class="box wide" role="dialog" aria-modal="true" aria-label="${t("Review the reading")}">
        <h2>${t("Review the reading before attaching it")}</h2><iframe title="${t("Review")}" src="${esc(url)}?embed=chat"></iframe>
        <div class="actions"><span class="note">${t("Correct what is needed and press «Accept and attach».")}</span>
        <button type="button" class="cancel">${t("Attach without reviewing")}</button></div></div></div>`);
      shadow().appendChild(veil);
      const done = (accepted: boolean) => {
        window.removeEventListener("message", listen);
        veil.remove();
        resolve(accepted);
      };
      const listen = (e: MessageEvent) => {
        if (e.origin === location.origin && e.data && e.data.type === "queve-review-accepted") done(true);
      };
      window.addEventListener("message", listen);
      find(veil, ".cancel").addEventListener("click", () => done(false));
    });
  }

  // -- A citation, in the viewer --------------------------------------------------------------------------------------

  // The viewer of «My documents» at the cited passage, in a panel beside the conversation (it stays usable): the
  // same panel for each citation, with «Open in another tab» and «Close» (also Escape).
  let side: HTMLElement | null = null;
  async function cite(name: string, fragment: string): Promise<void> {
    const form = new FormData();
    form.append("name", name);
    form.append("text", fragment);
    const found = await call<{ url: string; title?: string }>("chat/cite", { body: form });
    const url = found.url + (found.url.includes("?") ? "&" : "?") + "embed=chat";
    if (!side) {
      const panel = el(`<div class="side" role="dialog" aria-modal="false" aria-label="${t("Cited document")}"><header>
        <strong></strong><a class="tab" target="_blank" rel="noopener">${t("Open in another tab")}</a>
        <button type="button" class="close">${t("Close")}</button></header><iframe title="${t("Cited document")}"></iframe></div>`);
      side = panel;
      shadow().appendChild(panel);
      const close = () => {
        panel.remove();
        side = null;
        document.removeEventListener("keydown", escape, true);
      };
      const escape = (e: KeyboardEvent) => {
        if (e.key === "Escape" && side) close();
      };
      find(panel, ".close").addEventListener("click", close);
      document.addEventListener("keydown", escape, true);
      // The viewer takes the focus when it shows the document, and its keys do not leave its frame.
      const frame = find<HTMLIFrameElement>(panel, "iframe");
      frame.addEventListener("load", () => frame.contentDocument?.addEventListener("keydown", escape, true));
    }
    find(side, "strong").textContent = found.title || name;
    find<HTMLAnchorElement>(side, ".tab").href = found.url;
    find<HTMLIFrameElement>(side, "iframe").src = url;
    find(side, ".close").focus();
  }

  async function start(c: Config, state: State): Promise<void> {
    const d = state.d;
    const p = pill(`${d.name} · ${state.choice === "known" ? t("preparing") : t("sending")}…`);
    try {
      if (state.choice === "known" && d.known) return await attachDocument(c, d.known.id, state, p);
      const form = new FormData();
      form.append("file", d.file);
      if (state.pdf) form.append("pages", `${state.first}-${state.last}`);
      form.append("now", state.when === "now" ? "true" : "false");
      form.append("references", state.references ? "true" : "false");
      form.append("doi", state.references && state.doi ? "documents" : "none");
      const job = await call<{ id: string }>("chat/process", { body: form });
      for (;;) {
        const s = await call<{
          status: string; document?: string; review?: string; reason?: string; active?: boolean; percent?: number;
        }>(`chat/batches/${job.id}`);
        if (s.status === "completed" && s.document) {
          if (state.review && s.review) {
            p.set(`<strong>${esc(d.name)}</strong> · ${t("read: review it")}`);
            await review(s.review);
          }
          return await attachDocument(c, s.document, state, p);
        }
        if (["failed", "cancelled", "expired"].includes(s.status) || (s.status === "completed" && !s.document)) {
          throw new Error(s.reason || t("it could not be read"));
        }
        p.set(`<strong>${esc(d.name)}</strong> · ${s.active && s.status === "queued" && state.when === "queue" ? t("queued")
          : t("reading")}, ${s.percent || 0} %`);
        await new Promise((r) => setTimeout(r, 3000));
      }
    } catch (e) {
      p.set(`<strong>${esc(d.name)}</strong> · <span class="error">${esc(message(e))}</span><br>
        <button type="button" class="asis">${t("Attach as always")}</button><button type="button" class="drop">${t("Discard")}</button>`);
      find(p.node, ".asis").addEventListener("click", () => {
        if (state.search) giveToSearch([d.file]).catch((err) => console.warn("queve: the file search did not take it", err));
        else giveLater([d.file]);
        p.remove();
      });
      find(p.node, ".drop").addEventListener("click", p.remove);
    }
  }
}

function el(html: string): HTMLElement {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild as HTMLElement;
}

/** An element that the window itself wrote. */
function find<T extends HTMLElement = HTMLElement>(parent: ParentNode, selector: string): T {
  return parent.querySelector<T>(selector)!;
}

function esc(s: unknown): string {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

function message(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

const STYLE = `
  :host { all: initial; --bg: #fff; --fg: #111; --muted: #555; --line: #ddd; --chip: #f3f3f3; --warn: #8a5a00;
          --bad: #b00020; --accent: #c8102e; }
  :host(.dark) { --bg: #2f2f2f; --fg: #ececec; --muted: #b4b4b4; --line: #4a4a4a; --chip: #3a3a3a; --warn: #f0b85a;
                 --bad: #ff8a8a; }
  .veil { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 2147483000; display: grid; place-items: center;
          font: 14px/1.45 system-ui, sans-serif; color: var(--fg); }
  .box { background: var(--bg); color: var(--fg); border-radius: 16px; width: min(640px, 94vw);
         max-height: 90vh; overflow: auto; padding: 20px; box-shadow: 0 10px 40px rgba(0,0,0,.35); }
  .box.wide { width: min(1100px, 96vw); height: 90vh; display: flex; flex-direction: column; }
  h2 { font-size: 17px; margin: 0 0 12px; }
  .doc { border: 1px solid var(--line); border-radius: 12px; padding: 12px; margin: 10px 0; }
  .what { color: var(--muted); font-size: 13px; margin-bottom: 8px; }
  label { display: flex; gap: 8px; align-items: flex-start; margin: 6px 0; cursor: pointer; }
  label small, .note { display: block; color: var(--muted); font-size: 12.5px; }
  .sub { margin-left: 26px; }
  .warn { color: var(--warn); font-size: 12.5px; }
  .error { color: var(--bad); font-size: 13px; }
  .actions { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-top: 14px; flex-wrap: wrap; }
  button { font: inherit; border-radius: 999px; padding: 6px 14px; border: 1px solid var(--line);
           background: transparent; color: inherit; cursor: pointer; }
  button.primary { background: var(--accent); border-color: transparent; color: #fff; }
  input[type=number] { width: 4.5em; font: inherit; background: var(--bg); color: var(--fg); border: 1px solid var(--line);
                       border-radius: 6px; }
  iframe { flex: 1; border: 1px solid var(--line); border-radius: 10px; width: 100%; background: #fff; }
  .pills { position: fixed; right: 16px; top: 64px; z-index: 2147482000; display: flex; flex-direction: column; gap: 6px;
           font: 13px/1.4 system-ui, sans-serif; color: var(--fg); }
  .pill { background: var(--chip); border: 1px solid var(--line); border-radius: 12px;
          padding: 8px 12px; max-width: 360px; box-shadow: 0 2px 8px rgba(0,0,0,.15); }
  .pill button { padding: 2px 10px; margin: 4px 6px 0 0; font-size: 12.5px; }
  /* Half of the window at most, so that the conversation stays readable beside it; on a phone, all of it. */
  .side { position: fixed; top: 0; right: 0; bottom: 0; width: min(760px, 50vw); z-index: 2147482500;
          background: var(--bg); color: var(--fg); display: flex; flex-direction: column;
          box-shadow: -8px 0 30px rgba(0,0,0,.3); font: 14px/1.45 system-ui, sans-serif; }
  .side header { display: flex; align-items: center; gap: 8px; padding: 10px 14px; border-bottom: 1px solid var(--line); }
  .side header strong { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .side header a { color: inherit; font-size: 13px; }
  .side iframe { flex: 1; border: 0; width: 100%; background: #fff; }
  @media (max-width: 900px) { .side { width: 100vw; } }
`;
