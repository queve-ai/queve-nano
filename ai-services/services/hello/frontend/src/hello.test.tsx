// The page of «Saludos» as the shell of queve mounts it (<queve-hello> with its context): what a member sees, what who
// may greet does, and what the API refuses, through the API of the service with the token of context and without the
// session.
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { QueveContext } from "@queve/ui-kit/context";
import "./page";

const API = "/api/queve/v1/projects/alg0r1tm0s/hello";

interface Sent {
  url: string;
  method: string;
  headers: Record<string, string>;
  credentials?: RequestCredentials;
  body: unknown;
}

/** A fetch that answers with `answer` and keeps what it was asked. */
function serve(answer: (sent: Sent) => [number, unknown]): Sent[] {
  const sent: Sent[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const request = { url, method: init.method ?? "GET", headers: (init.headers ?? {}) as Record<string, string>,
                      credentials: init.credentials, body: init.body ? JSON.parse(init.body as string) : undefined };
    sent.push(request);
    const [status, body] = answer(request);
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  }));
  return sent;
}

function mount(): HTMLElement {
  const element = document.createElement("queve-hello") as HTMLElement & { context: QueveContext };
  element.context = { project: { id: "alg0r1tm0s", address: "algoritmos" }, theme: "light", language: "es",
                      apiBase: "/api/queve/v1", getToken: async () => "jwt-1", navigate: () => {} } as QueveContext;
  document.body.append(element);
  return element;
}

describe("the page of «Saludos»", () => {
  it("a member without greetings sees the list empty and no form", async () => {
    const sent = serve(() => [200, { greetings: [], can_greet: false, max_name: 80 }]);
    const element = mount();
    expect(await screen.findByText("Todavía no hay saludos.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Saludos" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Saludar" })).not.toBeInTheDocument();
    expect(sent[0]).toMatchObject({ url: API, method: "GET", credentials: "omit", headers: { Authorization: "Bearer jwt-1" } });
    element.remove();
  });

  it("who may greet greets: the notice, the greeting in the list and the form empty again", async () => {
    const greetings: { id: number; name: string; text: string; created_at: string }[] = [];
    const sent = serve((request) => {
      if (request.method === "POST") {
        const name = (request.body as { name: string }).name;
        greetings.push({ id: 1, name, text: `[simulado] ${name}`, created_at: "2026-12-07T10:00:00Z" });
        return [201, greetings[0]];
      }
      return [200, { greetings, can_greet: true, max_name: 80 }];
    });
    const element = mount();
    await userEvent.type(await screen.findByLabelText("¿A quién saludo?"), "Ada");
    await userEvent.click(screen.getByRole("button", { name: "Saludar" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Saludo para «Ada» guardado.");
    expect(element.querySelector(".hello-list")).toHaveTextContent("Ada: [simulado] Ada");
    expect(screen.getByLabelText("¿A quién saludo?")).toHaveValue("");
    expect(screen.getByLabelText("¿A quién saludo?")).toHaveAttribute("maxlength", "80");
    const post = sent.find((s) => s.method === "POST")!;
    expect(post.body).toEqual({ name: "Ada" });
    expect(post.headers).toMatchObject({ Authorization: "Bearer jwt-1", "Content-Type": "application/json" });
    element.remove();
  });

  it("what the API refuses, it says: a name too long, a project that does not offer it", async () => {
    serve((request) => (request.method === "POST"
      ? [400, { error: { message: "El nombre tiene como mucho 80 caracteres.", code: "invalid_fields" } }]
      : [200, { greetings: [], can_greet: true, max_name: 80 }]));
    let element = mount();
    await userEvent.type(await screen.findByLabelText("¿A quién saludo?"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Saludar" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("como mucho 80");
    element.remove();

    serve(() => [404, { error: { message: "El proyecto no ofrece «Saludos».", code: "not_offered" } }]);
    element = mount();
    const notice = await screen.findByRole("alert");
    expect(notice).toHaveTextContent("El proyecto no ofrece «Saludos».");
    await waitFor(() => expect(notice.querySelector("li")).toHaveClass("warning"));
    expect(element.querySelector(".hello-list")).toBeNull();
    element.remove();
  });
});
