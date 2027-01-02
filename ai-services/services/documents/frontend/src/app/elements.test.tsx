// The components of the collections (elements.tsx; docs/design/documents.md, 3.10): each mounted with its context,
// with the bootstrap data of the page of queve or asking the API for it with the token of context.
import { screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { setTokenSource } from "@queve/ui-kit/api";
import type { QueveContext } from "@queve/ui-kit/context";
import { makeBoot } from "../test/boot";
import { json, serve } from "@queve/ui-kit/testing";
import { TAGS, type CollectionElement } from "./elements";
import { leave, setLeave } from "./router";

afterEach(() => {
  document.body.replaceChildren();
  setTokenSource(null);
  setLeave(null);
  vi.unstubAllGlobals();
});

function context(overrides: Partial<QueveContext> = {}): QueveContext {
  return { project: { id: "p1r2o3y4e5" }, theme: "light", language: "es", apiBase: "/api/queve/v1", getToken: null,
           navigate: vi.fn(), ...overrides };
}

function mount(tag: string, collection: string, given: QueveContext, boot?: ReturnType<typeof makeBoot>): CollectionElement {
  const element = document.createElement(tag) as CollectionElement;
  if (boot) element.boot = boot;
  element.setAttribute("collection", collection);
  element.context = given;
  document.body.append(element);
  return element;
}

describe("the components of the collections", () => {
  it("are defined, one for each kind", () => {
    expect(Object.values(TAGS).map((tag) => Boolean(customElements.get(tag)))).toEqual([true, true, true]);
  });

  it("paint the expert of the page with its bootstrap data, and go out of it with the navigate() of the context", async () => {
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    const given = context();
    mount(TAGS.expert, "a1b2c3d4e5", given, makeBoot());
    expect(await screen.findByRole("heading", { level: 1, name: "Normativa" })).toBeInTheDocument();
    leave("/p/fisica/experts/");
    expect(given.navigate).toHaveBeenCalledWith("/p/fisica/experts/");
  });

  it("without the bootstrap data, ask the API for it with the token of the context", async () => {
    const sent = serve((r) => (r.url === "/api/queve/v1/collections/a1b2c3d4e5/app" ? json(makeBoot()) : undefined));
    mount(TAGS.expert, "a1b2c3d4e5", context({ getToken: async () => "ctx-1" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Normativa" })).toBeInTheDocument();
    expect(sent[0].headers.Authorization).toBe("Bearer ctx-1");
  });

  it("say so when the collection is not of their kind, or cannot be opened", async () => {
    serve((r) => (r.url.endsWith("/collections/a1b2c3d4e5/app") ? json(makeBoot()) : undefined));
    mount(TAGS.notebook, "a1b2c3d4e5", context());
    expect(await screen.findByRole("alert")).toHaveTextContent("Esta colección no es un cuaderno.");
    document.body.replaceChildren();
    mount(TAGS.expert, "nope", context());
    expect(await screen.findByRole("alert")).toHaveTextContent(/^No se puede abrir esta colección/);
  });

  it("stop when they leave the page", async () => {
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    const element = mount(TAGS.expert, "a1b2c3d4e5", context(), makeBoot());
    expect(await screen.findByRole("heading", { level: 1, name: "Normativa" })).toBeInTheDocument();
    element.remove();
    await waitFor(() => expect(element.childElementCount).toBe(0));
  });

  it("carry the logo, which leads back to the project, in their own page, and not in a shell, which has its header", async () => {
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    serve((r) => (r.url.endsWith("/collections/a1b2c3d4e5/app") ? json(makeBoot()) : undefined));
    const page = document.createElement("div");
    page.id = "queve-own-page";
    document.body.append(page);
    page.append(mount(TAGS.expert, "a1b2c3d4e5", context()));
    expect(await screen.findByRole("link", { name: "queve: Física I" })).toHaveAttribute("href", "/p/fisica/");
    document.body.replaceChildren();
    mount(TAGS.expert, "a1b2c3d4e5", context());
    expect(await screen.findByRole("heading", { level: 1, name: "Normativa" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "queve: Física I" })).toBeNull();
  });
});
