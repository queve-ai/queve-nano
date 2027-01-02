// The base of the components of the services (docs/design/software-architecture.md, 2.9): elements of HTML of their
// own (Web Components), so that the shell of queve, the minimal shell of the SDK, a page of Django or another web
// mount them the same way:
//
//   const element = document.createElement("queve-expert");
//   element.setAttribute("collection", "a1b2c3d4e5");
//   element.context = { project, theme, language, apiBase, getToken, navigate };   // QueveContext
//   parent.append(element);
//
// The element paints itself when it is in the page and has its context, again when the context or one of its
// attributes changes, and stops when it leaves the page. Without a shadow root: the style of the app (Tailwind and
// the tokens) is that of the page, and the dialogs of Radix go to <body>.

import type { QueveContext } from "./context";

export abstract class QueveElement extends HTMLElement {
  #context: QueveContext | null = null;
  #painted = false;

  get context(): QueveContext | null {
    return this.#context;
  }

  set context(context: QueveContext | null) {
    this.#context = context;
    this.#paint();
  }

  connectedCallback(): void {
    this.#paint();
  }

  disconnectedCallback(): void {
    if (!this.#painted) return;
    this.#painted = false;
    this.stop();
  }

  attributeChangedCallback(): void {
    this.#paint();
  }

  #paint(): void {
    if (!this.isConnected || !this.#context) return;
    this.#painted = true;
    this.paint(this.#context);
  }

  /** Paints the component (again) with its context and its attributes. */
  protected abstract paint(context: QueveContext): void;

  /** Stops it: it left the page. */
  protected abstract stop(): void;
}

/** Defines the element once (a second definition of the same name is an error of the browser). */
export function define(tag: string, element: CustomElementConstructor): void {
  if (!customElements.get(tag)) customElements.define(tag, element);
}
