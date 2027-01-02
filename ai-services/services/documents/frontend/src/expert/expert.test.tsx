// The root of an expert (docs/design/documents.md, 3): what the chat tests (chat/chat.test.tsx) leave out.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../app/App";
import { forgetDocuments } from "../sources/api";
import { API, rawDocument, rawList } from "../test/api";
import { makeBoot } from "../test/boot";
import { json, serve } from "@queve/ui-kit/testing";

const BASE = "/p/fisica/experts/a1b2c3d4e5/";
const DOCS = [
  { id: 1, slug: "normativa", title: "Normativa", url: `${BASE}docs/normativa`, kind: "md", pages: 0, inForce: true, public: false, version: 1, publishedAt: null, downloadable: true },
  { id: 2, slug: "guia", title: "Guía", url: `${BASE}docs/guia`, kind: "md", pages: 0, inForce: true, public: true, version: 1, publishedAt: null, downloadable: true },
];

afterEach(() => {
  vi.unstubAllGlobals();
  forgetDocuments();
});

describe("an expert", () => {
  it("without published documents, nobody asks it, and who manages it is sent to add them", async () => {
    serve(() => json({}));
    window.history.replaceState(null, "", BASE);
    const manager = makeBoot({ viewer: { ...makeBoot().viewer, manage: true } }, { hasDocuments: false });
    const { unmount } = render(<App boot={manager} />);
    expect(screen.getByText(/Este experto aún no tiene documentos publicados: nadie puede preguntarle/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Añade y publica sus documentos" })).toHaveAttribute("href", `${BASE}manage/`);
    expect(screen.getByLabelText("Tu pregunta")).toBeDisabled();
    expect(screen.getByLabelText("Tu pregunta")).toHaveAttribute("placeholder", "Publica algún documento para poder preguntar");
    unmount();
    render(<App boot={makeBoot({}, { hasDocuments: false })} />);
    expect(screen.getByText(/Este experto aún no tiene documentos publicados/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Añade y publica sus documentos" })).not.toBeInTheDocument();
  });

  it("opened at the address of a document, asks that document, until the scope is cleared", async () => {
    serve((r) => {
      if (r.url === `${API}a1b2c3d4e5/documents`) return json(rawList(DOCS));
      if (r.url === `${API}a1b2c3d4e5/documents/2`) {
        return json(rawDocument({ ...DOCS[1], pdf: null, html: "<p>La guía.</p>", outline: [], official: false, source: null, norm: null }));
      }
      return undefined;
    });
    window.history.replaceState(null, "", `${BASE}docs/guia`);
    render(<App boot={makeBoot()} />);
    const user = userEvent.setup();
    expect(await screen.findByTestId("document-text")).toHaveTextContent("La guía.");
    expect(await screen.findByText("Preguntas a «Guía»")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Preguntar a Guía" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Preguntar a Normativa" })).not.toBeChecked();
    expect(screen.getByLabelText("Tu pregunta")).toHaveAttribute("placeholder", "Pregunta a este documento o pide un resumen");
    expect(document.title).toBe("Guía · Normativa · queve");
    await user.click(screen.getByRole("button", { name: "Preguntar a todos los documentos" }));
    expect(screen.getByRole("checkbox", { name: "Preguntar a Normativa" })).toBeChecked();
    expect(screen.queryByText(/Preguntas a/)).not.toBeInTheDocument();
  });

  it("keeps the conversations in the server for who is in the project, and opens them whole", async () => {
    const kept = { id: "c1abcd", title: "¿Qué es un préstamo?", created_at: "2027-01-01T10:00:00Z", updated_at: "2027-01-01T10:00:00Z", api: "" };
    const messages = [{ id: "m1", role: "user", kind: "ask", text: "¿Qué es un préstamo?", sources: [], status: "done" },
                      { id: "m2", role: "assistant", kind: "ask", text: "Dejar un libro quince días.", sources: [], status: "done" }];
    serve((r) => {
      if (r.url === `${API}a1b2c3d4e5/documents`) return json(rawList(DOCS));
      if (r.url.endsWith("/a1b2c3d4e5/conversations")) return json({ object: "list", data: [kept] });
      if (r.url.endsWith("/a1b2c3d4e5/conversations/c1abcd")) return json({ ...kept, messages });
      return undefined;
    });
    window.history.replaceState(null, "", BASE);
    render(<App boot={makeBoot()} />);
    expect(await screen.findByText("Solo las ves tú, en cualquiera de tus dispositivos. Se borran a los 90 días sin usarlas.")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "¿Qué es un préstamo?" }));
    expect(await screen.findByText("Dejar un libro quince días.")).toBeInTheDocument();
  });

  it("keeps them in the browser for who is not", async () => {
    const asked = serve((r) => (r.url === `${API}a1b2c3d4e5/documents` ? json(rawList(DOCS)) : undefined));
    window.history.replaceState(null, "", BASE);
    render(<App boot={makeBoot({ viewer: { ...makeBoot().viewer, anonymous: true, member: false } })} />);
    await screen.findAllByText("Guía");
    expect(asked.some((r) => r.url.includes("conversations"))).toBe(false);
  });
});
