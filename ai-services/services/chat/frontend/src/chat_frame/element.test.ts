// <queve-chat> (element.ts): what the chat of the project carries, from the API with the token of context, and LibreChat
// of the project in its frame, opened with the session of the chat if there is one, or through its login.
import { afterEach, describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import { apiError, json, serve, type Sent } from "@queve/ui-kit/testing";
import "./element";

afterEach(() => {
  document.body.replaceChildren();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const APP = "/p/p1r2o3y4e5/chat/app/";
const API = "/api/queve/v1/projects/p1r2o3y4e5/chat";
const PAGE = {
  project: { id: "p1r2o3y4e5", address: "fisica", name: "Física" }, app: APP, page: "/p/fisica/chat/",
  ready: "/api/queve/v1/projects/p1r2o3y4e5/chat/ready", skills: [], connectors: [], carries: "",
};

function context(token = "jwt-1"): QueveContext {
  return { project: { id: "p1r2o3y4e5" }, theme: "light", language: "es", apiBase: "/api/queve/v1",
           getToken: async () => token, csrf: "csrf-1", navigate: vi.fn() };
}

function mount(conversation = "", token = "jwt-1"): HTMLElement {
  const element = document.createElement("queve-chat") as HTMLElement & { context: QueveContext };
  if (conversation) element.setAttribute("conversation", conversation);
  element.context = context(token);
  document.body.append(element);
  return element;
}

describe("<queve-chat>", () => {
  it("asks the API with the token of context and opens the conversation of its attribute with a session of the chat", async () => {
    const sent = serve((r) => (r.url === API ? json(PAGE) : r.url === `${APP}api/auth/refresh` ? json({ token: "t" }) : undefined));
    const element = mount("abc");
    await vi.waitFor(() => expect(element.querySelector("iframe")?.getAttribute("src")).toBe(`${APP}c/abc`));
    const frame = element.querySelector("iframe")!;
    expect(frame.id).toBe("chat-frame");
    expect(frame.title).toBe("Chat de Física");
    expect(sent[0].headers.Authorization).toBe("Bearer jwt-1");
    expect(sent.find((r) => r.url.endsWith("refresh"))?.method).toBe("POST");
    expect(element.querySelector(".chat-extras")).toBeNull();
  });

  it("without a session, the login of the chat", async () => {
    serve((r) => (r.url === API ? json(PAGE) : new Response("", { status: 200 })));
    const element = mount();
    await vi.waitFor(() => expect(element.querySelector("iframe")?.getAttribute("src")).toBe(`${APP}oauth/openid`));
    expect(element.querySelector("iframe")!.dataset.page).toBe("/p/fisica/chat/");
  });

  it("paints the line of what the chat carries, with its skills and its MCP servers", async () => {
    serve((r) => (r.url === API ? json({
      ...PAGE, carries: "1 habilidad · 1 servidor MCP",
      skills: [{ name: "resumir", title: "Resumir un texto", description: "Resume." }],
      connectors: [{ name: "Zotero", description: "Tu biblioteca.", domain: "api.zotero.org" }],
    }) : undefined));
    const element = mount();
    await vi.waitFor(() => expect(element.querySelector(".chat-extras")).not.toBeNull());
    expect(element.querySelector("summary")!.textContent).toBe("Este chat lleva 1 habilidad · 1 servidor MCP · Ver");
    const panel = element.querySelector(".chat-extras-panel")!;
    expect(panel.querySelector("button[data-skill=resumir]")!.textContent).toBe("Usar Resumir un texto");
    expect(panel.textContent).toContain("Envía los datos a api.zotero.org.");
    expect(element.querySelector("#chat-notice")!.getAttribute("role")).toBe("status");
  });

  it("opens LibreChat with the drafts of its person, and without those of who was in the browser before", async () => {
    const token = (sub: string) => `h.${btoa(JSON.stringify({ sub }))}.s`;
    serve((r) => (r.url === API ? json(PAGE) : new Response("", { status: 200 })));
    const open = async (sub: string) => {
      document.body.replaceChildren();
      const element = mount("", token(sub));
      await vi.waitFor(() => expect(element.querySelector("iframe")?.getAttribute("src")).toBeTruthy());
    };
    localStorage.setItem("color-theme", "dark");
    await open("ana");
    localStorage.setItem("textDraft_new", "mío");
    localStorage.setItem("filesDraft_new", "[]");
    await open("ana");
    expect(localStorage.getItem("textDraft_new")).toBe("mío");
    await open("luis");
    expect([localStorage.getItem("textDraft_new"), localStorage.getItem("filesDraft_new")]).toEqual([null, null]);
    expect(localStorage.getItem("color-theme")).toBe("dark");
    localStorage.clear();
  });

  it("says so when it cannot open the chat", async () => {
    serve((r: Sent) => (r.url === API ? apiError("No puedes usar el chat de este proyecto.", 403, "forbidden") : undefined));
    const element = mount();
    await vi.waitFor(() => expect(element.querySelector("[role=alert]")?.textContent).toBe(
      "No se ha podido abrir el chat: No puedes usar el chat de este proyecto."));
    expect(element.querySelector("iframe")).toBeNull();
  });
});
