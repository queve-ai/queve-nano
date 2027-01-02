// The services whose page is their own (own-pages@1), in the frame of the container (App.tsx): the browser opens them.
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { json, serve } from "@queve/ui-kit/testing";
import { App } from "./App";

const PROJECT = { id: "9msprd96e2", uid: "uid-1", address: "lab", name: "Laboratorio", personal: false, limit: null, refusal: "", lacking: {} };
const STATE = { sign_in: "keycloak", person: { name: "Eva" }, projects: [PROJECT, { ...PROJECT, id: "0000000002", uid: "uid-2", address: "other" }],
                gone: [], gives_keys: false, keys_url: "", capabilities: [],
                services: [{ id: "documents", name: "Documentos", note: "Lotes.", pages: [], own: "/p/:project/documents/" },
                           { id: "only_api", name: "Solo API", note: "", pages: [], own: "" }] };

afterEach(() => vi.unstubAllGlobals());

const show = (path: string) => {
  const replace = vi.fn();
  vi.stubGlobal("location", Object.assign(new URL(path, "http://localhost"), { replace, assign: vi.fn(), reload: vi.fn() }));
  serve(() => json(STATE));
  render(<App csrf="x" title="Servicios IA" />);
  return replace;
};

it("opens a service that has only its own page", async () => {
  show("/p/9msprd96e2/");
  expect(await screen.findByRole("link", { name: /Documentos/ })).toHaveAttribute("href", "/p/9msprd96e2/documents/");
  expect(screen.queryByRole("link", { name: /Solo API/ })).toBeNull();
});

it("asks an own page by the identifier of its project, if its name did not reach it, and only once", async () => {
  const replace = show("/p/lab/documents/?fixed");
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/p/9msprd96e2/documents/?fixed"));
});

it("says that there is no such page when the identifier does not reach it either", async () => {
  const replace = show("/p/9msprd96e2/nothing/");
  expect(await screen.findByRole("heading", { name: "No encontrado" })).toBeVisible();
  expect(replace).not.toHaveBeenCalled();
});
