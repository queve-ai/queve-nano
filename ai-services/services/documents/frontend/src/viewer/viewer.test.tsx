import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppContext } from "../app/context";
import { forgetDocuments } from "../sources/api";
import type { Source } from "../chat/types";
import { documentApi, rawDocument, rawList } from "../test/api";
import { makeBoot } from "../test/boot";
import { showsPdf, ViewerPanel } from "./ViewerPanel";
import { findBlocks } from "./highlight";

// It comes apart (lazy), with PDF.js, which jsdom cannot draw: without this, a test that ends before it arrives leaves it
// loading, and it fails when the window is gone («window is not defined»), with every test passed.
vi.mock("./PdfView", () => ({ default: ({ url }: { url: string }) => <div data-testid="pdf">{url}</div> }));

const DOC = {
  id: 1, slug: "guia", title: "Guía", url: "/p/fisica/experts/a1b2c3d4e5/docs/guia", kind: "docx", pages: 2,
  inForce: true, public: false, version: 2, publishedAt: "2026-11-20T10:00:00Z", downloadable: true, pdf: null as string | null,
  html: '<h2 id="plazos">Plazos</h2><p>Hasta el 15 de junio.</p>', outline: [{ level: 2, title: "Plazos", anchor: "plazos" }],
  official: true, source: { url: "https://www.example.org/guia", fetchedAt: "2026-11-19T10:00:00Z" }, norm: null,
};

/** The API: the list of the documents of the expert (to find it by its address), and the document. */
function serve(doc: typeof DOC) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) =>
    new Response(JSON.stringify(url.endsWith("/documents") ? rawList([doc]) : rawDocument(doc)), { status: 200 })));
}

function show(doc: typeof DOC, target = {}) {
  serve(doc);
  const onCitation = vi.fn();
  const boot = makeBoot();
  render(
    <AppContext.Provider value={{ boot, theme: "system", setTheme: () => {}, sidebarOpen: false, setSidebarOpen: () => {}, sidebarFolded: false, setSidebarFolded: () => {} }}>
      <ViewerPanel target={{ base: boot.base, doc: "guia", chunk: null, page: null, anchor: "", ...target }} onClose={() => {}} onCitation={onCitation} />
    </AppContext.Provider>,
  );
  return onCitation;
}

afterEach(() => {
  vi.unstubAllGlobals();
  forgetDocuments();
});

describe("the viewer", () => {
  it("without a PDF shows the text, the official source and the original", async () => {
    show(DOC);
    expect(await screen.findByRole("heading", { name: "Guía" })).toBeInTheDocument();
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
    expect(screen.getByTestId("document-text")).toHaveTextContent("Hasta el 15 de junio.");
    expect(screen.getByText(/prevalece la versión oficial/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Descargar el original (guia.docx)" }))
      .toHaveAttribute("href", `${documentApi(DOC)}/original?download=1`);
    expect(screen.queryByRole("link", { name: "Descargar en PDF" })).not.toBeInTheDocument();
  });

  it("with a PDF offers both tabs and both downloads, and moves between the citations", async () => {
    const citations = [1, 2, 3].map((n) => ({ n, url: `/x/docs/guia?hl=${n}` }) as unknown as Source);
    const onCitation = show({ ...DOC, pdf: `${DOC.url}/pdf` }, { citations, index: 1 });
    expect(await screen.findByRole("tab", { name: "PDF" })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByTestId("pdf")).toHaveTextContent(`${DOC.url}/pdf`);
    expect(screen.getByRole("link", { name: "Descargar en PDF" })).toHaveAttribute("href", `${DOC.url}/pdf?download=1`);
    expect(screen.getByText("Cita 2 de 3")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Cita siguiente" }));
    expect(onCitation).toHaveBeenCalledWith(citations[2], citations);
    await userEvent.click(screen.getByRole("tab", { name: "Texto" }));
    expect(screen.getByTestId("document-text")).toBeInTheDocument();
  });

  it("shows a Markdown or an HTML as text only, with its PDF to download, and enlarges itself over the app", async () => {
    const onWide = vi.fn();
    serve({ ...DOC, kind: "md", pdf: `${DOC.url}/pdf` });
    render(
      <AppContext.Provider value={{ boot: makeBoot(), theme: "system", setTheme: () => {}, sidebarOpen: false, setSidebarOpen: () => {}, sidebarFolded: false, setSidebarFolded: () => {} }}>
        <ViewerPanel target={{ base: makeBoot().base, doc: "guia", chunk: null, page: null, anchor: "" }} onClose={() => {}} onCitation={() => {}} onWide={onWide} />
      </AppContext.Provider>,
    );
    expect(await screen.findByTestId("document-text")).toHaveTextContent("Hasta el 15 de junio.");
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Descargar en PDF" })).toHaveAttribute("href", `${DOC.url}/pdf?download=1`);
    await userEvent.click(screen.getByRole("button", { name: "Ampliar el visor" }));
    expect(onWide).toHaveBeenCalledWith(true);
    expect(showsPdf({ kind: "md", pdf: "/x.pdf" })).toBe(false);
    expect(showsPdf({ kind: "html", pdf: "/x.pdf" })).toBe(false);
    expect(showsPdf({ kind: "pptx", pdf: "/x.pdf" })).toBe(true);
  });
});

describe("an element of the conversion", () => {
  it("is highlighted as a fragment, from its route in the API", async () => {
    const urls: string[] = [];
    const element = { id: "texts-1", document_id: 1, label: "text", anchor: "plazos", page: 1, text: "Hasta el 15 de junio.",
                      boxes: [[1, 0.1, 0.2, 0.3, 0.4]] };
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      urls.push(url);
      const body = url.endsWith("/documents") ? rawList([DOC]) : url.includes("/elements/") ? element : rawDocument(DOC);
      return new Response(JSON.stringify(body), { status: 200 });
    }));
    const boot = makeBoot();
    render(
      <AppContext.Provider value={{ boot, theme: "system", setTheme: () => {}, sidebarOpen: false, setSidebarOpen: () => {}, sidebarFolded: false, setSidebarFolded: () => {} }}>
        <ViewerPanel target={{ base: boot.base, doc: "guia", chunk: null, element: "texts-1", page: null, anchor: "" }} onClose={() => {}} onCitation={() => {}} />
      </AppContext.Provider>,
    );
    await waitFor(() => expect(document.querySelector(".hl")).toHaveTextContent("Hasta el 15 de junio."));
    expect(urls).toContain(`${documentApi(DOC)}/elements/texts-1`);
  });
});

describe("the highlight in the text", () => {
  it("finds the blocks of a fragment from the anchor of its section", () => {
    const box = document.createElement("div");
    box.innerHTML = '<h2 id="a">A</h2><p>Uno dos tres.</p><p>Cuatro **cinco**.</p><h2 id="b">B</h2><p>Seis.</p>';
    const found = findBlocks(box, "a", "Uno dos tres.\n\nCuatro cinco.");
    expect(found.map((el) => el.textContent)).toEqual(["Uno dos tres.", "Cuatro **cinco**."]);
  });
});
