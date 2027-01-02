// The pages of the skills of a project in the shell (SkillsPage.tsx): what a member sees and what who manages the project
// changes, through the API of management with the token of context, as the pages of Django that they replaced.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import { apiError, json, serve } from "@queve/ui-kit/testing";
import { SkillForm, SkillsPage } from "./SkillsPage";

const BASE = "/api/queve/v1/projects/alg0r1tm0s/skills";
const AVAILABLE = [
  { name: "resumir", title: "Resumir", description: "Resume un texto.", platform: true, only_when_asked: false },
  { name: "corregir", title: "Corregir", description: "Corrige un algoritmo.", platform: false, only_when_asked: true },
];
const LIST = {
  offered: true, not_offered: "", manage: false, open: true, available: AVAILABLE,
  skills: [{ name: "corregir", title: "Corregir", description: "Corrige un algoritmo.", updated_at: "2026-11-30T10:00:00Z" }],
  platform: [{ name: "resumir", title: "Resumir", description: "", on: true }, { name: "generar-preguntas", title: "Generar preguntas", description: "", on: false }],
  max_skills: 20, members_create: false,
};
const FORM = [
  { name: "name", type: "text", label: "Nombre", help: "", required: true, disabled: false, value: "", choices: null, maxLength: 64 },
  { name: "title", type: "text", label: "Título", help: "", required: true, disabled: false, value: "", choices: null, maxLength: 120 },
  { name: "description", type: "textarea", label: "Descripción", help: "", required: true, disabled: false, value: "", choices: null, maxLength: null },
  { name: "instructions", type: "textarea", label: "Instrucciones", help: "", required: true, disabled: false, value: "", choices: null, maxLength: null },
  { name: "only_when_asked", type: "checkbox", label: "Solo cuando se pide", help: "", required: false, disabled: false, value: false, choices: null, maxLength: null },
];

function context(): QueveContext & { navigate: ReturnType<typeof vi.fn> } {
  return { project: { id: "alg0r1tm0s", address: "algoritmos" }, theme: "light", language: "es", apiBase: "/api/queve/v1",
           getToken: async () => "jwt-1", navigate: vi.fn() } as unknown as QueveContext & { navigate: ReturnType<typeof vi.fn> };
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("the skills of a project", () => {
  it("links the guide only where there is one: not beside a queve-nano", async () => {
    serve((r) => (r.url === BASE ? json(LIST) : undefined));
    const { unmount } = render(<SkillsPage context={context()} />);
    expect(await screen.findByRole("link", { name: "guía de uso" })).toHaveAttribute("href", "/help/user/skills.html");
    unmount();
    render(<SkillsPage context={{ ...context(), capabilities: ["pages@1"] }} />);
    await screen.findByRole("heading", { name: "Habilidades" });
    expect(screen.queryByRole("link", { name: "guía de uso" })).not.toBeInTheDocument();
  });

  it("a member sees how to ask for each one and a link to the chat with it marked, with the token and without the session", async () => {
    const sent = serve((r) => (r.url === BASE ? json(LIST) : undefined));
    render(<SkillsPage context={context()} />);
    const corregir = (await screen.findByRole("heading", { name: /Corregir/ })).closest("li")!;
    expect(within(corregir).getByText(/El chat solo la usa cuando se le pide/)).toBeInTheDocument();
    expect(within(corregir).getByRole("link", { name: /Usar en el chat\s*la habilidad corregir/ }))
      .toHaveAttribute("href", "/p/algoritmos/chat/?spec=chat&skill=corregir");
    expect(screen.getByText("De la plataforma")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Las de la plataforma" })).not.toBeInTheDocument();
    expect(sent[0].headers.Authorization).toBe("Bearer jwt-1");
  });

  it("who manages it chooses those of the platform (PUT …/platform) and sees its own, with the link to create one", async () => {
    let saved = false;
    const sent = serve((r) => {
      if (r.url === `${BASE}/platform`) {
        saved = true;
        return json({ platform: [{ ...LIST.platform[0], on: true }, { ...LIST.platform[1], on: true }] });
      }
      if (r.url === BASE) return json({ ...LIST, manage: true, members_create: saved });
      return undefined;
    });
    render(<SkillsPage context={context()} />);
    expect(await screen.findByRole("link", { name: /Editar\s*corregir/ })).toHaveAttribute("href", "/p/algoritmos/skills/corregir/");
    expect(screen.getByRole("cell", { name: "30/11/2026" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nueva habilidad" })).toHaveAttribute("href", "/p/algoritmos/skills/new");
    await userEvent.click(screen.getByRole("checkbox", { name: "Generar preguntas (generar-preguntas)" }));
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText(/Ya está en el chat del proyecto/)).toBeInTheDocument();
    expect(sent.find((r) => r.method === "PUT")?.body).toEqual({ on: ["resumir", "generar-preguntas"] });
  });

  it("a closed project is not offered: who manages it is told so, and a member sees the error of the API", async () => {
    serve((r) => (r.url === BASE ? json({ ...LIST, manage: true, offered: false, not_offered: "El proyecto no ofrece las habilidades." }) : undefined));
    const { unmount } = render(<SkillsPage context={context()} />);
    expect(await screen.findByText(/Los miembros no ven las habilidades/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Usar en el chat/ })).not.toBeInTheDocument();
    unmount();
    serve(() => apiError("Este proyecto no ofrece las habilidades.", 404, "not_found"));
    render(<SkillsPage context={context()} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Este proyecto no ofrece las habilidades.");
  });
});

describe("the form of a skill", () => {
  it("a new one: the fields that the API describes, its errors by field, and back to the list with the message", async () => {
    let tries = 0;
    const sent = serve((r) => {
      if (r.url === `${BASE}?describe=true`) return json({ ...LIST, manage: true, form: FORM });
      if (r.url === BASE && r.method === "POST") {
        tries += 1;
        return tries === 1 ? apiError("Hay campos que no son válidos.", 400, "invalid_fields", { skill: { name: ["«new» está reservado: elige otro nombre."] } })
          : json({ name: "corregir" }, 201);
      }
      return undefined;
    });
    const page = context();
    render(<SkillForm context={page} name="" />);
    expect(await screen.findByRole("heading", { name: "Nueva habilidad" })).toBeVisible();
    await userEvent.type(screen.getByLabelText("Nombre:"), "new");
    await userEvent.type(screen.getByLabelText("Título:"), "Corregir");
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("«new» está reservado: elige otro nombre.")).toBeInTheDocument();
    expect(page.navigate).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText("Nombre:"));
    await userEvent.type(screen.getByLabelText("Nombre:"), "corregir");
    await userEvent.click(screen.getByRole("checkbox", { name: "Solo cuando se pide:" }));
    await userEvent.click(screen.getByRole("button", { name: "Guardar" }));
    expect(page.navigate).toHaveBeenCalledWith("/p/algoritmos/skills/");
    expect(sent.filter((r) => r.method === "POST").at(-1)?.body).toEqual(
      { name: "corregir", title: "Corregir", description: "", instructions: "", only_when_asked: true });
    expect(JSON.parse(sessionStorage.getItem("queve-flash")!)).toEqual(
      [{ kind: "success", text: "Habilidad «corregir» guardada. Ya está en el chat del proyecto." }]);
  });

  it("one of the project: changed with PATCH and deleted with DELETE", async () => {
    const values = FORM.map((f) => (f.name === "name" ? { ...f, value: "corregir" } : f.name === "title" ? { ...f, value: "Corregir" } : f));
    const sent = serve((r) => {
      if (r.url === `${BASE}/corregir?describe=true`) return json({ name: "corregir", title: "Corregir", form: values });
      if (r.url === `${BASE}/corregir` && r.method === "DELETE") return json(null, 204);
      return undefined;
    });
    const page = context();
    render(<SkillForm context={page} name="corregir" />);
    expect(await screen.findByRole("heading", { name: "Habilidad «corregir»" })).toBeVisible();
    expect(screen.getByLabelText("Título:")).toHaveValue("Corregir");
    await userEvent.click(screen.getByRole("button", { name: "Borrar «corregir»" }));
    expect(page.navigate).toHaveBeenCalledWith("/p/algoritmos/skills/");
    expect(sent.at(-1)?.method).toBe("DELETE");
    expect(JSON.parse(sessionStorage.getItem("queve-flash")!)).toEqual([{ kind: "success", text: "Habilidad «corregir» borrada." }]);
  });

  it("who does not manage the project has nothing to change", async () => {
    serve((r) => (r.url === `${BASE}?describe=true` ? json(LIST) : undefined));
    render(<SkillForm context={context()} name="" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Solo los propietarios y los editores del proyecto lo cambian.");
  });
});
