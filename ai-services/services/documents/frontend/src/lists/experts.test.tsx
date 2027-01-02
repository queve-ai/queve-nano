// The pages of the experts and the notebooks of a project in the shell (ExpertsPage.tsx, NotebooksPage.tsx): what a
// member and who manages the project see, with the token of context, as the pages of Django that they replaced; the
// expert by default of the project, and a new notebook.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import { apiError, json, serve } from "@queve/ui-kit/testing";
import { ExpertsPage, type Expert, type ExpertList } from "./ExpertsPage";
import { NotebooksPage, type Notebook, type NotebookList } from "./NotebooksPage";

const API = "/api/queve/v1/projects/alg0r1tm0s";
const URL = "https://queve.example/p/algoritmos/experts";

function context(): QueveContext & { navigate: ReturnType<typeof vi.fn> } {
  return { project: { id: "alg0r1tm0s", address: "algoritmos" }, theme: "light", language: "es", apiBase: "/api/queve/v1",
           getToken: async () => "jwt-1", navigate: vi.fn() } as unknown as QueveContext & { navigate: ReturnType<typeof vi.fn> };
}

// Only what the pages read of each one.
const expert = (id: string, more: object = {}) => ({
  id, name: id, description: "", url: `${URL}/${id}/`, manage: false, usable: true, documents: 2, personal: false,
  has_documents: true, ...more,
}) as Expert;

const experts = (data: Expert[], more: Partial<ExpertList> = {}): ExpertList => ({
  object: "list", data, project: { id: "alg0r1tm0s", address: "algoritmos", name: "Algoritmos", limit_mb: 500, used_mb: 12.25,
                   member_limit_mb: null, member_used_mb: null, member_max: null, active: true, offered: true },
  can_create: false, member: false, manage: false, members_create: true, default: null, ...more,
});

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("the experts of a project", () => {
  it("a member sees a card for each one they use, with the token of context", async () => {
    const sent = serve((r) => (r.url === `${API}/experts` ? json(experts([expert("grafos", { description: "Sobre grafos." })])) : undefined));
    render(<ExpertsPage context={context()} />);
    const card = (await screen.findByRole("link", { name: "grafos" })).closest("li")!;
    expect(within(card).getByRole("link", { name: "grafos" })).toHaveAttribute("href", `${URL}/grafos/`);
    expect(within(card).getByText("Sobre grafos.")).toBeInTheDocument();
    expect(within(card).getByText("2 documentos")).toBeInTheDocument();
    expect(screen.queryByText("Los que gestionas")).not.toBeInTheDocument();
    expect(sent[0].headers.Authorization).toBe("Bearer jwt-1");
  });

  it("who manages the project sees those they manage, their marks, «Nuevo experto» and the room of the documents", async () => {
    serve((r) => (r.url === `${API}/experts` ? json(experts([
      expert("grafos", { manage: true, usable: true }),
      expert("borrador", { manage: true, usable: false, has_documents: false, documents: 1, public: { wanted: true, approved: false } }),
    ], { manage: true, can_create: true, default: "grafos" })) : undefined));
    render(<ExpertsPage context={context()} />);
    const managed = (await screen.findByRole("heading", { name: "Los que gestionas" })).closest("section")!;
    expect(within(managed).getByRole("link", { name: "Nuevo experto" })).toHaveAttribute("href", "/p/algoritmos/experts/new");
    const draft = within(managed).getByRole("link", { name: "borrador" }).closest("li")!;
    expect(within(draft).getByText("Borrador")).toBeInTheDocument();
    expect(within(draft).getByText("Público, pendiente de aprobar")).toBeInTheDocument();
    expect(within(draft).getByRole("link", { name: /Gestionar\s*borrador/ })).toHaveAttribute("href", `${URL}/borrador/manage/`);
    expect(screen.getAllByText("Por defecto")).toHaveLength(2);
    expect(screen.getByText(/Espacio de los documentos: 12,3 MB de 500 MB/)).toBeInTheDocument();
  });

  it("goes to the expert by default of the project, unless ?list", async () => {
    const list = experts([expert("grafos")], { default: "grafos" });
    serve((r) => (r.url === `${API}/experts` ? json(list) : undefined));
    const first = context();
    render(<ExpertsPage context={first} />);
    await vi.waitFor(() => expect(first.navigate).toHaveBeenCalledWith(`${URL}/grafos/`));
    window.history.replaceState(null, "", "/p/algoritmos/experts/?list");
    const second = context();
    render(<ExpertsPage context={second} />);
    expect(await screen.findByRole("link", { name: "grafos" })).toBeInTheDocument();
    expect(second.navigate).not.toHaveBeenCalled();
  });

  it("a member with their own sees their limit, and that the project no longer offers the experts", async () => {
    serve((r) => (r.url === `${API}/experts` ? json(experts([expert("mio", { manage: true, usable: true, personal: true })], {
      member: true, members_create: false,
      project: { ...experts([]).project, member_limit_mb: 50, member_used_mb: 0.5, member_max: 3, offered: false },
    })) : undefined));
    render(<ExpertsPage context={context()} />);
    const section = (await screen.findByRole("heading", { name: "Los tuyos" })).closest("section")!;
    expect(within(section).getByText(/Puedes tener hasta 3, con 50 MB para sus documentos \(usas 0,5 MB\)\. Este proyecto ya no deja/))
      .toBeInTheDocument();
    expect(within(section).getByText(/no ofrece el servicio «Expertos»/)).toBeInTheDocument();
    expect(within(section).queryByRole("link", { name: "Nuevo experto" })).not.toBeInTheDocument();
  });
});

const notebook = (id: string, more: object = {}) => ({
  id, name: id, url: `https://queve.example/p/algoritmos/notebooks/${id}/`, manage: true, scope: "personal", sources: 1,
  summary: "", created_at: "2026-12-01T10:00:00Z", sharing: null, ...more,
}) as Notebook;

const notebooks = (data: Notebook[], more: Partial<NotebookList> = {}): NotebookList => ({
  object: "list", data, project: { id: "alg0r1tm0s", address: "algoritmos", name: "Algoritmos", active: true, offered: true, personal: false, audio: true,
                   member_limit: 10, member_limit_mb: 50, member_used_mb: 1.5 },
  can_create: true, member: true, members_create: true, refusal: "", ...more,
});

describe("the notebooks of a project", () => {
  it("those of the project first, then «Crear un cuaderno» and those of the person, with the room", async () => {
    serve((r) => (r.url === `${API}/notebooks` ? json(notebooks([
      notebook("del-curso", { scope: "project", manage: false, sources: 3, summary: "x".repeat(200), sharing: { view: "chat" } }),
      notebook("mio"),
    ])) : undefined));
    render(<NotebooksPage context={context()} />);
    const shared = await screen.findByRole("list", { name: "Cuadernos del proyecto" });
    expect(within(shared).getByText("Solo el chat")).toBeInTheDocument();
    expect(within(shared).getByText("3 fuentes")).toBeInTheDocument();
    expect(within(shared).getByText(`${"x".repeat(159)}…`)).toBeInTheDocument();
    const mine = screen.getByRole("list", { name: "Tus cuadernos" });
    expect(within(mine).getByRole("button", { name: "+ Crear un cuaderno" })).toBeInTheDocument();
    expect(within(mine).getByText("1 fuente")).toBeInTheDocument();
    expect(screen.getByText(/y resúmenes en audio/)).toBeInTheDocument();
    expect(screen.getByText(/Puedes tener hasta 10 en este proyecto.*usas 1,5 MB/)).toBeInTheDocument();
  });

  it("«Crear un cuaderno» creates one untitled (POST) and opens it with the dialog of its sources", async () => {
    const ctx = context();
    const sent = serve((r) => {
      if (r.url === `${API}/notebooks` && r.method === "POST") return json({ ...notebook("nuevo") }, 201);
      if (r.url === `${API}/notebooks`) return json(notebooks([]));
      return undefined;
    });
    render(<NotebooksPage context={ctx} />);
    await userEvent.click(await screen.findByRole("button", { name: "+ Crear un cuaderno" }));
    await vi.waitFor(() => expect(ctx.navigate).toHaveBeenCalledWith("https://queve.example/p/algoritmos/notebooks/nuevo/?fuentes"));
    expect(sent.find((r) => r.method === "POST")?.body).toEqual({});
  });

  it("says why the person cannot create one, and when creating fails", async () => {
    serve((r) => {
      if (r.method === "POST") return apiError("Ya tienes 10 cuadernos.", 409, "limit_reached");
      return json(notebooks([notebook("mio")], { refusal: "Ya tienes 10 cuadernos en este proyecto." }));
    });
    render(<NotebooksPage context={context()} />);
    expect(await screen.findByText("Ya tienes 10 cuadernos en este proyecto.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "+ Crear un cuaderno" }));
    expect(await screen.findByText("Ya tienes 10 cuadernos.")).toBeInTheDocument();
  });
});
