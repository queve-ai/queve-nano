import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../app/App";
import { forgetDocuments } from "../sources/api";
import { makeBoot } from "../test/boot";

const BASE = "/p/fisica/notebooks/n1o2t3e4b5/";
const NB = "/api/queve/v1/notebooks/n1o2t3e4b5";
const COLL = "/api/queve/v1/collections/n1o2t3e4b5";

function boot({ manage = true, shared = false, studio = true } = {}) {
  const expert = makeBoot().assistant!;
  return makeBoot({
    base: BASE, assistant: null,
    viewer: { anonymous: false, member: true, manage, staff: false, restrictedHidden: false, loginUrl: "/login/", name: "Ana" },
    collection: { ...expert, id: "n1o2t3e4b5", name: "Física", kind: "notebook",
                  notebook: { api: NB, sourcesMax: 50, audio: true, canAdd: true, untitled: false, shared, studio } },
  });
}

// What a member gets of a notebook of the project («Todo el cuaderno»), and with «Solo el chat».
const MEMBER = { manage: false, can_add: false, scope: "project", sharing: { view: "notebook", download: true, materials: false },
                 can_share: false, edits: false, can_make: false, studio: true, settings: undefined, form: [] };
const MAKER = { ...MEMBER, sharing: { view: "notebook", download: true, materials: true }, can_make: true };
const CHAT_ONLY = { ...MEMBER, sharing: { view: "chat", download: true, materials: true }, studio: false };

function json(data: object, status = 200): Response {
  return new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
}

function sse(events: object[]): Response {
  return new Response(events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join(""), { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

const SOURCE = { n: 1, document: "Óptica", section: "Refracción", path: "Óptica > Refracción", page: null,
                 url: `http://localhost${BASE}docs/optica?hl=3#refraccion`, chunk: 3, document_id: 7, text: "La luz cambia de dirección.",
                 score: 1, related: false, collection: "n1o2t3e4b5", boxes: [] };
const doc = (id: number, slug: string, title: string, status = "published") => ({
  id, slug, title, folder: "", url: status === "published" ? `http://localhost${BASE}docs/${slug}` : null, api: `${COLL}/documents/${id}`,
  kind: "md", pages: 0, in_force: true, public: false, version: status === "published" ? 1 : null, published_at: null,
  published: status === "published", downloadable: true, pdf: null, original: null,
  last: { status, status_label: status === "published" ? "Publicada" : "Convirtiendo", error: "", file: `${slug}.md` },
});
const material = (id: number, kind: string, status: string, result: object | null = null) => ({
  id, kind, kind_label: { flashcards: "Tarjetas", quiz: "Cuestionario", mind_map: "Mapa mental", overview: "Resumen del cuaderno" }[kind] ?? kind,
  title: result ? (result as { title: string }).title : "Tarjetas", status, status_label: status, error: "", options: {}, partial: false,
  template: `${kind}@x`, created_at: new Date().toISOString(), finished_at: null, api: `${NB}/materials/${id}`, audio: null,
  result, sources: [SOURCE], private: false, deletable: true,
});
const OVERVIEW = material(1, "overview", "ready", { title: "Física", summary: "Trata de la refracción [1].",
                                                    questions: ["¿Qué es la refracción?", "¿Y la reflexión?", "¿Quién era Snell?"] });
const CARDS = material(2, "flashcards", "ready", { title: "Óptica en tarjetas",
                                                   cards: [{ front: "¿Qué es la refracción?", back: "El cambio de dirección [1]." }] });
const QUIZ = material(3, "quiz", "ready", { title: "Repaso", questions: [
  { question: "¿Qué describe la ley de Snell?", options: ["La reflexión", "La refracción", "La difracción", "El color"], answer: 1,
    hint: "Piensa en el cambio de medio", explanation: "La refracción [1]." }] });
const MAP = material(4, "mind_map", "ready", { title: "Temas de óptica", root: { label: "Óptica", children: [
  { label: "Refracción", children: [] }, { label: "Reflexión", children: [] }] } });

interface Sent { url: string; method: string; body: unknown }

function serve(extra: { materials?: object[]; documents?: object[]; notebook?: object; notes?: object[] } = {}) {
  const sent: Sent[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body && typeof init.body === "string" ? JSON.parse(init.body) : init?.body ?? null;
    sent.push({ url, method, body });
    if (url === `${NB}?describe=true`) {
      return json({ id: "n1o2t3e4b5", name: "Física", sources: 1, sources_max: 50, has_documents: true, audio: true, manage: true,
                    can_add: true, scope: "personal", sharing: null, can_share: true, edits: true, studio: true,
                    overview: OVERVIEW, space: { max_file_mb: 50 },
                    settings: { name: "Física", chat_goal: "default", instructions: "", answer_length: "default", model: "llm-chat",
                                allow_general_knowledge: false, allow_exercises: false, describe_figures: false },
                    form: [{ name: "model", choices: [["llm-chat", "General"], ["llm-reasoning", "Razonamiento"]] }], ...extra.notebook });
    }
    if (url === `${COLL}/documents?describe=true`) return json({ data: extra.documents ?? [doc(7, "optica", "Óptica")], folders: [] });
    if (url === `${NB}/materials` && method === "GET") {
      return json({ data: extra.materials ?? [], kinds: [
        { kind: "study_guide", title: "Guía de estudio", options: ["focus"] }, { kind: "briefing", title: "Documento informativo", options: ["focus"] },
        { kind: "faq", title: "Preguntas frecuentes", options: ["focus"] }, { kind: "timeline", title: "Cronología", options: ["focus"] },
        { kind: "mind_map", title: "Mapa mental", options: ["focus"] }, { kind: "flashcards", title: "Tarjetas", options: ["focus", "difficulty", "count"] },
        { kind: "quiz", title: "Cuestionario", options: ["focus", "difficulty", "count"] }, { kind: "audio", title: "Resumen en audio", options: ["focus", "format", "length"] }] });
    }
    if (url === `${NB}/materials` && method === "POST") return json(material(9, (body as { kind: string }).kind, "pending"), 201);
    if (url === `${NB}/materials/2`) return json(CARDS);
    if (url === `${NB}/materials/3`) return json(QUIZ);
    if (url === `${NB}/materials/4`) return json(MAP);
    if (url === `${NB}/notes` && method === "GET") return json({ data: extra.notes ?? [] });
    if (url === `${NB}/sharing` && method === "PUT") return json({ scope: "project", view: "chat", download: false, can_share: true, notebook: NB, api: `${NB}/sharing` });
    if (url === `${NB}/notes` && method === "POST") {
      return json({ id: 5, title: "x", text: "y", sources: [], origin: "answer", document: null, private: false, editable: true,
                    updated_at: new Date().toISOString(),
                    created_at: new Date().toISOString(), api: `${NB}/notes/5` }, 201);
    }
    if (url === `${NB}/conversations`) return json({ data: [] });
    if (url.startsWith(`${NB}/conversations/`)) return json({ id: "c1", title: "t", created_at: "2026-11-30T10:00:00", updated_at: "2026-11-30T10:00:00" });
    if (url === `${COLL}/ask`) {
      return sse([{ type: "sources", sources: [SOURCE], query: "", reranked: false },
                  { type: "delta", text: "Es el cambio de dirección de la luz [1]." }, { type: "done", found: true }]);
    }
    if (url === `${COLL}/documents` && method === "POST") return json({ object: "list", data: [doc(8, "apuntes", "Apuntes", "converting")] }, 201);
    return json({ error: { message: `sin respuesta para ${method} ${url}`, code: "not_found" } }, 404);
  }));
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
  forgetDocuments();
});

describe("a notebook", () => {
  it("shows its sources, the overview with its questions, and asks one of them", async () => {
    const sent = serve();
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    expect(await screen.findByText("Óptica")).toBeInTheDocument();
    const overview = await screen.findByTestId("overview");
    expect(within(overview).getByText(/Trata de la refracción/)).toBeInTheDocument();
    await userEvent.click(within(overview).getByRole("button", { name: "¿Qué es la refracción?" }));
    expect(await within(screen.getByRole("log")).findByText(/Es el cambio de dirección de la luz/)).toBeInTheDocument();
    const ask = sent.find((s) => s.url === `${COLL}/ask`)!;
    expect(ask.body).toMatchObject({ question: "¿Qué es la refracción?", documents: null, stream: true });
    // The conversation goes to the server when the answer ends.
    await waitFor(() => expect(sent.some((s) => s.method === "PUT" && s.url.startsWith(`${NB}/conversations/`))).toBe(true));
    // «Guardar en una nota».
    await userEvent.click(screen.getByRole("button", { name: "Guardar en una nota" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${NB}/notes` && s.method === "POST")?.body)
      .toMatchObject({ text: "Es el cambio de dirección de la luz [1].", origin: "answer", title: "¿Qué es la refracción?" }));
    expect(await screen.findByText("Guardada en tus notas")).toBeInTheDocument();
  });

  it("leaves out the sources that are unmarked", async () => {
    const sent = serve({ documents: [doc(7, "optica", "Óptica"), doc(8, "ondas", "Ondas")] });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    await userEvent.click(await screen.findByRole("checkbox", { name: "Usar «Ondas»" }));
    expect(screen.getByRole("checkbox", { name: "Seleccionar todas las fuentes" })).toHaveAttribute("aria-checked", "mixed");
    expect(screen.getByText("Preguntas a «Óptica»")).toBeInTheDocument();
    // Typed without the pointer: in jsdom the separator of the panels takes the focus of every click.
    fireEvent.change(screen.getByPlaceholderText("Empieza a escribir…"), { target: { value: "¿Qué es la luz?" } });
    await userEvent.click(screen.getByRole("button", { name: "Preguntar" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${COLL}/ask`)?.body).toMatchObject({ documents: [7] }));
  });

  it("makes materials in «Estudio» and opens them", async () => {
    const sent = serve({ materials: [CARDS, QUIZ, MAP, material(6, "quiz", "pending")] });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    const studio = await screen.findByRole("complementary", { name: "Estudio" });
    await userEvent.click(within(studio).getByRole("button", { name: "Tarjetas" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${NB}/materials` && s.method === "POST")?.body)
      .toMatchObject({ kind: "flashcards", documents: null }));
    expect(within(studio).getByText("Generando: cuestionario…")).toBeInTheDocument();
    // The flashcards: turned over.
    await userEvent.click(within(studio).getByRole("button", { name: /^Óptica en tarjetas/ }));
    const card = await within(studio).findByTestId("flashcard");
    expect(card).toHaveTextContent("¿Qué es la refracción?");
    await userEvent.click(card);
    expect(card).toHaveTextContent("El cambio de dirección");
    await userEvent.click(within(studio).getByRole("button", { name: "Estudio" }));
    // The quiz: its correction and its explanation.
    await userEvent.click(within(studio).getByRole("button", { name: /^Repaso/ }));
    const saved = vi.fn((_: Blob) => "blob:1");
    Object.assign(URL, { createObjectURL: saved, revokeObjectURL: vi.fn() });
    await userEvent.click(await within(studio).findByRole("button", { name: "Descargar para Moodle" }));
    expect(saved.mock.calls[0][0].size).toBeGreaterThan(100);
    await userEvent.click(await within(studio).findByRole("button", { name: /La refracción/ }));
    expect(within(studio).getByText("Correcto")).toBeInTheDocument();
    await userEvent.click(within(studio).getByRole("button", { name: "Estudio" }));
    // The mind map: a topic asks the chat.
    await userEvent.click(within(studio).getByRole("button", { name: /^Temas de óptica/ }));
    // A mind map widens the panel (to half of the window), which is painted again.
    await waitFor(() => expect(screen.getByRole("complementary", { name: "Estudio" })).not.toBe(studio));
    const wide = screen.getByRole("complementary", { name: "Estudio" });
    expect(await within(wide).findByRole("button", { name: "Plegar «Óptica»" })).toBeInTheDocument();
    await userEvent.click(within(wide).getByRole("button", { name: "Reflexión" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${COLL}/ask`)?.body)
      .toMatchObject({ question: "Explícame «Reflexión» según las fuentes." }));
  });

  it("says that there is no audio overview where the installation has no speech", async () => {
    serve({ notebook: { audio: false, audio_missing: "El resumen en audio no está disponible en esta instalación." } });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    expect(await screen.findByText(/El resumen en audio no está disponible/)).toBeInTheDocument();
  });

  it("says beside its sources that the search goes only by words", async () => {
    serve({ notebook: { words_only: "1 fuente se busca ahora solo por palabras." } });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    expect(await screen.findByText("1 fuente se busca ahora solo por palabras.")).toBeInTheDocument();
  });

  it("says how long the audio overview may take, before asking for it and while it is made", async () => {
    serve({ notebook: { audio_waits: "Puede tardar horas." },
            materials: [material(9, "audio", "pending")] });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    const studio = await screen.findByRole("complementary", { name: "Estudio" });
    expect(await within(studio).findByText(/Resumen en audio: Puede tardar horas/)).toBeInTheDocument();
    await userEvent.click(await within(studio).findByRole("button", { name: /Generando: audio/ }));
    expect(await screen.findByText(/Generándose/)).toBeInTheDocument();
    expect(screen.getByText("Puede tardar horas.")).toBeInTheDocument();
  });

  it("customises a material before making it", async () => {
    const sent = serve();
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    const studio = await screen.findByRole("complementary", { name: "Estudio" });
    await userEvent.click(within(studio).getByRole("button", { name: "Personalizar: Resumen en audio" }));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click(within(dialog).getByRole("radio", { name: /Debate/ }));
    await userEvent.click(within(dialog).getByRole("radio", { name: "Más corta" }));
    await userEvent.type(within(dialog).getByRole("textbox"), "para quien empieza");
    await userEvent.click(within(dialog).getByRole("button", { name: "Generar" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${NB}/materials` && s.method === "POST")?.body)
      .toMatchObject({ kind: "audio", options: { format: "debate", length: "short", focus: "para quien empieza" } }));
  });

  it("adds a pasted text as a source, and shows it while it is converted", async () => {
    const sent = serve();
    window.history.replaceState(null, "", `${BASE}?fuentes`);
    render(<App boot={boot()} />);
    const dialog = await screen.findByRole("dialog", { name: "Añadir fuentes" });
    await userEvent.click(within(dialog).getByRole("button", { name: /Texto copiado/ }));
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Título" }), "Apuntes");
    await userEvent.type(within(dialog).getByRole("textbox", { name: "Texto" }), "La difracción.");
    await userEvent.click(within(dialog).getByRole("button", { name: "Añadir" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${COLL}/documents` && s.method === "POST")?.body)
      .toEqual({ title: "Apuntes", text: "La difracción." }));
    expect(window.location.search).toBe("");
  });

  it("configures its chat", async () => {
    const sent = serve();
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Configurar el chat" }));
    const dialog = await screen.findByRole("dialog", { name: "Configurar el chat" });
    await userEvent.click(within(dialog).getByRole("radio", { name: /Guía de aprendizaje/ }));
    await userEvent.click(within(dialog).getByRole("radio", { name: "Más corta" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(sent.find((s) => s.url === NB && s.method === "PATCH")?.body)
      .toMatchObject({ chat_goal: "learning", answer_length: "shorter" }));
  });

  it("is shared by an owner with the members of the project", async () => {
    const sent = serve();
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Compartir" }));
    const dialog = await screen.findByRole("dialog", { name: "Compartir «Física»" });
    await userEvent.click(within(dialog).getByRole("radio", { name: /Todos los miembros del proyecto/ }));
    await userEvent.click(within(dialog).getByRole("radio", { name: /Solo el chat/ }));
    await userEvent.click(within(dialog).getByRole("checkbox", { name: /descargar los originales/ }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${NB}/sharing` && s.method === "PUT")?.body)
      .toEqual({ scope: "project", view: "chat", download: false, materials: true }));
  });

  it("is used by a member of the project without managing it", async () => {
    const note = { id: 8, title: "Para el examen", text: "Repasad la refracción [1].", sources: [SOURCE], origin: "written", document: null,
                   private: false, editable: false, updated_at: new Date().toISOString() };
    serve({ notebook: MEMBER, materials: [{ ...CARDS, deletable: false }], notes: [note] });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot({ manage: false, shared: true })} />);
    const studio = await screen.findByRole("complementary", { name: "Estudio" });
    expect(await screen.findByText("Del proyecto")).toBeInTheDocument();
    expect(await within(studio).findByText("Los materiales de este cuaderno los genera quien lo gestiona. Tus notas son solo tuyas.")).toBeInTheDocument();
    // Neither the tiles nor the actions of a material, nor adding sources, sharing or configuring the chat.
    expect(within(studio).queryByRole("button", { name: "Tarjetas" })).toBeNull();
    expect(within(studio).queryByRole("button", { name: /Más acciones: Óptica en tarjetas/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Añadir fuentes" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Compartir" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Configurar el chat" })).toBeNull();
    // The materials of the notebook are read; a note of the notebook, without changing it.
    await userEvent.click(within(studio).getByRole("button", { name: /Para el examen/ }));
    expect(await within(studio).findByText("Nota del cuaderno: la escribe quien lo gestiona.")).toBeInTheDocument();
    expect(within(studio).queryByRole("button", { name: "Guardar" })).toBeNull();
  });

  it("is only a chat for a member when it is shared so", async () => {
    const sent = serve({ notebook: CHAT_ONLY });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot({ manage: false, shared: true, studio: false })} />);
    expect(await screen.findByTestId("overview")).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Estudio" })).toBeNull();
    expect(screen.queryByText("Fuentes")).toBeNull();
    expect(sent.some((s) => s.url === `${NB}/materials` || s.url === `${NB}/notes`)).toBe(false);
    expect(screen.getByText(/usa solo las fuentes del cuaderno/)).toBeInTheDocument();
  });

  it("lets a member make their own materials, only for them", async () => {
    const theirs = { ...QUIZ, private: true, deletable: true };
    const sent = serve({ notebook: MAKER, materials: [{ ...CARDS, deletable: false }, theirs] });
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot({ manage: false, shared: true })} />);
    const studio = await screen.findByRole("complementary", { name: "Estudio" });
    expect(await within(studio).findByText(/Los materiales y las notas que generes son solo tuyos/)).toBeInTheDocument();
    // Their material, with its lock and its menu; that of the notebook, without it.
    expect(within(studio).getByLabelText("Solo lo ves tú")).toBeInTheDocument();
    expect(within(studio).getByRole("button", { name: "Más acciones: Repaso" })).toBeInTheDocument();
    expect(within(studio).queryByRole("button", { name: "Más acciones: Óptica en tarjetas" })).toBeNull();
    await userEvent.click(within(studio).getByRole("button", { name: "Tarjetas" }));
    await waitFor(() => expect(sent.find((s) => s.url === `${NB}/materials` && s.method === "POST")?.body)
      .toMatchObject({ kind: "flashcards" }));
  });
});
