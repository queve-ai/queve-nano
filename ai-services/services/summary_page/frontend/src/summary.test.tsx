// The page of «Resumir» as the shell of queve mounts it (<queve-summary-page> with its context): the summary
// written as it comes, the jobs of the person with their state, ordering one in the queue, and what the API refuses;
// through the APIs with the token of context and without the session.
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import "./page";

const SERVICE = "/api/queve/v1/summary_page";
const JOBS = "/api/queve/v1/jobs";

interface Sent {
  url: string;
  method: string;
  headers: Record<string, string>;
  credentials?: RequestCredentials;
  body: unknown;
}

const job = (id: string, title: string, status_label: string) => ({
  id, title, status: status_label === "Terminado" ? "completed" : "queued", status_label,
  url: `/p/alg0r1tm0s/jobs/${id}`, estimated_cost: "0.25" });

const MODELS = `${SERVICE}/models`;
const option = (name: string) => ({ name, type: "chat", description: "", exact: null, context: 32768, vision: false, reasoning: null, tools: null,
                                    prices: null });

/** A fetch that answers with `answer` (a status and a JSON body, or the text of a stream) and keeps what it was asked. */
function serve(answer: (sent: Sent) => [number, unknown] | string): Sent[] {
  const sent: Sent[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const request = { url, method: init.method ?? "GET", headers: (init.headers ?? {}) as Record<string, string>,
                      credentials: init.credentials, body: init.body ? JSON.parse(init.body as string) : undefined };
    sent.push(request);
    const found = answer(request);
    if (typeof found === "string") {
      return new Response(found, { status: 200, headers: { "Content-Type": "text/event-stream" } });
    }
    return new Response(JSON.stringify(found[1]), { status: found[0], headers: { "Content-Type": "application/json" } });
  }));
  return sent;
}

function mount(navigate: (url: string) => void = () => {}, capabilities?: string[]): HTMLElement {
  const element = document.createElement("queve-summary-page") as HTMLElement & { context: QueveContext };
  element.context = { project: { id: "alg0r1tm0s", address: "algoritmos" }, theme: "light", language: "es",
                      apiBase: "/api/queve/v1", getToken: async () => "jwt-1", navigate, capabilities } as QueveContext;
  document.body.append(element);
  return element;
}

const events = (...items: object[]) => items.map((item) => `data: ${JSON.stringify(item)}\n\n`).join("");

describe("the page of «Resumir»", () => {
  it("does not speak of the queue on a platform without one", async () => {
    const sent = serve(() => [501, { error: { message: "Esta plataforma no tiene trabajos", code: "capability_absent" } }]);
    const element = mount(() => {}, ["pages@1"]);
    expect(await screen.findByRole("button", { name: "Resumir ahora" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Encargar en la cola" })).toBeNull();
    expect(screen.queryByText("Tus resúmenes en la cola")).toBeNull();
    expect(screen.getByText(/Aquí no hay cola/)).toBeInTheDocument();
    // Only which models there are: nothing of the queue.
    expect(sent.filter((s) => s.url !== MODELS)).toEqual([]);
    element.remove();
  });

  it("lists the jobs of the person with their state, and opens the page of one", async () => {
    const sent = serve(() => [200, { object: "list", data: [job("job_1", "Resumen de un texto de 9000 caracteres",
                                                                 "En cola")] }]);
    const navigate = vi.fn();
    const element = mount(navigate);
    const link = await screen.findByRole("link", { name: "Resumen de un texto de 9000 caracteres" });
    expect(element.querySelector(".summary-jobs")).toHaveTextContent("En cola (coste estimado: 0,25 créditos)");
    expect(sent.find((s) => s.url.startsWith(JOBS))).toMatchObject({ url: `${JOBS}?type=summary_page`, method: "GET", credentials: "omit",
                                    headers: { Authorization: "Bearer jwt-1" } });
    await userEvent.click(link);
    expect(navigate).toHaveBeenCalledWith("/p/alg0r1tm0s/jobs/job_1");
    element.remove();
  });

  it("writes the summary as it comes", async () => {
    const sent = serve((request) => (request.url === SERVICE
      ? events({ delta: "Un " }, { delta: "resumen " }, { delta: "breve." }, { done: true })
      : [200, { object: "list", data: [] }]));
    const element = mount();
    expect(await screen.findByText("Todavía no has encargado ninguno.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Modelo")).not.toBeInTheDocument();      // with none to choose, it does not ask
    await userEvent.type(screen.getByLabelText("Texto"), "Un texto largo.");
    await userEvent.click(screen.getByRole("button", { name: "Resumir ahora" }));
    expect(await screen.findByRole("region", { name: "Resumen" })).toHaveTextContent("Un resumen breve.");
    const post = sent.find((s) => s.method === "POST")!;
    expect(post.body).toEqual({ text: "Un texto largo.", stream: true });
    expect(post.headers).toMatchObject({ Authorization: "Bearer jwt-1", "Content-Type": "application/json" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    element.remove();
  });

  it("asks for the model that the person chooses, now and in the queue", async () => {
    const sent = serve((request) => (request.url === MODELS ? [200, { data: [option("llm-chat"), option("llm-agent")] }]
      : request.url === SERVICE ? events({ delta: "Un resumen." }, { done: true })
        : request.method === "POST" ? [201, job("job_3", "Resumen", "En cola")] : [200, { data: [] }]));
    const element = mount();
    const chooser = await screen.findByLabelText("Modelo");
    expect(chooser).toHaveValue("llm-chat");                 // the one by default, the first
    await userEvent.selectOptions(chooser, "llm-agent");
    await userEvent.type(screen.getByLabelText("Texto"), "Un texto.");
    await userEvent.click(screen.getByRole("button", { name: "Resumir ahora" }));
    await screen.findByText("Un resumen.");
    await userEvent.click(screen.getByRole("button", { name: "Encargar en la cola" }));
    await screen.findByRole("status");
    expect(sent.filter((s) => s.method === "POST").map((s) => (s.body as { model?: string }).model)).toEqual(["llm-agent", "llm-agent"]);
    element.remove();
  });

  it("orders a summary in the queue, and the list has it", async () => {
    const ordered: ReturnType<typeof job>[] = [];
    const sent = serve((request) => {
      if (request.method === "POST") {
        ordered.push(job("job_2", "Resumen de un texto de 15 caracteres", "En cola"));
        return [201, ordered[0]];
      }
      return [200, { object: "list", data: ordered }];
    });
    const element = mount();
    await userEvent.type(await screen.findByLabelText("Texto"), "Un texto largo.");
    await userEvent.click(screen.getByRole("button", { name: "Encargar en la cola" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Encargado: «Resumen de un texto de 15 caracteres».");
    expect(sent.find((s) => s.method === "POST")).toMatchObject({ url: JOBS,
      body: { type: "summary_page", text: "Un texto largo." } });
    await waitFor(() => expect(element.querySelector(".summary-jobs")).toHaveTextContent("Resumen de un texto de 15"));
    expect(screen.getByLabelText("Texto")).toHaveValue("");
    element.remove();
  });

  it("says that a summary of the queue has ended without asking for it", async () => {
    let ended = false;
    serve((request) => (request.url === MODELS ? [200, { data: [] }]
      : [200, { data: [job("job_4", "Un resumen", ended ? "Terminado" : "En cola")] }]));
    const element = mount();
    await waitFor(() => expect(element.querySelector(".summary-jobs")).toHaveTextContent("Un resumen: En cola"));
    ended = true;
    await waitFor(() => expect(element.querySelector(".summary-jobs")).toHaveTextContent("Un resumen: Terminado"), { timeout: 6000 });
    element.remove();
  }, 10_000);

  it("what the API refuses, it says: before the summary, while it is written, and in the queue", async () => {
    serve((request) => (request.url === SERVICE
      ? [400, { error: { message: "El texto tiene 7000 caracteres; al momento se resumen 6000 como mucho.",
                          code: "text_too_long" } }]
      : request.method === "POST"
        ? [422, { error: { message: "Has agotado la cuota del proyecto.", type: "budget_exceeded", code: "quota_exceeded" } }]
        : [200, { object: "list", data: [] }]));
    let element = mount();
    await userEvent.type(await screen.findByLabelText("Texto"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Resumir ahora" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("como mucho");
    await userEvent.click(screen.getByRole("button", { name: "Encargar en la cola" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Has agotado la cuota del proyecto."));
    element.remove();

    serve((request) => (request.url === SERVICE ? events({ delta: "Un " }, { error: "El modelo no responde ahora." })
      : [200, { object: "list", data: [] }]));
    element = mount();
    await userEvent.type(await screen.findByLabelText("Texto"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Resumir ahora" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("El modelo no responde ahora.");
    expect(screen.getByRole("region", { name: "Resumen" })).toHaveTextContent("Un");
    element.remove();
  });
});
