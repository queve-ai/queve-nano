import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { makeBoot } from "../test/boot";
import { App } from "./App";
import { parse } from "./router";
import { apply, initialTheme, remember } from "@queve/ui-kit/theme";

describe("router", () => {
  const base = "/p/fisica/experts/a1b2c3d4e5/";
  const at = (pathname: string, search = "", hash = "") => parse(base, { pathname, search, hash });

  it("reads the addresses of an assistant", () => {
    expect(at(base)).toEqual({ name: "chat" });
    expect(at(base + "embed")).toEqual({ name: "chat" });
    expect(at(base + "docs/guia", "?p=3&hl=12", "#art-4")).toEqual({ name: "doc", base, doc: "guia", page: 3, highlight: 12, anchor: "art-4" });
    expect(at(base + "docs/guia", "?p=x")).toMatchObject({ page: null, highlight: null });
    expect(at(base + "manage/docs/guia/")).toEqual({ name: "manage", path: ["docs", "guia"] });
    expect(at("/p/otro/")).toEqual({ name: "unknown" });
  });

  it("reads an element of the conversion, to cite without the index", () => {
    expect(at(base + "docs/guia", "?el=texts-12")).toEqual({ name: "doc", base, doc: "guia", page: null, highlight: null, anchor: "", element: "texts-12" });
    expect(at(base + "docs/guia", "?el=../x")).not.toHaveProperty("element");
  });

  it("opens in the viewer the documents of the other experts of the project, only in queve", () => {
    const other = (pathname: string, project?: string) => parse(base, { pathname, search: "?hl=4", hash: "" }, project);
    expect(other("/p/fisica/experts/f6e5d4c3b2/docs/tema-1", "/p/fisica/experts/"))
      .toEqual({ name: "doc", base: "/p/fisica/experts/f6e5d4c3b2/", doc: "tema-1", page: null, highlight: 4, anchor: "" });
    // Inside another web there is no project: only this expert.
    expect(other("/p/fisica/experts/f6e5d4c3b2/docs/tema-1")).toEqual({ name: "unknown" });
    expect(other("/p/fisica/experts/f6e5d4c3b2/manage/", "/p/fisica/experts/")).toEqual({ name: "unknown" });
  });
});

describe("theme", () => {
  it("takes ?theme= and marks the theme in force in data-theme", () => {
    expect(initialTheme("?theme=dark")).toBe("dark");
    expect(initialTheme("?theme=nope")).toBe("system");
    // Without a menu to choose it (queve with a session), what was chosen in the menu of the app before 12/2026 does
    // not count: the theme chosen with the button of queve (config/site/theme.js), or the system.
    localStorage.setItem("queve.assistant.theme", "dark");
    expect(initialTheme("")).toBe("dark");
    expect(initialTheme("", false)).toBe("system");
    // One key for every interface: what was chosen in queve counts also where the app has its menu.
    localStorage.setItem("queve-theme", "light");
    expect(initialTheme("", false)).toBe("light");
    expect(initialTheme("")).toBe("light");
    localStorage.removeItem("queve-theme");
    localStorage.removeItem("queve.assistant.theme");
    const root = document.createElement("html");
    expect(apply("dark", root)).toBe("dark");
    expect(root.getAttribute("data-theme")).toBe("dark");
    apply("light", root);
    expect(root.getAttribute("data-theme")).toBe("light");
    apply("system", root);
    expect(root.getAttribute("data-theme")).toBe("light");
  });

  it("keeps the choice under the key of queve, and the system by forgetting it", () => {
    localStorage.setItem("queve.assistant.theme", "dark");
    remember("light");
    expect(localStorage.getItem("queve-theme")).toBe("light");
    expect(localStorage.getItem("queve.assistant.theme")).toBeNull();
    remember("system");
    expect(localStorage.getItem("queve-theme")).toBeNull();
  });
});

describe("app", () => {
  it("offers to report a problem where the boot says, and nowhere without a manager of the incidents", () => {
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    const { unmount } = render(<App boot={makeBoot({ notices: ["El chat va lento."] })} />);
    expect(screen.getByRole("link", { name: "Informar de un problema" }).getAttribute("href")).toMatch(/^\/report\/\?service=experts/);
    expect(screen.getByRole("link", { name: "¿Te afecta?" })).toBeInTheDocument();
    unmount();
    render(<App boot={makeBoot({ notices: ["El chat va lento."], reportUrl: null })} />);
    expect(screen.queryByRole("link", { name: "Informar de un problema" })).toBeNull();
    expect(screen.queryByRole("link", { name: "¿Te afecta?" })).toBeNull();
    expect(screen.getByText("El chat va lento.")).toBeInTheDocument();
  });

  it("paints the assistant and sets the title of the page", () => {
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    render(<App boot={makeBoot()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Normativa" })).toBeInTheDocument();
    expect(document.title).toBe("Normativa · queve");
  });

  it("folds the side bar into a strip, as LibreChat, and remembers it", async () => {
    window.history.replaceState(null, "", "/p/fisica/experts/a1b2c3d4e5/");
    localStorage.removeItem("queve:sidebar-folded");
    const { unmount } = render(<App boot={makeBoot({}, { hasDocuments: false })} />);
    await userEvent.click(screen.getByRole("button", { name: "Cerrar la barra lateral" }));
    expect(screen.queryByRole("heading", { name: "Documentos" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nueva conversación" })).toBeInTheDocument();
    expect(localStorage.getItem("queve:sidebar-folded")).toBe("1");
    unmount();
    render(<App boot={makeBoot({}, { hasDocuments: false })} />);
    await userEvent.click(screen.getByRole("button", { name: "Abrir la barra lateral" }));
    expect(screen.getByRole("button", { name: "Cerrar la barra lateral" })).toHaveAttribute("aria-expanded", "true");
    expect(localStorage.getItem("queve:sidebar-folded")).toBe("0");
  });
});
