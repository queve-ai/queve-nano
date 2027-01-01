// <queve-chat>, the component of the Chat service (docs/design/software-architecture.md, 2.9; docs/design/addresses.md,
// 6), which the shell of queve mounts in the page of the chat of a project ([[page]] of services/chat/queve-service.toml,
// with the reduced header of queve): LibreChat of the project in its frame, at its address /p/<id>/chat/app/, which is
// of the same origin, so that the component can read where the frame is and act in it. It asks the API what the chat of
// the project carries and where it is (GET projects/{p}/chat, services/chat/api.py, with the token of context of its
// context), paints the line of what it carries with its panel (its skills, with «Use», and its MCP servers) and the
// frame, opens it (straight to the conversation of its attribute `conversation` with a session of the chat of this
// project, or through the login of the chat, which goes through the portal and asks for nothing), keeps the
// conversation in the address of the page, takes the whole tab to the links of the chat out of it (with the navigate()
// of its context), tells the chat that it is open, and marks in the box of LibreChat the skill of «Use in the
// chat» (docs/design/skills.md, 2.1), or says over the frame that it could not. The theme of LibreChat is the one of
// queve: src/chat_attach/ gives it.
import type { QueveContext } from "@queve/ui-kit/context";
import { define, QueveElement } from "@queve/ui-kit/element";
import { keepFor } from "@queve/ui-kit/private-storage";
import { BOX, DRAFTS, HIDDEN, LOGIN, REFRESH, SKILLS_LIST, SKILLS_SEARCH } from "../librechat/selectors";
import { t } from "../texts";
import { guardBox } from "./command";
import type { AnswerOf } from "@queve/ui-kit/answers";
import type { paths } from "../openapi";


/** What the page of the chat needs (GET projects/{p}/chat). */
export type ChatPage = AnswerOf<paths, "/projects/{project}/chat", "get">;

type Skill = ChatPage["skills"][number];

/** Where the frame may be without leaving the page: the chat, and the login of the chat. */
const INSIDE = ["/oauth/chat/", "/login/", "/auth/"];
const EVERY_MS = 400;

/** An element with its class and its text (or its children). */
function make<K extends keyof HTMLElementTagNameMap>(tag: K, className = "", ...children: (Node | string)[]): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

export class ChatElement extends QueveElement {
  #context: QueveContext | null = null;
  #frame: HTMLIFrameElement | null = null;
  #notices: HTMLUListElement | null = null;
  #loading = false;
  #timer = 0;
  #skills: Record<string, Skill> = {};
  #start = new URLSearchParams();
  #skill = "";
  #pending = false;
  #applied = false;
  #told = false;
  #marking: string[] = [];

  protected paint(context: QueveContext): void {
    this.#context = context;
    if (this.#frame || this.#loading) return;
    this.#loading = true;
    this.#load(context).then(async (found) => {
      const person = subject(await context.getToken?.());
      this.#loading = false;
      if (!this.isConnected || this.#frame) return;
      // The drafts of LibreChat are of the browser: those of another person go before it opens (docs/design/addresses.md, 6).
      keepFor(person, DRAFTS);
      this.#build(found);
      this.#open();
      this.#timer = window.setInterval(() => this.#sync(), EVERY_MS);
    }).catch((error: unknown) => {
      this.#loading = false;
      const text = error instanceof Error ? error.message : String(error);
      this.replaceChildren(make("p", "error", t("The chat could not be opened: {0}", text)));
      this.lastElementChild!.setAttribute("role", "alert");
    });
  }

  protected stop(): void {
    window.clearInterval(this.#timer);
    this.#frame = null;
  }

  get #app(): string {
    return this.#frame?.dataset.app ?? "";
  }

  async #load(context: QueveContext): Promise<ChatPage> {
    const token = context.getToken ? await context.getToken() : "";
    const response = await fetch(`${context.apiBase}/projects/${encodeURIComponent(context.project.id)}/chat`, {
      credentials: token ? "omit" : "same-origin", headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) {
      let message = t("Error {0}", response.status);
      try {
        message = ((await response.json()) as { error?: { message?: string } }).error?.message || message;
      } catch {
        // Not JSON: the status.
      }
      throw new Error(message);
    }
    return (await response.json()) as ChatPage;
  }

  /** What the page of Django had: the line of what the chat carries with its panel, the notices of the skills not
   *  marked, and the frame (the classes of the portal: portal.css). */
  #build(found: ChatPage): void {
    this.classList.add("chat-component");
    found.skills.forEach((s) => (this.#skills[s.name] = s));
    const parts: Node[] = [];
    if (found.skills.length || found.connectors.length) {
      const panel = make("aside", "chat-extras-panel");
      panel.setAttribute("aria-label", t("What this chat carries"));
      if (found.skills.length) {
        const how = make("p", "help", `${t("In the chat, write")} `, make("kbd", "", "$"), ` ${t("and choose one; or press «Use».")}`);
        panel.append(make("h2", "", t("Skills")), how, make("ul", "", ...found.skills.map((s) => {
          const use = make("button", "secondary", t("Use"), make("span", "visually-hidden", ` ${s.title ?? s.name}`));
          use.type = "button";
          use.dataset.skill = s.name;
          use.addEventListener("click", () => {
            details.open = false;
            this.#mark(s.name);
          });
          return make("li", "", make("strong", "", s.title ?? s.name), " ", make("code", "", s.name), make("br"),
                      make("span", "", s.description ?? ""), make("br"), use);
        })));
      }
      if (found.connectors.length) {
        panel.append(make("h2", "", t("MCP servers")), make("p", "help",
          t("Turn them on in the button «+» of the box of the chat, in «MCP Servers». What you write in that conversation may reach the external service.")),
        make("ul", "", ...found.connectors.map((c) => make("li", "", make("strong", "", c.name), make("br"),
          make("span", "", c.description), make("br"), make("span", "", t("It sends the data to {0}.", c.domain))))));
      }
      const details = make("details", "chat-extras",
        make("summary", "", `${t("This chat carries {0}", found.carries)} · `, make("span", "chat-extras-see", t("See"))), panel);
      parts.push(details);
    }
    if (found.skills.length) {
      this.#notices = make("ul", "messages chat-notice");
      this.#notices.id = "chat-notice";
      this.#notices.setAttribute("role", "status");
      parts.push(this.#notices);
    }
    const frame = make("iframe", "chat-frame");
    frame.id = "chat-frame";
    frame.title = t("Chat of {0}", found.project.name);
    frame.allow = "microphone; clipboard-write";
    Object.assign(frame.dataset, { app: found.app, page: found.page, ready: found.ready,
                                   conversation: this.getAttribute("conversation") ?? "" });
    parts.push(frame);
    this.replaceChildren(...parts);
    this.#frame = frame;
  }

  #open(): void {
    const frame = this.#frame!;
    // A conversation started from the portal ("Use in the chat" of a skill, docs/design/skills.md, 2.1):
    // ?spec=<entry of the selector>, which LibreChat takes in /c/new, and ?skill=<name>, which this component
    // marks in the box of LibreChat as if it had been chosen with $. Once the frame has them, out of the address
    // of the page.
    const given = new URLSearchParams(window.location.search);
    if (given.get("spec")) this.#start.set("spec", given.get("spec")!);
    this.#skill = this.#skills[given.get("skill") ?? ""] ? given.get("skill")! : "";
    this.#pending = Boolean(this.#start.toString() || this.#skill);
    const app = this.#app;
    const conversation = frame.dataset.conversation;
    // LibreChat answers 200 without a credential when there is no session.
    fetch(`${app}${REFRESH}`, { method: "POST", credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : null))
      .then((session: { token?: string } | null) => {
        frame.src = session?.token ? (this.#pending ? this.#fresh() : `${app}c/${conversation || "new"}`) : `${app}${LOGIN}`;
      })
      .catch(() => {
        frame.src = `${app}${LOGIN}`;
      });
  }

  #fresh(): string {
    this.#applied = true;
    return `${this.#app}c/new${this.#start.toString() ? `?${this.#start}` : ""}`;
  }

  /** The chat is open: the chat is told (POST projects/{p}/chat/ready, with the token of context, as #load), so that
   *  the user of the chat of this person, which LibreChat creates at the first entry, joins the group of the project
   *  and sees its skills. */
  #ready(): void {
    const ready = this.#frame?.dataset.ready;
    if (this.#told || !ready) return;
    this.#told = true;
    const context = this.#context;
    (context?.getToken ? context.getToken() : Promise.resolve(""))
      .then((token) => fetch(ready, {
        method: "POST", credentials: token ? "omit" : "same-origin",
        headers: token ? { Authorization: `Bearer ${token}` } : { "X-CSRFToken": context?.csrf ?? "" },
      }))
      .catch(() => undefined);
  }

  #sync(): void {
    const frame = this.#frame;
    if (!frame) return;
    let where: Location | undefined;
    try {
      where = frame.contentWindow?.location;
    } catch {
      return; // another origin (it should not happen): leave it
    }
    if (!where || where.href === "about:blank" || where.origin !== window.location.origin) return;
    const app = this.#app;
    const path = where.pathname;
    if (![app, ...INSIDE].some((p) => path.startsWith(p))) {
      // A link of the chat out of it ("Back to the project", the jobs...): the whole tab goes there.
      window.clearInterval(this.#timer);
      this.#context?.navigate(where.href);
      return;
    }
    if (!path.startsWith(app)) return;
    if (path.startsWith(`${app}c/`)) this.#ready();
    if (this.#pending && !this.#applied && path === `${app}c/new`) {
      // After the login of the chat, LibreChat opens a new conversation without the parameters: once more, with them.
      where.replace(this.#fresh());
      return;
    }
    if (this.#skill && this.#applied && path === `${app}c/new`) {
      const once = this.#skill;
      this.#skill = "";
      this.#mark(once);
    }
    // The conversation in the address of the page, so that reloading or keeping the link does not lose it.
    const open = path.slice(app.length).match(/^c\/([0-9A-Za-z_-]+)$/);
    const wanted = (frame.dataset.page ?? "") + (open && open[1] !== "new" ? `c/${open[1]}` : "");
    if (wanted !== window.location.pathname || (this.#applied && window.location.search)) history.replaceState(null, "", wanted);
  }

  // Mark a skill in the box of LibreChat: what its list of $ does (SkillsCommand), the only way to mark one
  // (docs/design/skills.md, 2.1). "$" in the box opens the list, its search takes the title, and Enter chooses the
  // first match. An end-to-end test watches it at every update of LibreChat (tests/e2e/portal/test_skills.py).
  // Never while something modal covers the box (LibreChat hides the rest of its page with aria-hidden), above all the
  // terms that each new user of the chat accepts: it waits for the person, without a limit. The terms may open just
  // after "$" and take the focus of the search of the list, which LibreChat closes when its search loses it: once
  // they are accepted, "$" again. One skill at a time, in the order asked. If it cannot mark one (the list does not
  // have it, because it has not reached the chat yet, or the box or the list do not answer), it says so over the
  // chat, with how to mark it by hand.
  #mark(name: string): void {
    this.#marking.push(name);
    if (this.#marking.length === 1) this.#marked();
  }

  /** The notices of the skills not marked, over the frame: one for each, until it is closed or marked. */
  #tell(name: string, title: string, marked: boolean): void {
    const notices = this.#notices;
    if (!notices) return;
    Array.from(notices.children).forEach((item) => {
      if ((item as HTMLElement).dataset.skill === name) item.remove();
    });
    if (marked) return;
    const close = make("button", "secondary", t("Close"));
    close.type = "button";
    const item = make("li", "warning", `${t("The chat could not mark")} «`, make("strong", "", title), `»${t(". Mark it yourself: write")} `, make("kbd", "", "$"),
      ` ${t("at the start of the box and choose it from the list. If it is not in the list, it may not have reached the chat yet: it takes a few minutes after creating or changing it.")} `, close);
    item.dataset.skill = name;
    close.addEventListener("click", () => item.remove());
    notices.appendChild(item);
  }

  #read(): { win: Window & typeof globalThis; doc: Document } | null {
    const doc = this.#frame?.contentDocument;
    const win = this.#frame?.contentWindow as (Window & typeof globalThis) | null | undefined;
    return doc && win ? { win, doc } : null;
  }

  #marked(): void {
    const name = this.#marking[0];
    const title = this.#skills[name]?.title || name;
    let where: string | null = null;
    let opened = 0;
    let seen = 0;
    let tries = 0;
    let waited = 0;
    const done = (marked?: boolean) => {        // marked: true, false (it says so) or nothing (the frame left)
      if (marked !== undefined) this.#tell(name, title, marked);
      this.#marking.shift();
      if (this.#marking.length) this.#marked();
      // The "$" written to open the list, out of the box also if the draft of LibreChat brings it back (command.ts).
      else if (marked !== undefined && where) guardBox(() => this.#read(), where, () => this.#marking.length > 0);
    };
    const step = (): void => {
      let doc: Document | null | undefined;
      let win: (Window & typeof globalThis) | null | undefined;
      try {
        doc = this.#frame?.contentDocument;
        win = this.#frame?.contentWindow as (Window & typeof globalThis) | null;
      } catch {
        return done();
      }
      const path = win?.location.pathname ?? null;
      if (where === null) where = path;
      if (!doc || !win || path !== where) return done();     // the frame left that conversation: nothing to mark
      const box = doc.querySelector<HTMLTextAreaElement>(BOX);
      const input = doc.querySelector<HTMLInputElement>(SKILLS_SEARCH);
      if (box?.closest(HIDDEN)) {
        opened = seen = 0;                                    // the list, if it was open, is closing
        window.setTimeout(step, 200);
        return;
      }
      if (input) {
        seen = seen || Date.now();
        if (input.value !== title) set(win, input, title);
        // When the list shows it (it is loaded and filtered), choose it.
        if ((input.closest(SKILLS_LIST)?.textContent ?? "").includes(title)) {
          input.dispatchEvent(new win.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
          return done(true);
        }
        if (Date.now() - seen > 5000) {                       // the list does not have it: closed, as Escape does
          input.dispatchEvent(new win.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
          return done(false);
        }
      } else if (seen) {
        return done(false);                                   // the list closed with nothing over the box: by the person
      } else if (box && (!opened || Date.now() - opened > 5000)) {
        if (tries++ === 5) return done(false);
        opened = Date.now();
        box.focus();
        set(win, box, "$");
        box.setSelectionRange(1, 1);
        box.dispatchEvent(new win.KeyboardEvent("keyup", { key: "$", bubbles: true }));
      }
      if ((waited += 100) >= 30000) return done(false);
      window.setTimeout(step, 100);
    };
    step();
  }
}

/** Of whom a token of context is (its `sub`), or "" if it does not say. */
function subject(token = ""): string {
  try {
    const claims = JSON.parse(atob((token.split(".")[1] ?? "").replace(/-/g, "+").replace(/_/g, "/"))) as { sub?: unknown };
    return typeof claims.sub === "string" ? claims.sub : "";
  } catch {
    return "";
  }
}

/** A value written as the person writes it, so that React (LibreChat) sees it. */
function set(win: Window & typeof globalThis, element: HTMLInputElement | HTMLTextAreaElement, value: string): void {
  const proto = element.tagName === "TEXTAREA" ? win.HTMLTextAreaElement.prototype : win.HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")!.set!.call(element, value);
  element.dispatchEvent(new win.Event("input", { bubbles: true }));
}

define("queve-chat", ChatElement);
