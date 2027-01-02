// A page of the documents opened with the identifier of a project that has a name (docs/design/addresses.md, 2). In a
// file of its own: a component in a shell leaves the routes in memory for the rest of its file (router.ts).
import { screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { json, serve } from "@queve/ui-kit/testing";
import { makeBoot } from "../test/boot";
import { TAGS, type CollectionElement } from "./elements";

afterEach(() => {
  document.body.replaceChildren();
  vi.unstubAllGlobals();
});

it("shows the document that its address says, at the principal address", async () => {
  // So does the chat open the document of a citation; the bootstrap has the address with the name.
  window.history.replaceState(null, "", "/p/1a2b3c4d5e/experts/a1b2c3d4e5/docs/normativa?el=texts-2#plazos");
  serve((r) => (r.url.endsWith("/collections/a1b2c3d4e5/app") ? json(makeBoot()) : undefined));
  const page = document.createElement("div");
  page.id = "queve-own-page";
  document.body.append(page);
  const element = document.createElement(TAGS.expert) as CollectionElement;
  element.setAttribute("collection", "a1b2c3d4e5");
  element.context = { project: { id: "1a2b3c4d5e" }, theme: "light", language: "es", apiBase: "/api/queve/v1", getToken: null,
                      navigate: vi.fn() };
  page.append(element);
  expect(await screen.findByRole("complementary", { name: "Visor del documento" })).toBeInTheDocument();
  expect(window.location.pathname + window.location.search + window.location.hash)
    .toBe("/p/fisica/experts/a1b2c3d4e5/docs/normativa?el=texts-2#plazos");
});
