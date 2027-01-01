// An expert inside another web (docs/design/documents.md, 7; the messages of services/documents/templates/documents/
// widget.js, version 1). In a file of its own: inside another web the address lives in memory (app/router.ts) for the
// rest of the module.
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../app/App";
import { forgetDocuments } from "../sources/api";
import { API, rawList } from "../test/api";
import { makeBoot } from "../test/boot";
import { json, serve } from "@queve/ui-kit/testing";

const BASE = "/p/fisica/experts/a1b2c3d4e5/";
const WEB = "https://campus.example.org";
const DOCS = [
  { id: 1, slug: "normativa", title: "Normativa", url: `${BASE}docs/normativa`, kind: "md", pages: 0, inForce: true, public: true, version: 1, publishedAt: null, downloadable: true },
];

afterEach(() => {
  vi.unstubAllGlobals();
  forgetDocuments();
});

function sse(events: object[]): Response {
  return new Response(events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join(""), { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

/** A message of the web that embeds the expert (its frame's parent). */
function fromParent(parent: object, data: object, origin = WEB) {
  const event = new MessageEvent("message", { data: { version: 1, ...data }, origin });
  Object.defineProperty(event, "source", { value: parent });
  act(() => void window.dispatchEvent(event));
}

describe("inside another web", () => {
  it("is only this expert, asks the first question of ?q=, opens in queve, and its frame is enlarged, reduced or closed", async () => {
    const parent = { postMessage: vi.fn() };
    vi.stubGlobal("parent", parent);
    const sent = serve((r) => {
      if (r.url === `${API}a1b2c3d4e5/documents?widget=1`) return json(rawList(DOCS));
      if (r.url === `${API}a1b2c3d4e5/ask?widget=1`) return sse([{ type: "sources", sources: [] }, { type: "delta", text: "Dos." }, { type: "done", found: true }]);
      return undefined;
    });
    window.history.replaceState(null, "", `${BASE}embed?q=${encodeURIComponent("¿Cuántas convocatorias hay?")}`);
    const boot = makeBoot({ mode: "embed", embed: { origins: [WEB], login: false, loginUrl: "" },
                            viewer: { anonymous: true, member: false, manage: false, staff: false, restrictedHidden: true, loginUrl: "/login/", name: "" } },
                          { otherExperts: 2 });
    render(<App boot={boot} />);
    const user = userEvent.setup();
    expect(parent.postMessage).toHaveBeenCalledWith({ type: "queve:ready", version: 1 }, WEB);
    expect(screen.getByRole("link", { name: "Abrir en queve" })).toHaveAttribute("href", BASE);
    expect(screen.getByRole("link", { name: "Abrir en queve" })).toHaveAttribute("target", "_blank");
    // The first question, once, and every request says that it comes from the embedding.
    expect(await screen.findByText("Dos.")).toBeInTheDocument();
    expect(sent.filter((s) => s.url.startsWith(`${API}a1b2c3d4e5/ask`)).map((s) => s.url)).toEqual([`${API}a1b2c3d4e5/ask?widget=1`]);
    expect(sent.find((s) => s.url.includes("/ask"))!.body).toMatchObject({ question: "¿Cuántas convocatorias hay?" });
    // Only this expert: no switch to ask all the experts of the project.
    expect(await screen.findByRole("checkbox", { name: "Preguntar a Normativa" })).toBeChecked();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    // The buttons of the frame, only when the web says how it shows it; a web that is not authorised does not count.
    expect(screen.queryByRole("button", { name: "Ampliar" })).not.toBeInTheDocument();
    fromParent(parent, { type: "queve:mode", mode: "small" }, "https://otra.example.org");
    expect(screen.queryByRole("button", { name: "Ampliar" })).not.toBeInTheDocument();
    fromParent(parent, { type: "queve:mode", mode: "small" });
    await user.click(await screen.findByRole("button", { name: "Ampliar" }));
    expect(parent.postMessage).toHaveBeenLastCalledWith({ type: "queve:expand", version: 1 }, WEB);
    fromParent(parent, { type: "queve:mode", mode: "full" });
    await user.click(await screen.findByRole("button", { name: "Reducir" }));
    expect(parent.postMessage).toHaveBeenLastCalledWith({ type: "queve:shrink", version: 1 }, WEB);
    await user.click(screen.getByRole("button", { name: "Cerrar el experto" }));
    expect(parent.postMessage).toHaveBeenLastCalledWith({ type: "queve:close", version: 1 }, WEB);
    // The theme, from the web.
    fromParent(parent, { type: "queve:theme", theme: "dark" });
    await waitFor(() => expect(document.documentElement).toHaveAttribute("data-theme", "dark"));
  });
});
