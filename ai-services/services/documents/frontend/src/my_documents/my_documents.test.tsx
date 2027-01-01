import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../app/App";
import { forgetDocuments } from "../sources/api";
import { makeBoot } from "../test/boot";

vi.mock("./api", async (original) => {
  const real = await original<typeof import("./api")>();
  return { ...real, estimate: vi.fn(), order: vi.fn(), again: vi.fn(), againEstimate: vi.fn() };
});

const BASE = "/p/fisica/documents/";
const API = "/api/queve/v1/collections/m1n2o3p4q5";

function boot(batches = true) {
  const expert = makeBoot().assistant!;
  return makeBoot({ base: BASE, assistant: null,
                    collection: { ...expert, id: "m1n2o3p4q5", name: "Mis documentos", kind: "my_documents", batches } });
}

const doc = (id: number, slug: string, title: string, folder: string) => ({
  id, slug, title, folder, url: `http://localhost${BASE}docs/${slug}`, api: `${API}/documents/${id}`, kind: "pdf", pages: 3,
  in_force: true, public: false, version: 1, published_at: null, published: true, downloadable: true, pdf: null,
  original: `${API}/documents/${id}/original`, last: { status: "published", status_label: "Publicada" },
});

const BATCH = { id: "job_1", title: "Lote de 2 documentos del 30/11/2026", status: "running", status_label: "En ejecución",
  created_at: "2026-11-30T10:00:00", estimated_end: null, expires_at: null, percent: 50, estimated_cost: 1, cost: 0.5,
  folder: "Lote del 30/11/2026 10:00", documents: { total: 2, done: 1, doubtful: 1, failed: 0 }, zip: false, active: true,
  page: "/p/fisica/jobs/job_1", result: "/api/queve/v1/jobs/job_1/result?access=s" };
// The same batch, as the API of the jobs gives it (jobs/api/jobs.py, job_json).
const JOB = { id: "job_1", object: "job", type: "documents", title: BATCH.title, status: "running", status_label: "En ejecución",
  url: "/p/fisica/jobs/job_1", created_at: 1796032800, estimated_end: null, expires_at: null, progress: { percent: 50 },
  estimated_cost: "1.00", cost: "0.50", params: { options: {} }, results: [], links: { result: BATCH.result },
  details: { documents: BATCH.documents, folder: BATCH.folder, followup: null, followup_of: null } };

function json(data: object): Response {
  return new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } });
}

function serve() {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/projects/fisica/experts")) {
      return json({ data: [{ id: "e1", name: "Redes", url: "http://localhost/p/fisica/experts/e1/", manage: true },
                           { id: "e2", name: "De otro", url: "http://localhost/p/fisica/experts/e2/", manage: false }], can_create: true });
    }
    if (url.endsWith("/experts/e1/documents/copy")) return json({ object: "list", data: [], sent: JSON.parse(String(init?.body)) });
    if (url.endsWith("/projects/fisica/notebooks")) {
      return json({ data: [{ id: "n1", name: "Física", url: "http://localhost/p/fisica/notebooks/n1/", manage: true }], can_create: true });
    }
    if (url.endsWith("/collections/n1/documents/copy")) return json({ object: "list", data: [] });
    if (url.endsWith("/documents?describe=true")) {
      return json({ data: [doc(7, "smith-2026", "Deep learning for X", "Lote del 30/11/2026 10:00"), doc(8, "acta", "Acta de 1998", "")], folders: [] });
    }
    if (url.endsWith("/documents") && !url.includes("/batches/")) {
      return json({ data: [doc(7, "smith-2026", "Deep learning for X", "Lote del 30/11/2026 10:00")], folders: [] });
    }
    if (url === "/api/queve/v1/jobs?type=documents&limit=50") return json({ object: "list", data: [JOB] });
    if (/\/jobs\/job_\d$/.test(url)) {
      const ended = url.endsWith("job_3") ? { status: "completed", status_label: "Completado", results: ["zip"], details: { ...JOB.details, followup: "job_6" } }
        : url.endsWith("job_6") ? { status: "completed", status_label: "Completado", results: ["zip"], details: { ...JOB.details, followup_of: "job_3" } } : {};
      return json({ ...JOB, ...ended, id: url.split("/").pop() });
    }
    if (/\/batches\/job_\d\/documents$/.test(url)) {
      return json({ object: "list", data: [
        { n: 1, file: "smith.pdf", title: "Deep learning for X", status: "done", pages: 3, reading: "full", quality: "regular", doubts: 2,
          about: "Propone un método.", reason: null, reused: false, my_document: 7 },
        { n: 2, file: "roto.pdf", title: "", status: "skipped", pages: 0, reading: "fast", quality: null, doubts: 0, about: null,
          reason: "está dañado", reused: false, my_document: null }] });
    }
    if (url.endsWith("/documents/7")) {
      return json({ ...doc(7, "smith-2026", "Deep learning for X", ""), html: "<p>Texto</p>", outline: [],
        doubts: [{ kind: "formula", reason: "esta fórmula no se puede pintar", page: 2, excerpt: "$$x" }],
        ai: { summary: "Propone un método (pág. 2).", card: { objetivo: { valor: "Clasificar", pagina: 1 } } }, batch: "job_1",
        bibliography: { header: { title: "Deep learning for X", year: 2026, container: "Journal of Networks", doi: "10.1/jn",
                                  authors: [{ family: "Smith", given: "Ana" }] },
                        references: [{ title: "TCP congestion control", year: 1988, doi: "10.1145/52325.52356",
                                       authors: [{ family: "Jacobson", given: "V" }] }] } });
    }
    return json({});
  }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  forgetDocuments();
});

describe("Mis documentos", () => {
  it("lists the batches and the documents, by batch, and offers to upload", async () => {
    serve();
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot()} />);
    expect(await screen.findByRole("heading", { level: 1, name: "Mis documentos" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Deep learning for X" })).toBeInTheDocument();
    expect(screen.getByText("Sueltos")).toBeInTheDocument();
    expect(await screen.findByText(/En ejecución · 1 de 2/)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Subir documentos" }).length).toBeGreaterThan(0);
  });

  it("without the service, no batches nor uploading", async () => {
    serve();
    window.history.replaceState(null, "", BASE);
    render(<App boot={boot(false)} />);
    expect(await screen.findByText(/No puedes subir lotes en este proyecto: un propietario puede permitirlo/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Lotes" })).not.toBeInTheDocument();
  });

  it("shows a document with its summary, its card and its doubts, which open their page", async () => {
    serve();
    window.history.replaceState(null, "", `${BASE}docs/smith-2026`);
    render(<App boot={boot()} />);
    expect(await screen.findByText("Propone un método (pág. 2).")).toBeInTheDocument();
    expect(screen.getByText("Clasificar")).toBeInTheDocument();
    const doubts = screen.getByRole("heading", { name: "Para revisar" }).closest("section")!;
    await userEvent.click(within(doubts).getByRole("button", { name: "pág. 2" }));
    expect(window.location.pathname + window.location.search).toBe(`${BASE}docs/smith-2026?p=2`);
    expect(screen.getByRole("link", { name: "Revisar la conversión" })).toHaveAttribute("href", `${BASE}manage/docs/smith-2026/v/1/review`);
    expect(screen.getByText(/Smith · 2026 · Journal of Networks/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "doi:10.1/jn" })).toHaveAttribute("href", "https://doi.org/10.1/jn");
    expect(screen.getByRole("heading", { name: "Referencias (1)" })).toBeInTheDocument();
    expect(screen.getByText("TCP congestion control")).toBeInTheDocument();
  });

  it("shows a batch with each document and what has ended to download", async () => {
    serve();
    window.history.replaceState(null, "", `${BASE}?lote=job_1`);
    render(<App boot={boot()} />);
    expect(await screen.findByText("Propone un método.")).toBeInTheDocument();
    expect(screen.getByText("está dañado")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Descargar lo terminado (ZIP)" })).toHaveAttribute("href", "/api/queve/v1/jobs/job_1/result?access=s&partial=true");
    expect(screen.getByRole("progressbar", { name: "Avance del lote" })).toHaveAttribute("aria-valuenow", "50");
  });

  it("analyses the files before ordering, and orders the batch", async () => {
    const api = await import("./api");
    vi.mocked(api.estimate).mockResolvedValue({
      files: 2, new: 1, pages: 38, pages_full: 38, estimated_cost: 0.08, estimated_cost_now: null,
      options: { reading: "auto", figures: "extract", summary: true, card: true, references: true, doi: "none", formats: [], originals: true, keep: true },
      space: { used_mb: 10, needed_mb: 4, limit_mb: 200, fits: true },
      documents: [
        { n: 1, name: "smith.pdf", kind: "pdf", pages: 38, scanned: 0, math: true, article: true, problem: "", reading: "full", status: "new" },
        { n: 2, name: "tesis.pdf", kind: "pdf", pages: 0, scanned: 0, math: false, article: false, problem: "está protegido con contraseña", reading: "fast", status: "skipped" }],
    });
    vi.mocked(api.order).mockResolvedValue({ ...BATCH, id: "job_2" });
    serve();
    window.history.replaceState(null, "", `${BASE}?subir`);
    render(<App boot={boot()} />);
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText("Ficheros del lote"),
                      [new File(["%PDF"], "smith.pdf", { type: "application/pdf" }), new File(["x"], "tesis.pdf")]);
    expect(await screen.findByText("está protegido con contraseña")).toBeInTheDocument();
    expect(screen.getByText("artículo, fórmulas")).toBeInTheDocument();
    expect(screen.getByLabelText(/Ficha de lectura \(1 de 2 parecen artículos\)/)).toBeChecked();
    expect(screen.getByText(/38 con lectura completa/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Extraer la cabecera y las referencias/)).toBeChecked();
    await user.click(screen.getByLabelText("Completar los datos de cada documento por su DOI"));
    expect(screen.getByText(/manda sus títulos a Crossref y OpenAlex/)).toBeInTheDocument();
    await user.click(screen.getByLabelText("Word, con las dudas como comentarios"));
    expect(screen.queryByRole("button", { name: /Procesar ahora/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Procesar cuando se pueda/ }));
    await waitFor(() => expect(window.location.search).toBe("?lote=job_2"));
    expect(vi.mocked(api.order).mock.calls[0][1]).toMatchObject({ card: true, keep: true, reading: "auto", references: true,
                                                                   doi: "documents", formats: ["docx"] });
  });

  it("does not offer the references where nothing reads them", async () => {
    const api = await import("./api");
    vi.mocked(api.estimate).mockResolvedValue({
      files: 1, new: 1, pages: 3, pages_full: 0, estimated_cost: 0, estimated_cost_now: 0, references_available: false,
      options: { reading: "auto", figures: "extract", summary: true, card: true, references: false, doi: "none", formats: [], originals: true, keep: true },
      space: { used_mb: 0, needed_mb: 1, limit_mb: 200, fits: true },
      documents: [{ n: 1, name: "a.pdf", kind: "pdf", pages: 3, scanned: 0, math: false, article: true, problem: "", reading: "fast", status: "new" }],
    });
    serve();
    window.history.replaceState(null, "", `${BASE}?subir`);
    render(<App boot={boot()} />);
    await userEvent.setup().upload(await screen.findByLabelText("Ficheros del lote"), [new File(["%PDF"], "a.pdf", { type: "application/pdf" })]);
    expect(await screen.findByLabelText(/Ficha de lectura/)).toBeChecked();
    expect(screen.queryByLabelText(/las referencias de los PDF/)).not.toBeInTheDocument();
  });

  it("says nothing of what it costs on a platform without prices", async () => {
    const api = await import("./api");
    vi.mocked(api.estimate).mockResolvedValue({
      files: 1, new: 1, pages: 3, pages_full: 0, estimated_cost: 0, estimated_cost_now: 0,
      options: { reading: "auto", figures: "extract", summary: true, card: false, references: false, doi: "none", formats: [], originals: true, keep: true },
      space: { used_mb: 0, needed_mb: 1, limit_mb: 200, fits: true },
      documents: [{ n: 1, name: "a.pdf", kind: "pdf", pages: 3, scanned: 0, math: false, article: false, problem: "", reading: "fast", status: "new" }],
    });
    serve();
    window.history.replaceState(null, "", `${BASE}?subir`);
    const page = render(<App boot={{ ...boot(), priced: false }} />);
    await userEvent.setup().upload(await screen.findByLabelText("Ficheros del lote"), new File(["%PDF"], "a.pdf"));
    expect(await screen.findByRole("button", { name: "Procesar cuando se pueda" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Procesar ahora" })).toBeInTheDocument();
    page.unmount();
    window.history.replaceState(null, "", `${BASE}?lote=job_1`);
    const batch = render(<App boot={{ ...boot(), priced: false }} />);
    expect(await screen.findByText(/1 de 2 terminados/)).toBeInTheDocument();
    expect(batch.container).not.toHaveTextContent(/crédito|coste|precio/i);
  });

  it("an ended batch again with the corrections, or some of its documents repeated with another reading", async () => {
    const api = await import("./api");
    vi.mocked(api.again).mockResolvedValue({ ...BATCH, id: "job_4" });
    vi.mocked(api.againEstimate).mockResolvedValue({ estimated_cost: 0.5 } as never);
    serve();
    window.history.replaceState(null, "", `${BASE}?lote=job_3`);
    render(<App boot={boot()} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Descargar con las correcciones" }));
    await waitFor(() => expect(window.location.search).toBe("?lote=job_4"));
    expect(vi.mocked(api.again).mock.calls[0]).toEqual(["rebuild", { batch: "job_3" }]);
    window.history.replaceState(null, "", `${BASE}?lote=job_3`);
    render(<App boot={boot()} />);
    await user.click((await screen.findAllByRole("button", { name: "Repetir…" }))[0]);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText(/Deep learning for X \(2 dudas\)/)).toBeChecked();
    expect(await within(dialog).findByText("Coste estimado: 0,5 créditos")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Repetir" }));
    await waitFor(() => expect(vi.mocked(api.again)).toHaveBeenLastCalledWith("repeat", { batch: "job_3", documents: "7", reading: "full" }));
  });

  it("what the AI did with a document, again", async () => {
    const api = await import("./api");
    vi.mocked(api.again).mockResolvedValue({ ...BATCH, id: "job_5" } as never);
    serve();
    window.history.replaceState(null, "", `${BASE}docs/smith-2026`);
    render(<App boot={boot()} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rehacer el resumen" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Rehacer" }));
    await waitFor(() => expect(window.location.search).toBe("?lote=job_5"));
    expect(vi.mocked(api.again)).toHaveBeenCalledWith("ai", { documents: "7", summary: "true", card: "true" });
  });

  it("adds a document to an expert that the person manages, without converting it again", async () => {
    serve();
    window.history.replaceState(null, "", `${BASE}docs/smith-2026`);
    render(<App boot={boot()} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Añadir a un experto…" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByLabelText("Redes")).toBeChecked();
    expect(within(dialog).queryByLabelText("De otro")).not.toBeInTheDocument();
    expect(within(dialog).getByLabelText("Nombre del experto nuevo")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await screen.findByText(/en «Redes», pendientes de revisión/)).toBeInTheDocument();
    const copied = vi.mocked(fetch).mock.calls.find(([url]) => String(url).endsWith("/experts/e1/documents/copy"))!;
    expect(JSON.parse(String(copied[1]?.body))).toEqual({ from: "m1n2o3p4q5", documents: [7] });
  });

  it("a document goes to a notebook, published there by itself", async () => {
    serve();
    window.history.replaceState(null, "", `${BASE}docs/smith-2026`);
    render(<App boot={{ ...boot(), features: { ...boot().features, notebooks: true } }} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Añadir a un cuaderno…" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByLabelText("Física")).toBeChecked();
    await user.click(within(dialog).getByRole("button", { name: "Añadir" }));
    expect(await screen.findByText(/se publican solos en cuanto se indexan/)).toBeInTheDocument();
    const copied = vi.mocked(fetch).mock.calls.find(([url]) => String(url).endsWith("/collections/n1/documents/copy"))!;
    expect(JSON.parse(String(copied[1]?.body))).toEqual({ from: "m1n2o3p4q5", documents: [7] });
  });

  it("the DOI of the references come in another batch, which says so and only gives its ZIP", async () => {
    serve();
    window.history.replaceState(null, "", `${BASE}?lote=job_6`);
    render(<App boot={boot()} />);
    expect(await screen.findByText(/Los DOI de las referencias de/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Descargar con las correcciones" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("link", { name: "otro lote" }));
    expect(window.location.search).toBe("?lote=job_3");
    expect(await screen.findByText(/llegan en/)).toBeInTheDocument();
  });

  it("one document can be processed now, at the interactive price", async () => {
    const api = await import("./api");
    vi.mocked(api.estimate).mockResolvedValue({
      files: 1, new: 1, pages: 10, pages_full: 0, estimated_cost: 0.01, estimated_cost_now: 0.02,
      options: { reading: "auto", figures: "extract", summary: true, card: false, references: false, doi: "none", formats: [], originals: true, keep: true },
      space: { used_mb: 10, needed_mb: 1, limit_mb: 200, fits: true },
      documents: [{ n: 1, name: "a.pdf", kind: "pdf", pages: 10, scanned: 0, math: false, article: false, problem: "", reading: "fast", status: "new" }],
    });
    vi.mocked(api.order).mockResolvedValue({ ...BATCH, id: "job_7" });
    serve();
    window.history.replaceState(null, "", `${BASE}?subir`);
    render(<App boot={boot()} />);
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText("Ficheros del lote"), [new File(["%PDF"], "a.pdf", { type: "application/pdf" })]);
    await user.click(await screen.findByRole("button", { name: "Procesar ahora (0,02 créditos)" }));
    await waitFor(() => expect(window.location.search).toBe("?lote=job_7"));
    expect(vi.mocked(api.order).mock.calls.at(-1)![1]).toMatchObject({ now: true });
  });

  it("inside the window of the chat, the review alone tells the window to attach", async () => {
    serve();
    const posted = vi.spyOn(window.parent, "postMessage");
    window.history.replaceState(null, "", `${BASE}manage/docs/smith-2026/v/1/review?embed=chat`);
    render(<App boot={boot()} />);
    const accept = await screen.findByRole("button", { name: "Aceptar y adjuntar" });
    expect(screen.getByText("Revisar «Deep learning for X»")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Lotes" })).not.toBeInTheDocument();
    await userEvent.click(accept);
    expect(posted).toHaveBeenCalledWith({ type: "queve-review-accepted", doc: 7 }, window.location.origin);
  });
});

describe("los documentos del equipo", () => {
  const TEAM = { id: "t1e2a3m4xx", base: `${BASE}team/` };
  const TEAM_API = `/api/queve/v1/collections/${TEAM.id}`;
  const theirs = (id: number, slug: string, title: string, by: string) => ({
    ...doc(id, slug, title, "Lote del 30/11/2026 10:00"), url: `http://localhost${TEAM.base}docs/${slug}`, api: `${TEAM_API}/documents/${id}`, uploaded_by: by });

  function teamBoot() {
    const base = boot();
    return { ...base, collection: { ...base.collection!, team: TEAM } };
  }

  function serveTeam() {
    serve();
    const rest = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.startsWith(`${TEAM_API}/documents/21`)) {
        return json({ ...theirs(21, "actas", "Actas de 1950", "Luis"), doubts: [], ai: {}, batch: "job_9", html: "<p>Actas</p>", outline: [] });
      }
      if (url.startsWith(`${TEAM_API}/documents`)) {
        return json({ data: [theirs(21, "actas", "Actas de 1950", "Luis"), theirs(22, "cartas", "Cartas", "")], folders: [] });
      }
      return rest(input, init);
    });
  }

  it("lists them first, by who uploaded them, and then the ones of the person", async () => {
    serveTeam();
    window.history.replaceState(null, "", BASE);
    render(<App boot={teamBoot()} />);
    const team = (await screen.findByRole("heading", { level: 2, name: "Del equipo" })).closest("section")!;
    const mine = screen.getByRole("heading", { level: 2, name: "Solo míos" }).closest("section")!;
    expect(team.compareDocumentPosition(mine) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(await within(team).findByRole("link", { name: "Actas de 1950" })).toHaveAttribute("href", `${TEAM.base}docs/actas`);
    expect(within(team).getByText("Lote del 30/11/2026 10:00 · Luis")).toBeInTheDocument();
    expect(within(team).getByText("Lote del 30/11/2026 10:00")).toBeInTheDocument();       // nobody knows whose it is
    expect(await within(mine).findByRole("link", { name: "Deep learning for X" })).toBeInTheDocument();
    expect(within(team).queryByRole("link", { name: "Deep learning for X" })).not.toBeInTheDocument();
    expect(screen.getByText(/lo que adjuntas en tu chat/)).toBeInTheDocument();
  });

  it("opens one that another person uploaded, to correct it, send it to an expert and delete it", async () => {
    const api = await import("./api");
    vi.mocked(api.again).mockResolvedValue({ ...BATCH, id: "job_8" });
    serveTeam();
    window.history.replaceState(null, "", `${TEAM.base}docs/actas`);
    render(<App boot={teamBoot()} />);
    const user = userEvent.setup();
    expect(await screen.findByText(/Del equipo, lo subió Luis/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Revisar la conversión" })).toHaveAttribute("href", `${TEAM.base}manage/docs/actas/v/1/review`);
    await user.click(screen.getByRole("button", { name: "Añadir a un experto…" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Añadir" }));
    expect(await screen.findByText(/en «Redes», pendientes de revisión/)).toBeInTheDocument();
    const copied = vi.mocked(fetch).mock.calls.find(([url]) => String(url).endsWith("/experts/e1/documents/copy"))!;
    expect(JSON.parse(String(copied[1]?.body))).toEqual({ from: TEAM.id, documents: [21] });
    await user.keyboard("{Escape}");
    await user.click(await screen.findByRole("button", { name: "Borrar" }));
    await user.click(within(await screen.findByRole("dialog", { name: /Borrar «Actas de 1950»/ })).getByRole("button", { name: "Borrar" }));
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url, init]) => url === `${TEAM_API}/documents/21` && init?.method === "DELETE")).toBe(true));
  });

  it("gives one with its corrections, in a batch", async () => {
    const api = await import("./api");
    vi.mocked(api.again).mockResolvedValue({ ...BATCH, id: "job_8" });
    serveTeam();
    window.history.replaceState(null, "", `${TEAM.base}docs/actas`);
    render(<App boot={teamBoot()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Descargar con las correcciones" }));
    await waitFor(() => expect(window.location.search).toBe("?lote=job_8"));
    expect(vi.mocked(api.again)).toHaveBeenLastCalledWith("rebuild", { documents: "21", summary: "false", card: "false" });
  });

  it("says who will see what is uploaded before choosing the files, and nothing where it is only theirs", async () => {
    serveTeam();
    window.history.replaceState(null, "", `${BASE}?subir`);
    const page = render(<App boot={teamBoot()} />);
    expect(await screen.findByText(/es del equipo: todos los propietarios y editores del proyecto lo pueden ver/)).toBeInTheDocument();
    page.unmount();
    render(<App boot={boot()} />);
    expect(await screen.findByLabelText("Ficheros del lote")).toBeInTheDocument();
    expect(screen.queryByText(/del equipo/)).not.toBeInTheDocument();
  });

  it("an address of the team does not say anything to a consumer", async () => {
    serve();
    window.history.replaceState(null, "", `${TEAM.base}docs/actas`);
    render(<App boot={boot()} />);
    expect(await screen.findByText("Ese documento no existe.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Del equipo" })).not.toBeInTheDocument();
    expect(vi.mocked(fetch).mock.calls.every(([url]) => !String(url).includes(TEAM.id))).toBe(true);
  });
});
