import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../app/App";
import { forgetDocuments } from "../sources/api";
import { API, rawDocument, rawList } from "../test/api";
import { makeBoot } from "../test/boot";
import { linkCitations } from "./Markdown";
import { citedNumbers, historyOf, shownSources } from "./useChat";
import type { Message, Source } from "./types";

const source = (n: number, doc = "Normativa", extra: Partial<Source> = {}): Source => ({
  n, document: doc, section: "Convocatorias", path: `${doc} > Convocatorias`, page: null,
  url: `/p/fisica/experts/a1b2c3d4e5/docs/normativa?hl=${n}#convocatorias`, chunk: n,
  text: "Hay dos convocatorias por curso.", score: 0.9, related: false, collection: "a1b2c3d4e5", ...extra,
});

function sse(events: object[]): Response {
  const body = events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join("");
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

function json(data: object, status = 200): Response {
  return new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
}

const DOCS = { documents: [
  { id: 1, slug: "normativa", title: "Normativa", url: "/p/fisica/experts/a1b2c3d4e5/docs/normativa", kind: "md", pages: 0, inForce: true, public: false, version: 1, publishedAt: null, downloadable: true },
  { id: 2, slug: "guia", title: "Guía", url: "/p/fisica/experts/a1b2c3d4e5/docs/guia", kind: "pdf", pages: 3, inForce: true, public: true, version: 1, publishedAt: null, downloadable: true },
] };
const ASK = `${API}a1b2c3d4e5/ask`;

function server(answer: (url: string, body: Record<string, unknown>) => Response) {
  const calls: { url: string; body: Record<string, unknown>; headers: Record<string, string> }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const body = init.body ? JSON.parse(String(init.body)) : {};
    calls.push({ url, body, headers: init.headers as Record<string, string> });
    if (url.endsWith("/documents")) return json(rawList(DOCS.documents));
    return answer(url, body);
  }));
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
  forgetDocuments();
});

describe("citations", () => {
  it("turns the numbers of the sources into links, never inside code", () => {
    const sources = [source(1), source(2)];
    expect(linkCitations("Dos [1] y tres [1, 2]; no [7].", sources)).toBe("Dos [1](cite:1) y tres [1](cite:1)[2](cite:2); no [7].");
    expect(linkCitations("`a[1]` [2]", sources)).toBe("`a[1]` [2](cite:2)");
    expect([...citedNumbers("a [1] b [2, 3]")]).toEqual([1, 2, 3]);
  });

  it("shows under an answer the sources that it cites", () => {
    const message: Message = { id: "a", role: "assistant", kind: "ask", text: "Sí [2].", sources: [source(1), source(2)], status: "done", found: true };
    expect(shownSources(message).map((s) => s.n)).toEqual([2]);
    expect(shownSources({ ...message, text: "Sin citas" }).map((s) => s.n)).toEqual([1, 2]);
  });

  it("sends as history only the questions that had an answer", () => {
    const messages: Message[] = [
      { id: "1", role: "user", kind: "ask", text: "¿Cuántas?", sources: [], status: "done" },
      { id: "2", role: "assistant", kind: "ask", text: "Dos.", sources: [], status: "done" },
      { id: "3", role: "user", kind: "search", text: "tribunal", sources: [], status: "done" },
      { id: "4", role: "assistant", kind: "search", text: "", sources: [], status: "done" },
      { id: "5", role: "user", kind: "ask", text: "¿Y?", sources: [], status: "done" },
      { id: "6", role: "assistant", kind: "ask", text: "", sources: [], status: "error", error: "x" },
    ];
    expect(historyOf(messages)).toEqual([{ role: "user", content: "¿Cuántas?" }, { role: "assistant", content: "Dos." }]);
  });
});

describe("the chat of an assistant", () => {
  const base = "/p/fisica/experts/a1b2c3d4e5/";

  it("asks, streams the answer with its citations, and sends the scope and the history", async () => {
    const calls = server(() =>
      sse([{ type: "sources", sources: [source(1), source(2, "Guía")] }, { type: "delta", text: "Hay dos " }, { type: "delta", text: "convocatorias [1]." }, { type: "done", found: true }]),
    );
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot()} />);
    const user = userEvent.setup();
    // All the documents marked at first; unmarking one leaves it out.
    const normativa = await screen.findByRole("checkbox", { name: "Preguntar a Normativa" });
    expect(normativa).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Preguntar a Guía" })).toBeChecked();
    await user.click(normativa);
    expect(screen.getByText(/Preguntas a «Guía»/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Tu pregunta"), "¿Cuántas convocatorias hay?{Enter}");
    const cite = await screen.findByRole("button", { name: "Cita 1: Normativa, Convocatorias" });
    expect(cite).toBeInTheDocument();
    const ask = calls.find((c) => c.url === ASK)!;
    expect(ask.body).toEqual({ question: "¿Cuántas convocatorias hay?", history: [], documents: [2], stream: true });
    expect(ask.headers["X-Requested-With"]).toBe("documents");
    expect(ask.headers["X-CSRFToken"]).toBe("token");
    // Under the answer, only the source it cites.
    await user.click(screen.getByRole("button", { name: "Fuentes (1)" }));
    expect(screen.getByRole("button", { name: /\[1\] Normativa/ })).toBeInTheDocument();
    // The next question carries the history.
    await user.type(screen.getByLabelText("Tu pregunta"), "¿Y el tribunal?{Enter}");
    await waitFor(() => expect(calls.filter((c) => c.url === ASK)).toHaveLength(2));
    expect(calls.filter((c) => c.url === ASK)[1].body.history).toEqual([
      { role: "user", content: "¿Cuántas convocatorias hay?" },
      { role: "assistant", content: "Hay dos convocatorias [1]." },
    ]);
    // «Nueva conversación» starts again.
    await user.click(screen.getByRole("button", { name: "Nueva conversación" }));
    expect(screen.queryByRole("log")).not.toBeInTheDocument();
  });

  it("shows what the agent does while it answers, and folds it once answered", async () => {
    server(() =>
      sse([
        { type: "step", id: 0, tool: "search", label: "Buscando en los documentos", status: "running" },
        { type: "step", id: 0, tool: "search", label: "Buscando en los documentos", status: "done", summary: "6 pasajes: Artículo 2" },
        { type: "thinking", status: "running" },
        { type: "thinking", text: "Leo el artículo 2." },
        { type: "thinking", status: "done" },
        { type: "step", id: 1, tool: "read", label: "Leyendo art-2", status: "running" },
        { type: "step", id: 1, tool: "read", label: "Leyendo Artículo 2. Convocatorias", status: "done", summary: "página 3" },
        { type: "delta", text: "Hay dos convocatorias [1]." },
        { type: "step", id: 2, tool: "check", label: "Comprobando las citas", status: "running" },
        { type: "step", id: 2, tool: "check", label: "Comprobando las citas", status: "done", summary: "1 cita comprobada; 1 no está en los documentos", error: true },
        { type: "notice", message: "Una cita de la respuesta no está en los documentos y no se muestra." },
        { type: "sources", sources: [source(1, "Normativa", { quote: "Hay dos convocatorias por curso." })] },
        { type: "done", found: true },
      ]),
    );
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot()} />);
    const user = userEvent.setup();
    await screen.findByRole("checkbox", { name: "Preguntar a Normativa" });
    await user.type(screen.getByLabelText("Tu pregunta"), "¿Cuántas convocatorias hay?{Enter}");
    expect(await screen.findByRole("button", { name: "Cita 1: Normativa, Convocatorias" })).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("Una cita de la respuesta no está en los documentos");
    // Answered, the steps fold into one line that opens them, with the reasoning, folded too.
    const steps = screen.getByRole("button", { name: "Ha consultado los documentos en 2 pasos" });
    expect(screen.queryByText("Leyendo Artículo 2. Convocatorias")).not.toBeInTheDocument();
    await user.click(steps);
    expect(screen.getAllByTestId("agent-step").map((li) => li.textContent)).toEqual([
      "Buscando en los documentos · 6 pasajes: Artículo 2",
      "Leyendo Artículo 2. Convocatorias · página 3",
      "Comprobando las citas · 1 cita comprobada; 1 no está en los documentos",
    ]);
    expect(screen.getByText("Ha pensado")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "ver" }));
    expect(screen.getByText("Leo el artículo 2.")).toBeInTheDocument();
  });

  it("does not ask without documents marked, opens a document with its eye and does not name the person", async () => {
    server((url) => (url.endsWith("/documents/2")
      ? json(rawDocument({ ...DOCS.documents[1], pdf: null, html: "<p>La guía.</p>", outline: [], official: false, source: null, norm: null }))
      : json({})));
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot()} />);
    const user = userEvent.setup();
    // The header of queve says who is in: the side bar does not.
    const nav = screen.getByRole("navigation", { name: "Experto" });
    expect(within(nav).queryByText(makeBoot().viewer.name)).not.toBeInTheDocument();
    expect(screen.queryByText(/¿Quieres seguir con otras herramientas\?/)).not.toBeInTheDocument();
    await user.click(await screen.findByRole("checkbox", { name: "Preguntar a Normativa" }));
    await user.click(screen.getByRole("checkbox", { name: "Preguntar a Guía" }));
    expect(screen.getByLabelText("Tu pregunta")).toBeDisabled();
    expect(screen.getByLabelText("Tu pregunta")).toHaveAttribute("placeholder", "Marca algún documento para poder preguntar");
    await user.click(screen.getByText("Guía"));                  // the name marks it too
    expect(screen.getByRole("checkbox", { name: "Preguntar a Guía" })).toBeChecked();
    expect(screen.getByLabelText("Tu pregunta")).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Ver Guía" }));
    expect(window.location.pathname).toBe(`${base}docs/guia`);
    expect(await screen.findByTestId("document-text")).toHaveTextContent("La guía.");
  });

  it("searches without the model and says when nothing is found", async () => {
    server((url) => (url.endsWith("search") ? json({ results: [source(1)] }) : json({}, 500)));
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot()} />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Tu pregunta"), "tribunal");
    await user.click(screen.getByRole("button", { name: "Buscar sin IA" }));
    expect(await screen.findByRole("button", { name: "Fragmentos encontrados (1)" })).toBeInTheDocument();
  });

  it("adds the note of the norms and shows the errors of the quota", async () => {
    let round = 0;
    server(() =>
      round++ === 0
        ? sse([{ type: "sources", sources: [source(1)] }, { type: "delta", text: "Dos [1]." }, { type: "done", found: true }])
        : sse([{ type: "error", message: "Has agotado tu límite semanal. Se renueva el lunes.", status: 422 }]),
    );
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot({ viewer: { ...makeBoot().viewer, member: false } }, { norms: true, template: "norms" })} />);
    expect(screen.getByText(/Prevalece siempre el texto oficial de la norma/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Tu pregunta"), "¿Cuántas?{Enter}");
    expect((await screen.findAllByText(/prevalece el texto oficial de la norma\./)).length).toBeGreaterThan(0);
    await user.type(screen.getByLabelText("Tu pregunta"), "¿Y?{Enter}");
    expect((await screen.findAllByText("Has agotado tu límite semanal. Se renueva el lunes.")).length).toBeGreaterThan(0);
  });

  it("says what is not found in the documents with the closest fragments", async () => {
    server(() => sse([{ type: "sources", sources: [source(1)] }, { type: "delta", text: "No consta en los documentos." }, { type: "done", found: false }]));
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot()} />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Tu pregunta"), "cafetería{Enter}");
    const closest = await screen.findByRole("button", { name: "Fragmentos más parecidos (1)" });
    expect(closest).toHaveAttribute("aria-expanded", "true");
  });

  it("tells who has no account what they see, and closes the chat when its dates say so", async () => {
    server(() => json({}));
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot({ viewer: { anonymous: true, member: false, manage: false, staff: false, restrictedHidden: true, loginUrl: "/login/?next=x", name: "" } }, { chatOpen: false })} />);
    expect(screen.getByText(/Sin cuenta: solo los documentos públicos/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "entra con tu cuenta" })).toHaveAttribute("href", "/login/?next=x");
    expect(screen.getByText(/El chat de este experto está cerrado ahora/)).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Experto" });
    expect(within(nav).getByText("Sin cuenta")).toBeInTheDocument();
  });
});

describe("the history in this browser, for who is not in the project", () => {
  it("keeps each conversation, groups them by date and opens, renames and deletes them", async () => {
    const { clear, list } = await import("../history/browser");
    const { groups } = await import("../history/store");
    await clear();
    server(() => sse([{ type: "sources", sources: [source(1)] }, { type: "delta", text: "Dos [1]." }, { type: "done", found: true }]));
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    render(<App boot={makeBoot({ viewer: { ...makeBoot().viewer, member: false } })} />);
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { name: "Conversaciones" })).toBeInTheDocument();
    expect(screen.queryByText(/Se guarda solo en este navegador/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Tu pregunta"), "¿Cuántas convocatorias hay?{Enter}");
    const side = screen.getByRole("navigation", { name: "Experto" });
    expect(await within(side).findByRole("button", { name: "¿Cuántas convocatorias hay?" })).toBeInTheDocument();
    expect((await list("a1b2c3d4e5"))[0].messages).toHaveLength(2);
    // A new conversation, and back to the first one.
    await user.click(within(side).getByRole("button", { name: "Nueva conversación" }));
    expect(screen.queryByRole("log")).not.toBeInTheDocument();
    await user.click(within(side).getByRole("button", { name: "¿Cuántas convocatorias hay?" }));
    expect(await screen.findByRole("log")).toHaveTextContent("Dos");
    // Rename and delete.
    await user.click(within(side).getByRole("button", { name: "Opciones de «¿Cuántas convocatorias hay?»" }));
    await user.click(await screen.findByRole("menuitem", { name: "Renombrar" }));
    const name = await within(side).findByLabelText("Nuevo nombre");
    await user.clear(name);
    await user.type(name, "Convocatorias{Enter}");
    expect(await within(side).findByRole("button", { name: "Convocatorias" })).toBeInTheDocument();
    await user.click(within(side).getByRole("button", { name: "Opciones de «Convocatorias»" }));
    await user.click(await screen.findByRole("menuitem", { name: "Borrar" }));
    expect(await within(side).findByText("Aún no hay ninguna.")).toBeInTheDocument();
    // The groups of the side bar.
    const now = new Date("2026-11-27T12:00:00").getTime();
    const at = (days: number) => ({ id: String(days), assistant: "a", title: "t", createdAt: 0, updatedAt: now - days * 86400000, messages: [] });
    expect(groups([at(0), at(1), at(3), at(20), at(90)], now).map((g) => g.label)).toEqual(["Hoy", "Ayer", "Últimos 7 días", "Últimos 30 días", "agosto de 2026"]);
  });
});

describe("the folders and all the experts of the project", () => {
  const base = "/p/fisica/experts/a1b2c3d4e5/";
  const doc = (id: number, title: string, folder = "", expert = "a1b2c3d4e5") => ({
    id, slug: `d${id}`, title, folder, url: `/p/fisica/experts/${expert}/docs/d${id}`, kind: "md", pages: 0,
    inForce: true, public: false, version: 1, publishedAt: null, downloadable: true, pdf: null,
  });
  const OWN = [doc(1, "Tema 1", "Teoría"), doc(2, "Tema 2", "Teoría"), doc(3, "Calendario")];
  const OTHER = [doc(7, "Práctica 1", "", "f6e5d4c3b2")];

  function stub() {
    const calls: { url: string; body: Record<string, unknown> }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
      const body = init.body ? JSON.parse(String(init.body)) : {};
      calls.push({ url, body });
      if (url.endsWith("/documents?experts=all")) {
        return json(rawList(OWN, { experts: [
          { id: "a1b2c3d4e5", name: "Normativa", url: `http://localhost${base}`, chat_open: true, norms: false, documents: OWN.map(rawDocument) },
          { id: "f6e5d4c3b2", name: "Prácticas", url: "http://localhost/p/fisica/experts/f6e5d4c3b2/", chat_open: false, norms: false,
            documents: OTHER.map(rawDocument) },
        ] }));
      }
      if (url.endsWith("/documents")) return json(rawList(OWN));
      return sse([{ type: "sources", sources: [] }, { type: "delta", text: "Sí." }, { type: "done", found: true }]);
    }));
    return calls;
  }

  it("groups the documents in their folders, and a folder is marked or unmarked whole", async () => {
    const calls = stub();
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot()} />);
    const user = userEvent.setup();
    const folder = await screen.findByRole("checkbox", { name: "Preguntar a la carpeta Teoría" });
    expect(screen.getByRole("checkbox", { name: "Preguntar a Calendario" })).toBeChecked();
    // Without the other experts, no switch to ask all of them.
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    await user.click(folder);
    expect(screen.getByRole("checkbox", { name: "Preguntar a Tema 1" })).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Preguntar a Tema 2" })).not.toBeChecked();
    await user.click(screen.getByRole("checkbox", { name: "Preguntar a Tema 1" }));
    expect(folder).toHaveAttribute("aria-checked", "mixed");
    await user.click(screen.getByRole("button", { name: "Plegar la carpeta Teoría" }));
    expect(screen.queryByRole("checkbox", { name: "Preguntar a Tema 1" })).not.toBeInTheDocument();
    await user.type(screen.getByRole("textbox"), "¿Cuándo?{Enter}");
    await waitFor(() => expect(calls.some((c) => c.url === ASK)).toBe(true));
    expect(calls.find((c) => c.url === ASK)!.body.documents).toEqual([1, 3]);
  });

  it("loads all the experts of the project in a tree and asks all of them at once", async () => {
    const calls = stub();
    window.history.replaceState(null, "", base);
    render(<App boot={makeBoot({}, { otherExperts: 1 })} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("switch", { name: /Todos los expertos del proyecto/ }));
    // This expert unfolded; the others folded, with their state.
    expect(await screen.findByRole("checkbox", { name: "Preguntar a el experto Prácticas" })).toBeChecked();
    expect(screen.getByText("Chat cerrado")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Preguntar a Tema 1" })).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: "Preguntar a Práctica 1" })).not.toBeInTheDocument();
    expect(screen.getByText(/Preguntas a todos los expertos del proyecto/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Desplegar el experto Prácticas" }));
    expect(screen.getByRole("checkbox", { name: "Preguntar a Práctica 1" })).toBeChecked();
    // All marked: the scope is everything (null), to all the experts of the project.
    await user.type(screen.getByRole("textbox"), "¿Qué hay?{Enter}");
    await waitFor(() => expect(calls.some((c) => c.url === ASK && c.body.experts === "all")).toBe(true));
    expect(calls.find((c) => c.url === ASK && c.body.experts === "all")!.body.documents).toBeNull();
    // Unmarking a document of the other expert leaves the rest; off again, this expert alone.
    await user.click(screen.getByRole("checkbox", { name: "Preguntar a Práctica 1" }));
    expect(screen.getByText("Preguntas a 3 de 4 documentos del proyecto")).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: /Todos los expertos del proyecto/ }));
    expect(screen.queryByRole("checkbox", { name: "Preguntar a el experto Prácticas" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Preguntas a/)).not.toBeInTheDocument();
  });
});
