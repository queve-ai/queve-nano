// A component of a service as an element of its own (docs/design/software-architecture.md, 2.9), with the base of
// element.ts: it paints a React tree with its context and its attributes, again when either changes, and stops when
// it leaves the page. Without CSS of its own: the pages of queve that mount it have the style of the portal.
import { StrictMode, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import type { QueveContext } from "./context";
import { define, QueveElement } from "./element";

export type Paint = (context: QueveContext, attributes: Record<string, string>) => ReactNode;

/** Defines `tag`, which paints `paint` with its context and the attributes `observed`. */
export function defineComponent(tag: string, observed: string[], paint: Paint): void {
  class Component extends QueveElement {
    static observedAttributes = observed;
    #root: Root | null = null;

    protected paint(context: QueveContext): void {
      this.#root ??= createRoot(this);
      const attributes = Object.fromEntries(observed.map((name) => [name, this.getAttribute(name) ?? ""]));
      this.#root.render(<StrictMode>{paint(context, attributes)}</StrictMode>);
    }

    protected stop(): void {
      this.#root?.unmount();
      this.#root = null;
    }
  }
  define(tag, Component);
}
