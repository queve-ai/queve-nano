// The management of an expert in the app (docs/design/documents.md, 3.6 and 7): its documents, its settings, what is
// public, the default expert of the project and deleting it, through the public API (docs/design/documents.md, 11.5).
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../app/App";
import type { Boot } from "../app/boot";
import type { Field } from "../forms/types";
import { forgetDocuments } from "../sources/api";
import { makeBoot } from "../test/boot";
import { stubAssign, unhandledRejections } from "../test/jsdom";
import { apiError, json, serve, type Sent } from "@queve/ui-kit/testing";
import { manageData } from "./manage";

const ID = "a1b2c3d4e5";
const BASE = `/p/fisica/experts/${ID}/`;
const EXPERT = `/api/queve/v1/experts/${ID}`;
// The project goes by its identifier in the API and by its address in the pages: they are different here, so that
// each request says which one it uses.
const DEFAULT = "/api/queve/v1/projects/p1r2o3y4e5/experts/default";

const field = (over: Partial<Field>): Field => ({
  name: "name", type: "text", label: "Nombre", help: "", required: true, disabled: false, value: "", choices: null, maxLength: 200, ...over,
});

// The form of the settings, as the server describes it (services/documents/forms_json.py), shortened.
const FORM: Field[] = [
  field({ value: "Normativa" }),
  field({ name: "description", type: "textarea", label: "Descripción", required: false, value: "Las normas de la escuela" }),
  field({ name: "default_visibility", type: "select", label: "Visibilidad por defecto", value: "restricted",
          choices: [["restricted", "Restringida"], ["public", "Pública"]] }),
  field({ name: "embed_origins", type: "textarea", label: "Webs que pueden incrustarlo", required: false, value: "" }),
  field({ name: "embed_members", type: "checkbox", label: "También con la cuenta de los miembros", required: false, value: false }),
];
const VALUES = { name: "Normativa", description: "Las normas de la escuela", default_visibility: "restricted", embed_origins: "", embed_members: false };

// An expert as its management gets it from the API (expert_json with manage, ?describe=true).
function expert(over: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: ID, kind: "expert", name: "Normativa", project: { id: "p1r2o3y4e5", address: "fisica", name: "Física I" },
    url: `http://localhost${BASE}`, personal: false, chat_open: true, norms: false,
    settings: { name: "Normativa", default_visibility: "restricted", embed_origins: [], instructions: "" },
    public: { requested: false, approved: false, embed: null }, default: false, author: "Ana",
    space: { used_mb: 1.5, project_mb: 3, limit_mb: 100, max_file_mb: 50 }, can_add: true, form: FORM, ...over,
  };
}

function version(status: string, label: string) {
  return { number: 1, status, status_label: label, error: "", warnings: [], file: "guia.pdf", source: "", converter: "docling", pages: 3,
           created_at: "2026-11-30T10:00:00", corrected: false, view_pdf: status === "converting" ? null : "ready", view_pdf_error: "",
           published: status === "published", original: null, pdf: null };
}

function doc(id: number, slug: string, title: string, last: ReturnType<typeof version>) {
  return { id, slug, title, folder: "", url: last.published ? `http://localhost${BASE}docs/${slug}` : null, api: `${EXPERT}/documents/${id}`,
           kind: "pdf", pages: 3, in_force: true, public: false, version: last.published ? 1 : null, published_at: null,
           published: last.published, downloadable: true, pdf: null, original: null, visibility: "", effective_visibility: "restricted",
           position: id, last };
}

// What the server has: each test changes it, and the next request sees the change.
let server: { expert: Record<string, unknown>; documents: object[] };

beforeEach(() => {
  server = { expert: expert(), documents: [doc(1, "guia", "Guía docente", version("published", "Publicada"))] };
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  forgetDocuments();
});

/** The API of the expert, with `first` before it (a test that answers otherwise). */
function serveExpert(first: (request: Sent) => Response | undefined = () => undefined): Sent[] {
  return serve((request) => first(request) ?? answer(request));
}

function answer({ url, method, body }: Sent): Response | undefined {
  if (url === `${EXPERT}?describe=true`) return json(server.expert);
  if (url === `${EXPERT}/documents?describe=true`) {
    return json({ object: "list", data: server.documents, folders: [], forms: { upload: [], import: [] } });
  }
  if (url === `${EXPERT}/documents`) return json({ object: "list", data: [], folders: [] });
  if (url === `${EXPERT}?validate=true` && method === "PATCH") return json({ fields: {} });
  if (url === EXPERT && method === "PATCH") return json(server.expert);
  if (url === EXPERT && method === "DELETE") return new Response(null, { status: 204 });
  if (url === DEFAULT && method === "PUT") {
    server.expert = { ...server.expert, default: (body as { expert: string | null }).expert === ID };
    return json({ default: (body as { expert: string | null }).expert });
  }
  if (url === `${EXPERT}/public` && method === "POST") {
    const approve = (body as { decision: string }).decision === "approve";
    server.expert = { ...server.expert, public: { requested: approve, approved: approve, embed: null } };
    return json({});
  }
  return undefined;
}

const describes = (sent: Sent[]) => sent.filter((s) => s.url === `${EXPERT}?describe=true`).length;

/** The app at an address of the management, for who manages the expert. */
function open(path: string, viewer: Partial<Boot["viewer"]> = {}, features: Boot["features"] = { documents_public: true }) {
  window.history.replaceState(null, "", `${BASE}manage/${path}`);
  const boot = makeBoot({
    features,
    viewer: { anonymous: false, member: true, manage: true, staff: false, restrictedHidden: false, loginUrl: "/login/", name: "Ana", ...viewer },
  });
  return render(<App boot={boot} />);
}

const tabs = () => within(screen.getByRole("navigation", { name: "Gestión del experto" }));

describe("the management of an expert", () => {
  it("shows its documents, whose expert it is and its tabs, in place of the chat", async () => {
    serveExpert();
    open("");
    expect(await screen.findByRole("link", { name: "Guía docente" })).toHaveAttribute("href", `${BASE}manage/docs/guia/`);
    expect(screen.getByText("v1: Publicada")).toBeInTheDocument();
    expect(screen.getByText(/Del proyecto «Física I» · Chat abierto/)).toBeInTheDocument();
    expect(screen.getByText(/Espacio: 1.5 MB en este experto; 3 MB de 100 en todo el proyecto/)).toBeInTheDocument();
    expect(tabs().getAllByRole("link").map((a) => a.textContent)).toEqual(["Documentos", "Ajustes", "Lo público"]);
    expect(tabs().getByRole("link", { name: "Documentos" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Volver al experto" })).toHaveAttribute("href", BASE);
    expect(screen.queryByLabelText("Tu pregunta")).not.toBeInTheDocument();
    expect(document.title).toBe("Documentos · Gestionar Normativa · queve");
  });

  it("says to who manages it what its search lacks in this installation", async () => {
    server.expert = expert({ search_notes: ["No hay un modelo que reordene los pasajes."] });
    serveExpert();
    open("");
    expect(await screen.findByTestId("search-notes")).toHaveTextContent("No hay un modelo que reordene los pasajes.");
  });

  it("has «Lo público» only for an expert of the project, with the public experts on", async () => {
    server.expert = expert({ personal: true, chat_open: false });
    serveExpert();
    const { unmount } = open("");
    expect(await screen.findByText(/Personal: solo lo usa Ana · Chat cerrado/)).toBeInTheDocument();
    expect(tabs().getAllByRole("link").map((a) => a.textContent)).toEqual(["Documentos", "Ajustes"]);
    unmount();
    server.expert = expert();
    open("", {}, {});
    expect(await screen.findByText(/Del proyecto «Física I»/)).toBeInTheDocument();
    // Nor whether a document is restricted, where none can be anything else.
    expect(await screen.findByRole("link", { name: "Guía docente" })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Visibilidad" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Marcar Guía docente"));
    expect(screen.getByRole("button", { name: /Retirar/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Hacer restringidos/ })).not.toBeInTheDocument();
    expect(tabs().getAllByRole("link").map((a) => a.textContent)).toEqual(["Documentos", "Ajustes"]);
  });

  it("moves between its tabs and back to the expert without reloading the page", async () => {
    serveExpert();
    open("");
    const user = userEvent.setup();
    await screen.findByRole("navigation", { name: "Gestión del experto" });
    await user.click(tabs().getByRole("link", { name: "Ajustes" }));
    expect(window.location.pathname).toBe(`${BASE}manage/settings`);
    expect(screen.getByRole("region", { name: "Ajustes" })).toBeInTheDocument();
    expect(document.title).toBe("Ajustes · Gestionar Normativa · queve");
    await user.click(tabs().getByRole("link", { name: "Lo público" }));
    expect(window.location.pathname).toBe(`${BASE}manage/public`);
    expect(screen.getByRole("region", { name: "Webs que pueden incrustarlo" })).toBeInTheDocument();
    expect(document.title).toBe("Lo público · Gestionar Normativa · queve");
    await user.click(screen.getByRole("link", { name: "Volver al experto" }));
    expect(window.location.pathname).toBe(BASE);
    expect(await screen.findByLabelText("Tu pregunta")).toBeInTheDocument();
  });

  it("says why it cannot be loaded", async () => {
    serveExpert((r) => (r.url === `${EXPERT}?describe=true` ? apiError("No puedes gestionar este experto.", 403, "forbidden") : undefined));
    open("settings");
    expect(await screen.findByRole("alert")).toHaveTextContent("No puedes gestionar este experto.");
  });

  it("is the chat for who cannot manage the expert", async () => {
    const sent = serveExpert();
    open("settings", { manage: false });
    expect(await screen.findByLabelText("Tu pregunta")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Gestión del experto" })).not.toBeInTheDocument();
    expect(describes(sent)).toBe(0);
  });

  it("opens a document of the expert at its address, and says when there is none", async () => {
    const sent = serveExpert();
    const { unmount } = open("docs/guia/");
    await waitFor(() => expect(sent.some((s) => s.url === `${EXPERT}/documents/1?describe=true`)).toBe(true));
    expect(screen.queryByRole("navigation", { name: "Gestión del experto" })).not.toBeInTheDocument();
    expect(document.title).toBe("Documento · Gestionar Normativa · queve");
    unmount();
    open("docs/no-existe/");
    expect(await screen.findByRole("alert")).toHaveTextContent("Ese documento no existe.");
  });
});

describe("while something is being converted", () => {
  /** The next question to the server, with the fake timers, until what it answers is painted (the chat, closed
   *  now) and the effects of that are done. */
  async function nextPoll() {
    server.expert = { ...server.expert, chat_open: false };
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(await screen.findByText(/Chat cerrado/)).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(100));
  }

  it("asks the server again every 3 s, and no more when nothing is", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.documents = [doc(1, "guia", "Guía docente", version("converting", "Convirtiendo"))];
    const sent = serveExpert();
    open("");
    expect(await screen.findByText("v1: Convirtiendo")).toBeInTheDocument();
    expect(describes(sent)).toBe(1);
    await act(() => vi.advanceTimersByTimeAsync(3000));
    await waitFor(() => expect(describes(sent)).toBe(2));
    server.documents = [doc(1, "guia", "Guía docente", version("review", "Pendiente de revisión"))];
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(await screen.findByText("v1: Pendiente de revisión")).toBeInTheDocument();
    expect(describes(sent)).toBe(3);
    await act(() => vi.advanceTimersByTimeAsync(10000));
    expect(describes(sent)).toBe(3);
  });

  it("keeps what is being written in «Ajustes»", async () => {
    // E34: every poll (every 3 s while a document is converted) brings a new data.form with the same
    // values of the server; what the person is typing in the settings stays
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.documents = [doc(1, "guia", "Guía docente", version("converting", "Convirtiendo"))];
    serveExpert();
    open("settings");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const name = await screen.findByRole("textbox", { name: "Nombre" });
    await user.clear(name);
    await user.type(name, "Normas de la escuela");
    await nextPoll();
    expect(name).toHaveValue("Normas de la escuela");
  });

  it("keeps what is being written in «Lo público»", async () => {
    // E34: the same in the form of the webs that can embed the expert
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server.documents = [doc(1, "guia", "Guía docente", version("converting", "Convirtiendo"))];
    serveExpert();
    open("public");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const webs = await screen.findByRole("textbox", { name: "Webs que pueden incrustarlo" });
    await user.type(webs, "https://campus.example.org");
    await nextPoll();
    expect(webs).toHaveValue("https://campus.example.org");
  });
});

describe("its settings", () => {
  it("makes it the default expert of the project, or not, and asks for its data again", async () => {
    const sent = serveExpert();
    open("settings");
    const user = userEvent.setup();
    const box = await screen.findByRole("checkbox", { name: "Es el experto por defecto del proyecto: la dirección /p/fisica/experts/ lleva aquí." });
    expect(box).not.toBeChecked();
    await user.click(box);
    await waitFor(() => expect(box).toBeChecked());
    expect(sent.filter((s) => s.url === DEFAULT)).toEqual([expect.objectContaining({ method: "PUT", body: { expert: ID } })]);
    expect(describes(sent)).toBe(2);
    await user.click(box);
    await waitFor(() => expect(box).not.toBeChecked());
    expect(sent.filter((s) => s.url === DEFAULT)[1].body).toEqual({ expert: null });
  });

  it("a personal expert cannot be the default one", async () => {
    server.expert = expert({ personal: true });
    serveExpert();
    open("settings");
    expect(await screen.findByRole("textbox", { name: "Nombre" })).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /experto por defecto/ })).not.toBeInTheDocument();
  });

  it("paints the form of the server, says what is wrong while typing and saves it", async () => {
    const sent = serveExpert((r) => {
      if (r.url !== `${EXPERT}?validate=true`) return undefined;
      return json({ fields: (r.body as { name: string }).name === "Física" ? { name: ["Ya hay otro experto con ese nombre en el proyecto."] } : {} });
    });
    open("settings");
    const user = userEvent.setup();
    const name = await screen.findByRole("textbox", { name: "Nombre" });
    expect(name).toHaveValue("Normativa");
    expect(screen.getByRole("textbox", { name: "Descripción" })).toHaveValue("Las normas de la escuela");
    expect(screen.getByRole("combobox", { name: "Visibilidad por defecto" })).toHaveValue("restricted");
    await user.clear(name);
    await user.type(name, "Física");
    expect(await screen.findByText("Ya hay otro experto con ese nombre en el proyecto.")).toBeInTheDocument();
    expect(sent.filter((s) => s.url === `${EXPERT}?validate=true`).every((s) => s.method === "PATCH")).toBe(true);
    await user.type(name, " II");
    await waitFor(() => expect(screen.queryByText("Ya hay otro experto con ese nombre en el proyecto.")).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Cambios guardados. Se aplican al instante a las páginas y a las búsquedas.")).toBeInTheDocument();
    expect(sent.filter((s) => s.url === EXPERT && s.method === "PATCH").map((s) => s.body)).toEqual([{ ...VALUES, name: "Física II" }]);
    expect(describes(sent)).toBe(2);
  });

  it("shows what the server refuses when saving, next to its field", async () => {
    serveExpert((r) => (r.url === EXPERT && r.method === "PATCH"
      ? apiError("Revisa los campos marcados.", 400, "invalid_fields", { expert: { name: ["Ya hay otro experto con ese nombre en el proyecto."] } })
      : undefined));
    open("settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Guardar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Revisa los campos marcados.");
    expect(screen.getByRole("textbox", { name: "Nombre" })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Ya hay otro experto con ese nombre en el proyecto.")).toBeInTheDocument();
  });

  it("deletes the expert after confirming, with its identifier as the confirmation, and goes to the experts of the project", async () => {
    const assign = stubAssign();
    const sent = serveExpert();
    open("settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Borrar «Normativa»" }));
    let dialog = screen.getByRole("dialog", { name: "¿Borrar «Normativa»?" });
    expect(dialog).toHaveTextContent("Se borran también sus 1 documento(s). No se puede deshacer.");
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(sent.some((s) => s.method === "DELETE")).toBe(false);
    await user.click(screen.getByRole("button", { name: "Borrar «Normativa»" }));
    dialog = screen.getByRole("dialog", { name: "¿Borrar «Normativa»?" });
    await user.click(within(dialog).getByRole("button", { name: "Borrar" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/p/fisica/experts/"));
    const deleted = sent.find((s) => s.method === "DELETE")!;
    expect(deleted.url).toBe(EXPERT);
    expect(deleted.headers["Queve-Confirm"]).toBe(ID);
  });

  it("says why the expert could not be deleted, and stays", async () => {
    const assign = stubAssign();
    serveExpert((r) => (r.method === "DELETE" ? apiError("No se ha podido borrar: inténtalo más tarde.", 409, "conflict") : undefined));
    open("settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Borrar «Normativa»" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Borrar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No se ha podido borrar: inténtalo más tarde.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(assign).not.toHaveBeenCalled();
  });

  it("says so when the default expert cannot be changed", async () => {
    serveExpert((r) => (r.url === DEFAULT ? apiError("No puedes cambiar el experto por defecto.", 403, "forbidden") : undefined));
    open("settings");
    const user = userEvent.setup();
    const box = await screen.findByRole("checkbox", { name: /experto por defecto/ });
    const unhandled = await unhandledRejections(async () => {
      await user.click(box);
      expect(await screen.findByRole("alert", {}, { timeout: 1000 })).toHaveTextContent("No puedes cambiar el experto por defecto.");
    });
    expect(unhandled).toEqual([]);
  });
});

describe("what is public of it", () => {
  it("says whether it is asked for or approved, and the administration approves or rejects it", async () => {
    server.expert = expert({ public: { requested: true, approved: false, embed: null } });
    const sent = serveExpert();
    open("public", { staff: true });
    const user = userEvent.setup();
    const region = await screen.findByRole("region", { name: "Lo público" });
    expect(within(region).getByRole("status")).toHaveTextContent(/^Pedido: la administración tiene que aprobarlo/);
    await user.click(within(region).getByRole("button", { name: "Aprobar lo público" }));
    await waitFor(() => expect(within(region).getByRole("status")).toHaveTextContent(/^Aprobado por la administración/));
    expect(screen.getByText("Para incrustarlo, añade abajo las webs que pueden hacerlo.")).toBeInTheDocument();
    await user.click(within(region).getByRole("button", { name: "Rechazar" }));
    await waitFor(() => expect(within(region).getByRole("status")).toHaveTextContent(/^Sin pedir/));
    expect(sent.filter((s) => s.url === `${EXPERT}/public`).map((s) => [s.method, s.body]))
      .toEqual([["POST", { decision: "approve" }], ["POST", { decision: "reject" }]]);
    expect(describes(sent)).toBe(3);
  });

  it("only the administration approves or rejects it", async () => {
    server.expert = expert({ public: { requested: true, approved: false, embed: null } });
    serveExpert();
    open("public");
    expect(await screen.findByRole("region", { name: "Lo público" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Aprobar lo público" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Rechazar" })).not.toBeInTheDocument();
  });

  it("approved, with its webs, gives the code to embed it, to copy, and a preview", async () => {
    const embed = { script: "https://queve.example.org/p/p1r2o3y4e5/experts/a1b2c3d4e5/widget.js",
                    iframe: "https://queve.example.org/p/p1r2o3y4e5/experts/a1b2c3d4e5/embed" };
    server.expert = expert({ public: { requested: true, approved: true, embed } });
    serveExpert();
    open("public");
    const user = userEvent.setup();
    const frame = await screen.findByLabelText("A pantalla completa");
    expect(frame.textContent).toBe(`<iframe src="${embed.iframe}"\n        style="position:fixed; inset:0; width:100%; height:100%; border:0"\n`
                                   + `        allow="clipboard-write; fullscreen" title="Normativa"></iframe>`);
    const button = screen.getByLabelText("Con un botón flotante");
    expect(button.textContent).toBe(`<script src="${embed.script}" defer></script>`);
    expect(screen.getByTitle("Vista previa de Normativa incrustado")).toHaveAttribute("src", embed.iframe);
    expect(screen.queryByText("Para incrustarlo, añade abajo las webs que pueden hacerlo.")).not.toBeInTheDocument();
    const section = screen.getByRole("region", { name: "Para incrustarlo" });
    await user.click(within(section).getAllByRole("button", { name: "Copiar" })[1]);
    expect(await within(section).findByRole("button", { name: "Copiado" })).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(`<script src="${embed.script}" defer></script>`);
  });

  it("the form of the webs has only its fields, and saves them with the rest of the settings", async () => {
    const sent = serveExpert();
    open("public");
    const user = userEvent.setup();
    const region = await screen.findByRole("region", { name: "Webs que pueden incrustarlo" });
    expect(within(region).getAllByRole("textbox").map((t) => t.getAttribute("name"))).toEqual(["embed_origins"]);
    expect(within(region).getByRole("checkbox", { name: "También con la cuenta de los miembros" })).not.toBeChecked();
    await user.type(within(region).getByRole("textbox", { name: "Webs que pueden incrustarlo" }), "https://campus.example.org");
    await waitFor(() => expect(sent.some((s) => s.url === `${EXPERT}?validate=true`)).toBe(true));
    await user.click(within(region).getByRole("button", { name: "Guardar" }));
    expect(await within(region).findByText("Guardado.")).toBeInTheDocument();
    expect(sent.filter((s) => s.url === EXPERT && s.method === "PATCH").map((s) => s.body))
      .toEqual([{ ...VALUES, embed_origins: "https://campus.example.org" }]);
    expect(describes(sent)).toBe(2);
  });

  it("says so when the decision cannot be saved", async () => {
    server.expert = expert({ public: { requested: true, approved: false, embed: null } });
    serveExpert((r) => (r.url === `${EXPERT}/public` ? apiError("Solo la administración aprueba lo público.", 403, "forbidden") : undefined));
    open("public", { staff: true });
    const user = userEvent.setup();
    const approve = await screen.findByRole("button", { name: "Aprobar lo público" });
    const unhandled = await unhandledRejections(async () => {
      await user.click(approve);
      expect(await screen.findByRole("alert", {}, { timeout: 1000 })).toHaveTextContent("Solo la administración aprueba lo público.");
    });
    expect(unhandled).toEqual([]);
  });
});

describe("its data, from the API", () => {
  it("fills what the API leaves out, and takes from the page whether the public experts are on and who looks", async () => {
    serve((r) => {
      if (r.url === `${EXPERT}?describe=true`) {
        return json({ id: ID, name: "Normativa", url: `http://localhost${BASE}`, project: { id: "p1r2o3y4e5", address: "fisica", name: "Física I" },
                      personal: true, chat_open: false, norms: false });
      }
      if (r.url === `${EXPERT}/documents?describe=true`) return json({ data: [doc(1, "guia", "Guía docente", version("review", "Pendiente de revisión"))], folders: ["Teoría"] });
      return undefined;
    });
    const boot = makeBoot({ features: {}, viewer: { ...makeBoot().viewer, manage: true, staff: true } });
    const data = await manageData(boot);
    expect(data.assistant).toEqual({
      id: ID, name: "Normativa", url: BASE, personal: true, author: "", defaultVisibility: "restricted", chatOpen: false,
      publicRequested: false, publicApproved: false, isDefault: false, origins: [], instructions: false,
    });
    expect(data.project).toEqual({ id: "p1r2o3y4e5", name: "Física I", url: "/p/fisica/", assistants: "/p/fisica/experts/" });
    expect(data).toMatchObject({ form: [], upload: [], import: [], folders: ["Teoría"], space: { used: 0, project: 0, limit: null, maxFile: 0 },
                                 canAdd: false, canMakePublic: false, staff: true, publicFeature: false, embed: null });
    expect(data.documents).toEqual([expect.objectContaining({
      id: 1, slug: "guia", url: `${BASE}docs/guia`, manage: `${BASE}manage/docs/guia/`, current: null,
      last: expect.objectContaining({ status: "review", review: `${BASE}manage/docs/guia/v/1/review` }),
    })]);
  });
});
