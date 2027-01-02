// The frame of the pages outside queve: a page that takes the whole window (that of the chat) goes under a bar that says which project
// pays; a project that cannot use it says why, with the rest of the frame. And signing out.
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { keepFor } from "@queve/ui-kit/private-storage";
import { json, serve } from "@queve/ui-kit/testing";
import { App } from "./App";
import { texts } from "./texts";

const page = (path: string, title: string, frame: string) => ({ path, title, frame, service: "chat", offered: "chat", element: `queve-of-${title.toLowerCase()}`,
  script: "data:text/javascript,", styles: [], attributes: {} });
const project = (id: string, name: string, lacking = {}) => ({ id, uid: "", name, personal: false, limit: null, refusal: "", lacking });
const STATE = { sign_in: "keycloak", person: { name: "Eva Ruiz" }, gone: [], gives_keys: false, keys_url: "",
  projects: [project("0000000001", "Humanidades"), project("0000000002", "Historia", { chat: "El proyecto no permite el modelo." })],
  services: [{ id: "chat", name: "Chat", note: "", pages: [page("/p/:project/chat/", "Chat", "bar"), page("/p/:project/other/", "Otra", "")] }] };

const open = (path: string) => {
  window.history.replaceState(null, "", path);
  render(<App csrf="csrf-1" title="Servicios IA" />);
};

beforeEach(() => void serve((request) => (request.url === "/frame/state" ? json(STATE) : undefined)));
afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

it("the chat takes the whole window, and the bar says who pays", async () => {
  open("/p/0000000001/chat/");
  expect(await screen.findByText("Paga: Humanidades")).toBeVisible();
  expect(document.body).toHaveClass("bar-page");
  expect(screen.queryByText("Proyecto que paga")).toBeNull();
});

it.each([["another page", "/p/0000000001/other/"], ["a project that cannot use it", "/p/0000000002/chat/"]])("not in %s", async (_, path) => {
  open(path);
  expect(await screen.findByText(/Proyecto que paga/)).toBeVisible();
  expect(document.body).not.toHaveClass("bar-page");
  if (path.includes("chat")) expect(screen.getByRole("alert")).toHaveTextContent("El proyecto no permite el modelo.");
});

it("takes away what the person did not send when they sign out, and nothing else", async () => {
  serve(() => json({ sign_in: "keycloak", person: { name: "Ana" }, projects: [], gone: [], gives_keys: false, keys_url: "", services: [],
                     capabilities: [] }));
  render(<App csrf="csrf-1" title="Servicios" />);
  const leave = await screen.findByRole("button", { name: texts.leave });
  keepFor("ana", ["textDraft_"]);
  localStorage.setItem("textDraft_new", "x");
  localStorage.setItem("queve-theme", "dark");
  fireEvent.submit(leave.closest("form")!);
  expect(Object.keys(localStorage)).toEqual(["queve-theme"]);
});

it("goes straight in who comes from the platform, where they have already signed in, but not after a failure", async () => {
  serve(() => json({ sign_in: "keycloak", person: null }));
  const replace = vi.fn();
  vi.stubGlobal("location", { origin: "https://services.example", href: "https://services.example/", hash: "", pathname: "/p/abc/", search: "?enter", replace });
  const shown = render(<App csrf="csrf-1" title="Servicios" />);
  await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/sign-in/authenticate/?next=%2Fp%2Fabc%2F"));
  expect(screen.queryByText(texts.signIn.keycloak)).toBeNull();
  shown.unmount();
  for (const [search, kept] of [["?enter&lang=es", ""], ["?lang=es&enter", ""], ["?fixed&lang=es&enter=", "%3Ffixed"]]) {
    replace.mockClear();
    vi.stubGlobal("location", { origin: "https://services.example", href: "https://services.example/", hash: "", pathname: "/p/abc/", search, replace });
    const again = render(<App csrf="csrf-1" title="Servicios" />);
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith(`/sign-in/authenticate/?next=%2Fp%2Fabc%2F${kept}`));
    again.unmount();
  }
  replace.mockClear();
  vi.stubGlobal("location", { origin: "https://services.example", href: "https://services.example/", hash: "", pathname: "/", search: "?enter&error=sign-in", replace });
  render(<App csrf="csrf-1" title="Servicios" />);
  expect(await screen.findByRole("link", { name: texts.signIn.button })).toBeVisible();
  expect(replace).not.toHaveBeenCalled();
});
